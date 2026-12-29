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

## Complete Researcher Workflow (End-to-End)

All commands below have been verified against the canonical CLI. Every step explicitly indicates whether it is **offline (\$0.00)**, **free network (USGS ComCat)**, or **paid Gemini API** (requiring explicit `--live --confirm-live-api`).

### 1. Installation and Configuration (Offline)

Install MMI-Gram (see [Installation](#installation) above), configure `GEMINI_API_KEY` in `.env` if running live inference, and verify configuration offline:

```bash
mmigram check-config
```

### 2. Retrieve Authoritative USGS Event Products (Free Network -> Cached Offline)

Fetch official USGS ComCat origin metadata, finite-fault `rupture.json`, `stationlist.json`, `attenuation_curves.json`, `info.json`, and `grid.xml` for any USGS earthquake event ID:

```bash
# Myanmar Mw 7.7 earthquake (March 28, 2025)
mmigram fetch-usgs us7000pn9s --allow-network

# Venezuela Mw 7.5 earthquake (June 2026)
mmigram fetch-usgs us6000t7zp --allow-network

# Inspect locally cached event products offline (zero network calls)
mmigram fetch-usgs us6000t7zp
```

Once cached under `data/events/<event_id>/usgs/`, passing `--event-id <event_id>` to `analyze`, `batch`, `plot-mmi-rrup`, or `export-shakemap` automatically loads event metadata, epicenter, regional bounds, and `rupture.json` offline without hardcoding Myanmar metadata. Local `--rupture` overrides remain supported.

### 3. Single-Document or Batch Inference (Offline Dry-Run Default; Paid Gemini Only When Authorized)

```bash
# Offline single-file test ($0.00; abstains cleanly without fabricating an MMI estimate)
mmigram analyze data/events/us7000pn9s/inbound/test_page1.pdf \
  --event-id us7000pn9s --output data/runs/local_offline_test.json

# Authorized live single-file inference (PAID GEMINI API)
mmigram analyze path/to/observation.pdf \
  --event-id us6000t7zp \
  --live --confirm-live-api \
  --budget-limit 0.50 --budget-ledger data/runs/us6000t7zp/budget_ledger.json \
  --output data/runs/us6000t7zp/observation.json

# Blind photograph inference (PAID GEMINI API; preserves unknown event, timestamp, and coordinates)
mmigram analyze data/social_demo/photo_01.jpeg \
  --live --confirm-live-api \
  --budget-limit 0.50 --budget-ledger data/runs/smoke/budget_ledger.json \
  --output data/runs/smoke/photo_01.json

# Offline batch dry-run ($0.00; verifies inputs, hashes, and checkpoint setup)
mmigram batch data/events/us7000pn9s/inbound/ --event-id us7000pn9s --output-dir data/runs/batch_dryrun

# Authorized live batch run for Myanmar (PAID GEMINI API)
mmigram batch path/to/myanmar_pdfs/ \
  --event-id us7000pn9s \
  --live --confirm-live-api --budget-limit 4.00 \
  --output-dir data/runs/us7000pn9s/batch_live

# Authorized live batch run for Venezuela (PAID GEMINI API)
mmigram batch path/to/venezuela_pdfs/ \
  --event-id us6000t7zp \
  --live --confirm-live-api --budget-limit 4.00 \
  --output-dir data/runs/us6000t7zp/batch_live
```

Live batch runs automatically create or update `<output-dir>/review_queue.json` (configurable via `--review-queue`) and print the exact review, plotting, export, and retry commands on completion. Checkpoints are keyed by `(sha256, event_id, provider, model_id, thinking_level, scale_id, prompt_version, mode, context)` and refuse to overwrite protected historical archive directories.

### 4. Resume an Interrupted Batch (Paid Gemini Only for Remaining Unprocessed Pages)

If a batch stops early (for example, due to a budget ceiling, prepaid balance depletion, or network interruption), re-run the exact same command pointing to the same `--output-dir`. Already-completed pages in `batch_checkpoint_pilot_live.json` are reused from cache at \$0.00:

```bash
mmigram batch path/to/myanmar_pdfs/ \
  --event-id us7000pn9s \
  --live --confirm-live-api --budget-limit 4.00 \
  --output-dir data/runs/us7000pn9s/batch_live
```

### 5. Reprocess Failed Pages Only (Paid Gemini Only for Previously Failed Pages)

To reprocess only pages recorded under `failed_pages` in the checkpoint (for example, after resolving transient API or structured-output errors) without rerunning already-completed pages:

```bash
# Myanmar failed pages only
mmigram batch path/to/myanmar_pdfs/ \
  --event-id us7000pn9s \
  --live --confirm-live-api --retry-failed --budget-limit 1.00 \
  --output-dir data/runs/us7000pn9s/batch_live

# Venezuela failed pages only
mmigram batch path/to/venezuela_pdfs/ \
  --event-id us6000t7zp \
  --live --confirm-live-api --retry-failed --budget-limit 1.00 \
  --output-dir data/runs/us6000t7zp/batch_live
```

### 6. Construct a Review Queue or Recover an `unknown`-Event Batch Offline (\$0.00)

Reconstruct a review queue from one or more existing batch directories (including multiple partial runs, such as two separate Myanmar batches) without making any Gemini API calls. Existing expert decisions are preserved unless underlying observation provenance changes, and unresolved processing failures are recorded visibly as `PROCESSING_FAILED` (never fabricated into MMI estimates):

```bash
# Combine two completed Myanmar batch directories into one review queue (offline)
mmigram review --queue-file data/runs/us7000pn9s/review_queue.json \
  import-batch data/runs/us7000pn9s/batch_live_part1 data/runs/us7000pn9s/batch_live_part2 \
  --event-id us7000pn9s

# Recover an existing batch processed without --event-id (e.g., Venezuela us6000t7zp) into a
# separate derived directory, preserving original files/provenance, recalculating Rrup from
# cached USGS products, reassessing PDF template duplicates, and flagging missing inference context:
mmigram associate-event data/runs/us6000t7zp/batch_live \
  --event-id us6000t7zp \
  --output-dir data/runs/us6000t7zp/recovered \
  --assigned-by <your_name> \
  --notes "Confirmed Venezuela Mw 7.5 StEER report; original batch omitted --event-id" \
  --source-pdfs path/to/venezuela_pdfs \
  --review-queue data/runs/us6000t7zp/recovered/review_queue.json
```

### 7. Inspect and Adjudicate Review Queue Items (Offline, \$0.00)

```bash
# Inspect all queued observations, unreviewed items, or processing failures
mmigram review --queue-file data/runs/us6000t7zp/recovered/review_queue.json list
mmigram review --queue-file data/runs/us6000t7zp/recovered/review_queue.json list --status UNREVIEWED
mmigram review --queue-file data/runs/us6000t7zp/recovered/review_queue.json list --status PROCESSING_FAILED

# Approve, reject, or override individual observations by item_id
# (PROCESSING_FAILED items cannot be approved or overridden)
mmigram review --queue-file data/runs/us6000t7zp/recovered/review_queue.json \
  approve <item_id> --reviewer <name> --notes "verified structural damage and event attribution"
mmigram review --queue-file data/runs/us6000t7zp/recovered/review_queue.json \
  reject <item_id> --reviewer <name> --notes "non-seismic or pre-event comparison photograph"
mmigram review --queue-file data/runs/us6000t7zp/recovered/review_queue.json \
  override-mmi <item_id> --reviewer <name> --mmi 7.5 --notes "adjusted for URM vulnerability"
mmigram review --queue-file data/runs/us6000t7zp/recovered/review_queue.json \
  override-coords <item_id> --reviewer <name> --lat 10.6500 --lon -62.5500 --notes "verified field pin"
```

### 8. Aggregate and Plot Batch Observations on MMI vs. Rrup (Offline, \$0.00)

Both `plot-mmi-rrup` and `export-shakemap` share one canonical observation loader accepting a single JSON file, a batch directory, multiple batch directories, or an aggregated JSON collection while automatically excluding checkpoints, execution inventories, review queues, budget ledgers, and unrelated JSON files:

```bash
# Plot combined Myanmar batches against cached USGS DYFI & GMPE curves
mmigram plot-mmi-rrup \
  --input data/runs/us7000pn9s/batch_live_part1 data/runs/us7000pn9s/batch_live_part2 \
  --output-dir data/runs/us7000pn9s/plots \
  --event-id us7000pn9s

# Plot Venezuela batch against cached USGS products
mmigram plot-mmi-rrup \
  --input data/runs/us6000t7zp/batch_live \
  --output-dir data/runs/us6000t7zp/plots \
  --event-id us6000t7zp
```

### 9. Export Expert-Approved Batch Observations for ShakeMap 4.5 (Offline, \$0.00)

Export all expert-approved, live, site-specific observations from one or more batch directories into a single ShakeMap 4.5 `agent_mmi_dat.json` (plus `excluded_observations.json` audit log):

```bash
# Myanmar combined multi-batch ShakeMap export
mmigram export-shakemap \
  --input data/runs/us7000pn9s/batch_live_part1 data/runs/us7000pn9s/batch_live_part2 \
  --output-dir data/runs/us7000pn9s/shakemap_export \
  --event-id us7000pn9s \
  --review-queue data/runs/us7000pn9s/review_queue.json \
  --require-expert-approval

# Venezuela batch ShakeMap export
mmigram export-shakemap \
  --input data/runs/us6000t7zp/batch_live \
  --output-dir data/runs/us6000t7zp/shakemap_export \
  --event-id us6000t7zp \
  --review-queue data/runs/us6000t7zp/review_queue.json \
  --require-expert-approval
```

### 10. Run Augmented ShakeMap 4.5 and Inspect Difference Maps (Offline, \$0.00)

Copy the exported `agent_mmi_dat.json` into a local ShakeMap 4.5 event `current/` directory alongside the baseline USGS event inputs, run `shake <event_id> assemble model mapping`, and compare the resulting `grid.xml` / `shake_result.hdf` against the baseline using the retained seismological evaluation utilities:

- `mmigram.seismology.shakemap_comparator.ShakeMapGridComparator` -- baseline vs. augmented ShakeMap `grid.xml` / `shake_result.hdf` difference maps and $\Delta\text{MMI}$ spatial metrics.
- `mmigram.seismology.station_audit` -- USGS DYFI vs. instrumental station auditing and nearest-assimilated distance reconciliation.
- `mmigram.seismology.sensitivity_runner` and `scripts/run_p02_sensitivity_experiment.py` -- reproducible isolated ShakeMap 4.5 single-observation sensitivity experiments.

### Offline Regression Test Suite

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
- [Release Notes (v0.3.2)](docs/release_v0.3.2.md)
- [Release Notes (v0.3.1)](docs/release_v0.3.1.md)
- [Release Notes & Migration Guide (v0.3.0)](docs/release_v0.3.0.md)
- [Coding Agent Development Protocol](.agents/skills/mmi-gram-workflow/SKILL.md)
