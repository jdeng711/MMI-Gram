# MMI-Gram Release Notes: v0.3.2

**Release Type:** Research software maintenance release (**not** an operationally validated seismic intensity-estimation system)  
**Branch / Base:** `fix/v0.3.2-batch-workflow` merged into `main` (from `v0.3.1` at `f6d4bc8`)  
**Canonical Architecture Status:** Unchanged (`MMIGramPipeline`, `CanonicalMMIEstimator`, `PROMPT_VERSION="canonical_v1"`, `usgs_10level_v1` definitions, and all historical research archives preserved untouched)

---

## Motivation

Independent end-to-end testing of `v0.3.1` across two StEER reconnaissance datasets -- Myanmar `us7000pn9s` (223 pages) and June 2026 Venezuela `us6000t7zp` (185 pages) -- identified batch-workflow, structured-output, template-deduplication, and event-recovery gaps preventing smooth progression from batch inference through human review, MMI vs. $R_{\text{rup}}$ plotting, and ShakeMap 4.5 augmentation.

---

## Summary of Changes Since v0.3.1

### 1. Batch Human Review Queue & Offline Multi-Batch Import (Issue A)

- `mmigram batch` now defaults to `--review-queue <output-dir>/review_queue.json` on live runs, enqueuing both `ESTIMATED` and `REVIEW_REQUIRED` observations, recording failures visibly as `PROCESSING_FAILED`, and printing exact next commands on completion.
- Added offline `mmigram review --queue-file <path> import-batch <inputs...> [--event-id ...] [--include-abstained]` to construct or combine review queues from one or more completed batch directories at \$0.00 API cost while preserving prior expert decisions unless observation provenance changes.
- Hardened `HumanReviewQueue.approve()`, `override_mmi()`, and `override_coordinates()` to refuse `PROCESSING_FAILED` entries so processing failures can never be approved or turned into fabricated MMI estimates.
- Hardened `HumanReviewQueue.apply_to_observation()` to invalidate active expert approvals (`INVALIDATED_PROVENANCE_MISMATCH`) if `event_id`, `sha256`, `model_identifier`, `prompt_version`, `mmi_estimation`, or `coordinates` materially changed after review.
- Added `--status` filtering on `mmigram review list`.

### 2. Shared Canonical Observation Loader for Batch Plotting & ShakeMap Export (Issue B)

- Added one shared loader [`mmigram.workflow.observation_loader.load_observations()`](../src/mmigram/workflow/observation_loader.py) backing `mmigram review import-batch`, `mmigram associate-event`, `mmigram plot-mmi-rrup --input`, and `mmigram export-shakemap --input`.
- Accepts a single JSON file, a batch directory, multiple batch directories (`--input dir1 dir2 ...`), or an aggregated JSON collection while automatically excluding checkpoints, inventories, review queues, budget ledgers, ShakeMap exports, and unrelated JSON files.
- Harvests unresolved `failed_pages` (automatically clearing failures superseded by a later completed observation with matching SHA-256), detects exact duplicates and version conflicts, blocks accidental cross-event mixing unless explicitly overridden, and preserves all `--require-expert-approval`, live-mode, and `event_id` safeguards.

### 3. Structured JSON Schema, Output Budget, Non-Thought Extraction, Bounded Retries, Prepaid-Depletion Abort & `--retry-failed` (Issue C)

- Passed `response_json_schema=CANONICAL_ASSESSMENT_SCHEMA` in `CanonicalMMIEstimator.analyze()` and expanded `DEFAULT_MAX_OUTPUT_TOKENS` from `8192` to `32768` in `gemini_provider.py` (billing only actual generated tokens while accommodating deep Gemini 3.8 Flash `HIGH` thinking on ambiguous slides).
- Stripped `part.thought == True` blocks during response extraction and recorded `finish_reason`, `block_reason`, `max_output_tokens`, `response_json_schema_enforced`, and `estimator_revision="v0.3.2"` in `ObservationRecord.provenance.inference_config`, while preserving `PROMPT_VERSION="canonical_v1"` for 100% checkpoint cache compatibility with existing `v0.3.1` results.
- Introduced `ModelOutputParseError` (`RuntimeError`) and hardened `parse_json_payload()` (Markdown fence stripping + strict `JSONDecoder.raw_decode`, zero fabrication).
- Updated `BatchRunner` so recoverable `ModelOutputParseError` instances receive bounded retries (every attempt charged in the budget ledger), while fatal account/billing/credit-depletion (`402`, `"prepayment credits are depleted"`) and authentication (`401`, invalid API key) errors **immediately abort the remaining batch** so unprocessed pages stay untouched for later resume.
- Scaled the CLI batch safety buffer proportionally (`min(0.50, 10% of --budget-limit)`) and added `--retry-failed` (`retry_failed_only=True`) to reprocess only previously failed pages without rerunning completed observations.

### 4. Template-Aware PDF Content Duplicate Detection

- Upgraded `mmigram.preprocess.hashing.DuplicateTracker` to exclude small UI icons/badges (`min_dim < 100 px` or `area < 20,000 px^2`), transparent logos/watermarks (`alpha < 250` fraction `>= 20%`), and batch-calibrated shared PDF template XObjects (`calibrate_batch_templates()` called automatically at batch start for `>= 5` PDFs).
- Verified offline on both real StEER decks:
  - **Venezuela (185 PDFs):** False template `DUPLICATE_MEDIA` flags dropped from **158/159** (`v0.3.1`) to **2/185** (`page-083.pdf` vs `page-082.pdf`, `page-151.pdf` vs `page-150.pdf` -- both genuine repeated reconnaissance photographs).
  - **Myanmar (222 PDFs):** Preserved all **6/222** legitimate duplicate pairs with zero regressions.

### 5. Explicit Offline Event Association (`mmigram associate-event`)

- Added [`mmigram.workflow.event_recovery.associate_batch_event()`](../src/mmigram/workflow/event_recovery.py) and CLI subcommand `mmigram associate-event` to recover existing batches processed without an earthquake event ID (`event_id="unknown"`) into a separate derived directory without overwriting originals or calling Gemini.
- Preserves original provenance (`original_event_id`, `inference_had_event_context`), records researcher-authorized `event_association`, rejects conflicting concrete event IDs, recalculates regional bounds and finite-fault $R_{\text{rup}}$ from cached USGS products, optionally reassesses PDF template duplicates via `--source-pdfs`, tags `MISSING_EVENT_CONTEXT_AT_INFERENCE` so observations require explicit human review (`REVIEW_REQUIRED`), preserves unresolved failures, and invalidates affected review approvals.

---

## Verification Summary

- **Targeted Live Regression (`gemini-3.8-flash`, `HIGH`, `usgs_10level_v1`, `canonical_v1`, \$1.8267 USD <= \$2.00 cap):**
  - **4/4 controls** passed on attempt 1 (\$0.0435 USD), matching prior `v0.3.1` MMI and abstention outcomes identically.
  - **19/21 Myanmar failed pages (90.5%)** and **9/10 representative Venezuela failed pages (90.0%)** recovered valid structured JSON (0 invalid-JSON errors at `32768` tokens; the 3 remaining failures were server-side `504 DEADLINE_EXCEEDED` timeouts cleanly isolated as `PROCESSING_FAILED`).
- **Offline Venezuela Recovery (`us6000t7zp`, \$0.00):** Derived 168 observations (`159` newly associated + `9` regression), `17` preserved failures, `142` recomputed finite-fault distances, `DUPLICATE_MEDIA` reduced `166 -> 1`, 1 out-of-region coordinate flagged, review queue generated (`129` queued, `17` failed), and combined MMI vs. $R_{\text{rup}}$ plot produced against official USGS DYFI (`n=445`) & GMPE overlays.
- **Offline Regression Suite & Clean Wheel Check:** 138/138 offline tests passing (`pytest`), `mmigram-0.3.2-py3-none-any.whl` built with packaged MMI definitions and verified from an isolated installation.

---

## Remaining Limitations

- Extreme ambiguous slides under `HIGH` thinking can occasionally exceed Google AI Studio's server-side deadline (`504 DEADLINE_EXCEEDED`); these remain isolated as non-approvable `PROCESSING_FAILED` records for optional selective retry or manual review.
- Valid structured JSON does not establish scientific correctness; model confidence remains uncalibrated (`is_calibrated=False`) and expert human review remains mandatory before ShakeMap assimilation.
