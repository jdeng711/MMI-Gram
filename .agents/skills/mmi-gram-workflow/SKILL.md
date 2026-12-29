---
name: mmi-gram-workflow
description: Concise engineering and scientific-integrity protocol for AI coding agents maintaining or extending MMI-Gram (canonical 3-stage pipeline, reference/prompt locations, invariants, review/export rules, testing, and session archival).
---

# MMI-Gram Coding Agent Protocol

> This file guides AI coding agents developing this repository. It is **not** loaded at runtime or sent to Gemini. Detailed scientific methodology lives in `docs/methodology.md`; user installation and CLI usage live in `README.md`.

---

## 1. Research Objective & Canonical Architecture

MMI-Gram estimates Modified Mercalli Intensity (MMI) from unstructured post-earthquake multimedia evidence using Gemini and evaluates its contribution to USGS ShakeMap.

Maintain **one canonical 3-stage pipeline** (`MMIGramPipeline` in `src/mmigram/workflow/pipeline.py`) and **one canonical multimodal estimator** (`CanonicalMMIEstimator` in `src/mmigram/inference/estimator.py`) across all modalities:

1. **Prepare observation** (`mmigram.ingestion.normalizer`, `mmigram.preprocess.*`, `mmigram.geolocation.*`): Normalize inputs (including PDF `/Annots` URI links) into `EvidenceBundle`, compute SHA-256 + template-excluded content `dHash` (excluding transparent logos/watermarks, small icons, and batch-calibrated shared template XObjects while preserving genuine duplicate reconnaissance photographs), resolve coordinates in strict 5-priority order (explicit -> embedded map URL -> SSRF-safe map-link resolution -> optional cached Google Maps Geocoding disabled by default -> unknown), parse EXIF `DateTimeOriginal` / TZ-aware UTC timestamps, and inspect file metadata software tags.
2. **Analyze observation** (`mmigram.inference.estimator`, `mmigram.inference.gemini_provider`): Run multimodal Gemini reasoning grounded in packaged local MMI definitions (`usgs_10level_v1`), or SHA-256-keyed offline replay.
3. **Finalize observation** (`mmigram.validation.validator`, `mmigram.review.queue`, `mmigram.seismology.*`): Validate schema/range/consistency, compute finite-fault distances (using cached USGS ComCat products or user-supplied rupture files), assign one status (`ESTIMATED`, `ABSTAINED`, `REVIEW_REQUIRED`, `REJECTED`) + `flags[]`, persist human review, plot MMI vs. Rrup, and export to ShakeMap 4.5 GeoJSON.

**Authoritative entry points:** `mmigram.workflow.pipeline.MMIGramPipeline`, `mmigram.workflow.batch_runner.BatchRunner`, `mmigram.workflow.observation_loader.load_observations`, `mmigram.workflow.event_recovery.associate_batch_event`, and `mmigram.cli` (`mmigram fetch-usgs|analyze|batch|review|associate-event|export-shakemap|plot-mmi-rrup|check-config|test`). `review import-batch`, `associate-event`, `plot-mmi-rrup`, and `export-shakemap` share `load_observations()` for single files, single/multi-batch directories, and aggregated collections. Do not introduce parallel inference pipelines, keyword-based pre-inference relevance blockers, extra QC scoring layers, or legacy CRAG/vector-store/web-server infrastructure.

---

## 2. Scientific Reference & Prompt Locations

- **Runtime MMI reference definitions:** `src/mmigram/assets/mmi_scale_definitions.json`, loaded via `mmigram.seismology.mmi_reference.LocalMMIReference` (pure stdlib, packaged in wheel, fails loudly if missing/corrupt). Never silently edit definitions.
- **Canonical inference prompt & schema:** `CanonicalMMIEstimator.build_prompt()` and `CANONICAL_ASSESSMENT_SCHEMA` in `src/mmigram/inference/estimator.py`, versioned via `PROMPT_VERSION`. Bump `PROMPT_VERSION` whenever core scientific instructions or output schema semantics change.

---

## 3. Adding Future Input Adapters

Future ingestion sources (including social media connectors) must be thin adapters in `src/mmigram/ingestion/` that normalize raw source data into `mmigram.core.models.EvidenceBundle`:
- Compute exact file `sha256`, `mime_type`, and `media_type`.
- Preserve unknown coordinates, timestamps, and event IDs strictly as `None` / `"unknown"` (never invent or assume Myanmar).
- Feed the resulting bundle directly into `MMIGramPipeline` without duplicating prompting, coordinate parsing, validation, or export logic.

---

## 4. Non-Negotiable Scientific & Engineering Invariants

1. **Deterministic vs. Gemini boundary:** Use deterministic Python for hashing, coordinate/timestamp parsing, finite-fault distance geometry, schema validation, cost accounting, atomic persistence, and ShakeMap export. Use Gemini for relevance, damage/vulnerability/mechanism interpretation, visual synthetic-media screening (never proof), and reference-grounded MMI estimation.
2. **Abstention & uncalibrated uncertainty:** Never fabricate numeric fallbacks (`5.0`, `0.0`, `0.8`). Offline runs without a matching SHA-256 replay record must emit `status="ABSTAINED"` and `mmi_estimation=None`. Model confidence is always `is_calibrated=False`; reject values outside `[0.0, 1.0]` and contradictory `NOT_ESTIMABLE` + numeric MMI or `abstained=True` + numeric MMI outputs (`status="REJECTED"`).
3. **Provenance integrity:** Preserve `document_coordinates`, `model_coordinates`, and unverified `location_text` separately; reject Null Island `(0, 0)` and out-of-range DMS/decimal truncations; read EXIF capture time strictly from sub-IFD `0x8769` tag `36867` (`DateTimeOriginal`), never IFD0 tag `306` (`ModifyDate`); keep `published_timestamp` strictly separate from observation/capture timestamps (post-event publication never establishes post-event capture, while reliable pre-event publication triggers `CONTRADICTS_EVENT_TIME`); record platform `license_or_terms` and exclude third-party social media collections (`data/collections/`) from Git; distinguish 3D finite-fault surface `rrup_km` from 1D `LineString` trace distance `rtrace_km` and `repi_km`, applying `PHYSICS_RRUP_ANOMALY` strictly to 3D finite-fault surface `rrup_km`.
4. **Paid API authorization, retry ownership & budget accounting:** Default execution is strictly offline. Live calls require explicit authorization (`allow_live_api=True`; CLI `--live --confirm-live-api`). `gemini_provider.generate_content_with_telemetry` executes **one bounded request** (`timeout_seconds`, `max_output_tokens=32768`, `response_json_schema=CANONICAL_ASSESSMENT_SCHEMA`), strips `thought=True` parts, records `finish_reason`/`block_reason` and `provenance.inference_config`, and accounts every attempt (success or failure); `BatchRunner` owns bounded retries (retrying recoverable `ModelOutputParseError` and transient transport errors, immediately aborting the remaining batch on account/billing/402 credit-depletion or 401 auth errors, and refusing permanent 400/403/404/policy blocks), checks budget before every attempt, charges failed live attempts conservatively, supports `--retry-failed`, and keys checkpoints by `(sha256, event_id, provider, model_id, thinking_level, scale_id, prompt_version, mode, context)`. Single-file live CLI runs use `--budget-limit` + `--budget-ledger`. Never print or commit secrets.
5. **Human review & scientific ShakeMap export:** `HumanReviewQueue` uses atomic fsync writes, fails loudly on corrupt JSON (`ReviewQueueCorruptionError`), records batch failures as non-approvable `PROCESSING_FAILED` items separate from scientific abstention, supports offline multi-batch reconstruction (`mmigram review import-batch`), validates MMI `[1.0, 10.0]`/`None` and coordinate overrides, preserves `decision_history`, invalidates active approval whenever scientifically relevant provenance (including `event_id`, `sha256`, `model_identifier`, `prompt_version`, `mmi_estimation`, or `coordinates`) changes, and recomputes or explicitly invalidates dependent distances on coordinate overrides. `ObservationRecord.export_eligible` reflects pre-review technical completeness only; `ShakeMapExporter(..., require_expert_approval=True)` enforces expert approval, `event_id` consistency, and live execution mode (excluding dry-run/simulated/mock/`offline_replay` records).
6. **Immutable historical research artifacts:** Never overwrite `data/events/us7000pn9s/{full_dataset_results,live_pilot_results,sensitivity_p02,baseline_recon,presentation_corrected}/`, `presentation_assets/social_demo_live/`, or `data/runs/canonical_smoke_2026_12_02/`. `BatchRunner` and `cli.py` guard these directories programmatically.

---

## 5. Testing & Research Archival Practices

- Keep all tests in `tests/` 100% offline with zero network calls and verify via bare `pytest` after `pip install -e ".[analysis,dev]"`.
- Focus tests on scientific invariants, reproduced regressions (`tests/test_audit_regressions.py`), unified modality contracts (`tests/test_canonical_pipeline.py`), and packaging/retired-path integrity (`tests/test_security_and_packaging.py`) — avoid testing obsolete internals or hardcoding brittle test counts in docs.
- Commit work in coherent, reviewable milestones on feature branches; never merge into `main` without explicit researcher review.
- Archive major design decisions, live inference runs, and audit responses in `docs/research/antigravity_sessions/` (excluding private collaborator links, raw datasets, and verbatim correspondence) and index significant milestones in `docs/research/INDEX.md`.
