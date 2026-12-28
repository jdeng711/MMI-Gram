# MMI-Gram Release Notes: v0.3.2 (Ready for Review)

**Status:** Maintenance release candidate on branch `fix/v0.3.2-batch-workflow` (pending independent review prior to version bump, merge to `main`, and `v0.3.2` tagging)  
**Release Type:** Research software maintenance release (**not** an operationally validated seismic intensity-estimation system)  
**Base Commit:** `main` (`7b795d9`, containing `v0.3.1` at `f6d4bc8`)  
**Canonical Architecture Status:** Unchanged (`MMIGramPipeline`, `CanonicalMMIEstimator`, `PROMPT_VERSION="canonical_v1"`, `usgs_10level_v1` definitions, Phase II branch `feature/phase2-social-ingestion` at `bea35a0`, and all historical research archives preserved untouched)

---

## Motivation

Independent end-to-end testing of `v0.3.1` across two StEER reconnaissance datasets -- Myanmar `us7000pn9s` (223 pages) and June 2026 Venezuela `us6000t7zp` (185 pages) -- identified three batch-workflow defects blocking progression from batch inference to human review, MMI vs. $R_{\text{rup}}$ plotting, and ShakeMap 4.5 export, alongside 21/223 Myanmar and 26/185 Venezuela invalid-JSON failures.

---

## Summary of Corrections

### 1. Issue A -- Batch Human Review Queue Generation, Offline Import & Provenance Guards

- `mmigram batch` now defaults to `--review-queue <output-dir>/review_queue.json` on live runs, automatically enqueuing both `ESTIMATED` and `REVIEW_REQUIRED` observations, recording unresolved failures as visible `PROCESSING_FAILED` items, and printing exact next commands on completion.
- Added offline `mmigram review --queue-file <path> import-batch <inputs...> [--event-id ...] [--include-abstained]` to construct or combine review queues from one or more completed batch directories at \$0.00 API cost while preserving existing expert decisions whenever underlying observation provenance is unchanged.
- Hardened `HumanReviewQueue.approve()`, `override_mmi()`, and `override_coordinates()` to refuse `PROCESSING_FAILED` records so processing failures can never be approved or turned into fabricated MMI estimates.
- Hardened `HumanReviewQueue.apply_to_observation()` to invalidate active expert approvals (`INVALIDATED_PROVENANCE_MISMATCH`) if `event_id`, `sha256`, `model_identifier`, `prompt_version`, `mmi_estimation`, or `coordinates` materially changed after review.
- Added `--status` filtering to `mmigram review list` (e.g., `--status UNREVIEWED`, `--status PROCESSING_FAILED`).

### 2. Issue B -- Shared Canonical Observation Loader for Multi-Batch Plotting & ShakeMap Export

- Added one shared loader [`mmigram.workflow.observation_loader.load_observations()`](../src/mmigram/workflow/observation_loader.py) backing `mmigram review import-batch`, `mmigram plot-mmi-rrup --input`, and `mmigram export-shakemap --input`.
- Accepts a single JSON file, a batch directory, multiple batch directories (`--input dir1 dir2 ...`), or an aggregated JSON collection.
- Automatically excludes checkpoints, inventories, review queues, budget ledgers, ShakeMap exports, and unrelated JSON files while harvesting unresolved `failed_pages` (automatically clearing failures superseded by a later completed observation with matching SHA-256).
- Detects exact duplicates and version conflicts, blocks accidental cross-event mixing unless explicitly overridden, reports malformed JSON files, and preserves all `--require-expert-approval`, live-mode, and `event_id` export safeguards.

### 3. Issue C -- Structured JSON Schema, Output Token Ceiling, Non-Thought Extraction, Bounded Retries & `--retry-failed`

- Passed `response_json_schema=CANONICAL_ASSESSMENT_SCHEMA` in `CanonicalMMIEstimator.analyze()` and expanded `DEFAULT_MAX_OUTPUT_TOKENS` from `8192` to `32768` in `gemini_provider.py` (billing only actual generated tokens while accommodating deep Gemini 3.8 Flash `HIGH` thinking on ambiguous slides).
- Stripped `part.thought == True` blocks during response extraction and persisted `finish_reason`, `block_reason`, `max_output_tokens`, `response_json_schema_enforced`, and `estimator_revision="v0.3.2"` in `ObservationRecord.provenance.inference_config` while preserving `PROMPT_VERSION="canonical_v1"` for 100% cache compatibility with existing `v0.3.1` checkpoints.
- Added `ModelOutputParseError` (`RuntimeError`) and hardened `parse_json_payload()` (Markdown fence stripping + strict `JSONDecoder.raw_decode`, zero fabrication).
- Updated `BatchRunner.is_transient_error()` to retry recoverable `ModelOutputParseError` (`MAX_TOKENS_TRUNCATED`, `EMPTY_RESPONSE`, `INVALID_JSON`) within bounded `max_retries` (charging every attempt in the budget ledger) while immediately stopping retries on permanent errors including `402` prepayment credit depletion, `400`/`401`/`403`/`404`, and safety/policy blocks.
- Scaled the CLI batch safety buffer proportionally (`min(0.50, 10% of --budget-limit)`) so small targeted retry batches (e.g., `--retry-failed --budget-limit 1.00`) remain usable while retaining conservative per-request reservations.
- Added `--retry-failed` (`retry_failed_only=True`) to `mmigram batch` to reprocess only previously failed pages without rerunning completed pages.

---

## Verification Results

- **Targeted Live Regression (`gemini-3.8-flash`, `HIGH`, `usgs_10level_v1`, `canonical_v1`, total spend \$1.8267 USD <= \$2.00 cap):**
  - **Controls (4/4):** 100% passed on attempt 1 (\$0.0435 USD total), matching prior `v0.3.1` MMI values and abstention classifications identically (`page-47` 8.0, `page-4` ABSTAINED, `page-017` 8.0, `page-004` ABSTAINED).
  - **Myanmar failed pages (21/21 tested):** **19/21 (90.5%)** recovered valid structured JSON (8 `ABSTAINED`, 11 `REVIEW_REQUIRED`); 2 remaining failures (`page-207`, `page-215`) were server-side `504 DEADLINE_EXCEEDED` after 4 attempts (0 invalid-JSON parse errors at `32768` tokens).
  - **Venezuela failed pages (10/10 representative subset tested):** **9/10 (90.0%)** recovered valid structured JSON (2 `ABSTAINED`, 7 `REVIEW_REQUIRED`; \$0.2402 USD total); 1 remaining failure (`page-182`) was server-side `504 DEADLINE_EXCEEDED` (0 invalid-JSON parse errors).
- **Offline Downstream Validation:** Combined Myanmar batches (`202` `v0.3.1` + `19` `v0.3.2` = `221` loaded, `2` failures, `0` duplicates, `0` conflicts) and combined Venezuela batches (`159` + `9` = `168` loaded, `17` failures, `0` duplicates, `0` conflicts) imported cleanly into `HumanReviewQueue`, plotted together on MMI vs. $R_{\text{rup}}$, verified exploratory multi-batch ShakeMap export, and confirmed provenance invalidation on mutated MMI.
- **Offline Test Suite & Clean Wheel Check:** 135/135 offline tests passing (`pytest`), wheel built cleanly with `mmi_scale_definitions.json` and `observation_loader.py`, and CLI commands verified from an isolated installation outside `src/`.

---

## Remaining Limitations

- Extreme ambiguous slides under `HIGH` thinking can occasionally exceed Google AI Studio's server-side request deadline (`504 DEADLINE_EXCEEDED`, observed on 3 of 31 hard regression pages: Myanmar `207`, `215` and Venezuela `182`); these remain explicitly isolated as non-approvable `PROCESSING_FAILED` records rather than fabricated estimates.
- Slide decks exported from PowerPoint with a shared full-bleed template image (observed in the 2026 Venezuela StEER deck) can trigger perceptual-hash `DUPLICATE_MEDIA` flags across slides, routing otherwise clean observations to `REVIEW_REQUIRED` until human review or template-masking improvements in a future release.
- Valid structured JSON does not establish scientific accuracy; model confidence remains uncalibrated (`is_calibrated=False`) and expert human review remains mandatory prior to ShakeMap assimilation.
