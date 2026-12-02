#!/usr/bin/env python3
"""
Generate a presentation-ready side-by-side comparison slide (PNG, 300 DPI)
and Markdown comparison summary from live manual social-media CLI results.
"""

from __future__ import annotations
import json
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
LIVE_DIR = REPO_ROOT / "presentation_assets" / "social_demo_live"
RESULTS_JSON = LIVE_DIR / "social_demo_results.json"


def wrap_bullets(items, width=54, max_items=4):
    lines = []
    for it in (items or [])[:max_items]:
        wrapped = textwrap.wrap(str(it), width=width)
        if wrapped:
            lines.append("• " + wrapped[0])
            for cont in wrapped[1:]:
                lines.append("  " + cont)
    return "\n".join(lines) if lines else "• None"


def main():
    if not RESULTS_JSON.exists():
        raise FileNotFoundError(f"Live results JSON not found: {RESULTS_JSON}")

    summary = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
    results = summary["results"]
    if len(results) < 2:
        raise ValueError(f"Expected 2 results, found {len(results)}")

    fig = plt.figure(figsize=(16, 10.5), dpi=300)
    fig.patch.set_facecolor("#f8fafc")

    fig.suptitle(
        "MMI-Gram Qualitative Social Media Demonstration: Blind Side-by-Side Comparison\n"
        "Model: Gemini 3.8 Flash (HIGH Thinking) via Google AI Studio | 10 Local USGS MMI Definitions | Zero Metadata Hints",
        fontsize=13.5,
        fontweight="bold",
        color="#0f172a",
        y=0.975,
    )

    for idx, rec in enumerate(results[:2]):
        photo = rec["original_photograph"]
        auth = rec["authenticity_assessment"]
        scr = rec["screening_provenance"]
        mmi_r = rec["mmi_result"]
        loc = rec["location_provenance"]
        tok = rec["token_usage"]

        # Image panel (top row)
        ax_img = fig.add_axes([0.04 + idx * 0.485, 0.54, 0.435, 0.35])
        im = Image.open(photo["file_path"])
        ax_img.imshow(im)
        ax_img.axis("off")

        mmi_str = f"MMI {mmi_r['mmi_estimation']}" if mmi_r["mmi_estimation"] is not None else "ABSTAINED (Null MMI)"
        conf_str = f"{mmi_r['raw_uncalibrated_confidence']:.2f} (Uncalibrated)" if mmi_r["raw_uncalibrated_confidence"] is not None else "N/A"
        badge_color = "#166534" if mmi_r["status"] == "ESTIMATED" else "#9a3412"

        ax_img.set_title(
            f"{rec['case_id']} — {mmi_str} | Raw Conf: {conf_str}",
            fontsize=11.5,
            fontweight="bold",
            color=badge_color,
            pad=8,
        )

        # Structured card (bottom row)
        ax_txt = fig.add_axes([0.04 + idx * 0.485, 0.04, 0.435, 0.48])
        ax_txt.set_xlim(0, 100)
        ax_txt.set_ylim(0, 100)
        ax_txt.axis("off")

        box = patches.FancyBboxPatch(
            (0.5, 0.5), 99, 99,
            boxstyle="round,pad=0.5,rounding_size=2.0",
            facecolor="white",
            edgecolor="#cbd5e1",
            linewidth=1.5,
        )
        ax_txt.add_patch(box)

        dmg_wrapped = "\n".join(textwrap.wrap(rec["ai_damage_description"], width=74)[:4])
        auth_det = auth.get("deterministic_metadata_status")
        auth_vis = auth.get("gemini_visual_status")
        auth_ind = auth.get("gemini_visual_indicators", [])
        auth_txt = wrap_bullets(auth_ind, width=70, max_items=3)
        rel_dec = scr.get("gemini_visual_assessment", {}).get("relevance_decision")
        ev_or_abs = (
            wrap_bullets(rec["supporting_evidence"], width=70, max_items=3)
            if rec["supporting_evidence"]
            else wrap_bullets([mmi_r.get("abstention_reason") or "Abstained"], width=70, max_items=2)
        )
        ev_hdr = "Supporting Evidence" if rec["supporting_evidence"] else "Abstention Reason"
        lim_txt = wrap_bullets(rec["scientific_limitations"], width=70, max_items=2)

        c = loc.get("active_coordinates")
        coord_s = f"({c['latitude']:.4f}, {c['longitude']:.4f})" if c else "UNKNOWN (Not Invented)"

        card_text = (
            f"PROVENANCE & SCREENING\n"
            f"• Deterministic Rules: Metadata Auth={auth_det}, Dup={photo['duplicate_status']}, Time=UNREPORTED\n"
            f"• Gemini Visual Gates: Authenticity={auth_vis} | Relevance={rel_dec}\n"
            f"• Visual Authenticity Indicators:\n{auth_txt}\n\n"
            f"DAMAGE INTERPRETATION & EVIDENCE\n"
            f"• Damage: {dmg_wrapped}\n"
            f"• {ev_hdr}:\n{ev_or_abs}\n\n"
            f"GEOLOCATION, COST & LIMITATIONS\n"
            f"• Coordinates: {coord_s} | Status: {loc['provenance_status']}\n"
            f"• Usage: {tok.get('calls', 0)} call(s), {tok.get('total_tokens', 0):,} tokens, USD {tok.get('estimated_cost_usd', 0.0):.5f}\n"
            f"• Limitations:\n{lim_txt}"
        )

        ax_txt.text(
            2.5, 97.0, card_text,
            ha="left", va="top",
            fontsize=7.9,
            color="#1e293b",
            linespacing=1.24,
            family="DejaVu Sans",
        )

    out_png = LIVE_DIR / "social_demo_comparison_slide.png"
    fig.savefig(out_png, dpi=300)
    plt.close(fig)
    print(f"Saved comparison slide: {out_png}")


if __name__ == "__main__":
    main()
