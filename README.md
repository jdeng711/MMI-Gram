# MMI-Gram

MMI-Gram is a research framework for estimating Modified Mercalli Intensity (MMI) from unstructured post-earthquake multimedia evidence using multimodal Gemini models, and evaluating the contribution of those observations to USGS ShakeMap.

---

## Research Motivation

Rapid post-earthquake reconnaissance reports (such as StEER field briefings) and field photographs contain rich macroseismic damage evidence in regions where instrumental stations or "Did You Feel It?" (DYFI) responses are sparse. MMI-Gram investigates whether multimodal foundation models can interpret this unstructured evidence transparently while keeping objectively computable seismological, spatial, and quality-assurance tasks deterministic and preserving human seismologist oversight before ShakeMap assimilation.

---

## Canonical Architecture

All supported inputs traverse one unified three-stage scientific pipeline (`mmigram.workflow.pipeline.MMIGramPipeline`) backed by one canonical multimodal estimator (`mmigram.inference.estimator.CanonicalMMIEstimator`):

```text
Input (PDF / Photograph / Video)
  |
  v
1. Prepare observation (mmigram.ingestion + mmigram.preprocess + mmigram.geolocation)
   - Normalize bytes, MIME type, SHA-256, image dimensions, PDF text & hyperlink annotations, and optional source provenance fields into EvidenceBundle
   - Exact SHA-256 and logo-excluded content perceptual hashing (dHash)
   - 5-priority geolocation: explicit coords -> embedded map URLs -> SSRF-safe map-link resolution -> optional cached Google Maps Geocoding API (disabled by default) -> unknown (preserving unverified location_text separately)
   - EXIF DateTimeOriginal (sub-IFD 36867), explicit capture timestamps, and timezone-aware UTC parsing strictly separated from social publication timestamps
   - Deterministic EXIF/PNG/PDF software-tag inspection (no keyword heuristics)
  |
  v
2. Analyze observation (mmigram.inference)
   - Single CanonicalMMIEstimator (PROMPT_VERSION="canonical_v1.1") grounded directly in
     all 10 packaged local USGS MMI definitions (usgs_10level_v1)
   - Google AI Studio (gemini-3.8-flash, HIGH thinking) or SHA-256-keyed offline replay
   - Offline runs without a matching SHA-256 replay record abstain cleanly (mmi=None)
  |
  v
3. Finalize observation (mmigram.validation + mmigram.review + mmigram.seismology)
   - Schema/range/consistency checks (rejects contradictory NOT_ESTIMABLE+MMI or confidence > 1.0)
   - Finite-fault 3D surface Rrup, 1D LineString trace distance (rtrace_km), Repi, and Rhypo
   - Single scientific status: ESTIMATED | ABSTAINED | REVIEW_REQUIRED | REJECTED + flags[]
   - Atomic HumanReviewQueue with provenance invalidation and ShakeMap 4.5 GeoJSON export
```

---

## Supported Input Modalities & Validation Status

| Modality | Extensions | Current Status |
| :--- | :--- | :--- |
| **Reconnaissance PDFs** | `.pdf` | Supported and live-verified in the canonical 4-file smoke test (`page-76.pdf`, `page-8.pdf`). |
| **Photographs** | `.jpg`, `.jpeg`, `.png`, `.webp`, `.bmp`, `.tiff` | Supported and live-verified in the canonical 4-file smoke test (`photo_01.jpeg`, `photo_02.jpeg`). |
| **Videos** | `.mp4`, `.mov`, `.webm` | Normalized into `EvidenceBundle` and accepted by `CanonicalMMIEstimator`; live video inference and duration budgeting have not yet been benchmarked. |
| **Automated Social Media Feeds** | N/A | **Not implemented.** Phase II research and access planning (Facebook, Instagram, X, TikTok) are underway on `feature/phase2-social-ingestion`; `EvidenceBundle` now supports optional source provenance fields (`published_timestamp`, `collected_timestamp`, `source_platform`, `source_record_id`, `source_language`, `location_text`, `license_or_terms`) while keeping automated connectors unimplemented until access is authorized. |

---

## Installation

MMI-Gram installs cleanly in editable or wheel mode with zero `langchain`, `langgraph`, or `pinecone` dependencies, automatically bundling `src/mmigram/assets/mmi_scale_definitions.json`.

```bash
python3 -m venv .venv
source .venv/bin/activate

# Core offline package
pip install -e .

# With live Google AI Studio Gemini SDK
pip install -e ".[live]"

# With plotting, pandas, HDF5 ShakeMap comparison, and pytest
pip install -e ".[analysis,dev]"

# Full research environment
pip install -e ".[live,analysis,dev]"
```

### Google AI Studio Configuration

Offline execution and the entire test suite require zero credentials. For explicitly authorized live Gemini inference:

```bash
cp .env.example .env
# Edit .env and set GEMINI_API_KEY="your-google-ai-studio-api-key"
```

Verify packaged MMI definitions and provider configuration:

```bash
mmigram check-config
```

---

## Usage & CLI Workflows

All live API commands require explicit confirmation (`--live --confirm-live-api` for Gemini, `--enable-geocoding --confirm-live-geocoding` for Google Maps Geocoding, and `--allow-network` for USGS ComCat downloads).

### 0. Event-Independent USGS Product Retrieval (Cached, Offline by Default)

Retrieve official USGS ComCat origin metadata, finite-fault `rupture.json`, `stationlist.json`, `attenuation_curves.json`, `info.json`, and `grid.xml` for any USGS earthquake event ID:

```bash
# Authorize live retrieval and cache locally under data/events/<event_id>/usgs/
mmigram fetch-usgs us6000jllz --allow-network

# Inspect locally cached products offline (zero network calls)
mmigram fetch-usgs us6000jllz
```

Once cached, passing `--event-id <event_id>` to `mmigram analyze`, `mmigram batch`, `mmigram export-shakemap`, or `mmigram plot-mmi-rrup` automatically loads the cached event metadata, epicenter, regional bounds, and `rupture.json` offline without hardcoding Myanmar metadata (local `--rupture` overrides remain supported).

### 1. Single-File Analysis (Offline Default & Authorized Live)

```bash
# Offline execution ($0.00; abstains cleanly without fabricating an MMI estimate)
mmigram analyze data/events/us7000pn9s/inbound/test_page1.pdf \
  --myanmar-event --output data/runs/local_offline_test.json

# Authorized live Gemini 3.8 Flash HIGH inference under a shared cumulative budget ledger
mmigram analyze path/to/observation.pdf \
  --myanmar-event --rupture data/events/us7000pn9s/usgs/rupture.json \
  --live --confirm-live-api \
  --budget-limit 0.50 --budget-ledger data/runs/smoke/budget_ledger.json \
  --output data/runs/smoke/observation.json

# Blind photograph analysis (preserves unknown event, timestamp, and coordinates)
mmigram analyze data/social_demo/photo_01.jpeg \
  --live --confirm-live-api \
  --budget-limit 0.50 --budget-ledger data/runs/smoke/budget_ledger.json \
  --output data/runs/smoke/photo_01.json
```

### 2. Batch Analysis (Dry-Run Default & Authorized Live)

Checkpoints are keyed by `(sha256, event_id, provider, model_id, thinking_level, scale_id, prompt_version, mode, context)` and refuse to overwrite protected historical archive directories.

```bash
# Dry-run simulation ($0.00, zero network)
mmigram batch data/events/us7000pn9s/inbound/ --output-dir data/runs/batch_dryrun

# Authorized live batch with explicit spending ceiling
mmigram batch path/to/inputs/ \
  --myanmar-event --rupture data/events/us7000pn9s/usgs/rupture.json \
  --live --confirm-live-api --budget-limit 3.00 \
  --output-dir data/runs/batch_live
```

### 3. Human Review & ShakeMap 4.5 Export

```bash
# Inspect and adjudicate queued observations
mmigram review --queue-file data/review_queue.json list
mmigram review --queue-file data/review_queue.json approve <item_id> --reviewer <name> --notes "verified"
mmigram review --queue-file data/review_queue.json override-mmi <item_id> --reviewer <name> --mmi 7.5 --notes "adjusted"
mmigram review --queue-file data/review_queue.json override-coords <item_id> --reviewer <name> --lat 21.8804 --lon 95.9849 --notes "verified pin"

# Scientific ShakeMap 4.5 export (enforces event_id, live execution mode, and expert approval)
mmigram export-shakemap \
  --input data/runs/smoke/observation.json \
  --output-dir data/runs/shakemap_export \
  --event-id us7000pn9s \
  --rupture data/events/us7000pn9s/usgs/rupture.json \
  --review-queue data/review_queue.json \
  --require-expert-approval

# Plot canonical observations on MMI vs. Rrup with optional cached USGS DYFI & GMPE overlays
mmigram plot-mmi-rrup \
  --input data/runs/smoke/observation.json \
  --output-dir data/runs/plots \
  --event-id us7000pn9s
```

### 4. ShakeMap v4.5 Comparison, Station Audit & Sensitivity Tools

Retained seismological evaluation utilities remain available in `mmigram.seismology` and `scripts/`:
- `mmigram.seismology.shakemap_comparator.ShakeMapGridComparator` — baseline vs. augmented ShakeMap `grid.xml` / `shake_result.hdf` difference maps and $\Delta\text{MMI}$ metrics.
- `mmigram.seismology.station_audit` — USGS DYFI vs. instrumental station auditing and nearest-assimilated distance reconciliation.
- `mmigram.seismology.sensitivity_runner` & `scripts/run_p02_sensitivity_experiment.py` — reproducible isolated ShakeMap 4.5 single-observation sensitivity experiments.

### 4. Offline Regression Test Suite

```bash
pytest
```

---

## Output Interpretation

Each finalized `ObservationRecord` JSON contains:

- `status`: One canonical classification (`ESTIMATED`, `ABSTAINED`, `REVIEW_REQUIRED`, or `REJECTED`) paired with an explicit `flags` list (no arbitrary numeric QC score).
- `seismic_intensity.confidence`: An **uncalibrated model judgment** (`is_calibrated: false`), not an empirical probability or ShakeMap standard deviation.
- `export_eligible` (`validation.technical_export_candidate`): Indicates **pre-review technical completeness** (valid MMI, site-specific in-bounds coordinates, zero validation flags). It does **not** grant scientific approval for ShakeMap assimilation; `mmigram export-shakemap --require-expert-approval` still blocks unreviewed records until an expert approves or overrides them in `HumanReviewQueue`.
- `distances`: Distinguishes 3D finite-fault surface distance (`rrup_km`, `finite_fault_mesh`), 1D `LineString` fault trace distance (`rtrace_km`, `fault_trace_linestring`), and epicentral/hypocentral distances (`repi_km`, `rhypo_km`).

---

## Historical Experiments vs. Canonical Estimator

- **Historical 222-Document Myanmar StEER Experiment (`v0.2.0`):** Executed previously under `GeneralSteerPipeline` and legacy CRAG (`data/events/us7000pn9s/full_dataset_results/`, with offline derived metadata corrections in `data/events/us7000pn9s/presentation_corrected/`). These outputs are preserved immutable and are **not** outputs of the new `v0.3.0` canonical estimator.
- **Canonical 4-File Live Smoke Test (`v0.3.0`):** Executed through the unified `MMIGramPipeline` / `CanonicalMMIEstimator` (`data/runs/canonical_smoke_2026_12_02/`, `$0.040685 USD` across `page-76.pdf`, `page-8.pdf`, `photo_01.jpeg`, and `photo_02.jpeg`).

---

## Current Scientific Limitations

- Model confidence scores are uncalibrated self-reports and do not establish empirical ShakeMap observation variance (`intensity_stddev`).
- Visual authenticity screening and EXIF metadata inspection provide transparent screening indicators, not forensic proof of authenticity or AI synthesis.
- Single-structure damage photographs can bias community-scale MMI estimates when structural vulnerability (e.g., soft-story or unreinforced masonry) dominates collapse behavior.
- Local ENU projection in `RrupCalculator` introduces minor spherical approximation at very long far-field distances (~600+ km).
- Unapproved AI outputs are experimental research records and must not be assimilated into operational ShakeMap products without expert review.

---

## Detailed Documentation

- [Architecture & Retired Component Recovery](docs/architecture.md)
- [Scientific Reference, Prompt & Validation Methodology](docs/methodology.md)
- [Research Experiments & Historical Artifact Index](docs/research/INDEX.md)
- [Release Notes (v0.3.1)](docs/release_v0.3.1.md)
- [Release Notes & Migration Guide (v0.3.0)](docs/release_v0.3.0.md)
- [Coding Agent Development Protocol](.agents/skills/mmi-gram-workflow/SKILL.md)
