"""
Unified Local CLI for MMI-Gram.

Supports the canonical 3-stage scientific workflow (Prepare -> Analyze -> Finalize)
across PDFs, photographs, and videos:
  - mmigram fetch-usgs       Fetch or inspect cached USGS ComCat metadata & ShakeMap products
  - mmigram analyze          Analyze a single PDF, photograph, or video
  - mmigram batch            Run checkpointed multi-file inference (dry-run by default)
  - mmigram review           Inspect, approve, reject, or override queued observations
  - mmigram export-shakemap  Export qualified observations (applying review overrides) to ShakeMap GeoJSON
  - mmigram plot-mmi-rrup    Plot canonical MMI vs. Rrup with optional USGS DYFI & GMPE overlays
  - mmigram check-config     Verify packaged MMI reference definitions and provider configuration
  - mmigram test             Run the offline pytest suite
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from mmigram.core.models import EventConfig
from mmigram.geolocation.geocoding_adapter import DEFAULT_CACHE_PATH, GoogleMapsGeocodingAdapter
from mmigram.inference.gemini_provider import (
    DEFAULT_MODEL,
    DEFAULT_PROVIDER,
    DEFAULT_THINKING_LEVEL,
    get_session_telemetry,
    reset_session_telemetry,
    validate_provider_configuration,
)
from mmigram.review.queue import DEFAULT_PERSISTENCE_PATH, HumanReviewQueue
from mmigram.seismology.mmi_reference import LocalMMIReference, validate_scale_completeness
from mmigram.seismology.shakemap_exporter import ShakeMapExporter
from mmigram.seismology.usgs_products import USGSProductProvider
from mmigram.workflow.batch_runner import (
    BatchRunner,
    BatchRunnerConfig,
    _assert_not_protected_archive,
)
from mmigram.workflow.event_recovery import associate_batch_event
from mmigram.workflow.observation_loader import ObservationLoadResult, load_observations
from mmigram.workflow.pipeline import MMIGramPipeline


def _build_event_config(args: argparse.Namespace) -> EventConfig:
    rupture = Path(args.rupture) if getattr(args, "rupture", None) else None
    if getattr(args, "myanmar_event", False):
        return EventConfig.myanmar_2025(rupture_path=rupture)

    event_id = getattr(args, "event_id", None) or "unknown"
    origin_time = getattr(args, "origin_time", None)
    if event_id != "unknown":
        cache_dir = Path(getattr(args, "usgs_cache_dir", "data/events"))
        return EventConfig.from_usgs(
            event_id,
            cache_dir=cache_dir,
            allow_live_download=False,
            rupture_path=rupture,
            origin_time_utc=origin_time,
        )

    return EventConfig(
        event_id=event_id,
        origin_time_utc=origin_time,
        rupture_path=rupture,
    )


def _print_load_summary(load_res: ObservationLoadResult) -> None:
    s = load_res.summary()
    print(
        f"Loaded {s['loaded_count']} canonical observation(s) "
        f"[events={s['event_ids_found'] or ['unknown']}, "
        f"duplicates={s['duplicate_count']}, conflicts={s['conflict_count']}, "
        f"failed={s['failed_record_count']}, excluded_files={s['excluded_file_count']}, "
        f"malformed_files={s['malformed_file_count']}]",
        file=sys.stderr,
    )
    for conflict in load_res.conflicts:
        print(
            f"  WARNING (version conflict): {conflict.get('file_name')} ({conflict.get('dedupe_id')}) "
            f"first={conflict.get('first_source')} (MMI={conflict.get('first_mmi')}) vs "
            f"conflicting={conflict.get('conflicting_source')} (MMI={conflict.get('conflicting_mmi')})",
            file=sys.stderr,
        )
    for bad in load_res.malformed_files:
        print(
            f"  WARNING (malformed JSON): {bad.get('file')} -> {bad.get('error')}",
            file=sys.stderr,
        )


def _build_geocoding_adapter(args: argparse.Namespace) -> tuple[Optional[GoogleMapsGeocodingAdapter], bool]:
    enable_live = bool(getattr(args, "enable_geocoding", False))
    confirm_live = bool(getattr(args, "confirm_live_geocoding", False))
    cache_arg = getattr(args, "geocoding_cache", None)
    if enable_live and not confirm_live:
        print(
            "ERROR: Live Google Maps geocoding requires both --enable-geocoding and "
            "--confirm-live-geocoding to prevent accidental paid API calls.",
            file=sys.stderr,
        )
        raise SystemExit(2)
    if enable_live and confirm_live:
        return (
            GoogleMapsGeocodingAdapter(
                allow_live_geocoding=True,
                cache_path=Path(cache_arg) if cache_arg else DEFAULT_CACHE_PATH,
            ),
            True,
        )
    if cache_arg:
        return (
            GoogleMapsGeocodingAdapter(
                allow_live_geocoding=False,
                cache_path=Path(cache_arg),
            ),
            False,
        )
    return None, False


def _load_budget_ledger(ledger_path: Path) -> Dict[str, Any]:
    if not ledger_path.exists():
        return {
            "total_calls": 0,
            "failed_calls": 0,
            "total_prompt_tokens": 0,
            "total_candidates_tokens": 0,
            "total_thoughts_tokens": 0,
            "total_cached_tokens": 0,
            "total_tokens": 0,
            "cumulative_cost_usd": 0.0,
            "entries": [],
        }
    return json.loads(ledger_path.read_text(encoding="utf-8"))


def _save_budget_ledger(ledger_path: Path, ledger: Dict[str, Any]) -> None:
    import os
    import tempfile

    _assert_not_protected_archive(ledger_path, "budget_ledger")
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(ledger_path.parent), prefix=f".{ledger_path.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(ledger, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, ledger_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def cmd_analyze(args: argparse.Namespace) -> int:
    if args.live and not args.confirm_live_api:
        print(
            "ERROR: Live Gemini inference requires both --live and --confirm-live-api "
            "to prevent accidental paid API calls.",
            file=sys.stderr,
        )
        return 2

    if args.output:
        _assert_not_protected_archive(Path(args.output), "output")

    is_live = bool(args.live and args.confirm_live_api)
    budget_limit = float(getattr(args, "budget_limit", 0.50))
    request_reservation = float(getattr(args, "request_reservation", 0.05))
    ledger_path = Path(args.budget_ledger) if getattr(args, "budget_ledger", None) else None

    ledger: Optional[Dict[str, Any]] = None
    if is_live:
        if ledger_path is not None:
            _assert_not_protected_archive(ledger_path, "budget_ledger")
            ledger = _load_budget_ledger(ledger_path)
            spent = float(ledger.get("cumulative_cost_usd", 0.0))
        else:
            spent = 0.0
        remaining = budget_limit - spent
        if remaining < request_reservation:
            print(
                f"ERROR: Budget ceiling reached before request. Cumulative spend ${spent:.6f} USD "
                f"vs limit ${budget_limit:.2f} USD (required reservation ${request_reservation:.2f} USD).",
                file=sys.stderr,
            )
            return 3

    event = _build_event_config(args)
    review_queue = HumanReviewQueue(args.review_queue) if args.review_queue else None
    try:
        geocoding_adapter, allow_live_geo = _build_geocoding_adapter(args)
    except SystemExit as exc:
        return int(exc.code or 2)

    pipeline = MMIGramPipeline(
        event=event,
        allow_live_api=is_live,
        model_name=args.model,
        thinking_level=args.thinking_level,
        provider=args.provider,
        review_queue=review_queue,
        geocoding_adapter=geocoding_adapter,
        allow_live_geocoding=allow_live_geo,
        allow_url_expansion=bool(getattr(args, "allow_url_expansion", False)),
    )

    if is_live:
        reset_session_telemetry()

    try:
        record = pipeline.process(
            args.input_file,
            caption=args.caption,
            source_url=args.source_url,
            source_attribution=args.source_attribution,
            reported_timestamp=args.timestamp,
            user_latitude=args.lat,
            user_longitude=args.lon,
        )
        payload = record.to_dict()
    finally:
        if is_live and ledger_path is not None and ledger is not None:
            tel = get_session_telemetry()
            calls = int(tel.get("calls", 0))
            failed_calls = int(tel.get("failed_calls", 0))
            actual_cost = float(tel.get("estimated_cost_usd", 0.0))
            # Conservative floor if an attempt failed without usage metadata
            charged_cost = round(max(actual_cost, 0.01 * failed_calls), 6) if failed_calls else round(actual_cost, 6)
            ledger["total_calls"] = int(ledger.get("total_calls", 0)) + calls
            ledger["failed_calls"] = int(ledger.get("failed_calls", 0)) + failed_calls
            ledger["total_prompt_tokens"] = int(ledger.get("total_prompt_tokens", 0)) + int(tel.get("prompt_tokens", 0))
            ledger["total_candidates_tokens"] = int(ledger.get("total_candidates_tokens", 0)) + int(tel.get("candidates_tokens", 0))
            ledger["total_thoughts_tokens"] = int(ledger.get("total_thoughts_tokens", 0)) + int(tel.get("thoughts_tokens", 0))
            ledger["total_cached_tokens"] = int(ledger.get("total_cached_tokens", 0)) + int(tel.get("cached_tokens", 0))
            ledger["total_tokens"] = int(ledger.get("total_tokens", 0)) + int(tel.get("total_tokens", 0))
            ledger["cumulative_cost_usd"] = round(float(ledger.get("cumulative_cost_usd", 0.0)) + charged_cost, 6)
            ledger["budget_limit_usd"] = budget_limit
            ledger.setdefault("entries", []).append(
                {
                    "input_file": str(Path(args.input_file).name),
                    "event_id": event.event_id,
                    "calls": calls,
                    "failed_calls": failed_calls,
                    "charged_cost_usd": charged_cost,
                    "invocations": tel.get("invocations", []),
                }
            )
            _save_budget_ledger(ledger_path, ledger)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"Saved observation record to: {out_path}")

    seis = payload["seismic_intensity"]
    geo = payload["geographic_resolution"]
    print(f"Observation ID:   {payload['observation_id']}")
    print(f"File:             {payload['file_name']} ({payload['media_type']})")
    print(f"Status:           {payload['status']}")
    print(f"MMI Estimation:   {seis['mmi_estimation']} (abstained={seis['abstained']})")
    print(f"Raw Confidence:   {seis['confidence']} (uncalibrated model judgment; calibrated={seis['is_calibrated']})")
    print(f"Coordinates:      {geo['coordinates']}")
    print(f"Flags:            {payload['flags']}")
    print(
        f"Export Candidate: {payload['export_eligible']} "
        "(pre-review technical completeness; scientific ShakeMap export requires expert approval)"
    )
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    dry_run = not args.live
    if args.live and not args.confirm_live_api:
        print(
            "ERROR: Live batch inference requires both --live and --confirm-live-api.",
            file=sys.stderr,
        )
        return 2

    input_paths: List[Path] = []
    for raw in args.inputs:
        p = Path(raw)
        if p.is_dir():
            for ext in ("*.pdf", "*.jpg", "*.jpeg", "*.png", "*.webp"):
                input_paths.extend(sorted(p.glob(ext)))
        elif p.exists():
            input_paths.append(p)
        else:
            print(f"WARNING: Input path not found, skipping: {p}", file=sys.stderr)

    if not input_paths:
        print("ERROR: No supported input files found.", file=sys.stderr)
        return 1

    event = _build_event_config(args)
    try:
        geocoding_adapter, allow_live_geo = _build_geocoding_adapter(args)
    except SystemExit as exc:
        return int(exc.code or 2)
    allow_url_expansion = bool(getattr(args, "allow_url_expansion", False))

    out_dir = Path(args.output_dir)
    review_queue_path = (
        Path(args.review_queue)
        if getattr(args, "review_queue", None)
        else (out_dir / "review_queue.json")
    )
    review_queue: Optional[HumanReviewQueue] = None
    if not dry_run:
        _assert_not_protected_archive(review_queue_path, "review_queue")
        review_queue = HumanReviewQueue(review_queue_path)

    effective_buffer = min(0.50, round(float(args.budget_limit) * 0.10, 4))
    cfg = BatchRunnerConfig(
        run_mode=args.run_mode,
        event_id=event.event_id,
        provider=args.provider,
        model_id=args.model,
        thinking_level=args.thinking_level,
        budget_limit_usd=args.budget_limit,
        budget_safety_buffer_usd=effective_buffer,
        checkpoint_path=Path(args.checkpoint) if args.checkpoint else None,
        output_dir=out_dir,
    )
    runner = BatchRunner(config=cfg, dry_run=dry_run)

    def _factory() -> MMIGramPipeline:
        return MMIGramPipeline(
            event=event,
            allow_live_api=True,
            model_name=args.model,
            thinking_level=args.thinking_level,
            provider=args.provider,
            review_queue=review_queue,
            geocoding_adapter=geocoding_adapter,
            allow_live_geocoding=allow_live_geo,
            allow_url_expansion=allow_url_expansion,
        )

    runner.process_batch(
        input_paths,
        pipeline_factory=_factory,
        retry_failed_only=bool(getattr(args, "retry_failed", False)),
    )

    if not dry_run and review_queue is not None:
        # Sync any completed pages from prior/current runs + failed pages into the review queue
        for comp in runner.completed_pages.values():
            if not isinstance(comp, dict) or comp.get("dry_run"):
                continue
            status = str(comp.get("status") or "").upper()
            hitl = comp.get("human_in_the_loop") if isinstance(comp.get("human_in_the_loop"), dict) else {}
            if status == "ESTIMATED" or hitl.get("review_required"):
                obs_id = str(comp.get("observation_id") or str(comp.get("sha256") or "")[:16] or comp.get("file_name"))
                review_queue.check_and_enqueue(item_id=obs_id, state=comp, force=True)
        for fail in runner.failed_pages.values():
            f_sha = str(fail.get("sha256") or "")
            f_id = f_sha[:16] if f_sha else str(fail.get("item_key") or fail.get("file_name") or "failed")
            review_queue.record_processing_failure(f_id, fail)
        review_queue._save()

        print(f"[Review Queue]     {review_queue_path} ({len(review_queue.items)} items; "
              f"{len(review_queue.get_pending())} pending, {len(review_queue.get_processing_failures())} failed)")
        print("Next commands:")
        print(f"  mmigram review --queue-file {review_queue_path} list")
        print(f"  mmigram plot-mmi-rrup --input {out_dir} --output-dir {out_dir / 'plots'} --event-id {event.event_id}")
        print(
            f"  mmigram export-shakemap --input {out_dir} --output-dir {out_dir / 'shakemap_export'} "
            f"--event-id {event.event_id} --review-queue {review_queue_path} --require-expert-approval"
        )
        if runner.failed_pages:
            print(
                f"  # Reprocess {len(runner.failed_pages)} failed page(s) only: re-run 'mmigram batch ... --retry-failed'"
            )
    return 0


def cmd_review(args: argparse.Namespace) -> int:
    queue = HumanReviewQueue(args.queue_file)

    if args.review_action == "import-batch":
        try:
            summary = queue.import_batch(
                args.inputs,
                event_id=getattr(args, "event_id", None),
                include_abstained=bool(getattr(args, "include_abstained", False)),
                allow_mixed_events=bool(getattr(args, "allow_mixed_events", False)),
            )
        except (FileNotFoundError, ValueError) as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(summary, indent=2))
        return 0

    if args.review_action == "list":
        status_filter = getattr(args, "status", None)
        items = list(queue.items.values())
        if status_filter:
            target_s = status_filter.strip().upper()
            items = [it for it in items if it.status.upper() == target_s]
        if not items:
            print(f"Review queue is empty ({args.queue_file}).")
            return 0
        counts: Dict[str, int] = {}
        for it in queue.items.values():
            counts[it.status] = counts.get(it.status, 0) + 1
        print(f"Review Queue: {args.queue_file} | Totals: {counts}")
        for item in items:
            fname = item.data.get("file_name") if isinstance(item.data, dict) else None
            seis = item.data.get("seismic_intensity") if isinstance(item.data, dict) else None
            mmi = seis.get("mmi_estimation") if isinstance(seis, dict) else None
            obs_status = item.data.get("status") if isinstance(item.data, dict) else None
            print(
                f"- {item.item_id} | file={fname} | obs_status={obs_status} | mmi={mmi} "
                f"| review_status={item.status} | reviewer={item.reviewer_id} "
                f"| overridden_mmi={item.overridden_mmi} | triggers={len(item.triggers)}"
            )
        return 0

    if args.review_action == "approve":
        item = queue.approve(args.item_id, args.reviewer, notes=args.notes or "")
        print(f"Approved {item.item_id} by {item.reviewer_id}.")
        return 0

    if args.review_action == "reject":
        item = queue.reject(args.item_id, args.reviewer, reason=args.reason)
        print(f"Rejected {item.item_id} by {item.reviewer_id}.")
        return 0

    if args.review_action == "override-mmi":
        new_val: Optional[float] = None if args.abstain else args.mmi
        item = queue.override_mmi(args.item_id, args.reviewer, new_val, notes=args.notes)
        print(f"Overrode MMI for {item.item_id} -> {item.overridden_mmi} (by {item.reviewer_id}).")
        return 0

    if args.review_action == "override-coords":
        item = queue.override_coordinates(
            args.item_id, args.reviewer, args.lat, args.lon, notes=args.notes
        )
        print(
            f"Overrode coordinates for {item.item_id} -> "
            f"({args.lat}, {args.lon}) (by {item.reviewer_id})."
        )
        return 0

    return 1


def cmd_fetch_usgs(args: argparse.Namespace) -> int:
    products = (
        [p.strip() for p in args.products.split(",") if p.strip()]
        if getattr(args, "products", None)
        else None
    )
    provider = USGSProductProvider(
        cache_dir=Path(args.cache_dir),
        allow_live_download=bool(args.allow_network),
    )
    bundle = provider.fetch_event_bundle(args.event_id, products=products)
    print(json.dumps(bundle, indent=2))
    if bundle["metadata"] is None and not any(bundle["products"].values()):
        if not args.allow_network:
            print(
                f"NOTE: No cached USGS products found for '{args.event_id}' in '{args.cache_dir}'. "
                "Pass --allow-network to authorize live retrieval from USGS ComCat.",
                file=sys.stderr,
            )
        return 1
    return 0


def cmd_plot_mmi_rrup(args: argparse.Namespace) -> int:
    from mmigram.cartography.mmi_rrup_plotter import MMIRrupPlotter

    try:
        load_res = load_observations(
            args.input,
            event_id=args.event_id if args.event_id != "unknown" else None,
            allow_mixed_events=bool(getattr(args, "allow_mixed_events", False)),
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    _print_load_summary(load_res)
    observations = load_res.observations

    event_id = args.event_id
    if event_id == "unknown" and len(load_res.event_ids_found) == 1:
        event_id = load_res.event_ids_found[0]
    event_name = args.event_name
    stationlist = None
    attenuation_curves = None

    if args.stationlist:
        stationlist = json.loads(Path(args.stationlist).read_text(encoding="utf-8"))
    if args.attenuation_curves:
        attenuation_curves = json.loads(Path(args.attenuation_curves).read_text(encoding="utf-8"))

    if event_id != "unknown":
        provider = USGSProductProvider(cache_dir=Path(args.usgs_cache_dir), allow_live_download=False)
        if event_name is None:
            meta = provider.get_event_metadata(event_id)
            if meta and meta.get("title"):
                event_name = str(meta["title"])
        if stationlist is None:
            stationlist = provider.get_stationlist(event_id)
        if attenuation_curves is None:
            attenuation_curves = provider.get_attenuation_curves(event_id)

    plotter = MMIRrupPlotter(
        event_id=event_id,
        event_name=event_name,
        output_dir=Path(args.output_dir),
    )
    outputs = plotter.plot(
        observations=observations,
        output_dir=Path(args.output_dir),
        plot_basename=args.basename,
        official_stationlist=stationlist,
        attenuation_curves=attenuation_curves,
    )
    outputs["load_summary"] = load_res.summary()
    print(json.dumps(outputs, indent=2))
    return 0


def cmd_export_shakemap(args: argparse.Namespace) -> int:
    try:
        load_res = load_observations(
            args.input,
            event_id=args.event_id if args.event_id != "unknown" else None,
            allow_mixed_events=bool(getattr(args, "allow_mixed_events", False)),
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    _print_load_summary(load_res)
    observations = load_res.observations

    queue = HumanReviewQueue(args.review_queue) if args.review_queue else None
    rrup_calc = None
    rupture_path = Path(args.rupture) if getattr(args, "rupture", None) else None
    if rupture_path is None and args.event_id != "unknown":
        provider = USGSProductProvider(
            cache_dir=Path(getattr(args, "usgs_cache_dir", "data/events")),
            allow_live_download=False,
        )
        rupture_path = provider.get_product_path(args.event_id, "rupture.json")
    if rupture_path is not None and rupture_path.exists():
        from mmigram.seismology.rrup_calculator import RrupCalculator

        rup_data = json.loads(rupture_path.read_text(encoding="utf-8"))
        rrup_calc = RrupCalculator(rupture_geojson=rup_data)

    exporter = ShakeMapExporter(
        event_id=args.event_id,
        default_stddev=args.stddev,
        output_dir=args.output_dir,
    )
    stats = exporter.export_observations(
        observations=observations,
        output_dir=args.output_dir,
        filename=args.filename,
        require_expert_approval=args.require_expert_approval,
        review_queue=queue,
        rrup_calculator=rrup_calc,
        allow_non_live_exploratory=bool(getattr(args, "allow_non_live_exploratory", False)),
    )
    print(json.dumps(stats, indent=2))
    return 0


def cmd_associate_event(args: argparse.Namespace) -> int:
    try:
        manifest = associate_batch_event(
            inputs=args.inputs,
            event_id=args.event_id,
            output_dir=args.output_dir,
            assigned_by=args.assigned_by,
            notes=args.notes or "",
            usgs_cache_dir=args.usgs_cache_dir,
            rupture_path=args.rupture,
            source_pdf_dir=args.source_pdfs,
            review_queue_path=args.review_queue,
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(manifest, indent=2))
    return 0


def cmd_check_config(args: argparse.Namespace) -> int:
    ref = LocalMMIReference()
    docs = ref.retrieve_full_scale("usgs_10level_v1")
    ok_scale, msg_scale, _ = validate_scale_completeness(docs, expected_levels_count=10)
    print(f"MMI Reference (usgs_10level_v1): {'OK' if ok_scale else 'ERROR'} - {msg_scale}")

    ok_prov, missing = validate_provider_configuration(args.provider)
    print(f"Gemini Provider ({args.provider}): {'READY' if ok_prov else 'NOT CONFIGURED'}")
    for m in missing:
        print(f"  - {m}")
    print(f"Default Model: {DEFAULT_MODEL} (thinking={DEFAULT_THINKING_LEVEL})")
    return 0 if ok_scale else 1


def cmd_test(_args: argparse.Namespace) -> int:
    res = subprocess.run([sys.executable, "-m", "pytest"], check=False)
    return int(res.returncode)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mmigram",
        description="MMI-Gram canonical CLI for macroseismic intensity estimation and ShakeMap export.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # fetch-usgs
    p_fu = sub.add_parser(
        "fetch-usgs",
        help="Fetch (with --allow-network) or inspect cached USGS ComCat metadata and ShakeMap products.",
    )
    p_fu.add_argument("event_id", help="USGS earthquake event ID (e.g., us7000pn9s, us6000jllz).")
    p_fu.add_argument("--cache-dir", default="data/events", help="Local event cache root directory.")
    p_fu.add_argument(
        "--allow-network",
        action="store_true",
        help="Explicitly authorize live HTTP retrieval from USGS ComCat.",
    )
    p_fu.add_argument(
        "--products",
        default=None,
        help="Comma-separated ShakeMap products (default: rupture.json,stationlist.json,attenuation_curves.json,info.json,grid.xml).",
    )
    p_fu.set_defaults(func=cmd_fetch_usgs)

    # analyze
    p_an = sub.add_parser("analyze", help="Analyze a single PDF, photograph, or video.")
    p_an.add_argument("input_file", help="Path to local PDF, image, or video file.")
    p_an.add_argument("--live", action="store_true", help="Enable live Gemini API inference.")
    p_an.add_argument("--confirm-live-api", action="store_true", help="Explicit confirmation required with --live.")
    p_an.add_argument("--provider", default=DEFAULT_PROVIDER, choices=["ai_studio", "vertex_ai"])
    p_an.add_argument("--model", default=DEFAULT_MODEL)
    p_an.add_argument("--thinking-level", default=DEFAULT_THINKING_LEVEL, choices=["HIGH", "MEDIUM", "LOW"])
    p_an.add_argument("--event-id", default="unknown")
    p_an.add_argument("--origin-time", default=None, help="Event origin UTC ISO-8601 timestamp.")
    p_an.add_argument("--rupture", default=None, help="Optional path to USGS ShakeMap rupture.json.")
    p_an.add_argument("--usgs-cache-dir", default="data/events", help="Local USGS event cache directory.")
    p_an.add_argument("--myanmar-event", action="store_true", help="Use explicit 2025 Myanmar event config.")
    p_an.add_argument("--enable-geocoding", action="store_true", help="Enable optional live Google Maps Geocoding API.")
    p_an.add_argument(
        "--confirm-live-geocoding",
        action="store_true",
        help="Explicit confirmation required with --enable-geocoding for paid geocoding requests.",
    )
    p_an.add_argument("--allow-url-expansion", action="store_true", help="Allow SSRF-guarded expansion of shortened map links.")
    p_an.add_argument("--geocoding-cache", default=None, help="Optional JSON cache path for Google Maps geocoding.")
    p_an.add_argument("--caption", default=None)
    p_an.add_argument("--source-url", default=None)
    p_an.add_argument("--source-attribution", default=None)
    p_an.add_argument("--timestamp", default=None, help="Explicit ISO-8601 observation timestamp.")
    p_an.add_argument("--lat", type=float, default=None)
    p_an.add_argument("--lon", type=float, default=None)
    p_an.add_argument("--review-queue", default=None, help="Optional review queue JSON path.")
    p_an.add_argument("--output", default=None, help="Optional path to write JSON observation record.")
    p_an.add_argument("--budget-limit", type=float, default=0.50, help="Cumulative USD spending ceiling for live calls.")
    p_an.add_argument("--request-reservation", type=float, default=0.05, help="Conservative USD reservation per live request.")
    p_an.add_argument("--budget-ledger", default=None, help="Optional JSON ledger tracking cumulative live spend across CLI runs.")
    p_an.set_defaults(func=cmd_analyze)

    # batch
    p_ba = sub.add_parser("batch", help="Run checkpointed batch inference (dry-run by default).")
    p_ba.add_argument("inputs", nargs="+", help="Input files or directories.")
    p_ba.add_argument("--live", action="store_true", help="Run live Gemini API calls instead of dry-run.")
    p_ba.add_argument("--confirm-live-api", action="store_true", help="Explicit confirmation required with --live.")
    p_ba.add_argument("--provider", default=DEFAULT_PROVIDER, choices=["ai_studio", "vertex_ai"])
    p_ba.add_argument("--model", default=DEFAULT_MODEL)
    p_ba.add_argument("--thinking-level", default=DEFAULT_THINKING_LEVEL, choices=["HIGH", "MEDIUM", "LOW"])
    p_ba.add_argument("--run-mode", default="pilot")
    p_ba.add_argument("--budget-limit", type=float, default=3.00)
    p_ba.add_argument("--output-dir", default="data/runs/batch")
    p_ba.add_argument("--checkpoint", default=None)
    p_ba.add_argument(
        "--review-queue",
        default=None,
        help="Human review queue JSON path (defaults to <output-dir>/review_queue.json on live runs).",
    )
    p_ba.add_argument(
        "--retry-failed",
        action="store_true",
        help="Reprocess ONLY pages recorded as failed in the checkpoint, skipping already-completed pages.",
    )
    p_ba.add_argument("--event-id", default="unknown")
    p_ba.add_argument("--origin-time", default=None)
    p_ba.add_argument("--rupture", default=None)
    p_ba.add_argument("--usgs-cache-dir", default="data/events")
    p_ba.add_argument("--myanmar-event", action="store_true")
    p_ba.add_argument("--enable-geocoding", action="store_true")
    p_ba.add_argument("--confirm-live-geocoding", action="store_true")
    p_ba.add_argument("--allow-url-expansion", action="store_true")
    p_ba.add_argument("--geocoding-cache", default=None)
    p_ba.set_defaults(func=cmd_batch)

    # review
    p_rv = sub.add_parser("review", help="Manage human expert review queue.")
    p_rv.add_argument("--queue-file", default=str(DEFAULT_PERSISTENCE_PATH))
    rv_sub = p_rv.add_subparsers(dest="review_action", required=True)

    p_ls = rv_sub.add_parser("list", help="List review queue items and processing failures.")
    p_ls.add_argument("--status", default=None, help="Optional status filter (e.g., UNREVIEWED, APPROVED, PROCESSING_FAILED).")

    p_ib = rv_sub.add_parser(
        "import-batch",
        help="Build or update a review queue offline from completed batch directory(ies) or JSON files.",
    )
    p_ib.add_argument("inputs", nargs="+", help="One or more batch output directories or observation JSON files.")
    p_ib.add_argument("--event-id", default=None, help="Optional USGS event ID consistency check.")
    p_ib.add_argument(
        "--include-abstained",
        action="store_true",
        help="Also enqueue cleanly ABSTAINED observations (otherwise only ESTIMATED, REVIEW_REQUIRED, REJECTED, and failed records).",
    )
    p_ib.add_argument("--allow-mixed-events", action="store_true", help="Allow importing observations from multiple event IDs.")

    p_ap = rv_sub.add_parser("approve", help="Approve an observation.")
    p_ap.add_argument("item_id")
    p_ap.add_argument("--reviewer", required=True)
    p_ap.add_argument("--notes", default="")

    p_rj = rv_sub.add_parser("reject", help="Reject an observation.")
    p_rj.add_argument("item_id")
    p_rj.add_argument("--reviewer", required=True)
    p_rj.add_argument("--reason", required=True)

    p_om = rv_sub.add_parser("override-mmi", help="Override estimated MMI (1.0-10.0) or abstain.")
    p_om.add_argument("item_id")
    p_om.add_argument("--reviewer", required=True)
    p_om.add_argument("--mmi", type=float, default=None)
    p_om.add_argument("--abstain", action="store_true")
    p_om.add_argument("--notes", required=True)

    p_oc = rv_sub.add_parser("override-coords", help="Override coordinates with expert-verified lat/lon.")
    p_oc.add_argument("item_id")
    p_oc.add_argument("--reviewer", required=True)
    p_oc.add_argument("--lat", type=float, required=True)
    p_oc.add_argument("--lon", type=float, required=True)
    p_oc.add_argument("--notes", required=True)
    p_rv.set_defaults(func=cmd_review)

    # export-shakemap
    p_ex = sub.add_parser("export-shakemap", help="Export observations to ShakeMap 4.5 GeoJSON.")
    p_ex.add_argument(
        "--input",
        nargs="+",
        required=True,
        help="One or more observation JSON files, completed batch directories, or aggregated JSON collections.",
    )
    p_ex.add_argument("--output-dir", required=True)
    p_ex.add_argument("--filename", default="agent_mmi_dat.json")
    p_ex.add_argument("--event-id", default="unknown")
    p_ex.add_argument("--stddev", type=float, default=0.50)
    p_ex.add_argument("--review-queue", default=None, help="Apply expert approvals/overrides from this queue JSON.")
    p_ex.add_argument("--rupture", default=None, help="Optional rupture.json to recompute distances after coordinate overrides.")
    p_ex.add_argument("--usgs-cache-dir", default="data/events", help="Local USGS event cache directory.")
    p_ex.add_argument("--require-expert-approval", action="store_true")
    p_ex.add_argument("--allow-mixed-events", action="store_true", help="Allow loading observations from multiple event IDs.")
    p_ex.add_argument(
        "--allow-non-live-exploratory",
        action="store_true",
        help="Explicitly allow non-live/offline-replay records in exploratory (non-scientific) exports.",
    )
    p_ex.set_defaults(func=cmd_export_shakemap)

    # plot-mmi-rrup
    p_pl = sub.add_parser(
        "plot-mmi-rrup",
        help="Plot canonical MMI vs. Rrup with optional USGS DYFI & GMPE overlays.",
    )
    p_pl.add_argument(
        "--input",
        nargs="+",
        required=True,
        help="One or more observation JSON files, completed batch directories, or aggregated JSON collections.",
    )
    p_pl.add_argument("--output-dir", required=True, help="Directory for PDF, PNG, CSV, and JSON outputs.")
    p_pl.add_argument("--event-id", default="unknown", help="USGS earthquake event ID.")
    p_pl.add_argument("--event-name", default=None, help="Optional plot title event name (auto-hydrated from USGS cache if available).")
    p_pl.add_argument("--usgs-cache-dir", default="data/events", help="Local USGS event cache directory.")
    p_pl.add_argument("--stationlist", default=None, help="Optional explicit local USGS stationlist.json path.")
    p_pl.add_argument("--attenuation-curves", default=None, help="Optional explicit local USGS attenuation_curves.json path.")
    p_pl.add_argument("--basename", default="mmi_vs_rrup", help="Output filename stem.")
    p_pl.add_argument("--allow-mixed-events", action="store_true", help="Allow loading observations from multiple event IDs.")
    p_pl.set_defaults(func=cmd_plot_mmi_rrup)

    # associate-event
    p_ae = sub.add_parser(
        "associate-event",
        help="Offline recovery: associate event_id='unknown' batch outputs with a confirmed USGS event ID.",
    )
    p_ae.add_argument(
        "inputs",
        nargs="+",
        help="One or more batch output directories or canonical observation JSON files.",
    )
    p_ae.add_argument("--event-id", required=True, help="Confirmed USGS earthquake event ID (e.g., us6000t7zp).")
    p_ae.add_argument(
        "--output-dir",
        required=True,
        help="Separate directory for derived observation records (originals are never overwritten).",
    )
    p_ae.add_argument("--assigned-by", required=True, help="Researcher name/ID authorizing the event association.")
    p_ae.add_argument("--notes", default="", help="Optional provenance note documenting why this event ID applies.")
    p_ae.add_argument(
        "--source-pdfs",
        default=None,
        help="Optional directory of original source PDFs to reassess template-induced duplicate flags offline.",
    )
    p_ae.add_argument(
        "--review-queue",
        default=None,
        help="Optional review queue JSON path to populate/update (invalidates prior approvals on changed event_id).",
    )
    p_ae.add_argument("--usgs-cache-dir", default="data/events", help="Local USGS event cache directory.")
    p_ae.add_argument("--rupture", default=None, help="Optional explicit local rupture.json path.")
    p_ae.set_defaults(func=cmd_associate_event)

    # check-config
    p_ck = sub.add_parser("check-config", help="Verify local MMI reference assets and provider settings.")
    p_ck.add_argument("--provider", default=DEFAULT_PROVIDER, choices=["ai_studio", "vertex_ai"])
    p_ck.set_defaults(func=cmd_check_config)

    # test
    p_ts = sub.add_parser("test", help="Run the offline pytest test suite.")
    p_ts.set_defaults(func=cmd_test)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
