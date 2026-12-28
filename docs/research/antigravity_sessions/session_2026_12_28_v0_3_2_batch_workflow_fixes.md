# Research Session Archive: MMI-Gram v0.3.2 Batch Workflow Corrections & Clara Independent Testing Feedback

**Date:** 2026-12-28  
**Branch:** `fix/v0.3.2-batch-workflow` (branched from `main` at `7b795d9`, containing `v0.3.1` at `f6d4bc8`)  
**Scope:** Maintenance corrections addressing Clara Yoon's independent `v0.3.1` testing feedback (Issues A, B, and C), README workflow documentation, offline regression suite, and focused live regression planning. No paid API calls executed; `main`, `v0.3.1`, historical datasets, and `feature/phase2-social-ingestion` preserved untouched.

---

## 1. User Request & Clara Yoon's Independent Testing Feedback (Verbatim Summary)

Clara Yoon (USGS) independently installed and tested MMI-Gram `v0.3.1` from `main` on two StEER earthquake reconnaissance datasets:

1. **Myanmar earthquake (`us7000pn9s`)**: 223 StEER PDF pages; total Gemini API expenditure `<$3.50` across two batches (prepaid balance ran out mid-run); reported that `ABSTAINED` classifications were generally appropriate where estimating MMI was scientifically unjustified; 21/223 pages failed with `[FAILED: permanent error (not retried)] Error: Model response did not contain valid JSON:` (`page-022`, `033`, `034`, `054`, `137`, `146`, `180`, `189`, `201`, `203`, `204`, `205`, `207`, `208`, `209`, `212`, `215`, `216`, `218`, `219`, `222`).
2. **Venezuela earthquake (`us6000t7zp`, June 2026 Mw 7.5)**: 185 StEER PDF pages; `$2.78` Gemini spend; ~90 minutes runtime.

### Collaborator's Three Reported Issues (Summarized)

- **Issue A (Missing batch human review queue):** Running `mmigram batch` on a 223-page run produced `batch_checkpoint_pilot_live.json`, `batch_execution_inventory.json`, and per-page `*_result.json` files, but no `review_queue.json`, and none of those files worked directly with `mmigram review --queue-file`.
- **Issue B (Batch aggregation, ShakeMap export, and Rrup plotting):** `mmigram export-shakemap` and `mmigram plot-mmi-rrup` only accepted a single observation JSON file at a time, with no direct way to pass an entire batch directory or combine multiple batches.
- **Issue C (Invalid Gemini JSON responses on ambiguous pages):** 21/223 Myanmar pages failed on Attempt 1 with `[FAILED: permanent error (not retried)] Error: Model response did not contain valid JSON:` on ambiguous cases where MMI estimability was unclear.

---

## 2. External Research Materials Handling

Private collaborator evaluation materials (Myanmar batch outputs, Venezuela StEER PDFs, Venezuela batch outputs, and execution logs) were staged locally by the project owner in a gitignored directory (`data/runs/clara_independent_eval/`). Private shared URLs, raw collaborator files, and verbatim correspondence are intentionally excluded from public Git history.

---

## 3. Verified Root Causes & Implemented Fixes

### Issue A -- Missing Batch Human Review Queue
- **Root Cause:** `cmd_batch()` in `src/mmigram/cli.py` never created or updated a `HumanReviewQueue`, lacked `--review-queue`, and had no offline `import-batch` command. Additionally, `MMIGramPipeline.finalize_observation()` only enqueued `review_required=True` observations, excluding `ESTIMATED` observations that still require expert approval for `--require-expert-approval` scientific ShakeMap export.
- **Changes:**
  - `src/mmigram/review/queue.py`: Added `record_processing_failure()`, `import_batch()`, `get_processing_failures()`, and hard guards in `approve()`, `override_mmi()`, and `override_coordinates()` rejecting `PROCESSING_FAILED` items.
  - `src/mmigram/workflow/pipeline.py`: Enqueued both `review_required=True` and `status == "ESTIMATED"` records when `review_queue` is attached.
  - `src/mmigram/cli.py`: Auto-created/synced `<output-dir>/review_queue.json` on live `mmigram batch`, printed exact next commands, added `mmigram review --queue-file <path> import-batch <inputs...>`, and added `--status` filtering to `mmigram review list`.

### Issue B -- Batch Aggregation, ShakeMap Export, and Rrup Plotting
- **Root Cause:** `_load_observations_json()` in `src/mmigram/cli.py` accepted only a single file path, failed on directories, had no multi-batch merging, and did not filter batch metadata files or guard against cross-event mixing.
- **Changes:**
  - `src/mmigram/workflow/observation_loader.py`: Implemented one shared `load_observations()` loader supporting single files, single/multiple directories, and aggregated JSON collections; excludes checkpoints/inventories/queues/ledgers/exports/unrelated JSONs while harvesting unresolved `failed_pages` (dropping failures resolved in later batches by SHA-256); detects duplicates, version conflicts, event ID mismatches, and malformed JSONs.
  - `src/mmigram/cli.py`: Updated `export-shakemap --input` and `plot-mmi-rrup --input` to `nargs="+"` backed by `load_observations()`, printing concise load summaries while preserving strict scientific export eligibility.

### Issue C -- Invalid Gemini JSON Responses (21/223 Myanmar Pages)
- **Root Cause:**
  1. `build_generation_config()` enabled `response_mime_type="application/json"` without `response_json_schema=CANONICAL_ASSESSMENT_SCHEMA`.
  2. `DEFAULT_MAX_OUTPUT_TOKENS = 8192` is shared across `thoughts_token_count + candidates_token_count` under Gemini 3.8 Flash `HIGH` thinking; on ambiguous slides (17 of Clara's 21 failed Myanmar pages were previously deferred by legacy `v0.2.0` gates and reached Gemini for the first time in `v0.3.1`), extended thinking could hit `MAX_TOKENS` before closing valid JSON, and `finish_reason`/`block_reason`/non-thought part filtering were omitted.
  3. `parse_json_payload()` raised `ValueError`, which `BatchRunner` classified under `PERMANENT_EXCEPTIONS`, immediately aborting on Attempt 1 without bounded retries.
- **Changes:**
  - `src/mmigram/inference/gemini_provider.py`: Increased `DEFAULT_MAX_OUTPUT_TOKENS` to `16384`, added `response_json_schema` pass-through, and added `_extract_response_text_and_diagnostics()` to strip `thought=True` parts and record `finish_reason` and `block_reason`.
  - `src/mmigram/inference/estimator.py`: Added `ModelOutputParseError` (`RuntimeError`, carrying `reason_code`, `finish_reason`, `block_reason`, `raw_response_excerpt`, `token_usage`, `recoverable`), hardened `parse_json_payload()` (fence stripping + `raw_decode`, zero fabrication), and passed `response_json_schema=CANONICAL_ASSESSMENT_SCHEMA` while preserving `PROMPT_VERSION="canonical_v1"` so all 202 already-completed `v0.3.1` Myanmar pages remain 100% cache-compatible.
  - `src/mmigram/workflow/batch_runner.py`: Updated `is_transient_error()` to respect `exc.recoverable` (retrying recoverable parse/truncation failures within `max_retries` while charging every attempt and blocking retries on policy/auth/billing errors), added machine-readable `record_type="PROCESSING_FAILURE"` diagnostics, and added `retry_failed_only=True` (`--retry-failed`).

---

## 4. Focused Live Regression Plan (Pending Explicit Authorization)

- **Filename & Page Reconciliation:** Historical `v0.2.0` Myanmar results (`data/events/us7000pn9s/full_dataset_results/`) contain 222 unpadded filenames (`page-1.pdf` .. `page-223.pdf`, missing `page-92.pdf`), whereas Clara's `v0.3.1` run contains 223 3-digit zero-padded filenames (`page-001.pdf` .. `page-223.pdf`, including `page-092.pdf`). Pairing must key on integer page index (`int(re.search(r"page-0*(\d+)", name).group(1))`) and/or SHA-256, noting `page-092.pdf` as Clara-only.
- **Target Subset (No Full 408-Page Rerun):**
  - Myanmar failed pages: 21 pages (`022, 033, 034, 054, 137, 146, 180, 189, 201, 203, 204, 205, 207, 208, 209, 212, 215, 216, 218, 219, 222`).
  - Venezuela failed pages: exact list extracted from the local Venezuela execution log once staged locally (26 failed pages identified).
  - Controls: 4 previously successful pages (2 clear numeric MMI estimates + 2 clear scientific abstentions across Myanmar/Venezuela) to verify zero regression on valid pages.
- **Model Configuration:** Google AI Studio, `gemini-3.8-flash`, `HIGH` thinking, `usgs_10level_v1`, `canonical_v1`, `response_json_schema=CANONICAL_ASSESSMENT_SCHEMA`, `max_output_tokens=16384`.
- **Estimated Conservative Cost:** At Clara's observed ~$0.015/page average (allowing up to 2x margin for expanded thinking budget + bounded retries), 21 Myanmar pages + ~15 Venezuela failed pages + 4 controls = ~40 pages -> estimated **$0.60--$1.20 USD**; recommended hard `--budget-limit 2.00` USD total cap.

---

## 5. Offline Verification Results

- `pytest`: **135 passed in 4.35s** (all 126 prior tests + 9 new `tests/test_v032_batch_workflow.py` tests; 0 failures, 0 live API calls).
- Historical archives (`data/events/us7000pn9s/full_dataset_results/`, `presentation_corrected/`, `data/runs/canonical_smoke_2026_12_02/`, `presentation_assets/`): untouched.
- `feature/phase2-social-ingestion` (`bea35a0`) and `main` (`7b795d9` / `v0.3.1` `f6d4bc8`): untouched.
