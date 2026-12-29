# Research Session Archive: MMI-Gram v0.3.2 Final Offline Corrections & Release

**Date:** 2026-12-29  
**Release Tag:** `v0.3.2` (merged from `fix/v0.3.2-batch-workflow` into `main`, then propagated into `feature/phase2-social-ingestion`)  
**API Expenditure This Session:** \$0.00 USD (100% offline verification and release preparation; cumulative authorized live regression expenditure from the preceding session remains \$1.8267 USD <= \$2.00 USD)  
**Privacy & Archival Compliance:** Private collaborator raw files, shared URLs, and verbatim correspondence remain excluded from public Git history and stored only in gitignored local directories.

---

## 1. Completed Final Offline Corrections

1. **Template-Aware PDF Duplicate Detection (`src/mmigram/preprocess/hashing.py`, `src/mmigram/workflow/batch_runner.py`):**
   - Added `is_template_or_icon_image()` excluding small icons/badges (`min_dim < 100 px` or `area < 20,000 px^2`) and transparent logos/watermarks (`alpha < 250` fraction `>= 0.20`).
   - Added `DuplicateTracker.calibrate_batch_templates()` (invoked automatically by `BatchRunner.process_batch()`) identifying shared PDF XObject streams appearing across `>= max(5, ceil(0.25 * N))` distinct PDFs (covering opaque shared slide backgrounds as well as transparent overlays).
   - Offline before-and-after reassessment across both full StEER PDF decks:
     - **Venezuela (185 PDFs):** `DUPLICATE_MEDIA` dropped from **158/159** (`v0.3.1`, or **166/168** combined with live regression) to **2/185** across all PDFs (`page-083.pdf` vs `page-082.pdf`, `page-151.pdf` vs `page-150.pdf` -- both genuine repeated reconnaissance photographs) and **1/168** among completed observations (`page-083.pdf` vs `page-082.pdf`).
     - **Myanmar (222 local PDFs):** Preserved all **6/222** legitimate duplicate pairs (`page-141/140`, `page-19/15`, `page-44/27`, `page-56/53`, `page-87/27`, `page-9/7`) with zero regressions.

2. **Explicit Offline Event Association (`src/mmigram/workflow/event_recovery.py`, `mmigram associate-event`):**
   - Recovers batches inferred without `--event-id` (`event_id="unknown"`) into a separate derived `--output-dir` without modifying originals or calling Gemini.
   - Preserves `provenance.original_event_id` and `provenance.inference_had_event_context`, records researcher-authorized `provenance.event_association`, rejects conflicting concrete event IDs, recalculates regional bounds and finite-fault $R_{\text{rup}}$ from cached USGS products, optionally reassesses PDF duplicates via `--source-pdfs`, tags `MISSING_EVENT_CONTEXT_AT_INFERENCE` so observations remain `REVIEW_REQUIRED` (never auto-approved), preserves unresolved failures in `derived_batch_failures.json`, and invalidates affected `HumanReviewQueue` approvals.
   - Demonstrated offline on Venezuela (`us6000t7zp`): `168` observations derived (`159` newly associated + `9` already matching), `17` preserved failures, `142` recomputed $R_{\text{rup}}$ values, `1` out-of-region coordinate newly flagged, `DUPLICATE_MEDIA` reduced `166 -> 1`, review queue generated (`129` queued, `17` failed), and combined MMI vs. $R_{\text{rup}}$ plot produced against cached USGS DYFI (`n=445`) & GMPE overlays.

3. **Operational Safeguards Confirmed:**
   - Added `is_batch_abort_error()` in `batch_runner.py` so `402` prepaid-credit depletion and `401`/invalid-key auth errors immediately halt remaining batch pages rather than issuing doomed requests on unprocessed pages.
   - Confirmed `provenance.inference_config` (`estimator_revision="v0.3.2"`, `response_json_schema_enforced`, `max_output_tokens`, `finish_reason`, `block_reason`) distinguishes new `v0.3.2` inferences from `v0.3.1` records while keeping `PROMPT_VERSION="canonical_v1"` cache-compatible.
   - Confirmed `README.md` documents exact commands for `review list`, `approve`, `reject`, `override-mmi`, `override-coords`, `import-batch`, `associate-event`, and `--retry-failed`.

---

## 2. Release Verification

- **Package Version:** Updated consistently to `0.3.2` (`pyproject.toml`, `src/mmigram/__init__.py`, `comparator.py`, `geocoding_adapter.py`, `url_resolver.py`, `usgs_products.py`).
- **Offline Regression Suite:** 138 passed (0 failures, 0 live calls), including 3 new tests for shared PDF template dedup, `402` batch abort, and `associate-event` recovery/provenance/conflict guards.
- **Fresh Wheel Build & Isolated Install:** `mmigram-0.3.2-py3-none-any.whl` built and verified from an isolated directory outside `src/`.
- **History & Privacy Audit:** Zero private collaborator files or shared URLs in Git history; all historical archives, `v0.3.0`/`v0.3.1` tags, and Phase II development commits (`bea35a0`) preserved intact.
