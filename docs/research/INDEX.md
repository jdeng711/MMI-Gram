# MMI-Gram Research Index & Historical Artifact Registry

This index catalogs all completed experiments, derived presentation corrections, ShakeMap sensitivity runs, independent audits, and session archives in this repository.

> **Important Distinction:** Historical Myanmar 222-document results and the original two-photo demonstration were produced under earlier (`v0.2.0`) pipelines and are preserved **byte-for-byte immutable**. Only the 4-file smoke test in `data/runs/canonical_smoke_2026_12_02/` was executed under the new canonical `v0.3.0` (`MMIGramPipeline` / `canonical_v1`) estimator.

---

## 1. Experiment & Dataset Registry

| Experiment | Architecture / Version | Observation Status | Primary Artifacts & Reports |
| :--- | :--- | :--- | :--- |
| **1. Original 222-Page Myanmar StEER Dataset** (`us7000pn9s`) | Historical `v0.2.0` (`GeneralSteerPipeline` + CRAG + Gemini 3.8 Flash HIGH, `usgs_10level_v1`) | Preliminary / unapproved AI estimates (`117` numerical estimates, `0` expert-approved ShakeMap exports) | `data/events/us7000pn9s/full_dataset_results/` (immutable live checkpoint & raw outputs), `docs/research/myanmar_mmi_gram_full_dataset_evaluation.md` |
| **2. Presentation-Era Offline Corrections** | Derived offline metadata correction over immutable `v0.2.0` outputs (no reinference) | Corrected logo-excluded duplicate metadata (`219 -> 6` content-image matches), restored 5 live pilot JSONs, verified USGS curves | `data/events/us7000pn9s/presentation_corrected/`, `presentation_assets/` (`PRESENTATION_GUIDE.md`, `concise_results_table.md`, `figures/`), `scripts/prepare_presentation_assets.py` |
| **3. Reconstructed USGS ShakeMap 4.5 Baseline** | Official USGS ShakeMap 4.5 local reconstruction (`us7000pn9s`) | Frozen baseline reference (DYFI + instrumented stations) | `data/events/us7000pn9s/baseline_recon/`, `docs/research/antigravity_sessions/session_2026_11_18_stage4b_part2a_baseline_reconstruction.md` |
| **4. P-02 ShakeMap Sensitivity Experiment** | Exploratory single-observation assimilation (`nresp=null` -> `-1` native ShakeMap 4.5) | Exploratory sensitivity experiment (not official ground truth) | `data/events/us7000pn9s/sensitivity_p02/`, `scripts/run_p02_sensitivity_experiment.py`, `presentation_assets/p02_sensitivity_metrics_summary.csv` |
| **5. Original Two-Photo Blind Demonstration** | Historical `v0.2.0` (`ManualSocialMediaWorkflow`, Gemini 3.8 Flash HIGH, blind) | Qualitative exploratory demo (`PHOTO-01`: MMI 5.2 / `PHOTO-02`: `SUSPICIOUS_SYNTHETIC` abstained; `0` exportable) | `presentation_assets/social_demo_live/` (`social_demo_results.json`, `social_demo_comparison_slide.jpg`, `social_demo_report.md`), `data/social_demo/` |
| **6. Canonical-Estimator Four-File Live Smoke Test** | **Canonical `v0.3.0`** (`MMIGramPipeline`, `CanonicalMMIEstimator`, `canonical_v1`, `usgs_10level_v1`, shared `$0.50` ledger, `$0.040685` spent) | Live verification of unified PDF + photo pipeline (`page-76`: MMI 8.5, `page-8`: ABSTAINED, `photo_01`: MMI 5.0 `REVIEW_REQUIRED`, `photo_02`: `SUSPICIOUS_SYNTHETIC` ABSTAINED; `0` scientific exports) | `data/runs/canonical_smoke_2026_12_02/` (`budget_ledger.json` + 4 canonical JSON records), `docs/research/antigravity_sessions/session_2026_12_03_live_canonical_smoke_test.md` |
| **7. Independent Audits & Corrective Refactoring** | Independent Claude & ChatGPT audits of `aefb6a0` + independent review of `3b51b42` | All reproduced failures ported into positive regression tests (`tests/test_audit_regressions.py`) | `docs/research/antigravity_sessions/session_2026_12_02_corrective_simplification_proposal.md`, `session_2026_12_02_canonical_refactor_implementation.md`, `session_2026_12_02_focused_invariants_and_smoke_plan.md` |

---

## 2. Historical & Session Archives

- **Session Log Directory:** `docs/research/antigravity_sessions/` (index at `docs/research/antigravity_sessions/historical_sessions_index.md` and `README.md`).
- **Pilot Source Review Packages:** `docs/research/pilot_evidence_review_package.md`, `docs/research/pilot_evidence_review_summary_text_only.md`.
- **Architecture & Release Documentation:**
  - `docs/architecture.md` — Canonical 3-stage architecture and Git recovery commands for retired `v0.2.0` components (`server/`, `src/client/`, `reddit_connector.py`).
  - `docs/methodology.md` — MMI reference scales, canonical prompt vs. `SKILL.md` separation, uncalibrated confidence, and distance/export rules.
  - `docs/release_v0.3.0.md` — Release notes and `v0.2.0 -> v0.3.0` migration guide.

---

## 3. Supported Analysis & Visualization Scripts (`scripts/`)

| Script | Purpose | Status |
| :--- | :--- | :--- |
| `scripts/evaluate_full_dataset.py` | Offline statistical evaluation & Clara baseline comparison on archived Myanmar results | Historical analysis script (read-only on archives) |
| `scripts/prepare_presentation_assets.py` | Recomputes offline corrected metadata & EPS 55 figures from archived Myanmar outputs | Historical presentation script |
| `scripts/generate_social_comparison_slide.py` | Renders side-by-side comparison slide (`.png`/`.jpg`) from archived `social_demo_results.json` | Historical presentation script |
| `scripts/run_p02_sensitivity_experiment.py` | Reproduces Workflow B P-02 ShakeMap 4.5 sensitivity experiment (requires local ShakeMap env) | Research experiment script |

Obsolete inference entry points (`scripts/run_gemini_pilot.py`, `scripts/analyze_social_photos.py`) were retired in `v0.3.0` in favor of the unified `mmigram analyze` and `mmigram batch` CLI.
