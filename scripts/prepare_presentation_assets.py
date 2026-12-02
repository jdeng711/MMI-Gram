#!/usr/bin/env python3
"""
MMI-Gram Presentation Preparation & Audit Correction Suite.

Preserves all original inference artifacts (commit aefb6a0) untouched and writes
all corrected metadata, restored genuine live single-page JSONs, corrected figures,
and curated presentation-ready assets into:
  - data/events/us7000pn9s/presentation_corrected/
  - presentation_assets/
"""

from __future__ import annotations
import csv
import hashlib
import json
import os
import re
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))
sys.path.insert(0, str(REPO_ROOT / "server"))

from mmigram.screening.recycled_gate import hamming_distance

# Preserve originals (read-only)
ORIG_RESULTS_DIR = REPO_ROOT / "data" / "events" / "us7000pn9s" / "full_dataset_results"
ORIG_CHECKPOINT_PATH = ORIG_RESULTS_DIR / "batch_checkpoint_full_live.json"
CLARA_BASELINE_PATH = REPO_ROOT / "tests" / "fixtures" / "usgs" / "agent_evaluations_myanmar.json"
USGS_DIR = REPO_ROOT / "data" / "events" / "us7000pn9s" / "usgs"
RUPTURE_JSON_PATH = USGS_DIR / "rupture.json"
ATTENUATION_JSON_PATH = USGS_DIR / "attenuation_curves.json"
STATIONLIST_JSON_PATH = USGS_DIR / "stationlist.json"
SENSITIVITY_DIR = REPO_ROOT / "data" / "events" / "us7000pn9s" / "sensitivity_p02"
BASELINE_RECON_DIR = REPO_ROOT / "data" / "events" / "us7000pn9s" / "baseline_recon"

# New non-overwriting output directories
CORRECTED_DIR = REPO_ROOT / "data" / "events" / "us7000pn9s" / "presentation_corrected"
CORRECTED_INDIV_DIR = CORRECTED_DIR / "individual_results"
PRESENTATION_DIR = REPO_ROOT / "presentation_assets"
FIGURES_OUT_DIR = PRESENTATION_DIR / "figures"

CONTENT_DHASH_CACHE = Path("/tmp/myanmar_content_dhashes.json")
LOCAL_DHASH_ARCHIVE = CORRECTED_DIR / "content_image_dhashes.json"


def parse_page_number(fname: str) -> int:
    m = re.search(r"(\d+)", fname)
    return int(m.group(1)) if m else -1


def load_content_dhash_map(sorted_page_keys: List[str]) -> Dict[str, List[Dict[str, Any]]]:
    """Load precomputed non-template content image dHashes or copy from /tmp cache."""
    if CONTENT_DHASH_CACHE.exists():
        shutil.copy2(CONTENT_DHASH_CACHE, LOCAL_DHASH_ARCHIVE)
    if LOCAL_DHASH_ARCHIVE.exists():
        with open(LOCAL_DHASH_ARCHIVE, "r", encoding="utf-8") as f:
            return json.load(f)

    # Fallback: run RecycledMediaGate directly if cache missing
    from mmigram.screening.recycled_gate import RecycledMediaGate
    pages_dir = Path("/Users/jasondeng/Downloads/Files/Harvard/F26/EPS 55/Final Project/2026_Macroseismic_AI_Myanmar/pages")
    gate = RecycledMediaGate()
    dhash_map: Dict[str, List[Dict[str, Any]]] = {}
    for fname in sorted_page_keys:
        p = pages_dir / fname
        if p.exists():
            hashes = gate._extract_content_dhashes(p)
            dhash_map[fname] = [{"dhash": h, "area": a} for h, a in hashes]
        else:
            dhash_map[fname] = []
    with open(LOCAL_DHASH_ARCHIVE, "w", encoding="utf-8") as f:
        json.dump(dhash_map, f, indent=2)
    return dhash_map


def recompute_duplicate_metadata(
    sorted_page_keys: List[str],
    content_dhashes: Dict[str, List[Dict[str, Any]]],
    threshold: int = 4,
) -> Dict[str, Dict[str, Any]]:
    """
    Deterministically recompute exact/near-duplicate metadata across all 222 PDFs
    with StEER template logos excluded.
    """
    seen_hashes: List[Tuple[str, Optional[str], str, str]] = []  # (dhash, sha16, fname, img_name)
    recomputed: Dict[str, Dict[str, Any]] = {}

    for fname in sorted_page_keys:
        imgs = content_dhashes.get(fname, [])
        valid_imgs = [im for im in imgs if "dhash" in im]
        primary_dh = valid_imgs[0]["dhash"] if valid_imgs else None

        best_dist: Optional[int] = None
        best_match_file: Optional[str] = None
        best_match_sha_equal = False

        for im in valid_imgs:
            dh = im["dhash"]
            sha16 = im.get("sha16")
            for prev_dh, prev_sha16, prev_file, _prev_iname in seen_hashes:
                if prev_file == fname:
                    continue
                dist = hamming_distance(dh, prev_dh)
                if dist <= threshold:
                    if best_dist is None or dist < best_dist:
                        best_dist = dist
                        best_match_file = prev_file
                        best_match_sha_equal = bool(sha16 and prev_sha16 and sha16 == prev_sha16)

        for im in valid_imgs:
            seen_hashes.append((im["dhash"], im.get("sha16"), fname, im.get("name", "content")))

        if best_match_file is not None and best_dist is not None:
            recomputed[fname] = {
                "status": "NEAR_DUPLICATE",
                "is_unique": False,
                "duplicate_of": best_match_file,
                "content_perceptual_hash": primary_dh,
                "hamming_distance": best_dist,
                "identical_image_stream": best_match_sha_equal,
                "content_image_count": len(valid_imgs),
                "reason": (
                    f"Content photograph matches '{best_match_file}' "
                    f"(dHash distance {best_dist} <= {threshold}; StEER logos excluded)."
                ),
            }
        elif not valid_imgs:
            recomputed[fname] = {
                "status": "UNIQUE",
                "is_unique": True,
                "duplicate_of": None,
                "content_perceptual_hash": None,
                "hamming_distance": None,
                "identical_image_stream": False,
                "content_image_count": 0,
                "reason": "No non-template content photographs present (StEER logos excluded).",
            }
        else:
            recomputed[fname] = {
                "status": "UNIQUE",
                "is_unique": True,
                "duplicate_of": None,
                "content_perceptual_hash": primary_dh,
                "hamming_distance": None,
                "identical_image_stream": False,
                "content_image_count": len(valid_imgs),
                "reason": "Content photographs are unique within the 222-document corpus (StEER logos excluded).",
            }

    return recomputed


def restore_genuine_individual_files(completed_pages: Dict[str, Any]) -> Dict[str, Any]:
    """
    Restore genuine live JSON results from batch_checkpoint_full_live.json into
    presentation_corrected/individual_results/ (fixing the 5 simulated files without
    touching original full_dataset_results/).
    """
    CORRECTED_INDIV_DIR.mkdir(parents=True, exist_ok=True)
    restored_five = []
    total_written = 0
    for fname, res in completed_pages.items():
        stem = Path(fname).stem
        out_path = CORRECTED_INDIV_DIR / f"{stem}_result.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=2)
        total_written += 1
        if fname in {"page-8.pdf", "page-22.pdf", "page-26.pdf", "page-47.pdf", "page-76.pdf"}:
            restored_five.append({
                "file_name": fname,
                "restored_path": str(out_path.relative_to(REPO_ROOT)),
                "pipeline_status": res.get("screening", {}).get("relevance_decision") or res.get("pipeline_status"),
                "baseline_type": res.get("provenance", {}).get("baseline_type"),
                "model_identifier": res.get("provenance", {}).get("model_identifier"),
                "mmi_estimation": res.get("seismic_intensity", {}).get("mmi_estimation"),
                "dry_run": res.get("dry_run", False),
            })
    return {"total_written": total_written, "restored_five_pilot_files": restored_five}


def load_rupture_geometry() -> Tuple[List[Tuple[float, float]], Tuple[float, float]]:
    if not RUPTURE_JSON_PATH.exists():
        return [], (22.011, 95.9363)
    with open(RUPTURE_JSON_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    meta = data.get("metadata", {})
    epicenter = (meta.get("lat", 22.011), meta.get("lon", 95.9363))
    coords = data["features"][0]["geometry"]["coordinates"][0][0]
    surface_trace = [(pt[1], pt[0]) for pt in coords if len(pt) >= 3 and pt[2] == 0.0]
    return surface_trace, epicenter


def load_usgs_attenuation_and_dyfi() -> Tuple[Dict[str, Any], List[Tuple[float, float]], List[Tuple[float, float]]]:
    att = {}
    if ATTENUATION_JSON_PATH.exists():
        with open(ATTENUATION_JSON_PATH, "r", encoding="utf-8") as f:
            att = json.load(f)

    dyfi_pts: List[Tuple[float, float]] = []
    seismic_pts: List[Tuple[float, float]] = []
    if STATIONLIST_JSON_PATH.exists():
        with open(STATIONLIST_JSON_PATH, "r", encoding="utf-8") as f:
            st = json.load(f)
        for feat in st.get("features", []):
            props = feat.get("properties", {})
            stype = props.get("station_type", "")
            raw_int = props.get("intensity")
            raw_rrup = props.get("distances", {}).get("rrup") or props.get("distance")
            if raw_int is not None and raw_rrup is not None:
                try:
                    fi = float(raw_int)
                    fr = float(raw_rrup)
                    if fr > 0.0 and 1.0 <= fi <= 12.0:
                        if stype == "macroseismic":
                            dyfi_pts.append((fr, fi))
                        elif stype == "seismic":
                            seismic_pts.append((fr, fi))
                except (ValueError, TypeError):
                    pass
    return att, dyfi_pts, seismic_pts


def build_corrected_records(
    chk_data: Dict[str, Any],
    clara_list: List[Dict[str, Any]],
    recomputed_dups: Dict[str, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    completed_pages = chk_data.get("completed_pages", {})
    clara_by_num = {parse_page_number(c["file_name"]): c for c in clara_list if parse_page_number(c.get("file_name", "")) > 0}
    sorted_keys = sorted(completed_pages.keys(), key=lambda k: (parse_page_number(k), k))

    records = []
    for fname in sorted_keys:
        res = completed_pages[fname]
        pnum = parse_page_number(fname)
        clara_item = clara_by_num.get(pnum)

        prov = res.get("provenance", {})
        ret = prov.get("retrieval", {}) or {}
        screen = res.get("screening", {}) or {}
        rel_dec = screen.get("relevance_decision") or res.get("pipeline_status", "UNKNOWN")
        dec_reasons = screen.get("decision_reasons", []) or []

        # Sub-categorize screening outcomes honestly
        if rel_dec == "ESTIMABLE":
            screening_subcat = "ESTIMABLE_STRUCTURAL"
        elif rel_dec == "NOT_ESTIMABLE":
            screening_subcat = "NOT_ESTIMABLE_MAP_OR_TITLE"
        elif any("does not contain recognized" in r for r in dec_reasons):
            screening_subcat = "REVIEW_REQUIRED_KEYWORD_DEFERRED"
        else:
            screening_subcat = "REVIEW_REQUIRED_GROUND_FAILURE_ONLY"

        intensity = res.get("seismic_intensity", {}) or {}
        mmi = intensity.get("mmi_estimation")
        conf = intensity.get("confidence")
        reasoning = intensity.get("reasoning", "")

        geo = res.get("geographic_resolution", {}) or {}
        coords = geo.get("coordinates") or geo.get("location", {}).get("coordinates", {})
        lat = coords.get("latitude") if isinstance(coords, dict) else None
        lon = coords.get("longitude") if isinstance(coords, dict) else None
        precision = coords.get("precision_level", "no_coordinates") if isinstance(coords, dict) else "no_coordinates"
        has_site_coords = bool(geo.get("has_exportable_site_coordinates", False))

        seismo = res.get("seismological_assessment", {}) or {}
        rrup = seismo.get("rrup_km")
        repi = seismo.get("repi_km")
        surface_faulting = bool(seismo.get("surface_faulting_observed", False))
        geol_type = seismo.get("geological_evidence_type", "unknown")
        is_plausible = bool(seismo.get("is_physically_plausible", True))
        critic_flags = seismo.get("plausibility_flags", []) or []

        qc = res.get("quality_control", {}) or {}
        qc_status = qc.get("status", "UNREVIEWED")
        qc_flags = qc.get("flags", []) or []

        hitl = res.get("human_in_the_loop", {}) or {}
        orig_review_required = bool(hitl.get("review_required", False))
        orig_triggers = hitl.get("triggers", []) or []
        orig_dup = screen.get("duplicate", {}) or {}

        recomp_dup = recomputed_dups[fname]
        # Recompute review_triggers removing the spurious StEER logo duplicate trigger
        clean_triggers = [
            t for t in orig_triggers
            if not (t.startswith("Duplicate observation detected:") and orig_dup.get("perceptual_hash") == "8196476545676780")
        ]
        if not recomp_dup["is_unique"]:
            clean_triggers.append(f"Duplicate content observation: {recomp_dup['status']} of '{recomp_dup['duplicate_of']}'")
        recomp_review_required = bool(orig_review_required and (len(clean_triggers) > 0 or rel_dec == "REVIEW_REQUIRED"))

        # Corrected preliminary candidate vs actual export flags
        has_mmi_and_site_coords = bool(has_site_coords and mmi is not None)
        actual_shakemap_exported = False  # Actual ShakeMapExporter currently exports 0 observations pending expert approval

        tok = prov.get("token_usage", {}) or {}
        clara_mmi = clara_item.get("mmi_estimation") if clara_item else None
        clara_rrup = clara_item.get("rrup_km") if clara_item else None

        if mmi is not None and clara_mmi is not None:
            diff = mmi - clara_mmi
            if abs(diff) <= 0.5:
                clara_comp = "CONCORDANT (|diff| <= 0.5)"
            elif diff > 0.5:
                clara_comp = "MMI-GRAM HIGHER (diff > +0.5)"
            else:
                clara_comp = "MMI-GRAM LOWER (diff < -0.5)"
        elif mmi is None and clara_mmi is not None:
            clara_comp = "DEFERRED BY MMI-GRAM (Clara evaluated)"
        else:
            clara_comp = "NEITHER EVALUATED"

        records.append({
            "file_name": fname,
            "page_number": pnum,
            "sha256": prov.get("source_sha256") or screen.get("sha256_hash", ""),
            "pipeline_status": rel_dec,
            "screening_subcategory": screening_subcat,
            "mmi_estimate": mmi,
            "uncalibrated_confidence": conf,
            "is_calibrated": False,
            "reference_mode": ret.get("reference_mode"),
            "reference_source": ret.get("source"),
            "reference_definition_count": ret.get("document_count"),
            "latitude": lat,
            "longitude": lon,
            "location_precision": precision,
            "has_exportable_site_coordinates": has_site_coords,
            "has_mmi_and_site_coords_preliminary": has_mmi_and_site_coords,
            "actual_shakemap_exported": actual_shakemap_exported,
            "rrup_km": rrup,
            "repi_km": repi,
            "surface_faulting_observed": surface_faulting,
            "geological_evidence_type": geol_type,
            "is_physically_plausible": is_plausible,
            "physics_critic_flags": "; ".join(critic_flags),
            "qc_status": qc_status,
            "qc_flags": "; ".join(qc_flags),
            "original_duplicate_status": orig_dup.get("status"),
            "original_perceptual_hash": orig_dup.get("perceptual_hash"),
            "recomputed_duplicate_status": recomp_dup["status"],
            "recomputed_duplicate_of": recomp_dup["duplicate_of"],
            "recomputed_content_perceptual_hash": recomp_dup["content_perceptual_hash"],
            "recomputed_content_image_count": recomp_dup["content_image_count"],
            "original_review_required": orig_review_required,
            "recomputed_review_required": recomp_review_required,
            "recomputed_review_triggers": "; ".join(clean_triggers),
            "api_calls": tok.get("calls", 0),
            "prompt_tokens": tok.get("prompt_tokens", 0),
            "candidates_tokens": tok.get("candidates_tokens", 0),
            "thoughts_tokens": tok.get("thoughts_tokens", 0),
            "total_tokens": tok.get("total_tokens", 0),
            "estimated_cost_usd": tok.get("estimated_cost_usd", 0.0),
            "clara_match_status": "PRELIMINARY_PAGE_NUM_MATCH" if clara_item else "NOT_IN_CLARA_DATASET",
            "clara_mmi": clara_mmi,
            "clara_rrup_km": clara_rrup,
            "clara_comparison": clara_comp,
            "reasoning_snippet": (reasoning or "")[:200].replace("\n", " "),
        })
    return records


def draw_architecture_diagram(out_path: Path) -> None:
    """Render a clean slide-ready architecture diagram of the unified MMI-Gram / QuakeLLMmap system."""
    fig, ax = plt.subplots(figsize=(15, 8.5), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 62)
    ax.axis("off")

    def box(x, y, w, h, title, body, fc="#e0f2fe", ec="#0284c7", title_color="#0f172a"):
        p = patches.FancyBboxPatch(
            (x, y), w, h, boxstyle="round,pad=0.6,rounding_size=1.2",
            facecolor=fc, edgecolor=ec, linewidth=1.8, zorder=2
        )
        ax.add_patch(p)
        ax.text(x + w / 2, y + h - 2.0, title, ha="center", va="top", fontsize=9.5, fontweight="bold", color=title_color, zorder=3)
        ax.text(x + w / 2, y + h / 2 - 1.1, body, ha="center", va="center", fontsize=8.0, color="#1e293b", linespacing=1.35, zorder=3)

    def arrow(x1, y1, x2, y2, label="", color="#334155", rad=0.0):
        ax.annotate(
            "", xy=(x2, y2), xytext=(x1, y1),
            arrowprops=dict(arrowstyle="-|>,head_width=0.45,head_length=0.7", color=color, lw=1.6, connectionstyle=f"arc3,rad={rad}"),
            zorder=4,
        )
        if label:
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            ax.text(mx, my + 0.9, label, ha="center", va="bottom", fontsize=7.5, fontweight="bold", color=color,
                    bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="none", alpha=0.85), zorder=5)

    # Title
    ax.text(50, 60.0, "Unified MMI-Gram / QuakeLLMmap Research Architecture", ha="center", va="center", fontsize=15, fontweight="bold", color="#0f172a")
    ax.text(50, 57.5, "Integrating QuakeLLMmap Multimodal CRAG & USGS ShakeMap v4 Physics with Deterministic Screening, QC & Human Review",
            ha="center", va="center", fontsize=9.5, color="#475569")

    # Row 1: Ingestion -> Screening -> Seismologist CRAG -> Geolocation/Physics
    box(2, 39, 17, 14, "1. Local-First Ingestion", "StEER PDFs / Social Photos\nText + Metadata + SHA-256\nContent Photo dHash\n(Logos Excluded)\nZero GCS / Bucket Upload", fc="#e0f2fe", ec="#0284c7")
    box(23, 39, 19, 14, "2. Pre-MMI Screening Gates", "Relevance, Temporal, Spatial,\nDuplicate & Authenticity\n• NOT_ESTIMABLE (Maps/Titles)\n• REVIEW_REQUIRED (Deferred)\n• ESTIMABLE (To AI Inference)", fc="#fef3c7", ec="#d97706")
    box(46, 39, 25, 14, "3. Multimodal CRAG Agent", "Google AI Studio: Gemini 3.8 Flash\n[Thinking Level: HIGH]\nPass 1: Damage & Fault Inspection\nLocal KB: 10 USGS MMI Defs (I-X)\nPass 2: Structured Synthesis + Abstention", fc="#ede9fe", ec="#6d28d9")
    box(75, 39, 23, 14, "4. Dual Geo & Rupture Physics", "Extract Doc vs Model Coords\nPreserve Unknowns (No Invention)\n3D Point-to-Mesh Rrup Distance\nPhysics Critic: Fault Slip vs Shaking\n& Regional Attenuation Check", fc="#dcfce7", ec="#15803d")

    arrow(19.6, 46, 22.4, 46)
    arrow(42.6, 46, 45.4, 46, "Estimable")
    arrow(71.6, 46, 74.4, 46)

    # Row 2: Early exits & Governance & Future Work
    box(23, 17, 19, 14, "Deferred / Screened Log", "Zero LLM API Cost ($0.00)\nMMI strictly null (never 0.0)\n• 4 NOT_ESTIMABLE Maps\n• 85 Keyword-Deferred (Unverified)\n• 16 Ground-Failure Only", fc="#fee2e2", ec="#dc2626")
    box(48, 17, 25, 14, "5. QC & Human-in-the-Loop Gate", "Multi-Rule QC + Calibration Guard\nRaw Confidence Only (Uncalibrated)\nTriggers: MMI >= 9, Fault Slip,\nNo Authoritative Coords, Duplicates\nPending Expert Review Queue", fc="#fce7f3", ec="#be185b")
    box(77, 17, 21, 14, "6. USGS ShakeMap 4.5 Interface", "Export GeoJSON (*_dat.json)\nRequires Expert Sign-Off\nCurrent Full Export Count: 0\n(P-02 Exploratory Sensitivity Only\nvia nresp=null, sigma=0.50 prior)", fc="#f1f5f9", ec="#475569")

    # Arrows connecting rows
    arrow(32.5, 38.4, 32.5, 31.6, "Screened / Deferred", color="#dc2626")
    arrow(86.5, 38.4, 66.0, 31.6, "QC Evaluation", color="#15803d")
    arrow(73.6, 24, 76.4, 24, "Approved Only", color="#be185b")

    # Status legend footer
    box(2, 2, 96, 10, "Implementation & Validation Boundaries (Harvard EPS 55 Presentation Scope)",
        "COMPLETED EXPERIMENTS: 222-PDF Myanmar StEER inference ($1.82 USD, Gemini 3.8 Flash HIGH)  |  Exploratory single-site P-02 ShakeMap sensitivity (baseline vs MMI 8.0 / 8.5 / 9.0)\n"
        "PRELIMINARY / MANUAL DEMO: Preliminary comparison with Clara (n=117 co-evaluated)  |  Trusted Local CLI workflow for manually selected social media photographs\n"
        "DEFERRED FUTURE WORK: Automated social media scrapers, web server deployment, statistical confidence calibration, and multi-observation operational ShakeMap assimilation",
        fc="#f8fafc", ec="#94a3b8")

    fig.tight_layout()
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def generate_all_presentation_figures(
    df: pd.DataFrame,
    clara_list: List[Dict[str, Any]],
    recomputed_dups: Dict[str, Dict[str, Any]],
) -> None:
    FIGURES_OUT_DIR.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.sans-serif"] = "DejaVu Sans"
    plt.rcParams["font.family"] = "sans-serif"

    # 1. Architecture Diagram
    draw_architecture_diagram(FIGURES_OUT_DIR / "01_unified_architecture_diagram.png")

    # 2. Corrected Screening & Duplicate Detection Summary
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.5, 6), dpi=300)

    sub_order = [
        ("ESTIMABLE_STRUCTURAL", "Estimable:\nStructural / Mixed\n(MMI Assigned)", "#10b981"),
        ("REVIEW_REQUIRED_KEYWORD_DEFERRED", "Review Required:\nKeyword-Deferred\n(Unverified Triage)", "#f59e0b"),
        ("REVIEW_REQUIRED_GROUND_FAILURE_ONLY", "Review Required:\nGround Failure Only\n(Fault/Liq Deferred)", "#f97316"),
        ("NOT_ESTIMABLE_MAP_OR_TITLE", "Not Estimable:\nOverview Map / Title\n(Screened Out)", "#ef4444"),
    ]
    counts1 = [int((df["screening_subcategory"] == k).sum()) for k, _, _ in sub_order]
    labels1 = [lbl for _, lbl, _ in sub_order]
    colors1 = [c for _, _, c in sub_order]
    bars1 = ax1.bar(range(len(counts1)), counts1, color=colors1, edgecolor="black", width=0.58)
    for b, cnt in zip(bars1, counts1):
        ax1.text(b.get_x() + b.get_width() / 2.0, cnt + 2, f"{cnt}\n({cnt/len(df)*100:.1f}%)",
                 ha="center", va="bottom", fontsize=9.5, fontweight="bold")
    ax1.set_xticks(range(len(labels1)))
    ax1.set_xticklabels(labels1, fontsize=8.8)
    ax1.set_ylabel("Document Count (Total N = 222)", fontsize=10.5, fontweight="bold")
    ax1.set_title("(A) Screening & Conservative Deferral Outcomes", fontsize=11, fontweight="bold")
    ax1.set_ylim(0, max(counts1) * 1.24)
    ax1.grid(axis="y", linestyle="--", alpha=0.45)

    # Panel B: Duplicate Detection Fix Comparison
    orig_dup_cnt = int((df["original_duplicate_status"] == "NEAR_DUPLICATE").sum())
    orig_uniq_cnt = len(df) - orig_dup_cnt
    corr_dup_cnt = int((df["recomputed_duplicate_status"] == "NEAR_DUPLICATE").sum())
    corr_uniq_img = int(((df["recomputed_duplicate_status"] == "UNIQUE") & (df["recomputed_content_image_count"] > 0)).sum())
    corr_no_img = int((df["recomputed_content_image_count"] == 0).sum())

    x_pos = np.array([0, 1])
    w = 0.34
    ax2.bar(x_pos - w/2, [orig_uniq_cnt, orig_dup_cnt], width=w, color="#94a3b8", edgecolor="black", label="Original Run (StEER Logo Im0 at idx 0)")
    ax2.bar(x_pos + w/2, [corr_uniq_img + corr_no_img, corr_dup_cnt], width=w, color="#2563eb", edgecolor="black", label="Corrected Gate (StEER Template Logos Excluded)")
    ax2.text(0 - w/2, orig_uniq_cnt + 3, f"{orig_uniq_cnt}", ha="center", va="bottom", fontsize=9.5, fontweight="bold")
    ax2.text(1 - w/2, orig_dup_cnt + 3, f"{orig_dup_cnt}", ha="center", va="bottom", fontsize=9.5, fontweight="bold", color="#b91c1c")
    ax2.text(0 + w/2, corr_uniq_img + corr_no_img + 3, f"{corr_uniq_img + corr_no_img}\n({corr_uniq_img} w/ photo,\n{corr_no_img} text-only)", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#1e40af")
    ax2.text(1 + w/2, corr_dup_cnt + 3, f"{corr_dup_cnt}\n(True Content\nMatches)", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#1e40af")
    ax2.set_xticks(x_pos)
    ax2.set_xticklabels(["Unique Documents", "Near-Duplicate Flagged"], fontsize=10, fontweight="bold")
    ax2.set_ylabel("Document Count (N = 222)", fontsize=10.5, fontweight="bold")
    ax2.set_title("(B) Duplicate Gate Correction (Logo Bug Remediation)", fontsize=11, fontweight="bold")
    ax2.set_ylim(0, 265)
    ax2.grid(axis="y", linestyle="--", alpha=0.45)
    ax2.legend(loc="upper right", fontsize=8.5, frameon=True)

    fig.suptitle("MMI-Gram Screening Outcomes & Duplicate Detection Correction (222 StEER PDFs)", fontsize=13, fontweight="bold", y=0.98)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIGURES_OUT_DIR / "02_screening_summary_corrected.png")
    plt.close(fig)

    # 3. MMI Distribution Histogram
    fig, ax = plt.subplots(figsize=(10.5, 6), dpi=300)
    mmigram_mmis = df["mmi_estimate"].dropna().values
    clara_mmis = [v["mmi_estimation"] for v in clara_list if v.get("mmi_estimation") is not None]

    bins = np.arange(4.75, 10.75, 0.5)
    ax.hist(
        clara_mmis, bins=bins, alpha=0.42, color="#7f7f7f",
        label=f"Clara Earlier Evaluations (N={len(clara_mmis)}, mean={np.mean(clara_mmis):.2f}, sd={np.std(clara_mmis):.2f})",
        edgecolor="black", hatch="//",
    )
    ax.hist(
        mmigram_mmis, bins=bins, alpha=0.78, color="#1f77b4",
        label=f"MMI-Gram Gemini 3.8 Flash HIGH (N={len(mmigram_mmis)}, mean={np.mean(mmigram_mmis):.2f}, sd={np.std(mmigram_mmis):.2f})",
        edgecolor="darkblue",
    )
    ax.set_xlabel("Modified Mercalli Intensity (MMI)", fontsize=11.5, fontweight="bold")
    ax.set_ylabel("Observation Count", fontsize=11.5, fontweight="bold")
    ax.set_title("Distribution of Reconnaissance-Derived MMI Estimates\n2025 Mw 7.7 Myanmar Earthquake (us7000pn9s) | 10 Local Reference Definitions", fontsize=12.5, fontweight="bold", pad=12)
    ax.set_xticks(np.arange(5.0, 10.5, 0.5))
    ax.set_xticklabels([f"{x:.1f}" for x in np.arange(5.0, 10.5, 0.5)])
    ax.grid(axis="y", linestyle="--", alpha=0.5)
    ax.legend(frameon=True, facecolor="white", edgecolor="lightgray", fontsize=9.5, loc="upper left")
    fig.tight_layout()
    fig.savefig(FIGURES_OUT_DIR / "03_mmi_distribution_histogram.png")
    plt.close(fig)

    # 4. Geographic Spatial Map (Two-Panel: Regional All-87 vs Central Sagaing Zoom so ZERO points hidden!)
    surface_trace, epicenter = load_rupture_geometry()
    geo_df = df[df["latitude"].notnull() & df["longitude"].notnull() & df["mmi_estimate"].notnull()].copy()
    exact = geo_df[geo_df["location_precision"].isin(["exact_site_dd", "exact_site_dms"])]
    approx = geo_df[~geo_df["location_precision"].isin(["exact_site_dd", "exact_site_dms"])]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 8.2), dpi=300)
    norm = plt.Normalize(vmin=5.0, vmax=10.0)
    cmap = plt.cm.plasma

    for ax, title_str, xlims, ylims in [
        (ax1, "(A) Full Regional Spatial Coverage (All Geolocated MMI Obs, N=87)", (94.5, 102.5), (13.0, 23.2)),
        (ax2, "(B) Central Myanmar / Sagaing Fault Corridor Zoom", (95.2, 96.8), (19.3, 22.8)),
    ]:
        if surface_trace:
            tx, ty = zip(*[(pt[1], pt[0]) for pt in surface_trace])
            ax.plot(tx, ty, color="#b91c1c", linewidth=2.3, label="Sagaing Fault Rupture Trace (Reitman et al. 2025)", zorder=3)
        ax.scatter(epicenter[1], epicenter[0], marker="*", color="#fbbf24", edgecolor="black", s=260,
                   label=f"USGS Epicenter ({epicenter[0]:.2f}N, {epicenter[1]:.2f}E)", zorder=6)
        if len(exact) > 0:
            ax.scatter(exact["longitude"], exact["latitude"], c=exact["mmi_estimate"], cmap=cmap, norm=norm,
                       s=75, marker="o", edgecolor="black", linewidth=0.9, label=f"Site-Specific Coords (N={len(exact)})", zorder=5)
        if len(approx) > 0:
            ax.scatter(approx["longitude"], approx["latitude"], c=approx["mmi_estimate"], cmap=cmap, norm=norm,
                       s=75, marker="d", edgecolor="black", linewidth=0.9, label=f"Township Centroid / Approx (N={len(approx)})", zorder=4)
        ax.set_xlim(*xlims)
        ax.set_ylim(*ylims)
        ax.set_xlabel("Longitude (°E)", fontsize=10.5, fontweight="bold")
        ax.set_ylabel("Latitude (°N)", fontsize=10.5, fontweight="bold")
        ax.set_title(title_str, fontsize=10.8, fontweight="bold")
        ax.grid(True, linestyle=":", alpha=0.5)

    for cname, clat, clon in [("Mandalay", 21.975, 96.083), ("Sagaing", 21.879, 95.979), ("Pyawbwe", 20.601, 96.050),
                              ("Pyinmana", 19.742, 96.213), ("Thazi", 20.850, 95.983), ("Bangkok (661 km)", 13.73, 100.58)]:
        if 13.0 <= clat <= 23.2 and 94.5 <= clon <= 102.5:
            offset = (-1.15, 0.25) if "Bangkok" in cname else (0.14, -0.15)
            ax1.annotate(cname, (clon + offset[0], clat + offset[1]), fontsize=8.0, fontweight="bold", color="#1e293b")
        if 19.3 <= clat <= 22.8 and 95.2 <= clon <= 96.8:
            ax2.annotate(cname, (clon + 0.04, clat + 0.03), fontsize=8.5, fontweight="bold", color="#1e293b")

    ax1.legend(frameon=True, facecolor="white", edgecolor="lightgray", fontsize=8.2, loc="upper right")
    ax2.legend(frameon=True, facecolor="white", edgecolor="lightgray", fontsize=8.2, loc="lower left")
    cbar = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=cmap), ax=[ax1, ax2], orientation="vertical", shrink=0.82, pad=0.02)
    cbar.set_label("MMI-Gram Estimated MMI (Uncalibrated)", fontsize=10.5, fontweight="bold")

    fig.suptitle("Geographic Distribution of All 87 Geolocated Myanmar StEER MMI Observations\n(Uncalibrated Preliminary Candidates; Remaining 30 Numeric MMI Sites Lack Coordinates)",
                 fontsize=12.5, fontweight="bold", y=0.98)
    fig.savefig(FIGURES_OUT_DIR / "04_myanmar_spatial_map.png", bbox_inches="tight")
    plt.close(fig)

    # 5. MMI vs Rrup Scatter with Sourced USGS Attenuation Data & ALL 87 Points Visible
    att, dyfi_pts, _seismic_pts = load_usgs_attenuation_and_dyfi()
    fig, ax = plt.subplots(figsize=(11, 6.8), dpi=300)

    # Plot Sourced USGS ShakeMap attenuation curves (soil & rock)
    if att:
        r_att = np.array(att["distances"]["rrup"], dtype=float)
        soil_mean = np.array(att["gmpe"]["soil"]["MMI"]["mean"], dtype=float)
        soil_std = np.array(att["gmpe"]["soil"]["MMI"]["stddev"], dtype=float)
        rock_mean = np.array(att["gmpe"]["rock"]["MMI"]["mean"], dtype=float)
        ax.fill_between(r_att, soil_mean - soil_std, soil_mean + soil_std, color="#e0f2fe", alpha=0.65,
                        label="USGS ShakeMap Soil Attenuation (±1σ, attenuation_curves.json)")
        ax.plot(r_att, soil_mean, color="#0284c7", linestyle="--", linewidth=2.0,
                label="USGS ShakeMap Soil Mean (VirtualIPE / WGRW12, Rrup ≥ 10 km)")
        ax.plot(r_att, rock_mean, color="#475569", linestyle=":", linewidth=1.7,
                label="USGS ShakeMap Rock Mean (Rrup ≥ 10 km)")

    if dyfi_pts:
        dx, dy = zip(*dyfi_pts)
        ax.scatter(dx, dy, marker="D", s=22, color="#cbd5e1", edgecolors="#64748b", linewidths=0.5, alpha=0.65,
                   label=f"USGS stationlist.json Macroseismic Entries (n={len(dyfi_pts)})", zorder=3)

    valid_rrup = df[(df["mmi_estimate"].notnull()) & (df["rrup_km"].notnull()) & (df["rrup_km"] > 0)].copy()
    pure_shaking = valid_rrup[valid_rrup["surface_faulting_observed"] == False]
    fault_obs = valid_rrup[valid_rrup["surface_faulting_observed"] == True]

    ax.axvspan(0.005, 1.0, color="#fef2f2", alpha=0.55, zorder=1, label="Proximal Fault Zone (Rrup ≤ 1.0 km)")
    if len(pure_shaking) > 0:
        ax.scatter(pure_shaking["rrup_km"], pure_shaking["mmi_estimate"], color="#2563eb", edgecolor="black",
                   s=65, alpha=0.9, marker="o", label=f"MMI-Gram: Structural Shaking Obs (n={len(pure_shaking)})", zorder=5)
    if len(fault_obs) > 0:
        ax.scatter(fault_obs["rrup_km"], fault_obs["mmi_estimate"], color="#dc2626", edgecolor="black",
                   s=85, alpha=0.95, marker="^", label=f"MMI-Gram: Faulting / Co-Located Rupture Flagged (n={len(fault_obs)})", zorder=6)

    ax.set_xscale("log")
    ax.set_xlim(0.005, 1200)
    ax.set_ylim(2.0, 10.5)
    ax.set_xlabel("Closest 3D Finite-Fault Rupture Distance $R_{rup}$ (km) [Log Scale — All 87 Obs Shown]", fontsize=11, fontweight="bold")
    ax.set_ylabel("Modified Mercalli Intensity (MMI)", fontsize=11, fontweight="bold")
    ax.set_title("MMI vs. Finite-Fault Distance ($R_{rup}$): All 87 Observations vs. USGS ShakeMap Attenuation Curves\n"
                 "Highlighting Proximal Fault Corridor (44/87 ≤ 5 km) and Distal Basin Response (Bangkok, 661 km)",
                 fontsize=12, fontweight="bold", pad=12)
    ax.grid(True, which="both", linestyle=":", alpha=0.55)
    ax.legend(frameon=True, facecolor="white", edgecolor="lightgray", fontsize=8.4, loc="lower left")
    fig.tight_layout()
    fig.savefig(FIGURES_OUT_DIR / "05_mmi_vs_rrup_usgs_attenuation.png")
    plt.close(fig)

    # 6. MMI-Gram vs Clara Preliminary Comparison
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 6), dpi=300)
    comp_df = df[df["mmi_estimate"].notnull() & df["clara_mmi"].notnull()].copy()
    comp_df["delta"] = comp_df["mmi_estimate"] - comp_df["clara_mmi"]

    ax1.scatter(comp_df["clara_mmi"], comp_df["mmi_estimate"], color="#059669", edgecolor="black", s=65, alpha=0.82,
                label=f"Co-Evaluated Pairs (n={len(comp_df)}, Preliminary Page-Number Match)")
    ax1.plot([4.5, 10.2], [4.5, 10.2], color="red", linestyle="--", linewidth=1.5, label="1:1 Line")
    ax1.fill_between([4.5, 10.2], [4.0, 9.7], [5.0, 10.7], color="#d1fae5", alpha=0.5, label="±0.5 MMI Concordance Band (96.6%)")
    ax1.set_xlabel("Clara Earlier MMI Estimate", fontsize=11, fontweight="bold")
    ax1.set_ylabel("MMI-Gram (Gemini 3.8 Flash HIGH) MMI", fontsize=11, fontweight="bold")
    ax1.set_title("(A) Preliminary Co-Evaluated MMI Correlation (r = 0.886)", fontsize=11, fontweight="bold")
    ax1.set_xlim(4.8, 10.2)
    ax1.set_ylim(4.8, 10.2)
    ax1.grid(True, linestyle=":", alpha=0.6)
    ax1.legend(frameon=True, facecolor="white", fontsize=8.5, loc="upper left")

    delta_bins = np.arange(-2.25, 2.75, 0.5)
    ax2.hist(comp_df["delta"], bins=delta_bins, color="#0284c7", edgecolor="black", alpha=0.82)
    mean_d = comp_df["delta"].mean()
    mae_d = comp_df["delta"].abs().mean()
    ax2.axvline(0.0, color="red", linestyle="--", linewidth=1.5, label="Zero Difference")
    ax2.axvline(mean_d, color="gold", linestyle="-", linewidth=2.0, label=f"Mean Diff = {mean_d:.3f} (MAE = {mae_d:.3f})")
    ax2.set_xlabel("MMI Difference (MMI-Gram − Clara)", fontsize=11, fontweight="bold")
    ax2.set_ylabel("Observation Count", fontsize=11, fontweight="bold")
    ax2.set_title("(B) Difference Distribution Across 117 Co-Evaluated Pairs", fontsize=11, fontweight="bold")
    ax2.set_xticks(np.arange(-2.0, 2.5, 0.5))
    ax2.grid(axis="y", linestyle="--", alpha=0.5)
    ax2.legend(frameon=True, facecolor="white", fontsize=9)

    fig.suptitle("Preliminary Comparison: MMI-Gram vs. Clara's Earlier Evaluations (183 Page-Number Overlaps; 117 Co-Evaluated, 66 Deferred)",
                 fontsize=12.5, fontweight="bold", y=0.98)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIGURES_OUT_DIR / "06_mmigram_vs_clara_comparison.png")
    plt.close(fig)

    # 7-9: Copy clean baseline & P-02 ShakeMap maps + CSV
    shutil.copy2(BASELINE_RECON_DIR / "myanmar_baseline_reconstruction.png", FIGURES_OUT_DIR / "07_reconstructed_baseline_shakemap.png")
    shutil.copy2(SENSITIVITY_DIR / "plots" / "augmented_mmi80_map.png", FIGURES_OUT_DIR / "08a_p02_augmented_mmi80_map.png")
    shutil.copy2(SENSITIVITY_DIR / "plots" / "augmented_mmi85_map.png", FIGURES_OUT_DIR / "08_p02_augmented_mmi85_map.png")
    shutil.copy2(SENSITIVITY_DIR / "plots" / "augmented_mmi90_map.png", FIGURES_OUT_DIR / "08b_p02_augmented_mmi90_map.png")
    shutil.copy2(SENSITIVITY_DIR / "plots" / "diff_mmi80_map.png", FIGURES_OUT_DIR / "09a_p02_diff_mmi80_map.png")
    shutil.copy2(SENSITIVITY_DIR / "plots" / "diff_mmi85_map.png", FIGURES_OUT_DIR / "09_p02_diff_mmi85_map.png")
    shutil.copy2(SENSITIVITY_DIR / "plots" / "diff_mmi90_map.png", FIGURES_OUT_DIR / "09c_p02_diff_mmi90_map.png")
    shutil.copy2(SENSITIVITY_DIR / "plots" / "p02_pyawbwe_data_void_map.png", FIGURES_OUT_DIR / "09b_p02_pyawbwe_data_void_map.png")
    shutil.copy2(SENSITIVITY_DIR / "p02_sensitivity_metrics_summary.csv", PRESENTATION_DIR / "p02_sensitivity_metrics_summary.csv")

    # 10. Clean Fixed P-02 Sensitivity Response Plot (replacing broken 0.00 plot from sensitivity_p02!)
    sens_csv = pd.read_csv(SENSITIVITY_DIR / "p02_sensitivity_metrics_summary.csv")
    fig, (ax1, ax2, ax3) = plt.subplots(1, 3, figsize=(16.5, 5.4), dpi=300)

    inputs = sens_csv["input_mmi"].values
    modeled = sens_csv["augmented_site_mmi"].values
    base_val = sens_csv["baseline_site_mmi"].values[0]
    deltas = sens_csv["delta_site_mmi"].values
    areas_01 = sens_csv["area_ge_01_km2"].values
    areas_05 = sens_csv["area_ge_05_km2"].values
    bias_deltas = sens_csv["event_bias_delta"].values

    # Panel A: Input vs Modeled (Bayesian Shrinkage)
    ax1.plot([7.8, 10.2], [7.8, 10.2], color="gray", linestyle="--", lw=1.4, label="1:1 Line (y = x)")
    ax1.axhline(base_val, color="#dc2626", linestyle=":", lw=1.8, label=f"Baseline at P-02 ({base_val:.2f})")
    ax1.plot(inputs, modeled, "o-", color="#2563eb", markersize=9, lw=2.0, label="Augmented Site MMI")
    for x, y in zip(inputs, modeled):
        ax1.annotate(f"({x:.1f} → {y:.2f})", (x, y), textcoords="offset points", xytext=(0, 10), ha="center", fontsize=8.8, fontweight="bold")
    ax1.set_xlim(7.8, 10.1)
    ax1.set_ylim(7.8, 10.2)
    ax1.set_xlabel("Hypothetical P-02 Input MMI (σ = 0.50, nresp = null)", fontsize=9.8, fontweight="bold")
    ax1.set_ylabel("Modeled ShakeMap MMI at Pyawbwe", fontsize=9.8, fontweight="bold")
    ax1.set_title("(A) Site Conditioning vs. Baseline Prior", fontsize=10.5, fontweight="bold")
    ax1.grid(True, linestyle=":", alpha=0.6)
    ax1.legend(loc="lower right", fontsize=8.2)

    # Panel B: Site Shift & Regional Bias Shift
    x_idx = np.arange(len(inputs))
    w = 0.36
    b1 = ax2.bar(x_idx - w/2, deltas, width=w, color="#0284c7", edgecolor="black", label="Site Shift ΔMMI")
    b2 = ax2.bar(x_idx + w/2, bias_deltas * 10.0, width=w, color="#f59e0b", edgecolor="black", label="Event Bias Shift (×10)")
    for b, v in zip(b1, deltas):
        ax2.text(b.get_x() + b.get_width()/2, v - 0.06, f"{v:.2f}", ha="center", va="top", fontsize=8.5, fontweight="bold")
    for b, v in zip(b2, bias_deltas):
        ax2.text(b.get_x() + b.get_width()/2, v*10 - 0.06, f"{v:.3f}\n(×10)", ha="center", va="top", fontsize=7.8, fontweight="bold")
    ax2.axhline(0, color="black", lw=1.0)
    ax2.set_xticks(x_idx)
    ax2.set_xticklabels([f"MMI {v:.1f}" for v in inputs], fontweight="bold")
    ax2.set_ylabel("Signed MMI / Bias Shift", fontsize=9.8, fontweight="bold")
    ax2.set_ylim(-1.38, 0.15)
    ax2.set_title("(B) Local Site ΔMMI vs. Regional Event Bias", fontsize=10.5, fontweight="bold")
    ax2.grid(axis="y", linestyle="--", alpha=0.5)
    ax2.legend(loc="lower right", fontsize=8.2)

    # Panel C: Spatial Footprint Area
    b3 = ax3.bar(x_idx - w/2, areas_01 / 1000.0, width=w, color="#6366f1", edgecolor="black", label="|ΔMMI| ≥ 0.1 Area (×1000 km²)")
    b4 = ax3.bar(x_idx + w/2, areas_05 / 1000.0, width=w, color="#ec4899", edgecolor="black", label="|ΔMMI| ≥ 0.5 Area (×1000 km²)")
    for b, v in zip(b3, areas_01):
        ax3.text(b.get_x() + b.get_width()/2, v/1000.0 + 0.25, f"{v:,.0f}\nkm²", ha="center", va="bottom", fontsize=8.0, fontweight="bold")
    for b, v in zip(b4, areas_05):
        ax3.text(b.get_x() + b.get_width()/2, v/1000.0 + 0.25, f"{v:,.0f}\nkm²", ha="center", va="bottom", fontsize=8.0, fontweight="bold")
    ax3.set_xticks(x_idx)
    ax3.set_xticklabels([f"MMI {v:.1f}" for v in inputs], fontweight="bold")
    ax3.set_ylabel("Impacted Area (Thousand km²)", fontsize=9.8, fontweight="bold")
    ax3.set_ylim(0, max(areas_01 / 1000.0) * 1.25)
    ax3.set_title("(C) Spatial Footprint of Single-Point Update", fontsize=10.5, fontweight="bold")
    ax3.grid(axis="y", linestyle="--", alpha=0.5)
    ax3.legend(loc="upper right", fontsize=8.0)

    fig.suptitle("Exploratory Single-Observation P-02 Sensitivity Experiment (Pyawbwe KBZ Bank, 38.005 km DYFI Data Void)",
                 fontsize=13, fontweight="bold", y=0.98)
    fig.tight_layout(rect=[0, 0, 1, 0.93])
    fig.savefig(FIGURES_OUT_DIR / "10_p02_sensitivity_response.png")
    plt.close(fig)

    # 11. Corrected Quality & ShakeMap Readiness Dashboard
    fig, ((p1, p2), (p3, p4)) = plt.subplots(2, 2, figsize=(14, 10), dpi=300)

    prec_counts = df["location_precision"].value_counts()
    p1.pie(prec_counts.values, labels=prec_counts.index, autopct="%1.1f%%", startangle=140,
           colors=["#3b82f6", "#9ca3af", "#10b981", "#f59e0b"], wedgeprops={"edgecolor": "white", "linewidth": 1.5})
    p1.set_title("(A) Geolocation Precision Distribution (N=222)", fontsize=11, fontweight="bold")

    cand_cnt = int(df["has_mmi_and_site_coords_preliminary"].sum())
    no_site_cnt = int((df["mmi_estimate"].notnull() & ~df["has_mmi_and_site_coords_preliminary"]).sum())
    deferred_cnt = int(df["mmi_estimate"].isnull().sum())
    exported_cnt = 0
    cats = ["Preliminary Candidates\n(MMI + Site Coords)", "MMI Only\n(No Site Coords)", "Deferred / Not Estimable\n(Null MMI)", "Actual ShakeMap\nExports (Gated)"]
    vals = [cand_cnt, no_site_cnt, deferred_cnt, exported_cnt]
    bars_p2 = p2.bar(cats, vals, color=["#0284c7", "#f59e0b", "#94a3b8", "#10b981"], edgecolor="black")
    for b, v in zip(bars_p2, vals):
        p2.text(b.get_x() + b.get_width()/2, v + 2, f"{v}", ha="center", va="bottom", fontsize=10, fontweight="bold")
    p2.set_ylabel("Document Count", fontsize=10, fontweight="bold")
    p2.set_title("(B) Preliminary Candidates vs. Gated ShakeMap Exports", fontsize=11, fontweight="bold")
    p2.set_ylim(0, max(vals) * 1.2)
    p2.tick_params(axis="x", labelsize=8.5)
    p2.grid(axis="y", linestyle="--", alpha=0.5)

    # Panel C: Physics & Review Drivers (Recomputed clean)
    driver_counts = {
        "Non-Authoritative Coords": sum(1 for r in df["recomputed_review_triggers"].fillna("") if "epicentral maps" in r or "could not be established" in r or "lacks ShakeMap" in r),
        "Keyword-Deferred (Triage)": int((df["screening_subcategory"] == "REVIEW_REQUIRED_KEYWORD_DEFERRED").sum()),
        "QC Flagged / Rejected": int(df["qc_status"].isin(["FLAGGED", "REJECTED"]).sum()),
        "High MMI (>= 9.0)": sum(1 for r in df["recomputed_review_triggers"].fillna("") if "MMI >= 9.0" in r),
        "Surface Faulting Observed": int(df["surface_faulting_observed"].sum()),
        "True Content Duplicates": int((df["recomputed_duplicate_status"] == "NEAR_DUPLICATE").sum()),
    }
    ds = pd.Series(driver_counts).sort_values(ascending=True)
    p3.barh(ds.index, ds.values, color="#6366f1", edgecolor="black", height=0.58)
    for i, v in enumerate(ds.values):
        p3.text(v + 2, i, f"{v}", va="center", fontsize=9.5, fontweight="bold")
    p3.set_xlim(0, max(ds.values) * 1.18)
    p3.set_xlabel("Document Count", fontsize=10, fontweight="bold")
    p3.set_title("(C) Recomputed Review & QC Drivers (Logo Bug Removed)", fontsize=11, fontweight="bold")
    p3.grid(axis="x", linestyle="--", alpha=0.5)

    # Panel D: Cost Telemetry
    cost_by_sub = df.groupby("pipeline_status")["estimated_cost_usd"].sum()
    bars_p4 = p4.bar(cost_by_sub.index, cost_by_sub.values, color=["#10b981", "#94a3b8", "#f59e0b"], edgecolor="black", width=0.45)
    for b in bars_p4:
        h = b.get_height()
        p4.text(b.get_x() + b.get_width()/2, h + 0.03, f"${h:.4f}", ha="center", va="bottom", fontsize=10, fontweight="bold")
    p4.set_ylabel("Billed Cost (USD)", fontsize=10, fontweight="bold")
    p4.set_ylim(0, max(cost_by_sub.values) * 1.25)
    p4.set_title(f"(D) Live API Cost Breakdown (Total: USD {df['estimated_cost_usd'].sum():.4f} / USD 25.00 Limit)", fontsize=11, fontweight="bold")
    p4.grid(axis="y", linestyle="--", alpha=0.5)

    fig.suptitle("MMI-Gram Corrected Quality Control, ShakeMap Gating & Telemetry Dashboard", fontsize=13, fontweight="bold", y=0.98)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(FIGURES_OUT_DIR / "11_quality_telemetry_dashboard.png")
    plt.close(fig)


def write_presentation_docs(df: pd.DataFrame, clara_list: List[Dict[str, Any]], restoration_info: Dict[str, Any]) -> None:
    co_eval = df[df["mmi_estimate"].notnull() & df["clara_mmi"].notnull()].copy()
    diff = co_eval["mmi_estimate"] - co_eval["clara_mmi"]
    rrup_num = df[df["mmi_estimate"].notnull() & df["rrup_km"].notnull()]["rrup_km"]
    rrup_all_geo = df[df["rrup_km"].notnull()]["rrup_km"]

    mmis = df["mmi_estimate"].dropna()
    est_cnt = int((df["pipeline_status"] == "ESTIMABLE").sum())
    rev_cnt = int((df["pipeline_status"] == "REVIEW_REQUIRED").sum())
    kw_def_cnt = int((df["screening_subcategory"] == "REVIEW_REQUIRED_KEYWORD_DEFERRED").sum())
    gf_def_cnt = int((df["screening_subcategory"] == "REVIEW_REQUIRED_GROUND_FAILURE_ONLY").sum())
    not_est_cnt = int((df["pipeline_status"] == "NOT_ESTIMABLE").sum())

    orig_dup = int((df["original_duplicate_status"] == "NEAR_DUPLICATE").sum())
    recomp_dup = int((df["recomputed_duplicate_status"] == "NEAR_DUPLICATE").sum())
    cand_prelim = int(df["has_mmi_and_site_coords_preliminary"].sum())

    # 1. Concise numerical results table (CSV + MD)
    table_rows = [
        ("Dataset Scope & Cost", "Source StEER PDFs processed", "222 / 222 (0 failed)", "Completed live run (5 pilot + 217 new); Gemini 3.8 Flash HIGH"),
        ("Dataset Scope & Cost", "API calls & billed tokens", "234 calls | 749,103 tokens", "329,010 prompt; 141,498 candidate; 278,595 thinking"),
        ("Dataset Scope & Cost", "Total live API cost", "$1.82211 USD", "7.29% of $25.00 budget ceiling (Standard Paid Tier)"),
        ("Dataset Scope & Cost", "MMI reference definitions", "10 local USGS defs (I-X)", "Versioned local asset (usgs_10level_v1, full_scale)"),
        ("Screening & Duplicates", "Estimable documents", f"{est_cnt} (52.7%)", "Assigned numeric uncalibrated MMI via multimodal CRAG"),
        ("Screening & Duplicates", "Review-required (keyword-deferred)", f"{kw_def_cnt} (38.3%)", "Conservative local text triage; NOT confirmed false-positive elimination"),
        ("Screening & Duplicates", "Review-required (ground-failure only)", f"{gf_def_cnt} (7.2%)", "Surface fault/liquefaction text without structural shaking keywords"),
        ("Screening & Duplicates", "Not estimable (screened out)", f"{not_est_cnt} (1.8%)", "Regional overview maps / non-reconnaissance slides ($0.00 API cost)"),
        ("Screening & Duplicates", "Near-duplicates (original vs corrected)", f"{orig_dup} -> {recomp_dup}", "Original bug hashed shared StEER header logo Im0; corrected excludes logos"),
        ("MMI & Spatial Metrics", "Numeric MMI summary (n=117)", f"Mean {mmis.mean():.2f}, Median {mmis.median():.2f}, SD {mmis.std():.2f}", "Range [5.0, 10.0]; uncalibrated model confidence only"),
        ("MMI & Spatial Metrics", "Geolocated records (all / w/ MMI)", f"{int(df['latitude'].notnull().sum())} all / 87 w/ MMI", "Includes 109 exact DD, 24 exact DMS, 3 township centroids"),
        ("MMI & Spatial Metrics", "Proximal Rrup <= 5 km (numeric MMI)", f"{int((rrup_num <= 5.0).sum())} / {len(rrup_num)} ({(rrup_num <= 5.0).mean()*100:.1f}%)", "All geolocated w/ Rrup <= 5 km: " + f"{int((rrup_all_geo <= 5.0).sum())} / {len(rrup_all_geo)}"),
        ("MMI & Spatial Metrics", "Surface faulting flagged", f"{int(df['surface_faulting_observed'].sum())} observations", "Physics Critic delineated fault slip from vibratory shaking"),
        ("MMI & Spatial Metrics", "Preliminary ShakeMap candidates vs exports", f"{cand_prelim} candidates -> 0 exported", "85 have numeric MMI + site coords; ShakeMap exporter exports 0 pending review"),
        ("Preliminary Clara Comparison", "Co-evaluated overlap (page-num match)", f"183 overlaps ({len(co_eval)} co-eval, 66 deferred)", "Preliminary filename/page matching; page-092 in Clara only, page-223 in source only"),
        ("Preliminary Clara Comparison", "Agreement within +-0.5 MMI", f"{int((diff.abs() <= 0.5).sum())} / {len(co_eval)} ({(diff.abs() <= 0.5).mean()*100:.1f}%)", f"r = {co_eval['mmi_estimate'].corr(co_eval['clara_mmi']):.3f}, MAE = {diff.abs().mean():.3f}, Mean Diff = {diff.mean():.3f}"),
        ("P-02 Sensitivity Exp.", "Pyawbwe KBZ Bank (page-76)", "38.005 km from nearest DYFI", "Rrup = 1.268 km; Reconstructed baseline at site = 9.95 MMI"),
        ("P-02 Sensitivity Exp.", "Single-point conditioning (sigma=0.50, nresp=null)", "-1.13 (8.0), -0.84 (8.5), -0.55 (9.0)", "Event bias shifts -0.058, -0.043, -0.029 MMI across 36->37 bias stations"),
    ]

    with open(PRESENTATION_DIR / "concise_results_table.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Section", "Metric", "Value", "Notes_and_Provenance"])
        w.writerows(table_rows)

    md_lines = [
        "# Concise Numerical Results Summary (Corrected for EPS 55 Presentation)\n",
        "| Section | Metric | Value | Notes & Provenance |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for s, m, v, n in table_rows:
        md_lines.append(f"| {s} | {m} | **{v}** | {n} |")
    (PRESENTATION_DIR / "concise_results_table.md").write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    # 2. Scientific Limitations & Validation Questions
    lim_md = """# Scientific Limitations & Outstanding Validation Questions

## 1. Completed Experiments vs. Preliminary Findings vs. Future Work

- **Completed Experiments (Frozen & Reproducible):**
  1. **222-PDF Myanmar StEER Inference Experiment (commit `aefb6a0`):** All 222 authentic StEER PDFs processed end-to-end with Gemini 3.8 Flash (`HIGH` thinking) using 10 local versioned USGS MMI definitions (`usgs_10level_v1`), spending **$1.82211 USD** across 234 API calls and 749,103 tokens. Five stale simulated single-page files (pages 8, 22, 26, 47, 76) have been restored into `presentation_corrected/individual_results/` from the genuine live checkpoint without modifying original outputs.
  2. **Exploratory P-02 Single-Observation ShakeMap Sensitivity Experiment (`us7000pn9s`):** Reconstructed USGS ShakeMap 4.5.0 baseline (`myanmar_recon`, 91 observed DYFI + 5 instrumental seismic stations) compared against 3 single-observation injections at Pyawbwe KBZ Bank (`nresp=null` / SQLite `-1`, experimental prior `sigma=0.50`) for hypothetical inputs MMI 8.0, 8.5, and 9.0.
- **Preliminary Findings & Demonstrations:**
  1. **Comparison with Clara's Earlier Baseline (`n=117` co-evaluated):** Numerically reproducible correlation (`r = 0.886`, 96.6% within `±0.5` MMI), but source alignment relies on preliminary filename page-number matching (`page-092.pdf` exists only in Clara's JSON; `page-223.pdf` exists only in the 222-PDF source directory).
  2. **Manual Social Media CLI Workflow:** Prepared for ~6 manually curated photographs in offline dry-run mode and local AI Studio live mode (no automated scrapers or exposed web server).
- **Future Work (Post-Presentation):**
  1. Independent structural-engineering calibration and multi-expert verification of the 85 preliminary ShakeMap candidates and 85 keyword-deferred pages.
  2. Empirical uncertainty calibration (`sigma`) for AI-derived macroseismic intensity estimates.
  3. Full codebase security/remediation sprint and controlled multi-station ShakeMap assimilation.

## 2. Key Scientific Limitations
1. **Uncalibrated AI Intensities & Confidence:** Gemini MMI scores and `[0, 1]` confidence values are uncalibrated LLM outputs, not validated instrumental or human expert measurements (`is_calibrated: false`).
2. **Structural Vulnerability Ambiguity:** Reconnaissance photos of URM or non-ductile frame collapses (common at MMI VIII–IX) cannot uniquely separate extreme ground motion from poor construction quality without structural drawings or nearby undamaged benchmarks.
3. **Permanent Displacement vs. Inertial Shaking:** In the near-fault corridor (`44/87` numeric MMI estimates with `Rrup <= 5 km`), surface fault slip and geotechnical failure (liquefaction/lateral spreading) can mimic high-MMI shaking damage. Eight observations were flagged by the Physics Critic (`surface_faulting_observed=True`).
4. **Conservative Keyword Screening Limits:** The `85` keyword-deferred `REVIEW_REQUIRED` pages lacked deterministic text keywords (`collapse`, `crack`, etc.), NOT proof that their photographs lack damage. True false-positive/false-negative rates of the text screener remain unmeasured pending human audit of those 85 slides.
5. **Coordinate Provenance:** Coordinates were parsed from StEER slide text/metadata and agree with model-extracted text coordinates only because both read the same slide — not independent GIS building-footprint verification. Three centroid-level sites were excluded from candidate site exports.
6. **Zero Operational ShakeMap Assimilation:** Although `85` records are preliminary candidates with both numeric MMI and site coordinates, the actual ShakeMap exporter currently outputs **0 observations** pending expert human approval. The P-02 experiment demonstrates model sensitivity to a single hypothetical input prior (`sigma=0.50`), NOT accuracy validation.

## 3. Outstanding Validation Questions
1. How many of the **85 keyword-deferred** StEER slides contain actionable damage photos missed by text heuristics?
2. What is the empirical residual variance (`sigma_AI`) of VLM-derived MMI when tested against well-instrumented global earthquakes with dense USGS DYFI/seismic networks?
3. How sensitive are VLM estimates to caption framing, structural typology prompts, and multi-photo aggregation within single StEER slides?
"""
    (PRESENTATION_DIR / "scientific_limitations_and_validation.md").write_text(lim_md, encoding="utf-8")

    # 3. Presentation Guide with Figure Captions and Talking Points
    guide_md = r"""# Harvard EPS 55 Presentation Guide & Assets Index

All presentation-ready figures, tables, and notes are organized in `presentation_assets/`.

## Presentation Narrative Structure
1. **Architecture ([`01_unified_architecture_diagram.png`](figures/01_unified_architecture_diagram.png))** — Show how we unified Clara's QuakeLLMmap CRAG workflow with deterministic pre-screening, local 10-level MMI knowledge base, 3D finite-fault `Rrup` physics, QC rules, and human-in-the-loop ShakeMap gating.
2. **222-PDF Myanmar Screening & Duplicate Audit ([`02_screening_summary_corrected.png`](figures/02_screening_summary_corrected.png))** — Explain the conservative screening funnel (117 Estimable, 85 Keyword-Deferred, 16 Ground-Failure-Deferred, 4 Map/Title Screened Out) and how an audit caught that `Im0.png` (StEER header logo) caused 219 false near-duplicates; fixing this reduced true content matches to **6**.
3. **MMI Distribution & Spatial Attenuation ([`03_mmi_distribution_histogram.png`](figures/03_mmi_distribution_histogram.png), [`04_myanmar_spatial_map.png`](figures/04_myanmar_spatial_map.png), [`05_mmi_vs_rrup_usgs_attenuation.png`](figures/05_mmi_vs_rrup_usgs_attenuation.png))** — Show all **87** geolocated MMI observations against sourced USGS ShakeMap attenuation curves (`attenuation_curves.json`, `Rrup >= 10 km`) and `stationlist.json` DYFI entries without axis-clipping, highlighting the 44/87 proximal sites (`<= 5 km`) and Bangkok distal basin response (`661 km`).
4. **Preliminary Comparison with Clara ([`06_mmigram_vs_clara_comparison.png`](figures/06_mmigram_vs_clara_comparison.png))** — Across 117 co-evaluated records (preliminary page-number match), `r = 0.886`, 96.6% agreement within `±0.5` MMI, MAE `0.268`, and 66 previously evaluated slides deferred to `REVIEW_REQUIRED` (not claimed as confirmed false-positive elimination).
5. **Exploratory P-02 ShakeMap Sensitivity ([`07_reconstructed_baseline_shakemap.png`](figures/07_reconstructed_baseline_shakemap.png), [`08_p02_augmented_mmi85_map.png`](figures/08_p02_augmented_mmi85_map.png), [`09_p02_diff_mmi85_map.png`](figures/09_p02_diff_mmi85_map.png), [`10_p02_sensitivity_response.png`](figures/10_p02_sensitivity_response.png))** — Injecting 1 unaggregated observation (`nresp=null`, prior `sigma=0.50`) at Pyawbwe (`38.005 km` DYFI void) shifts local modeled MMI by `-1.13` to `-0.55` units and adjusts regional event bias by `-0.058` to `-0.029`.
6. **Live Demo Preview: Manual Social Media CLI** — Show deterministic dry-run and audited live CLI analysis of manually selected earthquake photographs covering all 6 structural/abstention categories, using the trusted local CLI rather than the un-remediated web server.

## Ready-to-Use Figure Captions

- **Figure 1 (`01_unified_architecture_diagram.png`):** Unified MMI-Gram / QuakeLLMmap architecture separating completed experimental pipelines, preliminary cross-pipeline evaluations, and post-presentation hardening work.
- **Figure 2 (`02_screening_summary_corrected.png`):** *(A)* Screening breakdown of 222 Myanmar StEER slides showing 117 estimable documents, 85 keyword-deferred slides requiring human review, 16 ground-failure-only deferrals, and 4 non-estimable map/title slides. *(B)* Recomputed duplicate detection after excluding shared StEER template logos (`Im0`, `Im1`), reducing flagged near-duplicates from 219 to 6 genuine content-image matches.
- **Figure 3 (`03_mmi_distribution_histogram.png`):** Distribution of uncalibrated MMI-Gram intensity estimates (N=117, mean 8.39, median 8.50) alongside Clara's earlier unscreened dataset (N=184), grounded with 10 local USGS MMI reference definitions (I–X).
- **Figure 4 (`04_myanmar_spatial_map.png`):** Two-scale geographic distribution of all 87 geolocated numerical MMI estimates along the 2025 $M_w 7.7$ Sagaing Fault rupture trace (Reitman et al., 2025), showing both central Myanmar site density and distal observations in southern Myanmar and Thailand.
- **Figure 5 (`05_mmi_vs_rrup_usgs_attenuation.png`):** Uncalibrated MMI estimates (all 87 observations with calculated 3D $R_{\text{rup}}$, 0.009–661.3 km) compared against sourced USGS ShakeMap soil/rock attenuation curves (`attenuation_curves.json`, $R_{\text{rup}} \ge 10\text{ km}$) and USGS macroseismic `stationlist.json` entries. Red triangles mark 8 observations with Physics Critic surface-faulting flags.
- **Figure 6 (`06_mmigram_vs_clara_comparison.png`):** Preliminary comparison between MMI-Gram 2.0 and Clara's earlier estimates across 117 co-evaluated page-number matches (`r = 0.886`, 96.6% within `±0.5` MMI, MAE `0.268`).
- **Figure 7 (`07_reconstructed_baseline_shakemap.png`):** Reconstructed USGS ShakeMap 4.5.0 baseline (`myanmar_recon`) constrained by 91 observed DYFI macroseismic entries and 5 instrumental seismic stations.
- **Figures 8–10 (`08_p02_augmented_mmi85_map.png`, `09_p02_diff_mmi85_map.png`, `10_p02_sensitivity_response.png`):** Exploratory single-observation ShakeMap sensitivity at Pyawbwe KBZ Bank (`P-02`, 38.005 km from nearest DYFI, $R_{\text{rup}}=1.268\text{ km}$) with `nresp=null` and prior `sigma=0.50`, demonstrating Bayesian shrinkage between the hypothetical input prior and the 9.95 baseline prediction.
- **Figure 11 (`11_quality_telemetry_dashboard.png`):** Corrected quality-control, preliminary ShakeMap candidate count (85 candidates vs. 0 gated exports), recomputed review drivers, and live API cost telemetry ($1.82211 total across 234 calls and 749,103 tokens).
"""
    (PRESENTATION_DIR / "PRESENTATION_GUIDE.md").write_text(guide_md, encoding="utf-8")

    # Audit log JSON
    audit_payload = {
        "audit_remediation_date": "2026-12-02",
        "preserved_commit": "aefb6a0",
        "restoration_summary": restoration_info,
        "dataset_counts": {
            "total_source_pdfs": len(df),
            "estimable": est_cnt,
            "review_required_total": rev_cnt,
            "review_required_keyword_deferred": kw_def_cnt,
            "review_required_ground_failure_only": gf_def_cnt,
            "not_estimable": not_est_cnt,
            "original_near_duplicates": orig_dup,
            "recomputed_content_near_duplicates": recomp_dup,
            "preliminary_mmi_and_site_coords_candidates": cand_prelim,
            "actual_shakemap_exported_count": 0,
            "rrup_within_5km_of_numeric_mmi": f"{int((rrup_num <= 5.0).sum())} / {len(rrup_num)}",
            "rrup_within_5km_of_all_geolocated": f"{int((rrup_all_geo <= 5.0).sum())} / {len(rrup_all_geo)}",
            "reference_definitions_used": "10 local USGS MMI definitions (usgs_10level_v1, full_scale)",
            "clara_page_number_overlaps": 183,
            "clara_co_evaluated": len(co_eval),
        },
    }
    with open(CORRECTED_DIR / "recomputation_audit.json", "w", encoding="utf-8") as f:
        json.dump(audit_payload, f, indent=2)


def main():
    CORRECTED_DIR.mkdir(parents=True, exist_ok=True)
    PRESENTATION_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_OUT_DIR.mkdir(parents=True, exist_ok=True)

    with open(ORIG_CHECKPOINT_PATH, "r", encoding="utf-8") as f:
        chk_data = json.load(f)
    with open(CLARA_BASELINE_PATH, "r", encoding="utf-8") as f:
        clara_list = json.load(f)

    completed_pages = chk_data["completed_pages"]
    sorted_keys = sorted(completed_pages.keys(), key=lambda k: (parse_page_number(k), k))

    print("1. Restoring genuine live JSONs (fixing 5 simulated pilot files) into presentation_corrected/...")
    restoration_info = restore_genuine_individual_files(completed_pages)

    print("2. Loading non-template content image hashes & recomputing duplicate metadata offline...")
    content_dhashes = load_content_dhash_map(sorted_keys)
    recomputed_dups = recompute_duplicate_metadata(sorted_keys, content_dhashes)

    print("3. Building corrected summary tables...")
    records = build_corrected_records(chk_data, clara_list, recomputed_dups)
    df = pd.DataFrame(records)

    csv_out = CORRECTED_DIR / "corrected_dataset_summary.csv"
    json_out = CORRECTED_DIR / "corrected_dataset_summary.json"
    with open(csv_out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(records[0].keys()))
        w.writeheader()
        w.writerows(records)
    with open(json_out, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2)

    print("4. Generating corrected figures & presentation assets into presentation_assets/...")
    generate_all_presentation_figures(df, clara_list, recomputed_dups)
    write_presentation_docs(df, clara_list, restoration_info)

    print("\n=== DONE ===")
    print(f"Restored individual files: {restoration_info['total_written']} -> {CORRECTED_INDIV_DIR}")
    print(f"Duplicate status recomputed: {int((df['recomputed_duplicate_status'] == 'NEAR_DUPLICATE').sum())} content matches (down from {int((df['original_duplicate_status'] == 'NEAR_DUPLICATE').sum())})")
    print(f"Presentation assets ready at: {PRESENTATION_DIR}")


if __name__ == "__main__":
    main()
