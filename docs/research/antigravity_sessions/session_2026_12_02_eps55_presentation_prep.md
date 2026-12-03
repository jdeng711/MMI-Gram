# Antigravity Session Record: Harvard EPS 55 Presentation Preparation & Audit Corrections

## 1. Session Metadata
- **Date:** December 2, 2026
- **Researcher:** Jason Deng (Harvard EPS 55)
- **Model:** Gemini 4 Hydrogen (High)
- **Branch:** `presentation/eps55-final-prep` (branched from `feature/quake-agent-integration` at `aefb6a0`)
- **Preserved Baseline Commit:** `aefb6a0` (unmodified)
- **Tests Executed:** `PYTHONPATH="src:server:.clean_venv/lib/python3.13/site-packages" /opt/anaconda3/bin/pytest tests/` -> **236 passed, 1 skipped** in 16.08s

---

## 2. Objective
Address presentation-critical scientific and software audit findings without overwriting original inference artifacts at commit `aefb6a0`, implement a lightweight trusted local CLI workflow for manually selected social media earthquake photographs (dry-run demonstration + live command ready pending authorization), and organize all presentation-ready figures, captions, tables, and limitations into `presentation_assets/`.

---

## 3. Exact User Prompt

```text
I have my Harvard EPS 55 final research presentation tomorrow, so I am narrowing the immediate scope of MMI-Gram development.

The presentation will focus on:

1. The unified MMI-Gram / QuakeLLMmap architecture.
2. The completed 222-page Myanmar StEER inference experiment.
3. Comparison with Clara's earlier estimates.
4. The existing P-02 ShakeMap sensitivity experiment.
5. A small qualitative demonstration using manually selected social media earthquake photographs.

I will not pursue automated social media collection or a production deployment before the presentation.

Two independent software audits have identified issues that will require comprehensive remediation later. For now, prioritize only the research integrity and demonstration tasks necessary for tomorrow.

### 1. Preserve the completed research

Keep commit `aefb6a0` and all original inference artifacts intact.

Create a separate presentation-preparation branch if code changes are necessary.

Do not overwrite original model responses, checkpoints, or ShakeMap experiment outputs.

### 2. Correct presentation-critical issues

The independent audit confirmed:

- 219 of 222 documents were flagged as near duplicates, with every document sharing the same perceptual image hash. Investigate whether a shared StEER logo or template image caused this. Correct the duplicate-detection approach and recompute the relevant metadata offline if practical.
- Five individual result files (pages 8, 22, 26, 47, and 76) contain simulated rather than live results. Restore correct copies in a separate output directory using the genuine live checkpoint.
- The reported 85 technically eligible records are actually preliminary candidates with numerical MMI and potentially exportable coordinates. The actual ShakeMap exporter currently exports zero observations. Correct this terminology.
- The MMI-versus-Rrup figure uses a manually constructed reference curve labeled empirical. Replace this with properly sourced USGS attenuation data or remove the unsupported reference curve.
- The existing attenuation plot excludes 11 observations through its axis limits. Correct the visualization.
- The 44 observations within 5 km of rupture represent 44 of 87 numerical estimates with calculated Rrup, not 44 of all geolocated records.
- The actual full inference used ten local MMI reference definitions.
- The comparison with Clara is numerically reproducible but source matching should be described as preliminary.
- The 85 keyword-deferred pages should not be interpreted as confirmed false-positive elimination.

Do not make new paid Gemini calls to the original Myanmar dataset.

If a scientific issue cannot be corrected safely before the presentation, document it clearly and exclude the affected claim or figure rather than presenting misleading results.

### 3. Prepare a manual social media demonstration

Create a lightweight local CLI workflow that accepts manually selected earthquake photographs, optionally accompanied by:

- Original source URL.
- Original caption.
- Reported timestamp.
- Event ID.
- Known coordinates, if available.
- Source attribution.

Use the existing Gemini AI Studio configuration and MMI reference knowledge.

The demonstration should show:

- Original photograph.
- AI-generated damage description.
- Estimated MMI or an explicit abstention.
- Raw, uncalibrated model confidence.
- Evidence supporting the interpretation.
- Identified structural vulnerabilities.
- Location provenance.
- Physics and quality-control warnings.
- Scientific limitations.

Do not invent coordinates, timestamps, or MMI estimates when evidence is insufficient.

Use the trusted local CLI rather than exposing the existing web server, which has unresolved security issues.

Prepare the workflow for approximately six manually selected examples, including severe structural damage, moderate damage, household effects, permanent fault displacement, missing geolocation, and an irrelevant negative control.

Prepare a dry-run demonstration and the exact live execution command, but do not execute paid requests until I provide the selected photographs and explicitly authorize inference.

### 4. Prepare presentation-ready research assets

Organize the following into a dedicated presentation assets directory:

- Current architecture diagram.
- Corrected dataset screening summary.
- MMI distribution histogram.
- Myanmar geographic observation map.
- MMI-versus-Rrup figure.
- MMI-Gram versus Clara comparison.
- Reconstructed baseline ShakeMap.
- P-02 augmented ShakeMap and difference maps.
- Single-observation sensitivity results.
- Concise numerical results table.
- Scientific limitations and outstanding validation questions.

Provide figure captions and short explanations that I can use in my presentation.

Clearly distinguish completed experiments, preliminary findings, and future work.

### 5. Report

Provide a concise report of:

- Presentation-critical corrections completed.
- Original results preserved.
- Corrected metrics and figures.
- Remaining limitations.
- Exact command for analyzing my manually selected photographs.
- Location of all presentation-ready assets.

Archive this prompt and your actual response.

Do not begin comprehensive repository remediation, automated social media collection, full ShakeMap assimilation, or merging into main. These are deferred until after my presentation.
```

---

## 4. Presentation-Critical Audit Findings & Remediation

1. **Duplicate Detection (`src/mmigram/screening/recycled_gate.py`):**
   - Confirmed that every single PDF in the 222-document StEER set embeds two shared template logos (`/Im0` 300×229 PNG, dHash `8196476545676780`; `/Im1` 237×237 JP2, dHash `8e1737231f49238e`).
   - Updated `RecycledMediaGate` to exclude shared template logo stream hashes/dHashes and evaluate all non-template content images.
   - Recomputed duplicate metadata offline across all 222 PDFs: flagged near-duplicates dropped from **219** to **6** genuine content-image matches (`page-9↔page-7`, `page-19↔page-15`, `page-44↔page-27`, `page-56↔page-53`, `page-87↔page-27`, `page-141↔page-140`), with `216` unique docs (`199` with unique content photos, `17` text/template-only).
2. **Restored Genuine Live JSONs (`data/events/us7000pn9s/presentation_corrected/`):**
   - Extracted all 222 records directly from `batch_checkpoint_full_live.json` into `presentation_corrected/individual_results/`, restoring live results for pages 8, 22, 26, 47, and 76 without modifying original `full_dataset_results/`. Updated `src/mmigram/workflow/batch_runner.py` to overwrite stale simulated files upon live checkpoint resume.
3. **Terminology & Statistical Scope Corrections:**
   - Replaced "85 technically eligible" with **85 preliminary candidates (numeric MMI + potentially exportable site coordinates)**; actual `ShakeMapExporter` exports **0** pending human approval.
   - Clarified `44 / 87` (50.6%) proximal corridor count as `44 of 87` numeric MMI estimates with calculated `Rrup`.
   - Verified and documented that all **117** live MMI runs used **10 local USGS MMI definitions (`usgs_10level_v1`, `full_scale`)**.
   - Corrected Clara comparison framing to **preliminary page-number matching** (183 overlapping pages: `117` co-evaluated, `66` deferred; `page-092.pdf` exists only in Clara's JSON and `page-223.pdf` exists only in the 222-PDF deck).
   - Replaced "66 false positives eliminated" with conservative automated triage (`85 keyword-deferred` + `16 ground-failure-only`), explicitly noting that keyword deferral is unverified.
4. **Corrected Figures (`presentation_assets/figures/`):**
   - Replaced the hand-constructed reference curve in MMI-vs-Rrup with sourced USGS ShakeMap attenuation curves (`data/events/us7000pn9s/usgs/attenuation_curves.json`, `Rrup >= 10 km`) and `stationlist.json` macroseismic entries, widened x-limits to `[0.005, 1200]` km so all **87** points appear (none clipped), and added a two-panel spatial map so all **87** geolocated MMI sites (including Bangkok at 661 km) appear cleanly.
   - Re-plotted P-02 sensitivity metrics directly from `p02_sensitivity_metrics_summary.csv` into `10_p02_sensitivity_response.png` (fixing the `0.00` label bug in the prior composite plot).

---

## 5. Manual Social Media CLI Workflow Implemented
- Module: `src/mmigram/workflow/social_demo.py`
- CLI entrypoints: `python -m mmigram.cli analyze-photo`, `python -m mmigram.cli analyze-photo-batch`, and standalone `scripts/analyze_social_photos.py`
- Dry-run pack executed ($0.00 API cost): `data/social_demo/dryrun_examples/dryrun_manifest.json` -> `presentation_assets/social_demo_dryrun/` (`social_demo_results.json`, `social_demo_report.md`, `social_demo_report.html`)
- User template manifest staged: `data/social_demo/manual_examples_manifest.template.json`

---

## 6. Files Created / Modified
- Modified: `src/mmigram/screening/recycled_gate.py`, `src/mmigram/workflow/batch_runner.py`, `src/mmigram/cli.py`, `tests/test_screening_gates.py`, `docs/research/antigravity_sessions/README.md`
- Created: `src/mmigram/workflow/social_demo.py`, `scripts/prepare_presentation_assets.py`, `scripts/analyze_social_photos.py`, `tests/test_social_demo.py`, `data/social_demo/*`, `data/events/us7000pn9s/presentation_corrected/*`, `presentation_assets/*`, `docs/research/antigravity_sessions/session_2026_12_02_eps55_presentation_prep.md`
