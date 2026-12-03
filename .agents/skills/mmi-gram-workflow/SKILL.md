---
name: mmi-gram-workflow
description: Engineering and architectural guidelines for developing, testing, and extending MMI-Gram (Canonical Macroseismic Intensity Estimation and ShakeMap Integration). Instructs AI coding agents on the 3-stage canonical architecture, deterministic vs. Gemini boundaries, security invariants, immutable research artifacts, and test procedures.
---

# MMI-Gram Coding Agent Skill & Development Protocol

> **IMPORTANT DISTINCTION**: This skill is a developer/coding agent guide for maintainers working on this codebase. It is NOT invoked at runtime by the pipeline. Runtime execution is governed by `src/mmigram/workflow/pipeline.py`.

---

## 1. Canonical 3-Stage Architecture & Module Roles

MMI-Gram has **one canonical scientific inference workflow** (`MMIGramPipeline` in `src/mmigram/workflow/pipeline.py`) shared across PDFs, photographs, and videos. Do NOT introduce parallel inference workflows, keyword-based pre-inference relevance blockers, or redundant screening/QC layers.

```text
Input (PDF / Photo / Video)
  │
  ▼
Stage 1: Prepare observation (mmigram.ingestion + mmigram.preprocess)
  - normalize_input()         -> EvidenceBundle (SHA-256, MIME, bytes/text, nulls preserved)
  - DuplicateTracker          -> Exact SHA-256 + logo-excluded content dHash
  - resolve_coordinates()     -> Strict DMS / directional decimal / labeled pair / map URL + bounds
  - extract_timestamp()       -> EXIF DateTimeOriginal (sub-IFD 36867) & TZ-aware UTC parsing
  - inspect_file_metadata()   -> Deterministic EXIF/PNG/PDF software-tag check only
  │
  ▼
Stage 2: Analyze observation (mmigram.inference)
  - CanonicalMMIEstimator     -> Single multimodal Gemini call grounded in inline packaged
                                 usgs_10level_v1 MMI definitions (LocalMMIReference)
                                 or SHA-256-keyed offline replay
  │
  ▼
Stage 3: Finalize observation (mmigram.validation + mmigram.review + mmigram.seismology)
  - finalize_observation()    -> Schema/range validation, Rrup/Repi/Rhypo via RrupCalculator,
                                 Rrup-only physics warning, single status:
                                 ESTIMATED | ABSTAINED | REVIEW_REQUIRED | REJECTED + flags[]
  - HumanReviewQueue          -> Crash-safe atomic persistence, preserves expert approvals,
                                 validates MMI [1.0, 10.0]/None & coordinate overrides
  - ShakeMapExporter          -> Applies approved/overridden queue decisions -> agent_mmi_dat.json
```

### Subpackage Responsibilities

1. **`mmigram.core`**: `EventConfig` (zero hardcoded Myanmar defaults), `EvidenceBundle`, `PreparedObservation`, `ModelAssessment`, `ObservationRecord`, and `Coordinates`.
2. **`mmigram.ingestion`**: Media normalization (`normalizer.py`) and local PDF extraction (`pdf_extractor.py`).
3. **`mmigram.preprocess`**: Strictly objectively computable deterministic checks (`hashing.py`, `coordinates.py`, `temporal.py`, `metadata_forensics.py`).
4. **`mmigram.inference`**: Self-contained `gemini_provider.py` (lazy `google.genai` import, `ai_studio` default + optional `vertex_ai`, exact paid-tier pricing, zero `server/` imports) and single `CanonicalMMIEstimator` (`estimator.py`).
5. **`mmigram.validation`**: Single Stage 3 validator (`validator.py`) with explicit `flags[]` and zero arbitrary numeric QC scores.
6. **`mmigram.workflow`**: `MMIGramPipeline` (`pipeline.py`) and content-addressed `BatchRunner` (`batch_runner.py`).
7. **`mmigram.review`**: Atomic `HumanReviewQueue` (`queue.py`) with loud error handling (`ReviewQueueCorruptionError`) and downstream `apply_to_observation()`.
8. **`mmigram.seismology`**: Zero-LangChain packaged `LocalMMIReference`, `RrupCalculator` (degenerate-triangle safe + `LineString` segments), `ShakeMapExporter` (64-bit observation codes, `nresp=None`, applies review overrides), `USGSProductProvider`, `ShakeMapGridComparator`, `sensitivity_runner`, and `station_audit`.
9. **`mmigram.comparison`, `mmigram.cartography`, `mmigram.telemetry`**: Benchmark export, MMI-vs-Rrup plotting, and structured logging with credential redaction.

---

## 2. Deterministic vs. Gemini Responsibility Boundary

- **Use deterministic Python for:** cryptographic and perceptual hashing, coordinate parsing and regional bounds checking, EXIF `DateTimeOriginal` vs. `ModifyDate` and timezone-aware UTC timestamp parsing, finite-fault `Rrup`/`Repi`/`Rhypo` geometry, schema/range validation, per-request token/cost accounting, atomic persistence, and ShakeMap export.
- **Use Gemini for:** evidence relevance/estimability (never block visually rich documents with English keyword lists), visual synthetic-media screening (explicitly uncalibrated, never proof), structural damage & vulnerability description, damage mechanism (`shaking`, `ground_failure`, `surface_faulting`, `mixed`), and reference-grounded MMI estimation with explicit abstention.
- **Preserve human review for:** scientific adjudication, high-intensity (`MMI >= 9.0`) verification, ambiguity resolution, and expert MMI/coordinate overrides before ShakeMap assimilation.

---

## 3. Non-Negotiable Scientific, Security & Integrity Invariants

1. **Zero Unauthorized API Calls:** Default execution is strictly offline. Live Gemini calls require explicit `allow_live_api=True` (CLI: `--live --confirm-live-api`). All tests in `tests/` must execute 100% offline with zero network calls.
2. **Zero Fabricated Fallbacks:** Never substitute default numbers (`5.0`, `0.0`, `0.8`) for missing or failed inference. Offline runs without a matching SHA-256 replay record must emit `status="ABSTAINED"` and `mmi_estimation=None`.
3. **Strict Retry Ownership, Compatibility Keys & Cost Safeguards:**
   - `gemini_provider.generate_content_with_telemetry` executes a single bounded request (`timeout_seconds`, `max_output_tokens`) and logs every attempt (success or failure); retry loops and per-attempt budget reservations are owned exclusively by `BatchRunner`.
   - Checkpoints are keyed by `(sha256, event_id, provider, model_id, thinking_level, scale_id, prompt_version, execution_mode, context_fingerprint)` so legacy or incompatible outputs are never reused merely because bytes match.
   - Live runs never reuse dry-run `SIMULATED_SUCCESS` entries; failed live calls are charged conservatively; only transient network/429/5xx errors are retried; `BatchRunner` refuses to write into protected historical archive directories.
4. **Crash-Safe Human Review & Provenance Invalidation:**
   - Preserve active expert decisions when re-enqueuing unchanged provenance, but archive historical decisions in `decision_history` and invalidate active approval (`UNREVIEWED`) whenever scientifically relevant provenance (`event_id`, `sha256`, `mmi_estimation`, `model_identifier`, `prompt_version`, `coordinates`) changes.
   - Fail loudly on corrupt queue JSON or I/O errors; validate MMI overrides (`[1.0, 10.0]` or `None`) and coordinate overrides (rejecting `(0, 0)` and out-of-range lat/lon).
   - Applying a coordinate override recomputes dependent distances when a `RrupCalculator` is supplied, or explicitly invalidates stale distances (`rrup_km=None`, `distance_source="invalidated_after_coordinate_override"`).
5. **Output Consistency, Scientific Export & Finite-Fault Geometry:**
   - Reject contradictory outputs cleanly in Stage 3 (`NOT_ESTIMABLE` paired with numeric MMI, `abstained=True` paired with numeric MMI, confidence outside `[0.0, 1.0]`, invalid schema enums) -> `REJECTED`, `export_eligible=False`.
   - `ShakeMapExporter` enforces `event_id` consistency and excludes dry-run/simulated/mock/offline-replay records from scientific exports (`require_expert_approval=True` or default); non-live exploratory exports require explicit `allow_non_live_exploratory=True` and are labeled non-scientific.
   - Distinguish 3D finite-fault surface `rrup_km` (Polygon/MultiPolygon) from 1D fault trace distance `rtrace_km` (`LineString`/`MultiLineString`); apply `PHYSICS_RRUP_ANOMALY` strictly to 3D finite-fault surface `rrup_km`, never to `rtrace_km` or `repi_km`. Handle degenerate triangles without `ZeroDivisionError`.
6. **Security & Retired Paths:** Do not reintroduce unauthenticated local-file reads, unrestricted remote URL fetching (SSRF), or wildcard credentialed CORS. The legacy `server/`, `src/client/`, `screening/`, `qc/`, `adapters/crag_adapter.py`, `workflow/graph.py`, and `ingestion/reddit_connector.py` are retired and must remain absent from the active package.
7. **Immutable Historical Research Artifacts:** Never overwrite `data/events/us7000pn9s/full_dataset_results/`, `data/events/us7000pn9s/sensitivity_p02/`, `data/events/us7000pn9s/presentation_corrected/`, or `presentation_assets/social_demo_live/`. Write any future deterministic metadata updates to separate derived directories.
8. **Credential Safety:** Never print, log, or commit API keys or service account JSON files.

---

## 4. Installation & Verification

```bash
# Install cleanly in a virtual environment (no PYTHONPATH workarounds required)
pip install -e ".[analysis,dev]"

# Verify packaged MMI definitions load cleanly (zero LangChain dependency)
mmigram check-config

# Run the full offline test suite using bare pytest
pytest
```

### Verification Checklist
- Bare `pytest` discovers only `tests/` (configured via `pyproject.toml`) and passes with zero errors and zero network calls.
- Non-editable wheel builds (`pip wheel . --no-deps`) bundle `mmigram/assets/mmi_scale_definitions.json` and import `mmigram` cleanly without `langchain`, `pinecone`, or `google-genai`.

---

## 5. Extending for Future Modalities or Social Ingestion

When authorized to add a new data source (e.g., social media posts or new reconnaissance formats):

1. Write a thin input adapter in `src/mmigram/ingestion/` that normalizes the source into `EvidenceBundle` (preserving unknown coordinates/timestamps as `None`).
2. Pass the normalized input directly into `MMIGramPipeline` (`prepare_observation -> analyze_observation -> finalize_observation`).
3. Do NOT duplicate prompt construction, MMI reference loading, coordinate parsing, validation, or ShakeMap export logic.
4. Add offline invariant tests with SHA-256-keyed replay fixtures.
