# Antigravity Session Record: MMI-Gram Phase I Requirements Alignment

## 1. Session Metadata
- **Date:** December 3, 2026
- **Researcher:** Jason Deng (Harvard EPS 55)
- **Collaborator:** Clara Yoon (USGS)
- **Maintenance Branch:** `fix/phase1-requirements-alignment` (branched from `main` at `554ab9b`; `v0.3.0` release tag intact at `a1d48fec9b5b83bd44eb3f2f45df6a9b15e655ec`)
- **Comparison Baseline:** Original `QuakeLLMmap` integration commit `aefb6a0e174e9401c24ad6912c326be7ee9d0444`
- **Paid API Calls Executed:** `0` (\$0.00)
- **Offline Regression Suite:** `126 passed in 3.32s` (6 new Phase I alignment tests + 120 preserved tests)

---

## 2. Exact Archived User Prompt

> # MMI-Gram Phase I Requirements Alignment
>
> Before beginning Phase II social media ingestion, I want to ensure that our architectural simplification has not unintentionally removed functionality explicitly requested by Clara in her November 9 email.
>
> The canonical v0.3.0 architecture is accepted. Do not undertake another broad refactor or introduce additional screening gates.
>
> Compare the current main branch against the original QuakeLLMmap integration at `aefb6a0e174e9401c24ad6912c326be7ee9d0444`, focusing on preservation of Clara's original functional requirements.
>
> Two possible regressions have been identified by inspecting the original integration and canonical-refactor archives.
>
> ## 1. Restore optional Google Maps geocoding
>
> Clara specifically requested that when an input PDF does not contain latitude/longitude but does contain a Google Maps or other mapping link, the workflow should use geolocation services.
>
> The original Stage 3 integration implemented `geocoding_adapter.py`, `url_resolver.py`, and `unified_resolver.py`.
>
> These modules were retired during canonical simplification.
>
> Verify the current implementation and restore any missing required functionality through a lightweight optional adapter integrated with existing preprocessing.
>
> Preserve the following resolution order:
>
> 1. Explicit document coordinates.
> 2. Coordinates embedded in a mapping URL.
> 3. Supported mapping-link place or address resolution.
> 4. Optional Google Maps Geocoding API.
> 5. Unknown location.
>
> Preserve coordinate provenance and distinguish site-specific locations from approximate map viewports or administrative centroids.
>
> Support relevant PDF hyperlink annotations in addition to visible extracted text.
>
> Keep geocoding disabled by default, with explicit authorization for paid requests and offline mocked tests.
>
> Reuse suitable functionality from the original integration instead of rewriting everything or restoring the entire former gate architecture.
>
> ## 2. Reconnect USGS product retrieval
>
> Clara specifically requested retrieval of USGS ShakeMap products given an earthquake event ID, with support for earthquakes beyond Myanmar.
>
> The `USGSProductProvider` survives in v0.3.0, but the canonical pipeline previously inspected appeared to require manually supplied rupture geometry.
>
> Verify that a researcher can supply an event ID and retrieve the corresponding event metadata, rupture geometry, stationlist, attenuation curves and relevant ShakeMap products.
>
> Provide a simple documented CLI workflow for this, using local caching and explicit network authorization.
>
> Avoid requiring hardcoded Myanmar event metadata.
>
> Preserve support for local user-supplied rupture files and offline operation.
>
> ## 3. Verify existing scientific workflows
>
> Confirm that:
>
> - Canonical observations can be plotted on a general-purpose MMI versus Rrup graph using the retained cartography module.
> - USGS station and attenuation data can be used for comparisons.
> - The canonical exporter produces ShakeMap-compatible `agent_mmi_dat.json` inputs.
> - Existing ShakeMap v4.5 integration, baseline reconstruction, sensitivity experiments and difference-map tools remain accessible and documented.
>
> Do not perform additional live inference or ShakeMap assimilation.
>
> ## 4. Requirements traceability
>
> Prepare a concise table mapping every requirement in Clara's November 9 email to:
>
> - Original implementation.
> - Current v0.3.0 implementation.
> - Verification evidence.
> - Any missing functionality.
> - Any scientific or access limitation.
>
> Distinguish changes in implementation architecture from changes in supported research functionality.
>
> In particular, explain why removing CRAG and deterministic relevance gates does not remove reference grounding or relevance assessment.
>
> ## 5. Boundaries
>
> Keep the current canonical estimator, inference prompt, MMI reference definitions, repository structure, and scientific validation architecture unchanged unless a narrowly scoped correction is necessary.
>
> Create a small maintenance branch for any required corrections.
>
> Use offline regression tests and mocked external requests.
>
> Do not make paid API calls, overwrite historical research artifacts, rerun the Myanmar dataset, or begin automated social media ingestion.
>
> Update README and SKILL.md minimally if supported functionality changes.
>
> Report the actual gaps, corrections, remaining limitations, and recommended v0.3.1 release scope.
>
> Archive this prompt and your actual response.
>
> The objective is requirements alignment with Clara, not further architectural development.

---

## 3. Actual Gaps Found (Comparing `main` v0.3.0 vs. `aefb6a0`)

1. **Missing PDF Hyperlink Annotation Extraction & Optional Google Maps Geocoding:**
   - `src/mmigram/ingestion/pdf_extractor.py` extracted visible text (`page.extract_text()`) only and ignored PDF `/Annots` `/URI` hyperlinks.
   - `src/mmigram/preprocess/coordinates.py` parsed explicit text coordinates and basic embedded URL coordinates, but lacked SSRF-safe shortened mapping URL expansion (`maps.app.goo.gl`, `goo.gl/maps`), Google Maps `/place/` & search query extraction, and the optional cached `GoogleMapsGeocodingAdapter`.
   - `SITE_SPECIFIC_PRECISIONS` in `src/mmigram/validation/validator.py` did not include `url_poi_marker`, `url_query_pin`, `geocoded_rooftop`, or `geocoded_interpolated`.
2. **Disconnected USGS Product Retrieval:**
   - `USGSProductProvider` (`src/mmigram/seismology/usgs_products.py`) survived intact, but neither `EventConfig`, `MMIGramPipeline`, nor `mmigram` CLI exposed a command to fetch/cache products by arbitrary `--event-id` or auto-hydrate cached event metadata/rupture geometry for non-Myanmar earthquakes.
3. **Canonical Schema & Event-Agnostic Compatibility Bugs in Plotter & Exporter:**
   - `MMIRrupPlotter` (`src/mmigram/cartography/mmi_rrup_plotter.py`) read legacy `geo["can_export_to_shakemap"]` and `screening["relevance_decision"]` instead of canonical `obs["export_eligible"]`, `validation["export_eligible"]`, and `analysis["relevance_decision"]`, causing canonical `ESTIMATED` records to be plotted as `REVIEW_REQUIRED`. It also defaulted `event_name` to `"2025 Mw 7.7 Mandalay, Myanmar Earthquake"` even when initialized with a non-Myanmar `event_id`.
   - `ShakeMapExporter` (`src/mmigram/seismology/shakemap_exporter.py`) omitted top-level `obs["sha256"]` and `provenance["sha256"]` during exact-duplicate media detection.

---

## 4. Corrections Implemented on `fix/phase1-requirements-alignment`

1. **Restored Lightweight Optional Geolocation & PDF Hyperlink Annotations:**
   - Restored streamlined `src/mmigram/geolocation/url_resolver.py` (`MapURLResolver`, multi-provider embedded URL parsing, `/place/` & query extraction, SSRF-guarded short-link expansion) and `src/mmigram/geolocation/geocoding_adapter.py` (`GoogleMapsGeocodingAdapter`, offline-by-default `allow_live_geocoding=False`, atomic JSON disk cache, explicit `ROOFTOP`/`RANGE_INTERPOLATED` vs. `GEOMETRIC_CENTER`/`APPROXIMATE` precision mapping).
   - Added `/Annots` -> `/A` -> `/URI` hyperlink extraction in `src/mmigram/ingestion/pdf_extractor.py`, optional `extracted_links` on `EvidenceBundle` (`src/mmigram/core/models.py`, `src/mmigram/ingestion/normalizer.py`), and the strict 5-priority resolution order in `src/mmigram/preprocess/coordinates.py` (preserving every `v0.3.0` anti-truncation and anti-table-pair safeguard).
   - Updated `SITE_SPECIFIC_PRECISIONS` in `src/mmigram/validation/validator.py` so `geocoded_rooftop` and `geocoded_interpolated` qualify as site-specific while `approximate_viewport_center`, `geocoded_geometric_center`, and `city_centroid_approximate` remain flagged as `APPROXIMATE_COORDINATES` and excluded from ShakeMap export.
   - Wired explicit double-confirmation CLI flags (`--enable-geocoding --confirm-live-geocoding`, `--allow-url-expansion`, `--geocoding-cache`) into `mmigram analyze` and `mmigram batch`.
2. **Reconnected Event-Independent USGS ComCat Retrieval:**
   - Added `USGSProductProvider.fetch_event_bundle()` (`src/mmigram/seismology/usgs_products.py`) and `EventConfig.from_usgs()` (`src/mmigram/core/models.py`, offline cache by default, deriving origin time, epicenter, regional bounds, and `rupture.json` for any USGS event ID without hardcoding Myanmar).
   - Added `mmigram fetch-usgs <event_id> [--allow-network] [--cache-dir ...]` and automatic offline USGS cache hydration when `--event-id` is passed to `analyze`, `batch`, `export-shakemap`, or `plot-mmi-rrup` (while preserving explicit `--rupture` and `--origin-time` overrides).
3. **Aligned Scientific Workflows & Minimal Documentation:**
   - Updated `MMIRrupPlotter` for canonical `ObservationRecord` compatibility, event-agnostic titles, and 0-km on-fault log-axis handling, and added thin CLI wrapper `mmigram plot-mmi-rrup`.
   - Updated `ShakeMapExporter` SHA-256 lookup to read canonical `obs["sha256"]` / `provenance["sha256"]`.
   - Updated `README.md`, `.env.example`, and `.agents/skills/mmi-gram-workflow/SKILL.md` minimally.
   - Added 6 offline regression tests in `tests/test_phase1_requirements_alignment.py` (`126 passed in 3.32s`).

---

## 5. Clara November 9 Requirements Traceability Matrix

| Clara Requirement | Original `aefb6a0` Implementation | Current `v0.3.0` + `fix/phase1-requirements-alignment` | Verification Evidence | Remaining Gaps / Limitations |
| :--- | :--- | :--- | :--- | :--- |
| **1. Unified, consistent multimodal MMI estimator (PDFs, photos, videos)** | Multiple parallel workflows (`GeneralSteerPipeline`, `ManualSocialMediaWorkflow`, `SteerOfflinePipeline`, `server/services/crag.py`) | Single canonical 3-stage `MMIGramPipeline` + `CanonicalMMIEstimator` (`PROMPT_VERSION="canonical_v1"`) | `tests/test_canonical_pipeline.py`; live 4-file smoke archive (`data/runs/canonical_smoke_2026_12_02/`) | Live video duration/token budgeting not yet empirically benchmarked |
| **2. Local-first ingestion (no mandatory GCS) & Google AI Studio auth (+ Vertex AI option)** | `GeminiProvider` (`ai_studio` default + `vertex_ai` optional) with `Part.from_bytes()` | Preserved in `mmigram.inference.gemini_provider` with bounded single-attempt requests + `BatchRunner` retry/budget ownership | `tests/test_audit_regressions.py`, `tests/test_batch_runner.py`, `tests/test_security_and_packaging.py` | Requires user-supplied `GEMINI_API_KEY` for live runs |
| **3. Gemini 3.8 Flash HIGH thinking (no silent model/media failover)** | Enforced in `gemini_provider.py` | Preserved unchanged (`DEFAULT_MODEL="gemini-3.8-flash"`, `DEFAULT_THINKING_LEVEL="HIGH"`) | `tests/test_canonical_pipeline.py`, `tests/test_audit_regressions.py` | Dependent on Google AI Studio model availability & quota |
| **4. Reference-grounded MMI estimation (full USGS scale)** | Legacy Pinecone CRAG (`server/services/crag.py`) + local `LocalMMIReference` | Packaged local `src/mmigram/assets/mmi_scale_definitions.json` (`usgs_10level_v1`), injected directly in full into `CanonicalMMIEstimator.build_prompt()` | `mmigram check-config`; `tests/test_canonical_pipeline.py`; wheel packaging test | Full 10-level reference fits directly in prompt; removing CRAG/Pinecone removed brittle vector retrieval, **not** reference grounding |
| **5. Relevance screening (`page-8.pdf` non-damage slides) & explicit abstention** | Deterministic pre-LLM keyword/rule relevance gates + LLM check | Multimodal Gemini relevance & authenticity judgment (`ESTIMABLE` / `NOT_ESTIMABLE` / `REVIEW_REQUIRED`, `abstained=True`, `mmi=None`) + deterministic Stage 3 contradiction rejection | `tests/test_audit_regressions.py`, `tests/test_canonical_pipeline.py`; live smoke test abstained on `page-8.pdf` and `photo_02.jpeg` | Removing deterministic keyword pre-gates eliminated false rejections of valid local-terminology reports; multimodal relevance assessment & abstention are fully retained |
| **6. Geolocation from PDF coordinates, mapping links, PDF hyperlinks, and optional Google Maps Geocoding API** | `url_resolver.py`, `geocoding_adapter.py`, `unified_resolver.py` (without PDF `/Annots` link extraction) | Restored `MapURLResolver` + `GoogleMapsGeocodingAdapter` + PDF `/Annots` URI extraction in strict 5-priority order in `preprocess/coordinates.py`, offline by default | `tests/test_phase1_requirements_alignment.py` (4 geolocation/PDF-link/SSRF/geocoding tests) + `tests/test_location_comparison.py` | Paid Google Maps Geocoding requires `GOOGLE_MAPS_API_KEY` + explicit `--enable-geocoding --confirm-live-geocoding` |
| **7. Dual coordinate provenance & strict rejection of Null Island / epicenter substitution / approximate centroids** | `UnifiedGeolocationResolver` + `validator.py` | Preserved in `preprocess/coordinates.py`, `geolocation/validator.py`, and `validation/validator.py` (`document_coordinates` vs `model_coordinates`, `APPROXIMATE_COORDINATES`) | `tests/test_audit_regressions.py`, `tests/test_location_comparison.py`, `tests/test_phase1_requirements_alignment.py` | None |
| **8. Event-independent USGS ComCat product retrieval (`rupture.json`, `stationlist.json`, `attenuation_curves.json`, `grid.xml`)** | `USGSProductProvider` (disconnected from CLI in `v0.3.0`) | Reconnected via `EventConfig.from_usgs()`, `USGSProductProvider.fetch_event_bundle()`, `mmigram fetch-usgs <event_id> [--allow-network]`, and offline `--event-id` auto-hydration | `tests/test_seismology_shakemap.py`, `tests/test_phase1_requirements_alignment.py` (Turkey `us6000jllz` end-to-end test) | Live retrieval requires `--allow-network` and USGS ComCat availability; finite-fault `rupture.json` only exists for events where USGS publishes one |
| **9. 3D finite-fault $R_{rup}$ calculation & MMI vs. $R_{rup}$ plotting with USGS DYFI/GMPE overlays** | `RrupCalculator` + `MMIRrupPlotter` | Preserved `RrupCalculator` (3D surface `rrup_km` separated from 1D `rtrace_km` / `repi_km`); fixed `MMIRrupPlotter` canonical compatibility + event-agnostic titles + `mmigram plot-mmi-rrup` CLI | `tests/test_seismology_shakemap.py`, `tests/test_audit_regressions.py`, `tests/test_phase1_requirements_alignment.py` | On-fault $R_{rup}=0$ km points are plotted at `0.1` km on log axis while preserving exact `0.0` km in CSV/JSON |
| **10. Human review queue, uncalibrated confidence, & ShakeMap 4.5 `agent_mmi_dat.json` export** | `HumanReviewQueue` + `ShakeMapExporter` | Preserved with atomic writes, provenance invalidation, `require_expert_approval=True`, live-mode enforcement, and canonical SHA-256 dedupe fix | `tests/test_human_review_queue.py`, `tests/test_seismology_shakemap.py`, `tests/test_audit_regressions.py`, `tests/test_phase1_requirements_alignment.py` | AI observation uncertainty $\sigma$ remains an uncalibrated experimental prior (documented explicitly) |
| **11. ShakeMap v4.5 baseline reconstruction, difference maps ($\Delta\text{MMI}$), station audit, & P-02 sensitivity suite** | `shakemap_comparator.py`, `station_audit.py`, `sensitivity_runner.py`, `scripts/run_p02_sensitivity_experiment.py` | Fully retained and documented in `README.md` | `tests/test_shakemap_comparator.py`, `tests/test_shakemap_station_audit.py`, `tests/test_sensitivity_experiment.py` | Running live ShakeMap `shake` stages requires local ShakeMap 4.5 conda environment (`shakemap45`) |
| **12. Antigravity prompt/response archival & offline reproducibility** | `docs/research/antigravity_sessions/` + offline pytest suite | Preserved & expanded (`docs/research/antigravity_sessions/`, 126 offline tests, immutable historical archives) | `git diff main -- data/ presentation_assets/` empty; `126 passed` | None |

---

## 6. Recommended `v0.3.1` Release Scope
Merge `fix/phase1-requirements-alignment` into `main` (after user review) and tag **`v0.3.1`** as a focused Phase I requirements-alignment maintenance release:
- Restored optional cached Google Maps Geocoding (`--enable-geocoding --confirm-live-geocoding`), SSRF-safe short-link expansion, and PDF `/Annots` hyperlink extraction in strict 5-priority order.
- Reconnected event-independent USGS ComCat product retrieval (`mmigram fetch-usgs`, `EventConfig.from_usgs`) and offline cache hydration for arbitrary event IDs.
- Fixed canonical `ObservationRecord` compatibility in `MMIRrupPlotter` (plus `mmigram plot-mmi-rrup` CLI) and `ShakeMapExporter` SHA-256 duplicate detection.
- Zero changes to `CanonicalMMIEstimator`, `PROMPT_VERSION="canonical_v1"`, `usgs_10level_v1` definitions, historical Myanmar/ShakeMap/presentation/smoke archives, or Phase II ingestion scope.
