#!/usr/bin/env python3
"""
Local CLI wrapper for analyzing manually selected photographs through the single
canonical MMIGramPipeline (Prepare -> Analyze -> Finalize).

Defaults to offline mode ($0.00) unless both --live and --confirm-live-api are provided.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from mmigram.core.models import EventConfig
from mmigram.workflow.pipeline import MMIGramPipeline


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Analyze manually selected photographs via the canonical MMI-Gram pipeline."
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--manifest", "-m", type=str, help="Path to JSON manifest of photographs.")
    group.add_argument("--image", "-i", type=str, help="Path to a single photograph file.")

    parser.add_argument("--case-id", type=str, default=None)
    parser.add_argument("--source-url", type=str, default=None)
    parser.add_argument("--caption", type=str, default=None)
    parser.add_argument("--timestamp", type=str, default=None)
    parser.add_argument("--event-id", type=str, default="unknown")
    parser.add_argument("--lat", type=float, default=None)
    parser.add_argument("--lon", type=float, default=None)
    parser.add_argument("--source-attribution", type=str, default=None)
    parser.add_argument("--output-dir", "-o", type=str, default="data/photo_analysis_output")
    parser.add_argument("--live", action="store_true", help="Enable live Gemini inference.")
    parser.add_argument("--confirm-live-api", action="store_true", help="Required with --live.")
    parser.add_argument("--model", type=str, default="gemini-3.8-flash")
    parser.add_argument("--thinking-level", type=str, default="HIGH", choices=["HIGH", "MEDIUM", "LOW"])

    args = parser.parse_args()
    if args.live and not args.confirm_live_api:
        print("ERROR: --live requires explicit --confirm-live-api.", file=sys.stderr)
        return 2

    event = EventConfig(event_id=args.event_id or "unknown")
    pipeline = MMIGramPipeline(
        event=event,
        allow_live_api=bool(args.live and args.confirm_live_api),
        model_name=args.model,
        thinking_level=args.thinking_level,
    )

    out_dir = Path(args.output_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []
    if args.manifest:
        manifest_path = Path(args.manifest).resolve()
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))
        entries = manifest_data.get("examples") or manifest_data.get("items") or manifest_data
        for entry in entries:
            img_path = Path(entry["image_path"])
            if not img_path.is_absolute():
                img_path = (manifest_path.parent / img_path).resolve()
            rec = pipeline.process(
                img_path,
                case_id=entry.get("case_id"),
                caption=entry.get("caption"),
                source_url=entry.get("source_url"),
                source_attribution=entry.get("source_attribution"),
                reported_timestamp=entry.get("reported_timestamp"),
                user_latitude=entry.get("latitude"),
                user_longitude=entry.get("longitude"),
            )
            results.append(rec.to_dict())
    else:
        rec = pipeline.process(
            args.image,
            case_id=args.case_id,
            caption=args.caption,
            source_url=args.source_url,
            source_attribution=args.source_attribution,
            reported_timestamp=args.timestamp,
            user_latitude=args.lat,
            user_longitude=args.lon,
        )
        results.append(rec.to_dict())

    out_json = out_dir / "photo_analysis_results.json"
    out_json.write_text(json.dumps({"results": results}, indent=2), encoding="utf-8")
    print(f"Saved {len(results)} canonical observation record(s) to: {out_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
