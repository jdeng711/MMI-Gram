# MMI-Gram Release Summary: v0.3.0

**Recommended Version:** `0.3.0` (Minor breaking architectural consolidation within `0.x` research releases)  
**Development Branch:** `refactor/canonical-mmi-gram` (branched from `presentation/eps55-final-prep` `10b3714`; `aefb6a0` and all historical datasets preserved untouched)

---

## 1. Overview & Canonical Architecture

`v0.3.0` consolidates MMI-Gram from four inconsistent inference paths (`~15,910` LOC across `src/mmigram/` + `server/` + `src/client/`) into one clean, testable, offline-first research package (`~9,500` LOC across `src/mmigram/`) built around a single 3-stage pipeline (`MMIGramPipeline`):

1. **Prepare observation (`mmigram.ingestion`, `mmigram.preprocess`):** Normalize PDFs, photographs, and videos into `EvidenceBundle`; compute SHA-256 and logo-excluded content perceptual hashes (`dHash`); parse coordinates strictly (DMS, directional decimals, labeled pairs, map URLs); parse EXIF `DateTimeOriginal` (sub-IFD `36867`) and timezone-aware ISO-8601 timestamps; inspect file metadata software tags.
2. **Analyze observation (`mmigram.inference`):** Execute one unified multimodal `CanonicalMMIEstimator` (`PROMPT_VERSION = "canonical_v1"`) grounded directly in all 10 packaged local USGS MMI definitions (`usgs_10level_v1`) via Google AI Studio (`gemini-3.8-flash`, `HIGH` thinking) or SHA-256-keyed offline replay.
3. **Finalize observation (`mmigram.validation`, `mmigram.review`, `mmigram.seismology`):** Validate schema enums, confidence `[0.0, 1.0]`, MMI `[1.0, 10.0]` / explicit abstention, and internal consistency; compute 3D finite-fault surface `rrup_km`, 1D fault trace `rtrace_km`, `repi_km`, and `rhypo_km`; emit one status (`ESTIMATED`, `ABSTAINED`, `REVIEW_REQUIRED`, `REJECTED`) with explicit `flags[]`; manage crash-safe human expert review with provenance invalidation; and export expert-approved live observations to USGS ShakeMap 4.5 GeoJSON (`agent_mmi_dat.json`).

---

## 2. Major Changes Since v0.2.0

- **Retired Legacy & Vulnerable Surface:** Removed unauthenticated `server/` (FastAPI routes, CRAG/Pinecone/Tavily services, BigQuery/GMT scripts, `test_pipeline.py`), `src/client/` React frontend, 6 rule-based screening gates (`screening/`), arbitrary-score `qc/`, regex `physics_critic.py`, legacy `geolocation/parser.py`, stub `workflow/graph.py`, `adapters/crag_adapter.py`, unfinished `ingestion/reddit_connector.py`, obsolete `setup.py`, and redundant pilot/social scripts (`scripts/run_gemini_pilot.py`, `scripts/analyze_social_photos.py`).
- **Resolved Independent Audit Findings:**
  - Consolidated retry ownership into `BatchRunner`; provider executes a single bounded attempt (`timeout_seconds=120.0`, `max_output_tokens=8192`) and logs every attempt.
  - Added full compatibility checkpoint keys `(sha256, event_id, provider, model_id, thinking_level, scale_id, prompt_version, mode, context)` and protected historical archive directories from overwrites.
  - Hardened `HumanReviewQueue` (atomic fsync saves, loud `ReviewQueueCorruptionError`, validated MMI/coordinate overrides, historical `decision_history`, automatic active-approval invalidation on provenance changes, and dependent distance recomputation/invalidation on coordinate overrides).
  - Enforced strict output consistency (`NOT_ESTIMABLE` + numeric MMI and out-of-range confidence -> `REJECTED`) and scientific export guards (`event_id` consistency + exclusion of dry-run/simulated/mock/`offline_replay` records).
  - Fixed finite-fault geometry (degenerate-triangle guard, exact 3D `LineString` trace distance `rtrace_km` separated from 3D finite-fault surface `rrup_km`, finite-surface-only `PHYSICS_RRUP_ANOMALY`).
  - Fixed packaging (`pyproject.toml` declares all base dependencies, bundles `mmigram/assets/mmi_scale_definitions.json`, removes broken `pinecone-client` and eager `langchain` imports, and configures bare `pytest`).
- **Added Single-File CLI Cumulative Budget Ledger:** `mmigram analyze --live --confirm-live-api --budget-limit ... --budget-ledger ...` enforces shared spending ceilings across sequential CLI runs.

---

## 3. Live Canonical Smoke-Test Verification

Executed on 4 previously analyzed files under a shared `$0.50 USD` ledger (`data/runs/canonical_smoke_2026_12_02/`):
- **Spend & Calls:** 4 API attempts (`0` failed, `0` retries), `21,159` total tokens, **`$0.040685 USD`**.
- **Outcomes:** `page-76.pdf` -> `ESTIMATED`, MMI `8.5` (raw conf `0.75`, `Rrup = 1.268 km`); `page-8.pdf` -> `ABSTAINED` (`NOT_ESTIMABLE`, no keyword gate needed); `photo_01.jpeg` (blind) -> `REVIEW_REQUIRED`, MMI `5.0` (raw conf `0.72`, coords `None`); `photo_02.jpeg` (blind) -> `ABSTAINED` (`SUSPICIOUS_SYNTHETIC`, coords `None`).
- **Scientific Export Guard:** `ShakeMapExporter(..., require_expert_approval=True)` excluded all 4 unapproved observations (`0` exported).

---

## 4. Remaining Limitations

- Model confidence values remain uncalibrated self-reports (`is_calibrated=False`).
- Visual authenticity screening and EXIF metadata inspection cannot prove photographic authenticity or synthetic origin.
- Video files are normalized into `EvidenceBundle` and accepted by `CanonicalMMIEstimator`, but live video inference and duration/frame budgeting have not yet been benchmarked.
- Automated social media ingestion is not implemented in `v0.3.0` and will be designed as thin `EvidenceBundle` adapters in the next milestone.

---

## 5. Migration from v0.2.0

| Previous (`v0.2.0`) | Canonical (`v0.3.0`) |
| :--- | :--- |
| `GeneralSteerPipeline` / `ManualSocialMediaWorkflow` / `SteerOfflinePipeline` | `mmigram.workflow.pipeline.MMIGramPipeline` |
| `CRAGAdapter` + `server/services/crag.py` | `mmigram.inference.estimator.CanonicalMMIEstimator` |
| `scripts/run_gemini_pilot.py` / `scripts/analyze_social_photos.py` | `mmigram batch` / `mmigram analyze` |
| `mmigram.screening.*` + `mmigram.qc.*` + `PhysicsCritic` | `mmigram.preprocess.*` + `mmigram.validation.finalize_observation` |
| `pip install -e ".[live]"` (required `langchain`, `pinecone-client`) | `pip install -e ".[live]"` (`google-genai`, `python-dotenv` only) |

To inspect retired `v0.2.0` files preserved in Git history:
```bash
git show 10b3714:server/app.py
git show 10b3714:src/mmigram/ingestion/reddit_connector.py
```
