# MMI-Gram: Macroseismic Intensity Estimation and ShakeMap Integration

MMI-Gram is a research framework for estimating Modified Mercalli Intensity (MMI) from unstructured post-earthquake multimedia evidence (PDF reconnaissance reports, photographs, and videos) using Gemini, and evaluating its contribution to USGS ShakeMap.

The architecture follows a strict separation of responsibilities:

- **Deterministic Python** handles objectively computable operations: cryptographic and content-image duplicate hashing, strict coordinate and timezone-aware timestamp parsing, finite-fault rupture distance (`Rrup`, `Repi`, `Rhypo`), schema and range validation, per-request token/cost accounting, crash-safe human review persistence, and USGS ShakeMap GeoJSON export.
- **Multimodal Gemini** handles semantic and visual interpretation: evidence relevance, visual synthetic-media screening (as uncertain screening evidence, never proof), structural damage and vulnerability description, damage mechanism classification (shaking vs. ground failure vs. surface faulting), and reference-grounded MMI estimation with explicit abstention.
- **Human Seismologists** adjudicate flagged, ambiguous, or high-intensity observations through a persistent review queue whose approved overrides flow directly into ShakeMap export.

---

## Canonical 3-Stage Architecture

All supported modalities (PDFs, photographs, and videos) traverse one unified pipeline (`mmigram.workflow.pipeline.MMIGramPipeline`) and one canonical estimator (`mmigram.inference.estimator.CanonicalMMIEstimator`):

```text
Input (PDF / Photograph / Video)
  │
  ▼
1. Prepare observation (mmigram.ingestion + mmigram.preprocess)
   - Normalize input bytes, MIME type, SHA-256, image dimensions / PDF text
   - Compute exact (SHA-256) and logo-excluded content perceptual (dHash) duplicates
   - Parse coordinates strictly (DMS, directional decimal, labeled pairs, map URLs)
   - Parse EXIF DateTimeOriginal (sub-IFD 36867) & timezone-aware timestamps to UTC
   - Inspect EXIF/PNG/PDF software metadata tags (without keyword heuristics)
  │
  ▼
2. Analyze observation (mmigram.inference)
   - Single CanonicalMMIEstimator grounded in packaged local USGS 10-level MMI JSON
     (usgs_10level_v1 embedded directly in prompt; zero Pinecone/CRAG/LangGraph required)
   - Live mode (explicit --live --confirm-live-api) or SHA-256-keyed offline replay
   - Offline runs without a matching SHA-256 fixture explicitly abstain (mmi=None)
  │
  ▼
3. Finalize observation (mmigram.validation + mmigram.review + mmigram.seismology)
   - Validate schema, physical range [1.0, 10.0] or explicit None, Null Island, bounds
   - Compute finite-fault Rrup (triangulated surfaces + LineString traces), Repi, Rhypo
   - Emit simple, non-coercive warnings (Rrup-only physics check; never applied to Repi)
   - Assign one status: ESTIMATED | ABSTAINED | REVIEW_REQUIRED | REJECTED + flags[]
   - Route flagged items to atomic HumanReviewQueue; apply overrides in ShakeMapExporter
```

---

## Installation

MMI-Gram installs cleanly in both editable and non-editable (wheel) modes, bundling `mmigram/assets/mmi_scale_definitions.json` automatically with zero `langchain`, `langgraph`, or `pinecone` dependencies.

```bash
python3 -m venv .venv
source .venv/bin/activate

# Core offline package (PDF/image preprocessing, validation, review queue, Rrup, ShakeMap export)
pip install -e .

# With live Google AI Studio Gemini SDK
pip install -e ".[live]"

# With plotting, pandas, HDF5 ShakeMap comparison, and pytest
pip install -e ".[analysis,dev]"

# Full research environment
pip install -e ".[live,analysis,dev]"
```

For live Gemini inference via Google AI Studio, copy `.env.example` to `.env` and set `GEMINI_API_KEY`. Offline workflows and the entire test suite require zero credentials and make zero network requests.

---

## Supported CLI Workflows

Verify packaged MMI definitions and active provider configuration:

```bash
mmigram check-config
```

Analyze a single PDF, photograph, or video (defaults strictly to offline mode with zero API calls):

```bash
# Offline inspection (abstains cleanly if no live API / SHA-256 replay)
mmigram analyze data/events/us7000pn9s/inbound/test_page1.pdf --myanmar-event --output out.json

# Authorized live Gemini 3.8 Flash HIGH inference on a photograph or PDF
mmigram analyze path/to/photo.jpg --live --confirm-live-api --output out.json
```

Run checkpointed batch processing (dry-run by default; content-keyed by `(sha256, model_id, mode)`):

```bash
# Dry-run simulation ($0.00)
mmigram batch data/events/us7000pn9s/inbound/ --output-dir data/batch_dryrun

# Authorized live batch with explicit dollar budget ceiling
mmigram batch path/to/pdfs/ --live --confirm-live-api --budget-limit 3.00 --output-dir data/batch_live
```

Manage the crash-safe human expert review queue (preserves existing decisions on re-run, validates overrides):

```bash
mmigram review --queue-file data/review_queue.json list
mmigram review --queue-file data/review_queue.json approve <item_id> --reviewer <name> --notes "verified"
mmigram review --queue-file data/review_queue.json override-mmi <item_id> --reviewer <name> --mmi 7.5 --notes "adjusted"
mmigram review --queue-file data/review_queue.json override-coords <item_id> --reviewer <name> --lat 21.8804 --lon 95.9849 --notes "verified pin"
```

Export qualified observations (applying approved/overridden review decisions) to USGS ShakeMap 4.5 GeoJSON (`agent_mmi_dat.json`):

```bash
mmigram export-shakemap \
  --input out.json \
  --output-dir data/shakemap_export \
  --event-id us7000pn9s \
  --review-queue data/review_queue.json \
  --require-expert-approval
```

Run the full offline test suite:

```bash
pytest
```

---

## Scientific Integrity & Engineering Safeguards

1. **Zero Fabricated Outputs:** Missing, malformed, or offline-unmatched observations record explicit abstention (`status="ABSTAINED"`, `mmi_estimation=None`, `confidence=None`). No arbitrary defaults (`5.0`, `0.0`, `0.8`) are ever substituted.
2. **Epistemic Honesty:** Model confidence values are explicitly labeled uncalibrated (`is_calibrated=False`). Visual synthetic-media assessments and EXIF checks are screening evidence, never proof of authenticity or synthesis.
3. **Dual Coordinate Preservation & Null Island Rejection:** Document/user coordinates and model-inferred coordinates are stored separately; `(0.0, 0.0)` Null Island is rejected; unknown coordinates remain `None`.
4. **Finite-Fault Distance Integrity:** `Rrup` is computed only when finite-fault surface triangles or `LineString` fault traces exist. `Repi` is reported separately and never substituted into `Rrup` thresholds.
5. **Conservative Budget & Checkpoint Isolation:** Live runs never reuse `SIMULATED_SUCCESS` dry-run records, checkpoints are keyed by `(sha256, model_id, mode)`, failed live attempts are charged against the budget, and only transient network/rate-limit errors are retried.
6. **Immutable Historical Research Artifacts:** Completed Myanmar StEER inference outputs (`data/events/us7000pn9s/full_dataset_results/`), presentation-corrected derived metadata (`data/events/us7000pn9s/presentation_corrected/`), P-02 ShakeMap sensitivity outputs (`data/events/us7000pn9s/sensitivity_p02/`), and the blind two-photo demonstration (`presentation_assets/social_demo_live/`) are preserved intact and never overwritten.

---

## Retired Legacy Components & Git Recovery

To keep the active research package small, secure, and maintainable, several historical prototype components were retired from the active tree while remaining permanently preserved in Git history (commit `10b3714` on `presentation/eps55-final-prep` and `aefb6a0` on `feature/quake-agent-integration`):

- **Legacy FastAPI Server (`server/`) and React Frontend (`src/client/`):** Retired due to unauthenticated file-read/SSRF/CORS/shared-state risks and duplicated CRAG inference logic. Any future web UI should be built as a thin wrapper calling `MMIGramPipeline`.
- **Legacy CRAG / Pinecone / LangGraph Stack (`adapters/crag_adapter.py`, `server/services/crag.py`, `MMIRetriever.py`):** Retired because the complete 10-level USGS MMI scale (~2 KB JSON) is embedded directly into the canonical Gemini prompt with zero vector-store overhead.
- **Overengineered Rule-Based Screening Gates (`screening/*`, `qc/*`, `seismology/physics_critic.py`):** Retired in favor of lightweight deterministic preprocessing (`preprocess/`) and multimodal Gemini interpretation (`inference/estimator.py`).
- **Reddit Connector (`ingestion/reddit_connector.py`, `ingestion/social_interface.py`):** Retired from the active package until automated social media ingestion is explicitly authorized and redesigned around `EvidenceBundle`.

To inspect or recover any historical file from Git without affecting the active branch:

```bash
# View a historical file (e.g., legacy Reddit connector or FastAPI server)
git show 10b3714:src/mmigram/ingestion/reddit_connector.py
git show 10b3714:server/app.py

# Recover a historical directory into a temporary inspection folder
git archive 10b3714 server src/client | tar -x -C /tmp/mmigram_legacy_archive
```

---

## Repository Structure

```text
src/mmigram/
├── __init__.py                  # Lightweight package exports
├── cli.py                       # Unified local CLI
├── assets/
│   └── mmi_scale_definitions.json   # Versioned USGS 10-level & classical 12-level scales
├── core/
│   ├── models.py                # EventConfig, EvidenceBundle, PreparedObservation, ModelAssessment, ObservationRecord
│   └── state.py                 # Coordinates and shared state dataclasses
├── ingestion/
│   ├── normalizer.py            # PDF, photograph, and video -> EvidenceBundle
│   └── pdf_extractor.py         # Local pypdf text & image count extraction
├── preprocess/
│   ├── hashing.py               # SHA-256 & logo-excluded content perceptual hashing
│   ├── coordinates.py           # Strict DMS, directional decimal, labeled pair & URL parser
│   ├── temporal.py              # EXIF DateTimeOriginal (sub-IFD 36867) & TZ-aware UTC parser
│   └── metadata_forensics.py    # Lightweight EXIF/PNG/PDF software-tag inspection
├── inference/
│   ├── gemini_provider.py       # Self-contained Google AI Studio / Vertex AI client & telemetry
│   └── estimator.py             # Single CanonicalMMIEstimator for PDFs, photos, and videos
├── validation/
│   └── validator.py             # Stage 3 schema/range validation, Rrup check, single status
├── workflow/
│   ├── pipeline.py              # Canonical 3-stage MMIGramPipeline
│   └── batch_runner.py          # Content-keyed checkpointing & per-request budget guards
├── review/
│   └── queue.py                 # Crash-safe atomic HumanReviewQueue with validated overrides
├── seismology/
│   ├── mmi_reference.py         # Zero-LangChain packaged local MMI scale loader
│   ├── rrup_calculator.py       # Finite-fault 3D triangle + LineString Rrup calculator
│   ├── shakemap_exporter.py     # USGS ShakeMap 4.5 GeoJSON exporter (applies review overrides)
│   ├── usgs_products.py         # Local USGS ShakeMap/rupture product loader
│   ├── shakemap_comparator.py   # ShakeMap grid comparison metrics
│   ├── sensitivity_runner.py    # Workflow B ShakeMap sensitivity experiment runner
│   └── station_audit.py         # DYFI/station provenance audit
├── comparison/
│   └── comparator.py            # Benchmark record normalization and CSV/JSON export
├── cartography/
│   └── mmi_rrup_plotter.py      # MMI vs. Rrup attenuation & spatial plotting
└── telemetry/
    └── tracer.py                # Structured logging and credential redaction
```
