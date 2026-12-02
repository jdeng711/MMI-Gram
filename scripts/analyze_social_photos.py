#!/usr/bin/env python3
"""
Standalone Trusted Local CLI for Manual Social Media Photograph Analysis.

Examples:
  # Dry-run 6-example demonstration pack ($0.00):
  PYTHONPATH="src:server:.clean_venv/lib/python3.13/site-packages" /opt/anaconda3/bin/python \
    scripts/analyze_social_photos.py --manifest data/social_demo/dryrun_examples/dryrun_manifest.json \
    --output-dir presentation_assets/social_demo_dryrun

  # Live inference on user-selected photographs (requires explicit --live --confirm-live-api):
  PYTHONPATH="src:server:.clean_venv/lib/python3.13/site-packages" /opt/anaconda3/bin/python \
    scripts/analyze_social_photos.py --manifest data/social_demo/manual_examples_manifest.json \
    --output-dir presentation_assets/social_demo_live --live --confirm-live-api

  # Single photograph live analysis:
  PYTHONPATH="src:server:.clean_venv/lib/python3.13/site-packages" /opt/anaconda3/bin/python \
    scripts/analyze_social_photos.py --image path/to/photo.jpg \
    --caption "..." --source-url "..." --timestamp "..." --event-id us7000pn9s \
    --source-attribution "..." --output-dir presentation_assets/social_demo_live --live --confirm-live-api
"""

from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "server"))
clean_venv_site = REPO_ROOT / ".clean_venv" / "lib" / "python3.13" / "site-packages"
if clean_venv_site.exists():
    sys.path.insert(0, str(clean_venv_site))

from mmigram.workflow.social_demo import (
    ManualSocialPhotoInput,
    ManualSocialMediaWorkflow,
    format_console_card,
    render_markdown_report,
    render_html_report,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="MMI-Gram Manual Social Media Demonstration CLI")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--manifest", "-m", type=str, help="Path to JSON manifest of selected photographs")
    group.add_argument("--image", "-i", type=str, help="Path to single photograph file")

    parser.add_argument("--case-id", type=str, default=None)
    parser.add_argument("--category", type=str, default=None)
    parser.add_argument("--source-url", type=str, default=None)
    parser.add_argument("--caption", type=str, default=None)
    parser.add_argument("--timestamp", type=str, default=None)
    parser.add_argument("--event-id", type=str, default=None)
    parser.add_argument("--lat", type=float, default=None)
    parser.add_argument("--lon", type=float, default=None)
    parser.add_argument("--source-attribution", type=str, default=None)
    parser.add_argument("--output-dir", "-o", type=str, default="presentation_assets/social_demo_output")

    mode_grp = parser.add_mutually_exclusive_group()
    mode_grp.add_argument("--dry-run", action="store_true", default=True, help="Offline dry-run preview (default, $0.00)")
    mode_grp.add_argument("--live", action="store_true", default=False, help="Live Gemini 3.8 Flash HIGH inference via AI Studio")
    parser.add_argument("--confirm-live-api", action="store_true", default=False, help="Required authorization flag for paid live API calls")
    parser.add_argument("--model", type=str, default="gemini-3.8-flash")
    parser.add_argument("--thinking-level", type=str, default="HIGH", choices=["HIGH", "MEDIUM", "LOW"])

    args = parser.parse_args()
    is_live = bool(args.live)
    if is_live and not args.confirm_live_api:
        print("\n❌ Live Execution Blocked: '--live' requires explicit user authorization '--confirm-live-api'.")
        print("   Re-run without '--live' for zero-cost dry-run demonstration.")
        return 1

    wf = ManualSocialMediaWorkflow(
        dry_run=not is_live,
        allow_live_api=(is_live and args.confirm_live_api),
        model_name=args.model,
        thinking_level=args.thinking_level,
        provider="ai_studio",
    )

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.manifest:
        summary = wf.analyze_manifest(args.manifest, output_dir=out_dir)
    else:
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
        summary = {
            "execution_mode": rec["execution_mode"],
            "total_photographs": 1,
            "estimated_count": 1 if rec["mmi_result"]["status"] == "ESTIMATED" else 0,
            "abstained_count": 1 if rec["mmi_result"]["status"] == "ABSTAINED" else 0,
            "total_estimated_cost_usd": rec["token_usage"].get("estimated_cost_usd", 0.0),
            "results": [rec],
        }
        (out_dir / "social_demo_results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        (out_dir / "social_demo_report.md").write_text(render_markdown_report(summary, out_dir), encoding="utf-8")
        (out_dir / "social_demo_report.html").write_text(render_html_report(summary, out_dir), encoding="utf-8")

    for rec in summary["results"]:
        print(format_console_card(rec))

    print(
        f"\nCompleted {summary['execution_mode'].upper()} run | "
        f"Photos: {summary['total_photographs']} | "
        f"Estimated: {summary['estimated_count']} | "
        f"Abstained: {summary['abstained_count']} | "
        f"Cost: ${summary['total_estimated_cost_usd']:.6f} USD"
    )
    print(f"Reports exported to: {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
