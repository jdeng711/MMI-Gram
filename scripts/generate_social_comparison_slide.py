#!/usr/bin/env python3
"""
Generate a high-readability presentation comparison slide (PNG & JPG, 300 DPI)
summarizing ONLY the essential findings from the blind two-photo live demo.
"""

from __future__ import annotations
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
LIVE_DIR = REPO_ROOT / "presentation_assets" / "social_demo_live"
RESULTS_JSON = LIVE_DIR / "social_demo_results.json"


def add_summary_row(ax, y_top: float, label: str, text_lines: list[str], label_color="#0f172a") -> float:
    """Render a clean labeled summary row and return next y position."""
    ax.text(3.5, y_top, label, ha="left", va="top", fontsize=12.0, fontweight="bold", color=label_color)
    body = "\n".join(text_lines)
    ax.text(3.5, y_top - 7.5, body, ha="left", va="top", fontsize=10.8, color="#1e293b", linespacing=1.42)
    return y_top - (10.5 + 7.2 * len(text_lines))


def main():
    if not RESULTS_JSON.exists():
        raise FileNotFoundError(f"Live results JSON not found: {RESULTS_JSON}")

    summary = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
    results = summary["results"]
    if len(results) < 2:
        raise ValueError(f"Expected 2 results, found {len(results)}")

    fig = plt.figure(figsize=(16, 9.5), dpi=300)
    fig.patch.set_facecolor("#f8fafc")

    # Slide Title
    fig.text(
        0.5, 0.96,
        "Manual Social Media Demo: Blind Authenticity & Intensity Screening",
        ha="center", va="top", fontsize=18, fontweight="bold", color="#0f172a",
    )
    fig.text(
        0.5, 0.922,
        "Gemini 3.8 Flash (HIGH Thinking) via Google AI Studio  |  Identical Neutral Prompt (Zero Hints)  |  10 Local USGS MMI Definitions",
        ha="center", va="top", fontsize=11.5, color="#475569",
    )

    for idx, rec in enumerate(results[:2]):
        photo = rec["original_photograph"]
        auth = rec["authenticity_assessment"]
        scr = rec["screening_provenance"]
        mmi_r = rec["mmi_result"]
        tok = rec["token_usage"]

        is_est = mmi_r["status"] == "ESTIMATED"
        accent = "#15803d" if is_est else "#b91c1c"
        pill_bg = "#dcfce7" if is_est else "#fee2e2"
        pill_ec = "#16a34a" if is_est else "#dc2626"

        x_left = 0.04 + idx * 0.485
        col_w = 0.435

        # Top Photo Panel
        ax_img = fig.add_axes([x_left, 0.50, col_w, 0.35])
        im = Image.open(photo["file_path"])
        ax_img.imshow(im)
        ax_img.axis("off")

        badge_text = (
            f"{rec['case_id']}:  AUTHENTIC  |  MMI {mmi_r['mmi_estimation']}  (Raw Conf: {mmi_r['raw_uncalibrated_confidence']:.2f})"
            if is_est
            else f"{rec['case_id']}:  SUSPICIOUS SYNTHETIC  |  ABSTAINED (Null MMI)"
        )
        ax_img.set_title(
            badge_text,
            fontsize=12.5,
            fontweight="bold",
            color=accent,
            pad=8,
            bbox=dict(boxstyle="round,pad=0.35", facecolor=pill_bg, edgecolor=pill_ec, linewidth=1.6),
        )

        # Clean Summary Card
        ax_card = fig.add_axes([x_left, 0.11, col_w, 0.37])
        ax_card.set_xlim(0, 100)
        ax_card.set_ylim(0, 100)
        ax_card.axis("off")

        box = patches.FancyBboxPatch(
            (0.5, 0.5), 99, 99,
            boxstyle="round,pad=0.6,rounding_size=2.2",
            facecolor="white",
            edgecolor=pill_ec if not is_est else "#cbd5e1",
            linewidth=1.8,
        )
        ax_card.add_patch(box)

        det_auth = auth.get("deterministic_metadata_status")
        vis_auth = auth.get("gemini_visual_status")
        rel_dec = scr.get("gemini_visual_assessment", {}).get("relevance_decision")

        if is_est:
            rows = [
                ("1. Screening (Deterministic vs. Gemini)", [
                    f"• EXIF Gate: {det_auth} (stripped EXIF)",
                    f"• Visual Gate: {vis_auth} → {rel_dec}",
                ], "#0f172a"),
                ("2. Key Visual Observations & Vulnerability", [
                    "• Glass bottles fallen from retail shelves; spilled dark liquid",
                    "• Legible Chinese & Korean signage/labels; racks stay plumb",
                    "• Vulnerability: unrestrained shelves without retaining bars",
                ], "#0f172a"),
                ("3. Output, Provenance & Cost", [
                    f"• MMI {mmi_r['mmi_estimation']} (MMI V contents effects) | Raw Conf: {mmi_r['raw_uncalibrated_confidence']:.2f}",
                    f"• Coords/Time: UNKNOWN (not invented) | {tok.get('total_tokens', 0):,} tok (USD {tok.get('estimated_cost_usd', 0.0):.4f})",
                ], "#166534"),
            ]
        else:
            rows = [
                ("1. Screening (Deterministic vs. Gemini)", [
                    f"• EXIF Gate: {det_auth} (stripped EXIF missed AI!)",
                    f"• Visual Gate: {vis_auth} → {rel_dec}",
                ], "#0f172a"),
                ("2. Key AI Artifacts Flagged by Gemini", [
                    "• Dry smoke/dust rising from street chasm during heavy rain",
                    "• Gale-bent trees vs. static pedestrian hair & clothing",
                    "• Garbled emergency lightbars/plates & neat bricks on road",
                ], "#0f172a"),
                ("3. Output, Provenance & Cost", [
                    "• Explicit ABSTAINED (Null MMI) — synthetic media excluded",
                    f"• Coords/Time: UNKNOWN (not invented) | {tok.get('total_tokens', 0):,} tok (USD {tok.get('estimated_cost_usd', 0.0):.4f})",
                ], "#991b1b"),
            ]

        y_cur = 93.0
        for lbl, tlines, col in rows:
            y_cur = add_summary_row(ax_card, y_cur, lbl, tlines, label_color=col)

    # Bottom Takeaway Banner
    ax_foot = fig.add_axes([0.04, 0.015, 0.92, 0.075])
    ax_foot.set_xlim(0, 100)
    ax_foot.set_ylim(0, 10)
    ax_foot.axis("off")
    foot_box = patches.FancyBboxPatch(
        (0.2, 0.5), 99.6, 9.0,
        boxstyle="round,pad=0.3,rounding_size=1.2",
        facecolor="#1e293b", edgecolor="none",
    )
    ax_foot.add_patch(foot_box)
    ax_foot.text(
        50, 5.0,
        "Takeaway: Stripped EXIF bypassed metadata rules on both photos; blind Gemini visual screening separated\nreal indoor shaking (MMI 5.2) from synthetic AI media (ABSTAINED) for USD 0.021 total.",
        ha="center", va="center", fontsize=11.0, fontweight="bold", color="white", linespacing=1.32,
    )

    out_png = LIVE_DIR / "social_demo_comparison_slide.png"
    out_jpg = LIVE_DIR / "social_demo_comparison_slide.jpg"
    fig.savefig(out_png, dpi=300)
    fig.savefig(out_jpg, dpi=300, pil_kwargs={"quality": 95})
    plt.close(fig)
    print(f"Saved readable comparison slides:\n  - {out_png}\n  - {out_jpg}")


if __name__ == "__main__":
    main()
