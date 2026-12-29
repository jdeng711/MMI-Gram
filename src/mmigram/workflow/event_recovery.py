"""
Explicit Offline Event Association & Derived-Batch Recovery.

Allows a researcher to associate completed canonical observations processed without an
earthquake event ID (``event_id="unknown"``) with a confirmed USGS earthquake event ID,
recalculate event-dependent regional bounds and finite-fault distances using cached USGS
products, and optionally reassess PDF template-induced duplicate flags offline -- without
overwriting original inference records, without executing Gemini API calls, and without
implying that the original model inference received earthquake context.
"""

from __future__ import annotations

import copy
import datetime
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Union

from ..core.models import EventConfig
from ..core.state import Coordinates
from ..geolocation.validator import validate_coordinates
from ..preprocess.hashing import DuplicateTracker
from ..review.queue import HumanReviewQueue
from ..seismology.rrup_calculator import RrupCalculator
from ..validation.validator import SITE_SPECIFIC_PRECISIONS
from .batch_runner import _assert_not_protected_archive
from .observation_loader import load_observations

MISSING_EVENT_CONTEXT_FLAG = "MISSING_EVENT_CONTEXT_AT_INFERENCE"


def _resolve_source_pdf_map(source_pdf_dir: Optional[Union[str, Path]]) -> Dict[str, Path]:
    """Index source PDFs by both SHA-256 and filename for deterministic offline reassessment."""
    if source_pdf_dir is None:
        return {}
    root = Path(source_pdf_dir)
    if not root.exists():
        raise FileNotFoundError(f"Source PDF directory not found: {root}")
    mapping: Dict[str, Path] = {}
    for p in sorted(root.glob("*.pdf")):
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        mapping[f"sha256:{sha}"] = p
        mapping[f"name:{p.name}"] = p
    return mapping


def _coords_from_dict(raw: Any) -> Optional[Coordinates]:
    if not isinstance(raw, dict):
        return None
    if raw.get("latitude") is None or raw.get("longitude") is None:
        return None
    return Coordinates(
        latitude=float(raw["latitude"]),
        longitude=float(raw["longitude"]),
        source=str(raw.get("source") or "document_parsed"),
        confidence=float(raw.get("confidence", 0.8)),
        is_authoritative=bool(raw.get("is_authoritative", False)),
        precision_level=str(raw.get("precision_level") or "unknown"),
    )


def associate_batch_event(
    inputs: Union[str, Path, Sequence[Union[str, Path]]],
    *,
    event_id: str,
    output_dir: Union[str, Path],
    assigned_by: str,
    notes: str = "",
    usgs_cache_dir: Union[str, Path] = "data/events",
    rupture_path: Optional[Union[str, Path]] = None,
    source_pdf_dir: Optional[Union[str, Path]] = None,
    review_queue_path: Optional[Union[str, Path]] = None,
) -> Dict[str, Any]:
    """
    Create derived observation records associating ``event_id="unknown"`` batches with a
    confirmed USGS earthquake event ID offline.

    Guarantees:
      - Original input files are NEVER overwritten or modified.
      - Conflicting non-unknown existing event IDs raise ValueError immediately.
      - Original event provenance (``original_event_id``, ``inference_had_event_context``)
        is preserved alongside the explicit researcher-authorized ``event_association``.
      - Observations inferred without event context receive ``MISSING_EVENT_CONTEXT_AT_INFERENCE``
        and remain ``REVIEW_REQUIRED`` (never auto-approved or silently promoted to ``ESTIMATED``).
      - Event-dependent regional coordinate bounds, finite-fault distances, and
        ``PHYSICS_RRUP_ANOMALY`` are recalculated from cached USGS products.
      - When ``source_pdf_dir`` is provided, PDF duplicate flags are reassessed offline
        using template-aware ``DuplicateTracker`` while preserving legitimate duplicates
        and all other scientific flags.
      - Unresolved processing failures are preserved in ``derived_batch_failures.json``.
    """
    target_event = str(event_id or "").strip()
    if not target_event or target_event.lower() == "unknown":
        raise ValueError("A concrete USGS earthquake event_id (not 'unknown') is required.")
    if not str(assigned_by or "").strip():
        raise ValueError("assigned_by (researcher identifier) is required for explicit event association.")

    out_dir = Path(output_dir)
    _assert_not_protected_archive(out_dir, "output_dir")

    # Refuse writing derived outputs on top of any input directory
    raw_inputs = [Path(inputs)] if isinstance(inputs, (str, Path)) else [Path(p) for p in inputs]
    resolved_out = out_dir.resolve()
    for inp in raw_inputs:
        inp_res = inp.resolve()
        if inp_res == resolved_out or (inp.is_file() and inp_res.parent == resolved_out):
            raise ValueError(
                f"Refusing to overwrite original input directory '{inp_res}'. "
                "Specify a separate --output-dir for derived recovery outputs."
            )

    # Load cached USGS event config offline (never auto-downloads or substitutes Myanmar)
    event_cfg = EventConfig.from_usgs(
        target_event,
        cache_dir=Path(usgs_cache_dir),
        allow_live_download=False,
        rupture_path=str(rupture_path) if rupture_path else None,
    )
    rupture = event_cfg.load_rupture()
    if rupture is None and event_cfg.epicenter is None:
        raise ValueError(
            f"No cached USGS event metadata or rupture geometry found for '{target_event}' under "
            f"'{usgs_cache_dir}'. Run 'mmigram fetch-usgs {target_event} --allow-network' first or pass --rupture."
        )
    rrup_calc = RrupCalculator(rupture_geojson=rupture, epicenter=event_cfg.epicenter)

    # Load canonical observations & failures (allow_mixed_events=False; explicit check below handles conflicts)
    load_res = load_observations(raw_inputs, event_id=None, allow_mixed_events=True)
    if not load_res.observations and not load_res.failed_records:
        raise ValueError("No canonical observations or failure records found in the provided inputs.")

    # Fail fast BEFORE writing anything if ANY observation belongs to a different concrete earthquake!
    for obs in load_res.observations:
        prov = obs.get("provenance") if isinstance(obs.get("provenance"), dict) else {}
        orig_ev = str(obs.get("event_id") or prov.get("event_id") or "unknown").strip() or "unknown"
        if orig_ev.lower() != "unknown" and orig_ev != target_event:
            raise ValueError(
                f"Conflicting event_id on '{obs.get('file_name')}': observation already belongs to "
                f"'{orig_ev}', refusing to associate with '{target_event}'."
            )

    # Optional offline template-aware duplicate reassessment using local source PDFs
    pdf_map = _resolve_source_pdf_map(source_pdf_dir)
    dedup_tracker: Optional[DuplicateTracker] = None
    calibrated_templates: List[str] = []
    if pdf_map:
        dedup_tracker = DuplicateTracker()
        unique_pdfs = sorted({p for p in pdf_map.values()})
        calibrated_templates = sorted(dedup_tracker.calibrate_batch_templates(unique_pdfs))

    out_dir.mkdir(parents=True, exist_ok=True)
    associated_at = datetime.datetime.now(datetime.timezone.utc).isoformat()

    # Sort deterministically by filename so duplicate reassessment order is reproducible
    ordered_obs = sorted(load_res.observations, key=lambda o: str(o.get("file_name") or ""))

    derived_observations: List[Dict[str, Any]] = []
    dedup_before_count = 0
    dedup_after_count = 0
    event_newly_associated_count = 0
    event_already_matching_count = 0
    rrup_recomputed_count = 0
    status_counts: Dict[str, int] = {}

    for raw_obs in ordered_obs:
        obs = copy.deepcopy(raw_obs)
        prov = obs.setdefault("provenance", {})
        orig_ev = str(obs.get("event_id") or prov.get("event_id") or "unknown").strip() or "unknown"
        had_event_context = orig_ev == target_event

        if had_event_context:
            event_already_matching_count += 1
        else:
            event_newly_associated_count += 1

        # 1. Record explicit researcher-authorized event association without erasing original provenance
        prov.setdefault("original_event_id", orig_ev)
        prov["inference_had_event_context"] = had_event_context
        prov["event_association"] = {
            "assigned_event_id": target_event,
            "original_event_id": orig_ev,
            "assigned_by": assigned_by,
            "assigned_at_utc": associated_at,
            "notes": notes,
            "offline_post_inference": True,
        }
        obs["event_id"] = target_event
        prov["event_id"] = target_event

        # 2. Extract existing flags, warnings, fatal_errors
        validation = obs.setdefault("validation", {})
        flags: List[str] = list(obs.get("flags") or validation.get("flags") or [])
        warnings: List[str] = list(validation.get("warnings") or [])
        fatal_errors: List[str] = list(validation.get("fatal_errors") or [])

        if "DUPLICATE_MEDIA" in flags:
            dedup_before_count += 1

        # 3. Optional offline template-aware duplicate reassessment
        if dedup_tracker is not None:
            sha = str(obs.get("sha256") or prov.get("sha256") or "")
            fname = str(obs.get("file_name") or "")
            pdf_path = pdf_map.get(f"sha256:{sha}") or pdf_map.get(f"name:{fname}")
            if pdf_path is not None:
                prev_dup = copy.deepcopy((obs.get("prepared") or {}).get("duplicate") or {})
                new_dup = dedup_tracker.check(pdf_path, sha256_hash=sha or None).to_dict()
                obs.setdefault("prepared", {})["duplicate"] = new_dup
                prov.setdefault("offline_reassessment", {})["duplicate_reassessment"] = {
                    "reassessed_at_utc": associated_at,
                    "previous_duplicate": prev_dup,
                    "reassessed_duplicate": new_dup,
                    "calibrated_template_stream_shas": calibrated_templates,
                }
                # Update ONLY the DUPLICATE_MEDIA flag and duplicate warning; preserve all other flags!
                flags = [f for f in flags if f != "DUPLICATE_MEDIA"]
                warnings = [w for w in warnings if "duplicate" not in w.lower()]
                if not new_dup.get("is_unique", True):
                    flags.append("DUPLICATE_MEDIA")
                    warnings.append(str(new_dup.get("reason", "Duplicate or near-duplicate media detected.")))

        if "DUPLICATE_MEDIA" in flags:
            dedup_after_count += 1

        # 4. Revalidate coordinates against target event regional bounds & recompute finite-fault distances
        geo = obs.setdefault("geographic_resolution", {})
        active_coords = _coords_from_dict(geo.get("coordinates"))
        flags = [f for f in flags if f not in ("COORDINATES_OUT_OF_REGION", "PHYSICS_RRUP_ANOMALY")]
        warnings = [
            w for w in warnings
            if "outside event regional bounds" not in w.lower()
            and "high intensity mmi" not in w.lower()
            and "finite-fault surface distance" not in w.lower()
        ]

        has_site_coords = False
        if active_coords is not None:
            checked = validate_coordinates(active_coords, region_bounds=event_cfg.region_bounds)
            geo["coordinates"] = checked.to_dict()
            if not checked.is_within_regional_bounds and event_cfg.region_bounds is not None:
                flags.append("COORDINATES_OUT_OF_REGION")
                warnings.append(checked.validation_error or "Coordinates outside event regional bounds.")
            has_site_coords = bool(
                checked.is_valid
                and checked.is_within_regional_bounds
                and checked.precision_level in SITE_SPECIFIC_PRECISIONS
            )
            geo["has_exportable_site_coordinates"] = has_site_coords

            if checked.is_valid:
                new_dist = rrup_calc.calculate_distances(checked.latitude, checked.longitude)
                obs["distances"] = new_dist
                geo["rrup_km"] = new_dist.get("rrup_km")
                geo["rtrace_km"] = new_dist.get("rtrace_km")
                geo["repi_km"] = new_dist.get("repi_km")
                geo["rhypo_km"] = new_dist.get("rhypo_km")
                rrup_recomputed_count += 1

                seis = obs.get("seismic_intensity") or {}
                mmi = seis.get("mmi_estimation")
                rrup_km = new_dist.get("rrup_km")
                if (
                    mmi is not None
                    and rrup_km is not None
                    and new_dist.get("distance_source") == "finite_fault_mesh"
                    and new_dist.get("has_finite_fault") is True
                ):
                    if (float(mmi) >= 9.0 and rrup_km > 80.0) or (float(mmi) >= 8.0 and rrup_km > 150.0):
                        flags.append("PHYSICS_RRUP_ANOMALY")
                        warnings.append(
                            f"High intensity MMI {mmi} at finite-fault surface distance Rrup={rrup_km:.1f} km "
                            "(check for basin amplification, liquefaction, or coordinate error)."
                        )

        # 5. Explicitly flag observations inferred without earthquake context (never auto-approve!)
        if not had_event_context:
            if MISSING_EVENT_CONTEXT_FLAG not in flags:
                flags.append(MISSING_EVENT_CONTEXT_FLAG)
            ctx_warn = (
                f"Original inference ran without earthquake event context (original_event_id='{orig_ev}'); "
                f"event '{target_event}' was associated offline by '{assigned_by}'. Verify event attribution "
                "during human review or rerun selectively."
            )
            if ctx_warn not in warnings:
                warnings.append(ctx_warn)

        # 6. Recompute canonical status & pre-review technical completeness
        unique_flags = list(dict.fromkeys(flags))
        seis = obs.get("seismic_intensity") or {}
        mmi = seis.get("mmi_estimation")
        abstained = bool(seis.get("abstained", mmi is None))
        review_flags = [f for f in unique_flags if f not in ("UNESTIMATED_INTENSITY",)]

        if fatal_errors:
            new_status = "REJECTED"
        elif abstained:
            new_status = "ABSTAINED"
        elif review_flags:
            new_status = "REVIEW_REQUIRED"
        else:
            new_status = "ESTIMATED"

        coords_disagree = bool(geo.get("coordinates_disagree", False))
        export_eligible = bool(
            new_status == "ESTIMATED"
            and mmi is not None
            and has_site_coords
            and not coords_disagree
        )
        review_required = new_status in ("REVIEW_REQUIRED", "REJECTED") or (
            new_status == "ABSTAINED"
            and (obs.get("analysis") or {}).get("relevance_decision") == "REVIEW_REQUIRED"
        )

        obs["status"] = new_status
        obs["flags"] = unique_flags
        obs["export_eligible"] = export_eligible
        validation["status"] = new_status
        validation["flags"] = unique_flags
        validation["warnings"] = warnings
        validation["fatal_errors"] = fatal_errors
        validation["export_eligible"] = export_eligible
        validation["technical_export_candidate"] = export_eligible

        hitl = obs.setdefault("human_in_the_loop", {})
        hitl["review_required"] = review_required
        hitl["triggers"] = warnings + fatal_errors
        if review_required and hitl.get("review_status") == "NOT_ENQUEUED":
            hitl["review_status"] = "UNREVIEWED"

        status_counts[new_status] = status_counts.get(new_status, 0) + 1
        derived_observations.append(obs)

        stem = Path(str(obs.get("file_name") or obs.get("observation_id") or "obs")).stem
        obs_id = str(obs.get("observation_id") or prov.get("sha256", "")[:16] or "unknown")[:16]
        out_file = out_dir / f"{stem}_{obs_id}_result.json"
        out_file.write_text(json.dumps(obs, indent=2), encoding="utf-8")

    # Preserve unresolved processing failures separately so downstream loaders & review queues see them
    preserved_failures: List[Dict[str, Any]] = []
    for fail in load_res.failed_records:
        fcopy = copy.deepcopy(fail)
        fcopy.setdefault("original_event_id", fcopy.get("event_id", "unknown"))
        fcopy["event_id"] = target_event
        fcopy["record_type"] = "PROCESSING_FAILURE"
        preserved_failures.append(fcopy)
    if preserved_failures:
        (out_dir / "derived_batch_failures.json").write_text(
            json.dumps({"failed_pages": preserved_failures}, indent=2),
            encoding="utf-8",
        )

    # Optional review queue sync (invalidates any prior approvals on changed event_id/provenance!)
    queue_summary: Optional[Dict[str, Any]] = None
    if review_queue_path is not None:
        rq_path = Path(review_queue_path)
        _assert_not_protected_archive(rq_path, "review_queue")
        queue = HumanReviewQueue(rq_path)
        queue_summary = queue.import_batch(out_dir, event_id=target_event)

    manifest = {
        "recovery_type": "offline_event_association",
        "event_id": target_event,
        "assigned_by": assigned_by,
        "assigned_at_utc": associated_at,
        "notes": notes,
        "source_inputs": [str(p) for p in raw_inputs],
        "output_dir": str(out_dir),
        "observations_processed": len(derived_observations),
        "event_newly_associated": event_newly_associated_count,
        "event_already_matching": event_already_matching_count,
        "preserved_failures": len(preserved_failures),
        "rrup_recomputed_count": rrup_recomputed_count,
        "duplicate_reassessment_performed": dedup_tracker is not None,
        "duplicate_flags_before": dedup_before_count,
        "duplicate_flags_after": dedup_after_count,
        "calibrated_template_stream_shas": calibrated_templates,
        "status_counts_after": status_counts,
        "review_queue_summary": queue_summary,
    }
    (out_dir / "recovery_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
