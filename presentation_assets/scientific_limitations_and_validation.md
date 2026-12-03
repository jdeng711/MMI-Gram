# Scientific Limitations & Outstanding Validation Questions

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
