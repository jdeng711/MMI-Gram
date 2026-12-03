# Antigravity Session Record: Four-File Live Canonical-Estimator Smoke Test

## 1. Session Metadata
- **Date:** December 2–3, 2026
- **Researcher:** Jason Deng (Harvard EPS 55)
- **Branch:** `refactor/canonical-mmi-gram` (continuing from `8a1af88`; NOT merged into `main`)
- **Provider & Model:** Google AI Studio (`ai_studio`), `gemini-3.8-flash`, `thinking_level=HIGH`, `max_output_tokens=8192`
- **Reference Scale & Prompt:** `usgs_10level_v1` (10 local USGS definitions inline), `prompt_version="canonical_v1"`
- **Authorized Ceiling:** `$0.50 USD` (shared cumulative ledger `data/runs/canonical_smoke_2026_12_02/budget_ledger.json`)
- **Actual Expenditure:** **`$0.040685 USD`** across **4 API calls** (`0` failed calls, `21,159` total tokens)
- **Historical Artifact Integrity:** `git diff --stat 10b3714 -- data/events/ presentation_assets/` = empty (0 files modified)

---

## 2. Archived User Prompt

> I approve the focused invariant corrections at commit `8a1af88`.
>
> Proceed with the proposed four-file live canonical-estimator smoke test.
>
> I authorize a maximum application-managed expenditure of $0.50 USD for these four selected inputs only.
>
> Use: Google AI Studio, `gemini-3.8-flash`, `HIGH` thinking, `usgs_10level_v1`, `canonical_v1`, and the new canonical `MMIGramPipeline`.
>
> Execution requirements:
> 1. Use the same canonical estimator for all four inputs.
> 2. Verify that all requests, including the single-file CLI execution path, are covered by a shared cumulative budget or equivalent conservative request reservations.
> 3. Preserve the blind nature of the two photograph tests (no previous estimates, expected classifications, or synthetic-media labels).
> 4. Supply Myanmar event metadata only for the two reconnaissance PDFs.
> 5. Preserve unknown event, time, and location information for the photographs.
> 6. Save all outputs in `data/runs/canonical_smoke_2026_12_02/`.
> 7. Retain exact prompts, raw responses, source hashes, inference configuration, token usage, request attempts, and estimated costs.
> 8. Preserve all historical research artifacts.
>
> Evaluation: compare new assessments against historical results honestly (no prompt tweaking/reruns to force matches), check relevance, damage interpretation, abstention justification, internal field consistency, coordinate/distance provenance, scientific export ineligibility of unverified observations, and identical core instructions/reference knowledge across all four inputs.
>
> Provide: previous-versus-canonical table, scientific interpretation of differences, actual API attempts/tokens/cost, historical artifact integrity check, genuine implementation blockers (if any), Git commit/branch status. Archive this prompt and your responses. Do not rerun the full Myanmar dataset, initiate ShakeMap assimilation, begin automated social media ingestion, or merge into `main` yet.

---

## 3. Previous vs. Canonical Result Comparison

| Input File (SHA-256 prefix) | Modality & Event | Historical Result | Canonical Result (`canonical_v1`) | Distance / Coords | Tokens & Cost |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `page-76.pdf` (`91ee03ca569fe929`) | PDF (`us7000pn9s`) | `ESTIMABLE`, **MMI 9.0** (conf `0.92`), `Rrup=1.268 km` | `ESTIMATED`, `AUTHENTIC_CANDIDATE`, `shaking`, **MMI 8.5** (raw conf `0.75`), `flags=[]` | `(20.589678, 96.05242)` (`DOCUMENT_PARSED`), `Rrup=1.268 km` (`finite_fault_mesh`), `Repi=158.501 km` | 3,051 in / 869 cand / 2,224 think = **6,144 tok** (`$0.013887`) |
| `page-8.pdf` (`0477e0daf7e08f35`) | PDF (`us7000pn9s`) | `NOT_ESTIMABLE` (regex gate), **MMI None** | `ABSTAINED`, `NOT_ESTIMABLE`, `mech=none`, **MMI None** (no keyword gate!) | `coords=None`, `rrup=None` | 2,989 in / 536 cand / 1,122 think = **4,647 tok** (`$0.008459`) |
| `photo_01.jpeg` (`afa1d0d24a0cf717`) | Image (`unknown`, blind) | `AUTHENTIC_CANDIDATE`, **MMI 5.2** (conf `0.78`) | `REVIEW_REQUIRED`, `AUTHENTIC_CANDIDATE`, `ESTIMABLE`, `shaking`, **MMI 5.0** (raw conf `0.72`), `flags=['LOW_CONFIDENCE', 'COORDINATES_UNKNOWN']` | `coords=None`, `event=unknown`, `timestamp=UNKNOWN` | 3,419 in / 707 cand / 1,226 think = **5,352 tok** (`$0.009813`) |
| `photo_02.jpeg` (`f33e23c55fc84165`) | Image (`unknown`, blind) | `SUSPICIOUS_SYNTHETIC`, `ABSTAINED`, **MMI None** | `ABSTAINED`, `SUSPICIOUS_SYNTHETIC`, `NOT_ESTIMABLE`, **MMI None**, `flags=['UNESTIMATED_INTENSITY', 'SUSPICIOUS_SYNTHETIC', 'COORDINATES_UNKNOWN']` | `coords=None`, `event=unknown`, `timestamp=UNKNOWN` | 3,428 in / 607 cand / 981 think = **5,016 tok** (`$0.008526`) |

**Totals:** 4 API attempts (`0` failed, `0` retries), `12,887` prompt + `2,719` candidate + `5,553` thinking = **`21,159` total tokens**, **`$0.040685 USD`** total spend (vs. `$0.50 USD` authorized ceiling).

---

## 4. Scientific Evaluation & Verification Findings

1. **Unified Estimator & Shared Core Instructions:** All 4 prompts embedded identical `Perform ALL FOUR scientific assessment steps` instructions and the full 10-level `usgs_10level_v1` definitions (`9,520–9,936` chars), with zero filename hints and zero Myanmar leakage onto the two blind photographs.
2. **Substantive Difference on `page-76.pdf` (`MMI 9.0 -> 8.5`, `conf 0.92 -> 0.75`):** Scientifically reasonable and arguably more defensible. The canonical prompt explicitly requests structural vulnerability analysis, and Gemini identified soft-story collapse at the ground floor of a 5-story RC bank building—moderating the single-structure collapse estimate from IX down to VIII–IX (`8.5`) with appropriately lower uncalibrated confidence (`0.75`). Exact site coordinates `(20.589678, 96.05242)` and finite-fault surface `Rrup = 1.268 km` matched the historical baseline to 3 decimal places.
3. **Negative-Control PDF Abstention Without Keyword Blocking (`page-8.pdf`):** Without the retired 439-line regex `RelevanceGate`, Gemini accurately recognized the slide as USGS ShakeMap liquefaction probability and PGA model contours with no in-situ damage evidence and abstained cleanly (`mmi_estimation=None`, `relevance_decision="NOT_ESTIMABLE"`).
4. **Blind Photograph Consistency (`photo_01.jpeg` and `photo_02.jpeg`):** `photo_01.jpeg` yielded `MMI 5.0` (vs. `5.2` historically — well within expected MMI V contents-disturbance variance) and was routed to `REVIEW_REQUIRED` due to `LOW_CONFIDENCE (0.72 < 0.75)` and `COORDINATES_UNKNOWN`. `photo_02.jpeg` independently flagged `SUSPICIOUS_SYNTHETIC` (smoke rising in active rain, uniform scattered bricks without wall collapse source, painterly skin/hand artifacts) and abstained cleanly.
5. **Scientific Export Enforcement:** Passing all 4 live canonical outputs to `ShakeMapExporter(event_id="us7000pn9s").export_observations(..., require_expert_approval=True)` resulted in **`0` exported, `4` excluded** (`page-76.pdf` excluded pending expert approval; `page-8.pdf` excluded as `NOT_ESTIMABLE`/`ABSTAINED`; `photo_01.jpeg` and `photo_02.jpeg` excluded for `EVENT_ID_MISMATCH`, unknown coordinates, and unapproved/abstained status).
6. **No Genuine Implementation Blockers Found (One Minor Naming Note):** Every stage, schema, budget ledger check, and exporter rule worked cleanly on live Gemini 3.8 Flash HIGH calls. One small clarity improvement to note for release prep: `ObservationRecord.export_eligible=True` on `page-76.pdf` reflects *pre-review technical completeness* (while scientific ShakeMap export still requires expert approval and properly blocked it); clarifying this field name or docstring as `technical_export_candidate` during final consolidation will prevent ambiguity.

---

## 5. Retained Smoke-Test Artifacts
- `data/runs/canonical_smoke_2026_12_02/budget_ledger.json`
- `data/runs/canonical_smoke_2026_12_02/page-76_canonical.json`
- `data/runs/canonical_smoke_2026_12_02/page-8_canonical.json`
- `data/runs/canonical_smoke_2026_12_02/photo_01_canonical.json`
- `data/runs/canonical_smoke_2026_12_02/photo_02_canonical.json`
