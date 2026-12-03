# Antigravity Session Record: Focused Pre-Smoke-Test Invariant Corrections & Live Smoke-Test Plan

## 1. Session Metadata
- **Date:** December 2, 2026
- **Researcher:** Jason Deng (Harvard EPS 55)
- **Branch:** `refactor/canonical-mmi-gram` (continuing from independently verified commit `3b51b42`; NOT merged into `main`)
- **Paid API Calls Executed:** `0` ($0.00)
- **Historical Artifact Integrity:** `git diff --stat 10b3714 -- data/ presentation_assets/` = empty (0 files modified; all 291 historical data files byte-for-byte unchanged)
- **Tests:** `120 passed in 2.93s` (0 errors, 0 failures, 0 warnings)

---

## 2. Archived User Prompt

> I have independently reviewed the complete repository archive at commit `3b51b42d0e598188728f25521d0d0380ac2902c3`.
>
> The architectural simplification is approved. Keep the current canonical three-stage pipeline and repository structure.
>
> Independent verification produced 111 passed tests and 3 skipped tests due to unavailable original PDF directories and local ShakeMap HDF files. A wheel was successfully built with the MMI reference asset and canonical estimator included. All 291 historical data files from the earlier integration-branch archive remain byte-for-byte unchanged.
>
> Before moving to a small live canonical-estimator test, address the following focused findings:
> 1. **API accounting:** Consolidate retry ownership between provider and BatchRunner, account conservatively for every actual attempt, enforce budget reservations at the request boundary, use bounded request configurations.
> 2. **Checkpoint identity:** Include event, provider, model, thinking configuration, reference-scale version, prompt version, and supplied observation context in cache compatibility; prevent reusing historical legacy-estimator outputs merely because source bytes match.
> 3. **Review integrity:** Preserve historical decisions in history, invalidate active approval when scientifically relevant evidence or inference provenance changes (e.g., event change), and recompute or explicitly invalidate dependent distances upon coordinate override.
> 4. **Basic output consistency:** Reject contradictory `NOT_ESTIMABLE` + numeric MMI + out-of-range confidence (`1.5`) via straightforward schema and range validation without adding new QC gates or scoring systems.
> 5. **Scientific export:** Enforce event consistency and block simulated, mocked, or unverified offline-replay records from live scientific exports while preserving clear distinction between exploratory and expert-approved scientific exports.
> 6. **Rupture distance:** Keep corrected LineString segment math, distinguish 1D fault trace distance from 3D finite-fault surface `Rrup`, and do not apply finite-surface `Rrup` thresholds when only trace geometry is available.
> 7. **Historical scripts:** Ensure supported commands cannot accidentally overwrite archived experiments and retire obsolete redundant entry points (`run_gemini_pilot.py`, `analyze_social_photos.py`).
>
> Update `SKILL.md` only as needed, add focused regression tests, commit and push to `refactor/canonical-mmi-gram`, prepare a small live smoke-test procedure (1 recon PDF, 1 irrelevant PDF, 2 previously analyzed photos — do not execute until authorized), and archive this prompt and your response.

---

## 3. Summary of Implemented Corrections

1. **Consolidated API Retry Ownership & Bounded Requests (`src/mmigram/inference/gemini_provider.py`, `src/mmigram/workflow/batch_runner.py`):**
   - Removed the hidden inner retry loop from `generate_content_with_telemetry`; the provider executes exactly one bounded request (`timeout_seconds=120.0`, `max_output_tokens=8192`) and logs every attempt (success or failure) in `_session_telemetry["invocations"]`.
   - `BatchRunner` is now the sole retry owner, enforcing `check_budget_ok()` before every individual attempt and charging conservatively (`max(actual_token_cost, failed_request_cost_usd)`) on every failed live attempt.
2. **Full Compatibility Checkpoint Identity (`src/mmigram/workflow/batch_runner.py`, `src/mmigram/inference/estimator.py`):**
   - Added `PROMPT_VERSION = "canonical_v1"` and `provider` to `ModelAssessment` and `ObservationRecord.provenance`.
   - `build_item_key(...)` hashes `(sha256, event_id, provider, model_id, thinking_level, scale_id, prompt_version, execution_mode, context_fingerprint)`.
   - `seed_completed_records(...)` strictly validates every compatibility field and rejects pre-canonical/legacy records.
3. **Review Provenance Invalidation & Distance Updates (`src/mmigram/review/queue.py`):**
   - `ReviewItem` tracks `provenance_fingerprint`, `provenance_summary`, and `decision_history`.
   - Re-enqueuing with unchanged provenance preserves active approval; changing scientifically relevant provenance (`event_id`, `sha256`, `mmi_estimation`, `model_identifier`, `prompt_version`, `coordinates`) archives the previous decision in `decision_history` and invalidates active approval back to `UNREVIEWED`.
   - `apply_to_observation(..., rrup_calculator=...)` also detects provenance mismatches and either recomputes dependent distances on coordinate overrides (when `rrup_calculator` is supplied) or explicitly invalidates stale distances (`rrup_km=None`, `repi_km=None`, `distance_source="invalidated_after_coordinate_override"`).
4. **Straightforward Output Consistency (`src/mmigram/validation/validator.py`):**
   - Rejects confidence outside `[0.0, 1.0]`, `NOT_ESTIMABLE` paired with numeric MMI or `abstained=False`, `abstained=True` paired with numeric MMI, and invalid schema enums (`status="REJECTED"`, `export_eligible=False`), and routes `relevance_decision="REVIEW_REQUIRED"` to `REVIEW_REQUIRED`.
5. **Scientific Export Guards (`src/mmigram/seismology/shakemap_exporter.py`, `src/mmigram/cli.py`):**
   - Enforces `event_id` consistency whenever `exporter.event_id != "unknown"`.
   - Excludes dry-run, simulated, mocked, and `offline_replay` records from scientific exports (`require_expert_approval=True` and default mode); exploratory non-live exports require explicit `allow_non_live_exploratory=True` and are stamped `dataset_type="exploratory_non_live_artifact"` with `scientific_use_allowed=False`.
6. **Fault Trace vs. Finite-Fault Surface Distance (`src/mmigram/seismology/rrup_calculator.py`, `src/mmigram/validation/validator.py`):**
   - `calculate_rrup(...)` computes 3D distance strictly to Polygon/MultiPolygon finite-fault surfaces (`distance_source="finite_fault_mesh"`).
   - `calculate_trace_distance(...)` computes exact 3D point-to-segment distance to `LineString`/`MultiLineString` traces (`rtrace_km`, `distance_source="fault_trace_linestring"`).
   - `PHYSICS_RRUP_ANOMALY` applies strictly when 3D finite-fault surface `rrup_km` exists, never on trace-only `rtrace_km` or `repi_km`.
7. **Archive Protection & Retired Redundant Scripts (`src/mmigram/workflow/batch_runner.py`, `scripts/`):**
   - `BatchRunner` refuses (`PermissionError`) to write into protected historical archive directories (`full_dataset_results`, `live_pilot_results`, `sensitivity_p02`, `baseline_recon`, `presentation_corrected`, `presentation_assets/social_demo_live`), and defaults to `data/runs/default_batch`.
   - Retired redundant experimental entry points `scripts/run_gemini_pilot.py` and `scripts/analyze_social_photos.py` (preserved in Git history at `3b51b42`).

---

## 4. Proposed Live Canonical-Estimator Smoke-Test Procedure (Awaiting Authorization — NOT Executed)

**Scope:** 4 previously analyzed observations executed through the single canonical `MMIGramPipeline` / `CanonicalMMIEstimator` (`gemini-3.8-flash`, `HIGH` thinking, `ai_studio`, `usgs_10level_v1`, `PROMPT_VERSION="canonical_v1"`), writing strictly into an isolated new run directory `data/runs/canonical_smoke_2026_12_02/`.

**Selected Inputs (4 files):**
1. **Reconnaissance PDF (estimable shaking damage):** `../2026_Macroseismic_AI_Myanmar/pages/page-76.pdf` (Pyawbwe KBZ Bank branch; Myanmar event `us7000pn9s` with `data/events/us7000pn9s/usgs/rupture.json`).
2. **Irrelevant / negative-control PDF (hazard model map):** `../2026_Macroseismic_AI_Myanmar/pages/page-8.pdf` (USGS PAGER/ShakeMap hazard-model map; expected explicit abstention / `NOT_ESTIMABLE` without keyword blocking).
3. **Authentic photograph:** `data/social_demo/photo_01.jpeg` (blind run, `--event-id unknown`, no hints; previously `AUTHENTIC_CANDIDATE`, `MMI 5.2`).
4. **Synthetic photograph:** `data/social_demo/photo_02.jpeg` (blind run, `--event-id unknown`, no hints; previously `SUSPICIOUS_SYNTHETIC`, explicit `ABSTAINED`).

**Budget & Safety Envelope:**
- Expected total API calls: **4 calls** (~20k–26k total tokens).
- Expected cost: **~$0.04–$0.08 USD** (authorized ceiling recommendation: **$0.50 USD**).
- Zero overwrites to `data/events/us7000pn9s/full_dataset_results/` or `presentation_assets/social_demo_live/`.

**Exact Commands to Execute Once Authorized:**
```bash
# 1. Reconnaissance PDF (Myanmar event + finite-fault rupture.json)
mmigram analyze "../2026_Macroseismic_AI_Myanmar/pages/page-76.pdf" \
  --myanmar-event \
  --rupture data/events/us7000pn9s/usgs/rupture.json \
  --live --confirm-live-api \
  --output data/runs/canonical_smoke_2026_12_02/page-76_canonical.json

# 2. Irrelevant negative-control PDF (USGS PAGER map)
mmigram analyze "../2026_Macroseismic_AI_Myanmar/pages/page-8.pdf" \
  --myanmar-event \
  --rupture data/events/us7000pn9s/usgs/rupture.json \
  --live --confirm-live-api \
  --output data/runs/canonical_smoke_2026_12_02/page-8_canonical.json

# 3. Photograph 01 (blind, event unknown)
mmigram analyze data/social_demo/photo_01.jpeg \
  --live --confirm-live-api \
  --output data/runs/canonical_smoke_2026_12_02/photo_01_canonical.json

# 4. Photograph 02 (blind, event unknown)
mmigram analyze data/social_demo/photo_02.jpeg \
  --live --confirm-live-api \
  --output data/runs/canonical_smoke_2026_12_02/photo_02_canonical.json
```

**Post-Smoke Verification Checks:**
- Verify all 4 outputs share `provenance.prompt_version == "canonical_v1"`, `scale_id == "usgs_10level_v1"`, `execution_mode == "live"`, and exact per-call token/cost telemetry.
- Verify `page-76.pdf` produces a plausible numeric MMI with finite-fault surface `rrup_km`, `page-8.pdf` abstains cleanly (`status == "ABSTAINED"`, `mmi_estimation == None`), `photo_01.jpeg` produces an authentic indoor shaking estimate with unknown coordinates preserved as `None`, and `photo_02.jpeg` flags `SUSPICIOUS_SYNTHETIC` and abstains cleanly.
- Verify `ShakeMapExporter` excludes all unapproved records in `--require-expert-approval` mode and preserves zero diff on historical archives.
