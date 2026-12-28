# Research Session Archive: MMI-Gram v0.3.2 Targeted Live Regression & Independent Dataset Evaluation

**Date:** 2026-12-28  
**Branch:** `fix/v0.3.2-batch-workflow` (based on `main` `7b795d9`, containing `v0.3.1` `f6d4bc8`)  
**Authorized Budget:** \$2.00 USD cumulative application-managed Gemini API ceiling  
**Actual Cumulative Expenditure:** **\$1.8267 USD** across 35 live pages (21 Myanmar failed pages + 10 representative Venezuela failed pages + 4 numeric/abstention controls, including all retries and conservative failure charges)  
**Privacy & Archival Compliance:** Private collaborator raw files, shared Box URLs, and verbatim correspondence are excluded from this repository and remain strictly local under gitignored `data/runs/clara_independent_eval/`.

---

## 1. Confirmed v0.3.1 Failure Forensics vs. Hypotheses

Inspecting the locally staged `v0.3.1` collaborator batch checkpoints (`batch_live_001_135`, `batch_live`, and `venezuela_batch_all`) established three verified root causes:

1. **Direct Textual Proof of Unstripped Thinking Leakage (9 of 47 failures):** Myanmar pages `146, 201, 215, 216` and Venezuela pages `034, 085, 150, 176, 182` contained raw internal chain-of-thought reasoning inside the failed response excerpt (`thought\nLet's re-read step 2:...`, `Wait! Could abstained be false, or true?...`), proving `response.text` under `include_thoughts=True` without `part.thought` filtering or `response_json_schema` leaked thinking text into JSON parsing.
2. **Direct Quantitative Proof of 8,192-Token Budget Exhaustion:** Both the Myanmar Batch 2 checkpoint (`17` failed calls costing `\$0.560722` = `\$0.03298`/failure) and the Venezuela checkpoint (`26` failed calls costing `\$0.857516` = `\$0.03298`/failure) match Gemini 3.8 Flash's exact 8,192-token cap (`8,192 × \$3.75/1M = \$0.03072` output+thinking + `~3,000 × \$0.75/1M = \$0.00225` prompt = `\$0.03297`). Because `v0.3.1` did not persist `finish_reason` and clipped error strings at 240 characters, individual attribution for each of the 38 JSON-prefixed failures in `v0.3.1` is inferred quantitatively rather than from saved `finish_reason` fields; however, live `v0.3.2` regression directly confirmed `finish_reason=MAX_TOKENS` on retries at `16,384` tokens (`page-33`, `137`, `201`, `207`, `208`) and observed `8,480–16,639` thinking+output tokens on 12 of the recovered pages.
3. **Confirmed Retry Defect on Prepaid Balance Depletion (`402`):** In `v0.3.1`, `402 RESOURCE_EXHAUSTED` ("Your prepayment credits are depleted") matched `transient_markers` (`"resource_exhausted"`), triggering 3 wasted retries per page (`356` failed calls across `88` depleted pages + `4` JSON failures in Myanmar Batch 1). Fixed in `v0.3.2` by classifying `402 ` and `"prepayment credits are depleted"` as permanent non-retryable errors.

---

## 2. Targeted Live Regression Results (`gemini-3.8-flash`, `HIGH`, `usgs_10level_v1`, `canonical_v1`)

Model configuration recorded explicitly in `ObservationRecord.provenance.inference_config`: `estimator_revision="v0.3.2"`, `response_mime_type="application/json"`, `response_json_schema_enforced=True`, `max_output_tokens=16384` (first 13 Myanmar pages + 4 controls) raised to `32768` (final 8 Myanmar pages + 10 Venezuela pages) after `page-207` hit `MAX_TOKENS` at `16,384`.

### A. Controls (4/4 Passed on Attempt 1 -- \$0.0435 USD)

| Event | File | v0.3.1 Outcome | v0.3.2 Outcome | MMI | Attempts | Finish Reason | Tokens (p / c / th) | Cost (USD) |
| :--- | :--- | :--- | :--- | :---: | :---: | :--- | :--- | :---: |
| `us7000pn9s` | `page-47.pdf` | `ESTIMATED` (8.0) | `ESTIMATED` | 8.0 | 1 | `STOP` | 3,033 / 754 / 1,365 | \$0.0102 |
| `us7000pn9s` | `page-4.pdf` | `ABSTAINED` | `ABSTAINED` | None | 1 | `STOP` | 3,056 / 506 / 1,558 | \$0.0100 |
| `us6000t7zp` | `page-017.pdf` | `REVIEW_REQUIRED` (8.0) | `ESTIMATED` | 8.0 | 1 | `STOP` | 3,164 / 846 / 2,337 | \$0.0143 |
| `us6000t7zp` | `page-004.pdf` | `ABSTAINED` | `ABSTAINED` | None | 1 | `STOP` | 3,063 / 550 / 1,200 | \$0.0089 |

### B. Myanmar Failed Pages (21/21 Tested -- 19/21 Recovered, 2 Server-Side `504` Failures -- \$1.5430 USD across 41 API calls)

| File | Valid JSON | Final Status | MMI | Max Out | Finish Reason | Tokens (p / c / th) | Final-Call Cost | Key Flags / Failure Note |
| :--- | :---: | :--- | :---: | :---: | :--- | :--- | :---: | :--- |
| `page-22.pdf` | Yes | `ABSTAINED` | None | 16384 | `STOP` | 3,116 / 796 / 5,004 | \$0.0241 | `NON_SHAKING_MECHANISM` |
| `page-33.pdf` | Yes (retry 1) | `ABSTAINED` | None | 16384 | `STOP` | 3,033 / 856 / 12,848 | \$0.0527 | Attempt 1 `MAX_TOKENS`; `MODEL_REQUESTED_REVIEW` |
| `page-34.pdf` | Yes | `ABSTAINED` | None | 16384 | `STOP` | 3,053 / 934 / 14,915 | \$0.0617 | `MODEL_REQUESTED_REVIEW`, `APPROXIMATE_COORDINATES` |
| `page-54.pdf` | Yes | `ABSTAINED` | None | 16384 | `STOP` | 3,003 / 1,122 / 9,423 | \$0.0418 | `SUSPICIOUS_SYNTHETIC` |
| `page-137.pdf` | Yes (retry 1) | `REVIEW_REQUIRED` | 5.5 | 16384 | `STOP` | 3,019 / 639 / 6,498 | \$0.0280 | Attempt 1 `MAX_TOKENS`; `LOW_CONFIDENCE` |
| `page-146.pdf` | Yes | `ABSTAINED` | None | 16384 | `STOP` | 3,055 / 1,020 / 3,897 | \$0.0207 | Recovered former thought-leak page cleanly |
| `page-180.pdf` | Yes | `REVIEW_REQUIRED` | 6.5 | 16384 | `STOP` | 3,202 / 1,199 / 6,380 | \$0.0308 | `LOW_CONFIDENCE`, `APPROXIMATE_COORDINATES` |
| `page-189.pdf` | Yes | `ABSTAINED` | None | 16384 | `STOP` | 3,034 / 963 / 12,420 | \$0.0525 | `MODEL_REQUESTED_REVIEW` |
| `page-201.pdf` | Yes (retry 2) | `ABSTAINED` | None | 16384 | `STOP` | 3,036 / 731 / 5,615 | \$0.0251 | Attempts 1–2 `MAX_TOKENS`; `NON_SHAKING_MECHANISM` |
| `page-203.pdf` | Yes | `REVIEW_REQUIRED` | 7.0 | 16384 | `STOP` | 3,017 / 611 / 5,938 | \$0.0268 | `LOW_CONFIDENCE` |
| `page-204.pdf` | Yes | `REVIEW_REQUIRED` | 8.0 | 16384 | `STOP` | 3,049 / 653 / 11,197 | \$0.0467 | `LOW_CONFIDENCE`, `NON_SHAKING_MECHANISM` |
| `page-205.pdf` | Yes | `REVIEW_REQUIRED` | 8.0 | 16384 | `STOP` | 2,993 / 790 / 7,906 | \$0.0349 | `LOW_CONFIDENCE`, `APPROXIMATE_COORDINATES` |
| `page-207.pdf` | No | `PROCESSING_FAILED` | None | 16384 / 32768 | `MAX_TOKENS` / `504` | 3,014 / 645 / 15,725 (at 16k) | -- | Hit `MAX_TOKENS` (4x at 16k), then `504 DEADLINE_EXCEEDED` (4x at 32k) |
| `page-208.pdf` | Yes (retry 2) | `REVIEW_REQUIRED` | 8.0 | 16384 | `STOP` | 2,997 / 560 / 7,920 | \$0.0331 | Attempts 1–2 `MAX_TOKENS`; `NON_SHAKING_MECHANISM` |
| `page-209.pdf` | Yes (retry 1) | `REVIEW_REQUIRED` | 8.0 | 32768 | `STOP` | 2,970 / 690 / 11,400 | \$0.0466 | Attempt 1 `504`; `NON_SHAKING_MECHANISM` |
| `page-212.pdf` | Yes | `REVIEW_REQUIRED` | 7.5 | 32768 | `STOP` | 2,980 / 702 / 7,086 | \$0.0314 | `LOW_CONFIDENCE`, `NON_SHAKING_MECHANISM` |
| `page-215.pdf` | No | `PROCESSING_FAILED` | None | 32768 | `504` | N/A | -- | Exhausted 3 retries on server-side `504 DEADLINE_EXCEEDED` |
| `page-216.pdf` | Yes (retry 2) | `REVIEW_REQUIRED` | 8.0 | 32768 | `STOP` | 3,011 / 713 / 13,631 | \$0.0560 | Attempts 1–2 `504`; `NON_SHAKING_MECHANISM` |
| `page-218.pdf` | Yes | `REVIEW_REQUIRED` | 9.0 | 32768 | `STOP` | 3,017 / 831 / 11,979 | \$0.0503 | `HIGH_INTENSITY_ANOMALY`, `NON_SHAKING_MECHANISM` |
| `page-219.pdf` | Yes | `ABSTAINED` | None | 32768 | `STOP` | 3,011 / 916 / 14,153 | \$0.0588 | `NON_SHAKING_MECHANISM` |
| `page-222.pdf` | Yes | `REVIEW_REQUIRED` | 7.5 | 32768 | `STOP` | 3,146 / 554 / 3,070 | \$0.0159 | `LOW_CONFIDENCE`, `APPROXIMATE_COORDINATES` |

### C. Venezuela Representative Failed Pages (10/10 Tested -- 9/10 Recovered, 1 Server-Side `504` Failure -- \$0.2402 USD across 14 API calls)

| File | v0.3.1 Pattern | Valid JSON | Final Status | MMI | Finish Reason | Tokens (p / c / th) | Final-Call Cost | Key Flags / Note |
| :--- | :--- | :---: | :--- | :---: | :--- | :--- | :---: | :--- |
| `page-026.pdf` | JSON truncated | Yes | `REVIEW_REQUIRED` | 9.0 | `STOP` | 3,065 / 724 / 1,497 | \$0.0106 | `HIGH_INTENSITY_ANOMALY`, `DUPLICATE_MEDIA` |
| `page-031.pdf` | JSON truncated | Yes | `REVIEW_REQUIRED` | 9.0 | `STOP` | 3,069 / 626 / 1,893 | \$0.0117 | `HIGH_INTENSITY_ANOMALY`, `LOW_CONFIDENCE` |
| `page-032.pdf` | JSON truncated | Yes | `ABSTAINED` | None | `STOP` | 3,063 / 784 / 3,611 | \$0.0188 | `SUSPICIOUS_SYNTHETIC` |
| `page-034.pdf` | Thought leak | Yes | `REVIEW_REQUIRED` | 9.0 | `STOP` | 3,078 / 667 / 3,694 | \$0.0187 | `HIGH_INTENSITY_ANOMALY` |
| `page-045.pdf` | JSON truncated | Yes | `REVIEW_REQUIRED` | 9.0 | `STOP` | 3,093 / 789 / 3,201 | \$0.0173 | Reference/comparison slide -- confirms JSON validity != scientific accuracy |
| `page-048.pdf` | JSON truncated | Yes | `REVIEW_REQUIRED` | 9.0 | `STOP` | 3,034 / 602 / 2,273 | \$0.0131 | `HIGH_INTENSITY_ANOMALY`, `APPROXIMATE_COORDINATES` |
| `page-085.pdf` | Thought leak | Yes | `REVIEW_REQUIRED` | 9.0 | `STOP` | 3,079 / 801 / 2,333 | \$0.0141 | `HIGH_INTENSITY_ANOMALY`, `LOW_CONFIDENCE` |
| `page-150.pdf` | Thought leak | Yes | `REVIEW_REQUIRED` | 7.5 | `STOP` | 3,034 / 788 / 4,274 | \$0.0213 | `LOW_CONFIDENCE`, `APPROXIMATE_COORDINATES` |
| `page-176.pdf` | Thought leak | Yes (retry 1) | `ABSTAINED` | None | `STOP` | 3,085 / 758 / 15,881 | \$0.0647 | Exceeded 16k; succeeded at 32k (`NON_SHAKING_MECHANISM`) |
| `page-182.pdf` | Thought leak | No | `PROCESSING_FAILED` | None | `504` | N/A | -- | Exhausted 3 retries on server-side `504 DEADLINE_EXCEEDED` |

---

## 3. Offline Independent Dataset Evaluation Summary

### Myanmar (`us7000pn9s`: Canonical `v0.3.1` 223-Page Run vs. Legacy `v0.2.0` 222-Page Run)
- **Exact SHA-256 Reconciliation:** 222/222 legacy pages matched `v0.3.1` byte-for-byte on SHA-256 (0 page-number-only mismatches); `page-092.pdf` exists only in the 223-page run (`REVIEW_REQUIRED`, MMI 8.0, `APPROXIMATE_COORDINATES`).
- **Outcome Counts (`v0.3.1` pre-regression):** 44 `ESTIMATED`, 97 `REVIEW_REQUIRED`, 61 `ABSTAINED`, 21 `PROCESSING_FAILED` (141 numeric MMI estimates, range 5.0–10.0, median 8.0, mean 7.98; 93 exportable site coordinates; 133 numeric MMI with finite-fault $R_{\text{rup}}$).
- **Paired Numerical Agreement ($N = 109$ co-estimated pages):** Pearson $r = 0.8964$, MAE = `0.3523`, RMSE = `0.4602`, mean difference (`v0.3.1 - v0.2.0`) = `-0.3028`, concordance within $\pm 0.5$ MMI = **94.5%** (`103/109`), within $\pm 1.0$ MMI = **99.1%** (`108/109`). All 6 disagreements $\ge 1.0$ MMI reflect `v0.3.1` reducing legacy `9.5–10.0` estimates by 1.0–1.5 units.
- **Previously Legacy-Gate-Deferred Pages (101 `REVIEW_REQUIRED` + 4 `NOT_ESTIMABLE`):** 4/4 `NOT_ESTIMABLE` cleanly `ABSTAINED`; among 101 previously deferred `REVIEW_REQUIRED` pages, 52 cleanly `ABSTAINED`, **31 recovered numeric MMI estimates** (5 `ESTIMATED` + 26 `REVIEW_REQUIRED`, 17 with site-specific coordinates), and 18 hit the `v0.3.1` JSON failure (of which 16/18 recovered in `v0.3.2`).

### Venezuela (`us6000t7zp`, June 24, 2026 $M_w$ 7.5 -- 185-Page Run)
- **Outcome Counts (`v0.3.1` pre-regression):** 0 `ESTIMATED`, 121 `REVIEW_REQUIRED` (all numeric MMI, range 5.0–9.0, median 8.0, mean 7.77), 38 `ABSTAINED`, 26 `PROCESSING_FAILED` (actual run cost `\$2.7726` across 185 calls).
- **Root Cause of `0 ESTIMATED`:** 158/159 completed slides tripped perceptual-hash `DUPLICATE_MEDIA` against `page-001.pdf` (`dHash=c3c3c3c1c3c180a0`) due to a shared slide-deck background template image; 37 numeric observations had verified site coordinates and zero flags other than `DUPLICATE_MEDIA`, while 84 had substantive review flags (`HIGH_INTENSITY_ANOMALY`: 39, `LOW_CONFIDENCE`: 35, `APPROXIMATE_COORDINATES`: 29, `NON_SHAKING_MECHANISM`: 4, `SUSPICIOUS_SYNTHETIC`: 2, `COORDINATE_DISCREPANCY`: 1).
- **Coordinate, $R_{\text{rup}}$, and USGS Comparison:** 134/159 (84.3%) had coordinates, 105/159 (66.0%) had exportable site-specific coordinates (`93` decimal, `10` DMS, `2` URL POI markers), and 99 had numeric MMI + site coordinates + finite-fault $R_{\text{rup}}$ (`4.80–235.42 km`, median `4.86 km`). Official USGS `us6000t7zp` `stationlist.json` contains 445 DYFI observations (MMI 1.0–9.1, median 6.2) and 0 instrumental MMI stations. Because the original Venezuela run omitted `--event-id us6000t7zp`, `event_id` was recorded as `"unknown"`, which `ShakeMapExporter` rightly blocks under `--require-expert-approval`.

---

## 4. Verification Checklist

- Offline `pytest`: **135 passed** (0 failures, 0 live calls).
- Clean wheel build (`mmigram-0.3.1-py3-none-any.whl` prior to version bump) + isolated install + CLI help/config checks: **PASSED**.
- Downstream workflow & provenance invalidation (`apply_to_observation()` fixed to invalidate approvals on mutated `mmi_estimation` or `coordinates`): **PASSED**.
- Private shared links & collaborator correspondence audit across tracked history: **0 matches**.
- `main` (`7b795d9`), `v0.3.1` (`f6d4bc8`), `feature/phase2-social-ingestion` (`bea35a0`), and all historical data archives: **untouched**.
