"""
Unified Command-Line Interface (CLI) for MMI-Gram.

Commands:
  demo       Run the self-contained offline StEER demonstration pipeline (zero credentials).
  analyze    Analyze a single StEER reconnaissance PDF document.
  batch      Process a directory of StEER reconnaissance PDFs for an event.
  check-env  Preflight verification of local dependencies and cloud credentials.
  test       Execute the complete offline test suite.

Examples:
  python -m mmigram.cli demo
  python -m mmigram.cli analyze --pdf data/events/us7000pn9s/inbound/test_page1.pdf
  python -m mmigram.cli batch --event-id us7000pn9s --inbound-dir data/events/us7000pn9s/inbound --pace 2.0
  python -m mmigram.cli check-env
  python -m mmigram.cli test
"""

from __future__ import annotations
import os
import sys
import time
import json
import argparse
from pathlib import Path
from typing import Optional, List

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from mmigram.workflow.general_steer_pipeline import GeneralSteerPipeline
from mmigram.workflow.steer_offline_pipeline import SteerOfflinePipeline
from mmigram.review.queue import HumanReviewQueue, DEFAULT_PERSISTENCE_PATH
from mmigram.telemetry.tracer import StructuredAgentLogger
from mmigram.adapters.crag_adapter import check_live_prerequisites
from mmigram.adapters.gemini_provider import (
    SUPPORTED_PROVIDERS,
    DEFAULT_PROVIDER,
    get_active_provider,
    set_active_provider,
    validate_provider_configuration,
)
from mmigram.comparison.comparator import BenchmarkComparator
from mmigram.workflow.social_demo import (
    ManualSocialPhotoInput,
    ManualSocialMediaWorkflow,
    format_console_card,
    render_markdown_report,
    render_html_report,
)

# Standard verified Vertex AI / Gemini models
VERIFIED_MODELS = [
    "gemini-3.8-flash",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
    "gemini-1.5-pro",
]
DEFAULT_MODEL = "gemini-3.8-flash"
DEFAULT_THINKING_LEVEL = "HIGH"
# Supported thinking levels for Gemini 3.8 Flash (Google does not support MINIMAL for this model)
SUPPORTED_THINKING_LEVELS = ["HIGH", "MEDIUM", "LOW"]
DEFAULT_REFERENCE_MODE = "full_scale"
SUPPORTED_REFERENCE_MODES = ["full_scale", "vector_search"]


def validate_model_identifier(model_name: Optional[str]) -> str:
    """Validate model identifier and display a cautionary note if unverified."""
    if not model_name:
        return DEFAULT_MODEL
    clean_name = model_name.strip()
    if clean_name not in VERIFIED_MODELS:
        print(f"⚠️  Note on Model Identifier: '{clean_name}' is not in the verified Vertex AI model registry.")
        print(f"   Known verified models: {', '.join(VERIFIED_MODELS)}.")
        print(f"   If live execution fails, override with: --model {DEFAULT_MODEL}\n")
    return clean_name


# ──────────────────────────────────────────────────────────────────────────────
# Subcommand: demo
# ──────────────────────────────────────────────────────────────────────────────
def cmd_demo(args: argparse.Namespace) -> int:
    """Run the offline demonstration pipeline."""
    print("=" * 80)
    print("🌍 MMI-GRAM: OFFLINE STEER LANGGRAPH DEMONSTRATION")
    print("⚙️ Mode: Self-contained offline replay (Zero cloud credentials required)")
    print("=" * 80)

    logger = StructuredAgentLogger(name="mmigram.demo", console_output=True)
    pipeline = SteerOfflinePipeline(logger=logger)
    result = pipeline.execute()
    summary = result.get("structured_summary", {})
    seis = summary.get("seismic_intensity", {})
    geo = summary.get("geographic_resolution", {})
    qc = summary.get("quality_control_audit", {})
    hitl = summary.get("human_in_the_loop", {})

    print("\n" + "=" * 80)
    print("📋 DEMONSTRATION WORKFLOW COMPLETED")
    print("=" * 80)
    print(f"Observation ID:     {summary.get('observation_id')}")
    print(f"MMI Estimation:     {seis.get('mmi_estimation')} (Confidence: {seis.get('confidence'):.2f})")
    print(f"Calibration Status: {'Calibrated' if seis.get('is_calibrated') else 'Uncalibrated (AI Estimate)'}")
    print(f"Coordinates:        Lat {geo.get('latitude'):.4f}, Lon {geo.get('longitude'):.4f}")
    print(f"Coordinate Origin:  Source: {geo.get('coordinate_source')} (Authoritative: {geo.get('is_authoritative')})")
    print(f"QC Status:          {qc.get('final_status')} | Flags: {qc.get('active_flags')}")
    print(f"Review Gate:        Status: {hitl.get('review_status')} | Triggers: {hitl.get('review_triggers')}")
    print("=" * 80)
    return 0


# ──────────────────────────────────────────────────────────────────────────────
# Subcommand: analyze
# ──────────────────────────────────────────────────────────────────────────────
def cmd_analyze(args: argparse.Namespace) -> int:
    """Analyze a single StEER PDF."""
    mode = "live" if args.live else "offline"
    model = validate_model_identifier(args.model)
    thinking_level = getattr(args, "thinking_level", DEFAULT_THINKING_LEVEL)
    reference_mode = getattr(args, "reference_mode", DEFAULT_REFERENCE_MODE)
    provider = getattr(args, "provider", DEFAULT_PROVIDER)

    if args.live and not args.confirm_live_api:
        print("\n❌ Live Execution Blocked: Running with '--live' requires explicit user authorization via '--confirm-live-api'.")
        print("This prevents accidental paid cloud invocations (Google AI Studio / Vertex AI).")
        return 1

    print("=" * 80)
    print("🌍 MMI-GRAM: STEER RECONNAISSANCE ANALYSIS")
    print(f"📄 Input File:  {args.pdf}")
    thinking_mode_str = f" [Thinking: {thinking_level}]" if ("3.8" in model or "gemini-3" in model) else ""
    provider_str = provider.replace("_", " ").title()
    print(f"⚙️ Mode:        {mode.upper()} {'(Offline Fixtures Only)' if mode == 'offline' else f'(Live {provider_str}: {model}{thinking_mode_str})'}")
    ref_desc = "All 10 MMI definitions without vector exclusions" if reference_mode == "full_scale" else "Top-k semantic similarity search"
    print(f"📚 Ref Mode:    {reference_mode.upper()} ({ref_desc})")
    if mode == "live":
        print(f"🔌 Provider:    {provider} (Distinguish offline development $0.00 from live API usage)")
    print("=" * 80)

    # Explicit CLI arguments strictly override .env configuration
    os.environ["GEMINI_MODEL"] = model
    os.environ["GEMINI_THINKING_LEVEL"] = thinking_level
    os.environ["MMI_REFERENCE_MODE"] = reference_mode
    os.environ["GEMINI_PROVIDER"] = provider
    set_active_provider(provider)

    logger = StructuredAgentLogger(name="mmigram.cli", console_output=not args.quiet)
    review_queue = HumanReviewQueue(persistence_file=args.review_db)

    pipeline = GeneralSteerPipeline(
        mode=mode,
        logger=logger,
        review_queue=review_queue,
        allow_live_api=(args.live and args.confirm_live_api),
        model_name=model,
        thinking_level=thinking_level,
        reference_mode=reference_mode,
        provider=provider,
    )

    t0 = time.time()
    try:
        result = pipeline.process_pdf(args.pdf)
    except PermissionError as pe:
        print(f"\n❌ Execution Blocked: {pe}")
        return 1
    except Exception as e:
        print(f"\n❌ Pipeline Error: {e}")
        import traceback
        traceback.print_exc()
        return 1
    duration_ms = (time.time() - t0) * 1000.0

    print("\n" + "=" * 80)
    print("📊 STRUCTURED ANALYSIS SUMMARY:")
    print("=" * 80)

    status = result.get("pipeline_status", "COMPLETED")
    if status == "FIXTURE_NOT_FOUND":
        print("⚠️ Status: FIXTURE_NOT_FOUND")
        print(f"File:    {result.get('file_name')}")
        print(f"Message: {result.get('message')}")
    elif status == "INVALID_PDF":
        print("❌ Status: INVALID_PDF")
        print(f"File:    {result.get('file_name')}")
        print(f"Error:   {result.get('error_message')}")
    else:
        prov = result.get("provenance", {})
        prov_label = "SYNTHETIC TEST FIXTURE" if prov.get("is_synthetic") else "AUTHENTIC STEER REPORT"
        print(f"Artifact Provenance:   {prov_label} (Baseline: {prov.get('baseline_type')})")
        sha_str = prov.get('source_sha256', 'N/A')
        short_sha = sha_str[:12] + "..." if len(sha_str) > 12 else sha_str
        thinking_str = f" [Thinking: {prov.get('thinking_level')}]" if prov.get('thinking_level') else ""
        print(f"Execution Provenance:  Mode: {prov.get('execution_mode', mode).upper()} | Model: {prov.get('model_identifier', 'N/A')}{thinking_str} | SHA256: {short_sha}")
        if prov.get("token_usage"):
            tu = prov["token_usage"]
            if tu.get("calls", 0) > 0 or tu.get("total_tokens", 0) > 0:
                print(f"Token Consumption:     Prompt: {tu.get('prompt_tokens', 0)} | Candidates: {tu.get('candidates_tokens', 0)} | Thinking: {tu.get('thoughts_tokens', 0)} | Total: {tu.get('total_tokens', 0)}")
        if prov.get("retrieval"):
            ret = prov["retrieval"]
            auth_str = "Yes (Official MMI Scale)" if ret.get("has_authoritative_reference") else "No"
            ref_mode_str = f" | Mode: {ret.get('reference_mode')}" if ret.get('reference_mode') else ""
            count_str = f" ({ret.get('document_count')} defs)" if ret.get('document_count') else ""
            print(f"Reference Retrieval:   Status: {ret.get('status')} | Source: {ret.get('source')}{ref_mode_str}{count_str} | Authoritative: {auth_str}")
        print(f"Document Text Status:  {result.get('document_extraction', {}).get('extraction_status')}")

        seis = result.get("seismic_intensity", {})
        mmi_display = seis.get('mmi_estimation') if seis.get('mmi_estimation') is not None else "UNESTIMATED (Requires Human Expert)"
        conf_display = f"{seis.get('confidence'):.2f}" if seis.get('confidence') is not None else "N/A"
        print(f"MMI Estimation:        {mmi_display} (Confidence: {conf_display})")
        print(f"Calibration Status:    {'Calibrated' if seis.get('is_calibrated') else 'Uncalibrated (AI Estimate)'}")

        geo = result.get("geographic_resolution", {})
        coords = geo.get("coordinates")
        doc_c = geo.get("document_coordinates")
        model_c = geo.get("model_coordinates")

        if coords and coords.get("latitude") is not None:
            print(f"Candidate Coords:      Lat {coords.get('latitude'):.4f}, Lon {coords.get('longitude'):.4f} (Source: {coords.get('source')})")
        else:
            print("Candidate Coords:      UNKNOWN (Coordinates could not be established)")

        if doc_c and doc_c.get("latitude") is not None:
            if not doc_c.get("is_valid", True) and doc_c.get("validation_error"):
                doc_str = f"Lat {doc_c.get('latitude'):.4f}, Lon {doc_c.get('longitude'):.4f} [INVALID: {doc_c.get('validation_error')}]"
            else:
                doc_str = f"Lat {doc_c.get('latitude'):.4f}, Lon {doc_c.get('longitude'):.4f}"
        else:
            doc_str = "None (No coordinates detected in document text)"

        if model_c and model_c.get("latitude") is not None:
            if not model_c.get("is_valid", True) and model_c.get("validation_error"):
                model_str = f"Lat {model_c.get('latitude'):.4f}, Lon {model_c.get('longitude'):.4f} [INVALID: {model_c.get('validation_error')}]"
            else:
                model_str = f"Lat {model_c.get('latitude'):.4f}, Lon {model_c.get('longitude'):.4f}"
        else:
            model_str = "Unknown (Model provided no coordinates)"

        print(f"Document Coords:       {doc_str}")
        print(f"Model Coords:          {model_str}")
        print(f"Location Status:       {geo.get('comparison_status', 'LOCATION_UNKNOWN')}")

        if geo.get("coordinates_disagree"):
            print(f"⚠️ Coordinate Conflict: {geo.get('discrepancy_details')}")

        qc = result.get("quality_control", {})
        print(f"Quality Control:       Status: {qc.get('status')} | Score: {qc.get('score')} | Flags: {qc.get('flags')}")

        hitl = result.get("human_in_the_loop", {})
        print(f"Human Review Queue:    Required: {hitl.get('review_required')} | Status: {hitl.get('review_status')}")
        if hitl.get("triggers"):
            print(f"Review Triggers:       {hitl.get('triggers')}")
        print(f"Queue Storage:         {args.review_db} (Pending in queue: {len(review_queue.get_pending())})")

    print(f"⏱️ Execution Time:      {duration_ms:.1f} ms")
    print("=" * 80)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        print(f"💾 Results saved to: {out_path}")

    return 0


# ──────────────────────────────────────────────────────────────────────────────
# Subcommand: batch
# ──────────────────────────────────────────────────────────────────────────────
def cmd_batch(args: argparse.Namespace) -> int:
    """Process a batch of StEER PDFs from an inbound directory."""
    inbound_dir = Path(args.inbound_dir)
    if not inbound_dir.exists() or not inbound_dir.is_dir():
        print(f"❌ Error: Inbound directory not found: {inbound_dir}")
        return 1

    pdf_files = sorted(list(inbound_dir.glob("*.pdf")))
    if not pdf_files:
        print(f"⚠️ Warning: No PDF files found in inbound directory: {inbound_dir}")
        return 0

    mode = "live" if args.live else "offline"
    model = validate_model_identifier(args.model)
    thinking_level = getattr(args, "thinking_level", DEFAULT_THINKING_LEVEL)
    reference_mode = getattr(args, "reference_mode", DEFAULT_REFERENCE_MODE)
    provider = getattr(args, "provider", DEFAULT_PROVIDER)
    pace = max(0.0, float(args.pace))

    if args.live and not args.confirm_live_api:
        print("\n❌ Live Batch Execution Blocked: Running with '--live' requires explicit user authorization via '--confirm-live-api'.")
        return 1

    print("=" * 80)
    print("🌍 MMI-GRAM: BATCH RECONNAISSANCE PROCESSING")
    print(f"📍 Event ID:       {args.event_id}")
    print(f"📁 Inbound Dir:    {inbound_dir} ({len(pdf_files)} documents found)")
    thinking_mode_str = f" [Thinking: {thinking_level}]" if ("3.8" in model or "gemini-3" in model) else ""
    provider_str = provider.replace("_", " ").title()
    print(f"⚙️ Mode:           {mode.upper()} {'(Strict Offline Fixtures)' if mode == 'offline' else f'(Live {provider_str}: {model}{thinking_mode_str})'}")
    ref_desc = "All 10 MMI definitions without vector exclusions" if reference_mode == "full_scale" else "Top-k semantic similarity search"
    print(f"📚 Ref Mode:       {reference_mode.upper()} ({ref_desc})")
    if mode == "live":
        print(f"🔌 Provider:       {provider} (Distinguish offline development $0.00 from live API usage)")
    if pace > 0:
        print(f"⏱️ Request Pacing: {pace:.1f}s between documents")
    print("=" * 80)

    # Explicit CLI arguments strictly override .env configuration
    os.environ["GEMINI_MODEL"] = model
    os.environ["GEMINI_THINKING_LEVEL"] = thinking_level
    os.environ["MMI_REFERENCE_MODE"] = reference_mode
    os.environ["GEMINI_PROVIDER"] = provider
    set_active_provider(provider)

    comparator = BenchmarkComparator(event_id=args.event_id)
    review_queue = HumanReviewQueue(persistence_file=args.review_db)
    logger = StructuredAgentLogger(name="mmigram.batch", console_output=False)

    pipeline = GeneralSteerPipeline(
        mode=mode,
        logger=logger,
        review_queue=review_queue,
        allow_live_api=(args.live and args.confirm_live_api),
        model_name=model,
        thinking_level=thinking_level,
        reference_mode=reference_mode,
        provider=provider,
    )

    out_dir = Path(args.output_dir) if args.output_dir else inbound_dir.parent / "results"
    out_dir.mkdir(parents=True, exist_ok=True)

    for i, pdf_path in enumerate(pdf_files, 1):
        print(f"[{i}/{len(pdf_files)}] Processing: {pdf_path.name} ... ", end="", flush=True)
        t0 = time.time()
        try:
            result = pipeline.process_pdf(pdf_path)
            duration_ms = (time.time() - t0) * 1000.0
            comparator.add_mmigram_result(result, duration_ms=duration_ms, model_name=model)

            status = result.get("pipeline_status", "COMPLETED")
            seis = result.get("seismic_intensity", {})
            mmi = seis.get("mmi_estimation")
            mmi_str = f"MMI {mmi}" if mmi is not None else "UNESTIMATED"
            print(f"Done ({duration_ms:.0f}ms) | {mmi_str} | Status: {status}")
        except Exception as e:
            duration_ms = (time.time() - t0) * 1000.0
            print(f"FAILED: {e}")

        if i < len(pdf_files) and pace > 0:
            time.sleep(pace)

    # Export batch results
    json_path = out_dir / f"{args.event_id}_mmigram_results.json"
    csv_path = out_dir / f"{args.event_id}_mmigram_summary.csv"
    comparator.export_json(json_path)
    comparator.export_csv(csv_path)

    print("\n" + "=" * 80)
    print("📊 BATCH PROCESSING COMPLETE")
    print(f"Processed:         {len(pdf_files)} documents")
    print(f"Results Exported:  {json_path}")
    print(f"Summary Table:     {csv_path}")
    print(f"Pending Reviews:   {len(review_queue.get_pending())} items in queue ({args.review_db})")
    print("=" * 80)
    return 0


# ──────────────────────────────────────────────────────────────────────────────
# Subcommand: check-env
# ──────────────────────────────────────────────────────────────────────────────
def cmd_check_env(args: argparse.Namespace) -> int:
    """Preflight check on environment configuration and credentials."""
    print("=" * 80)
    print("🔍 MMI-GRAM: ENVIRONMENT PREFLIGHT VERIFICATION")
    print("=" * 80)

    # Offline capability check
    try:
        import pypdf
        print(f"✅ pypdf installed (Version: {pypdf.__version__}) — Offline PDF parsing is operational.")
    except ImportError:
        print("❌ pypdf NOT installed — Run: pip install pypdf")

    # google-genai SDK check
    try:
        import google.genai
        print(f"✅ google-genai installed (Version: {google.genai.__version__}) — Gemini 3.8 Flash HIGH thinking is operational.")
    except ImportError:
        print("❌ google-genai NOT installed — Run: pip install google-genai")

    # Provider configurations
    active_p = get_active_provider()
    print(f"\n🔌 Active Gemini Provider: {active_p.upper()}")

    # 1. Google AI Studio check
    ai_studio_ok, ai_studio_missing = validate_provider_configuration("ai_studio")
    print("\n[Provider 1: Google AI Studio (Local Development Default)]")
    if ai_studio_ok:
        print("✅ Google AI Studio is configured (GEMINI_API_KEY detected).")
        print("   Direct local media ingestion: Active (zero GCS / service account dependencies).")
    else:
        print("⚠️  Google AI Studio is NOT configured:")
        for m in ai_studio_missing:
            print(f"   - {m}")

    # 2. Google Cloud Vertex AI check
    vertex_ok, vertex_missing = validate_provider_configuration("vertex_ai")
    print("\n[Provider 2: Google Cloud Vertex AI (Institutional / Cloud)]")
    if vertex_ok:
        print("✅ Vertex AI is configured (GCP Project ID and credentials detected).")
    else:
        print("⚠️  Vertex AI is NOT configured:")
        for m in vertex_missing:
            print(f"   - {m}")

    # MMI Reference definitions check
    from mmigram.seismology.mmi_reference import LocalMMIReference
    local_mmi = LocalMMIReference()
    scale_10 = local_mmi.retrieve_full_scale("usgs_10level_v1")
    scale_12 = local_mmi.retrieve_full_scale("full_12level_v1")
    print(f"\n📚 Local Seismic Reference Definitions:")
    print(f"✅ USGS 10-level scale loaded ({len(scale_10)} levels: I–X)")
    print(f"✅ Standard 12-level scale loaded ({len(scale_12)} levels: I–XII)")
    print("   Local inference operates without Pinecone or external vector index dependency.")

    # Billing Notice
    print("\n💳 Billing and Cost Notice:")
    print("   • Offline development mode: $0.00 (replays fixtures without API calls)")
    print("   • Live Google AI Studio requests: Free tier available, or billed per token on paid tier")
    print("   • Live Google Cloud Vertex AI: Billed per token via Google Cloud billing account")
    print("   • Live Google Maps geocoding: Billed per request via Google Maps Platform API key")

    print("\n🤖 Supported Verified Gemini Models:")
    for m in VERIFIED_MODELS:
        marker = " (Primary Default: Thinking Level HIGH)" if m == DEFAULT_MODEL else ""
        print(f"   • {m}{marker}")

    print("\n💾 Review Queue Persistent Location:")
    print(f"   • {DEFAULT_PERSISTENCE_PATH}")
    print("=" * 80)
    return 0


# ──────────────────────────────────────────────────────────────────────────────
# Subcommand: test
# ──────────────────────────────────────────────────────────────────────────────
def cmd_test(args: argparse.Namespace) -> int:
    """Run the offline test suite."""
    import unittest
    repo_root = Path(__file__).resolve().parents[2]
    tests_dir = repo_root / "tests"

    print("=" * 80)
    print("🧪 MMI-GRAM: RUNNING OFFLINE TEST SUITE")
    print(f"📂 Directory: {tests_dir}")
    print("=" * 80)

    loader = unittest.TestLoader()
    suite = loader.discover(str(tests_dir), pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    return 0 if result.wasSuccessful() else 1


# ──────────────────────────────────────────────────────────────────────────────
# Subcommands: analyze-photo & analyze-photo-batch (Manual Social Media Demo)
# ──────────────────────────────────────────────────────────────────────────────
def cmd_analyze_photo(args: argparse.Namespace) -> int:
    """Analyze a single manually selected earthquake photograph (offline dry-run default)."""
    is_live = bool(args.live)
    if is_live and not args.confirm_live_api:
        print("\n❌ Live Execution Blocked: '--live' requires explicit authorization via '--confirm-live-api'.")
        print("Run without '--live' (or with '--dry-run') for zero-cost offline preview.")
        return 1

    model = validate_model_identifier(args.model)
    thinking = getattr(args, "thinking_level", DEFAULT_THINKING_LEVEL)
    provider = getattr(args, "provider", DEFAULT_PROVIDER)

    wf = ManualSocialMediaWorkflow(
        dry_run=not is_live,
        allow_live_api=(is_live and args.confirm_live_api),
        model_name=model,
        thinking_level=thinking,
        provider=provider,
    )
    item = ManualSocialPhotoInput(
        image_path=args.image,
        case_id=args.case_id,
        category=args.category,
        source_url=args.source_url,
        caption=args.caption,
        reported_timestamp=args.timestamp,
        event_id=args.event_id,
        latitude=args.lat,
        longitude=args.lon,
        source_attribution=args.source_attribution,
    )
    rec = wf.analyze_photo(item)
    print(format_console_card(rec))

    if args.output_dir:
        out_d = Path(args.output_dir).resolve()
        out_d.mkdir(parents=True, exist_ok=True)
        summary = {
            "execution_mode": rec["execution_mode"],
            "total_photographs": 1,
            "estimated_count": 1 if rec["mmi_result"]["status"] == "ESTIMATED" else 0,
            "abstained_count": 1 if rec["mmi_result"]["status"] == "ABSTAINED" else 0,
            "total_estimated_cost_usd": rec["token_usage"].get("estimated_cost_usd", 0.0),
            "results": [rec],
        }
        (out_d / "social_demo_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        (out_d / "social_demo_report.md").write_text(render_markdown_report(summary, out_d), encoding="utf-8")
        (out_d / "social_demo_report.html").write_text(render_html_report(summary, out_d), encoding="utf-8")
        print(f"💾 Saved JSON/MD/HTML reports to: {out_d}")
    return 0


def cmd_analyze_photo_batch(args: argparse.Namespace) -> int:
    """Analyze a manifest JSON of manually selected social media photographs."""
    is_live = bool(args.live)
    if is_live and not args.confirm_live_api:
        print("\n❌ Live Execution Blocked: '--live' requires explicit authorization via '--confirm-live-api'.")
        print("Run with '--dry-run' for zero-cost offline demonstration.")
        return 1

    model = validate_model_identifier(args.model)
    thinking = getattr(args, "thinking_level", DEFAULT_THINKING_LEVEL)
    provider = getattr(args, "provider", DEFAULT_PROVIDER)

    wf = ManualSocialMediaWorkflow(
        dry_run=not is_live,
        allow_live_api=(is_live and args.confirm_live_api),
        model_name=model,
        thinking_level=thinking,
        provider=provider,
    )
    out_dir = Path(args.output_dir).resolve() if args.output_dir else None
    summary = wf.analyze_manifest(args.manifest, output_dir=out_dir)

    for rec in summary["results"]:
        print(format_console_card(rec))

    print(
        f"\nSummary: mode={summary['execution_mode'].upper()} | "
        f"total={summary['total_photographs']} | "
        f"estimated={summary['estimated_count']} | "
        f"abstained={summary['abstained_count']} | "
        f"cost=${summary['total_estimated_cost_usd']:.6f} USD"
    )
    if out_dir:
        print(f"💾 Reports saved to: {out_dir}")
    return 0


# ──────────────────────────────────────────────────────────────────────────────
# Main Argument Parser
# ──────────────────────────────────────────────────────────────────────────────
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mmigram",
        description="MMI-Gram: Agentic AI System for Earthquake Intensity Estimation",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # demo
    p_demo = subparsers.add_parser("demo", help="Run the self-contained offline demonstration")
    p_demo.set_defaults(func=cmd_demo)

    # analyze
    p_analyze = subparsers.add_parser("analyze", help="Analyze a single StEER reconnaissance PDF")
    p_analyze.add_argument("--pdf", "-p", required=True, type=str, help="Path to the PDF file")
    p_mode = p_analyze.add_mutually_exclusive_group()
    p_mode.add_argument("--offline", action="store_true", default=True, help="Run in strict offline mode (default)")
    p_mode.add_argument("--live", action="store_true", default=False, help="Run in live cloud mode")
    p_analyze.add_argument("--confirm-live-api", action="store_true", default=False, help="Explicit confirmation for paid live cloud calls")
    p_analyze.add_argument("--provider", type=str, default=DEFAULT_PROVIDER, choices=list(SUPPORTED_PROVIDERS), help=f"Gemini API provider backend (choices: {', '.join(SUPPORTED_PROVIDERS)}; default: {DEFAULT_PROVIDER})")
    p_analyze.add_argument("--model", type=str, default=DEFAULT_MODEL, help=f"Gemini model ID (default: {DEFAULT_MODEL})")
    p_analyze.add_argument("--thinking-level", type=str, default=DEFAULT_THINKING_LEVEL, choices=SUPPORTED_THINKING_LEVELS, help=f"Thinking level for Gemini 3.8 Flash (choices: {', '.join(SUPPORTED_THINKING_LEVELS)}; default: {DEFAULT_THINKING_LEVEL})")
    p_analyze.add_argument("--reference-mode", type=str, default=DEFAULT_REFERENCE_MODE, choices=SUPPORTED_REFERENCE_MODES, help=f"MMI reference retrieval mode (choices: {', '.join(SUPPORTED_REFERENCE_MODES)}; default: {DEFAULT_REFERENCE_MODE})")
    p_analyze.add_argument("--review-db", type=str, default=str(DEFAULT_PERSISTENCE_PATH), help="Path to review queue storage")
    p_analyze.add_argument("--output", "-o", type=str, default=None, help="Path to export JSON output")
    p_analyze.add_argument("--quiet", "-q", action="store_true", help="Quiet mode")
    p_analyze.set_defaults(func=cmd_analyze)

    # batch
    p_batch = subparsers.add_parser("batch", help="Batch process StEER reconnaissance PDFs for an event")
    p_batch.add_argument("--event-id", required=True, type=str, help="USGS ComCat event ID (e.g. us7000pn9s)")
    p_batch.add_argument("--inbound-dir", required=True, type=str, help="Path to directory containing inbound PDFs")
    p_mode_b = p_batch.add_mutually_exclusive_group()
    p_mode_b.add_argument("--offline", action="store_true", default=True, help="Run in strict offline mode (default)")
    p_mode_b.add_argument("--live", action="store_true", default=False, help="Run in live cloud mode")
    p_batch.add_argument("--confirm-live-api", action="store_true", default=False, help="Explicit confirmation for paid live cloud calls")
    p_batch.add_argument("--provider", type=str, default=DEFAULT_PROVIDER, choices=list(SUPPORTED_PROVIDERS), help=f"Gemini API provider backend (choices: {', '.join(SUPPORTED_PROVIDERS)}; default: {DEFAULT_PROVIDER})")
    p_batch.add_argument("--model", type=str, default=DEFAULT_MODEL, help=f"Gemini model ID (default: {DEFAULT_MODEL})")
    p_batch.add_argument("--thinking-level", type=str, default=DEFAULT_THINKING_LEVEL, choices=SUPPORTED_THINKING_LEVELS, help=f"Thinking level for Gemini 3.8 Flash (choices: {', '.join(SUPPORTED_THINKING_LEVELS)}; default: {DEFAULT_THINKING_LEVEL})")
    p_batch.add_argument("--reference-mode", type=str, default=DEFAULT_REFERENCE_MODE, choices=SUPPORTED_REFERENCE_MODES, help=f"MMI reference retrieval mode (choices: {', '.join(SUPPORTED_REFERENCE_MODES)}; default: {DEFAULT_REFERENCE_MODE})")
    p_batch.add_argument("--pace", type=float, default=0.0, help="Seconds to sleep between documents (e.g. 2.0)")
    p_batch.add_argument("--review-db", type=str, default=str(DEFAULT_PERSISTENCE_PATH), help="Path to review queue storage")
    p_batch.add_argument("--output-dir", type=str, default=None, help="Directory to export batch results and summary")
    p_batch.set_defaults(func=cmd_batch)

    # check-env
    p_check = subparsers.add_parser("check-env", help="Preflight check on dependencies and cloud setup")
    p_check.set_defaults(func=cmd_check_env)

    # test
    p_test = subparsers.add_parser("test", help="Execute the complete offline test suite")
    p_test.set_defaults(func=cmd_test)

    # analyze-photo
    p_photo = subparsers.add_parser("analyze-photo", help="Analyze a manually selected earthquake photograph (dry-run default)")
    p_photo.add_argument("--image", "-i", required=True, type=str, help="Path to local photograph (.jpg/.png/.webp)")
    p_photo.add_argument("--case-id", type=str, default=None, help="Optional scenario/case identifier")
    p_photo.add_argument("--category", type=str, default=None, help="Scenario category (e.g. severe_structural_damage, negative_control)")
    p_photo.add_argument("--source-url", type=str, default=None, help="Original social media post URL")
    p_photo.add_argument("--caption", type=str, default=None, help="Original post caption text")
    p_photo.add_argument("--timestamp", type=str, default=None, help="Reported timestamp ISO-8601 (never invented if omitted)")
    p_photo.add_argument("--event-id", type=str, default=None, help="USGS event ID (e.g. us7000pn9s)")
    p_photo.add_argument("--lat", type=float, default=None, help="Known latitude if available")
    p_photo.add_argument("--lon", type=float, default=None, help="Known longitude if available")
    p_photo.add_argument("--source-attribution", type=str, default=None, help="Source attribution (e.g. X @handle, Facebook)")
    p_photo.add_argument("--output-dir", "-o", type=str, default=None, help="Directory to export JSON, MD, and HTML reports")
    p_mode_ph = p_photo.add_mutually_exclusive_group()
    p_mode_ph.add_argument("--dry-run", action="store_true", default=True, help="Zero-cost offline preview (default)")
    p_mode_ph.add_argument("--live", action="store_true", default=False, help="Run live Gemini AI Studio inference")
    p_photo.add_argument("--confirm-live-api", action="store_true", default=False, help="Explicit user authorization for paid live calls")
    p_photo.add_argument("--provider", type=str, default=DEFAULT_PROVIDER, choices=list(SUPPORTED_PROVIDERS))
    p_photo.add_argument("--model", type=str, default=DEFAULT_MODEL)
    p_photo.add_argument("--thinking-level", type=str, default=DEFAULT_THINKING_LEVEL, choices=SUPPORTED_THINKING_LEVELS)
    p_photo.set_defaults(func=cmd_analyze_photo)

    # analyze-photo-batch
    p_pbatch = subparsers.add_parser("analyze-photo-batch", help="Analyze a manifest JSON of manually selected social media photographs")
    p_pbatch.add_argument("--manifest", "-m", required=True, type=str, help="Path to manifest JSON file")
    p_pbatch.add_argument("--output-dir", "-o", type=str, default=None, help="Directory to export JSON, MD, and HTML reports")
    p_mode_pb = p_pbatch.add_mutually_exclusive_group()
    p_mode_pb.add_argument("--dry-run", action="store_true", default=True, help="Zero-cost offline preview (default)")
    p_mode_pb.add_argument("--live", action="store_true", default=False, help="Run live Gemini AI Studio inference")
    p_pbatch.add_argument("--confirm-live-api", action="store_true", default=False, help="Explicit user authorization for paid live calls")
    p_pbatch.add_argument("--provider", type=str, default=DEFAULT_PROVIDER, choices=list(SUPPORTED_PROVIDERS))
    p_pbatch.add_argument("--model", type=str, default=DEFAULT_MODEL)
    p_pbatch.add_argument("--thinking-level", type=str, default=DEFAULT_THINKING_LEVEL, choices=SUPPORTED_THINKING_LEVELS)
    p_pbatch.set_defaults(func=cmd_analyze_photo_batch)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
