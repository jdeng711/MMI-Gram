# MMI-Gram Release Notes: v0.3.1

**Release Type:** Research software maintenance release (Phase I requirements-alignment baseline; **not** an operationally validated seismic intensity-estimation system)  
**Maintenance Branch:** `fix/phase1-requirements-alignment` (branched from `main` / `v0.3.0`)  
**Canonical Architecture Status:** Unchanged (`MMIGramPipeline`, `CanonicalMMIEstimator`, `PROMPT_VERSION="canonical_v1"`, `usgs_10level_v1` definitions, and all historical research archives preserved untouched)

---

## Summary of Changes Since v0.3.0

1. **Optional Google Maps Geocoding & Mapping-URL Resolution (Offline by Default):**
   - Restored lightweight, SSRF-guarded `mmigram.geolocation.url_resolver.MapURLResolver` and cached `mmigram.geolocation.geocoding_adapter.GoogleMapsGeocodingAdapter`.
   - Integrated strict 5-priority coordinate resolution directly into `mmigram.preprocess.coordinates.resolve_coordinates()`:
     1. Explicit user-supplied or document coordinates (DMS, directional decimals, labeled pairs).
     2. Direct coordinates embedded in mapping URLs (Google Maps, OpenStreetMap, Apple Maps, Bing Maps, `geo:` URIs; zero network).
     3. Supported mapping-link place/address extraction and optional SSRF-guarded short-link expansion (`maps.app.goo.gl`, `goo.gl/maps`; disabled unless explicitly authorized via `--allow-url-expansion`).
     4. Optional cached Google Maps Geocoding API (`allow_live_geocoding=False` by default; requires explicit double confirmation `--enable-geocoding --confirm-live-geocoding`).
     5. Unknown location (`None`, provenance `"UNKNOWN"`; never substitutes earthquake epicenter).
   - Preserved site-specific vs. approximate coordinate distinction: `url_poi_marker`, `url_query_pin`, `geocoded_rooftop`, and `geocoded_interpolated` qualify as site-specific, while `approximate_viewport_center`, `geocoded_geometric_center`, and `city_centroid_approximate` are flagged `APPROXIMATE_COORDINATES` and excluded from ShakeMap export.

2. **PDF Hyperlink Annotation Extraction:**
   - Updated `mmigram.ingestion.pdf_extractor.PDFExtractor` and `mmigram.ingestion.normalizer` to extract clickable PDF `/Annots` -> `/A` -> `/URI` links into `EvidenceBundle.extracted_links` (defaulting to `[]` for backward compatibility) and feed them into coordinate resolution alongside visible text.

3. **Event-Independent USGS ComCat Product Retrieval:**
   - Added `USGSProductProvider.fetch_event_bundle()` and `EventConfig.from_usgs()` (offline cache lookup by default) to retrieve and cache USGS ComCat origin metadata, finite-fault `rupture.json`, `stationlist.json`, `attenuation_curves.json`, `info.json`, and `grid.xml` for arbitrary earthquake event IDs beyond Myanmar.
   - Added `mmigram fetch-usgs <event_id> [--allow-network] [--cache-dir ...]` and offline USGS cache auto-hydration on `--event-id` across `analyze`, `batch`, `export-shakemap`, and `plot-mmi-rrup` while preserving local `--rupture` / `--origin-time` overrides and never silently substituting Myanmar metadata.

4. **Canonical MMI vs. Rrup Plotting & ShakeMap Exporter Compatibility:**
   - Updated `mmigram.cartography.mmi_rrup_plotter.MMIRrupPlotter` to read canonical `ObservationRecord` fields (`export_eligible`, `validation.export_eligible`, `analysis.relevance_decision`, `distances.rrup_km`), use event-agnostic titles for non-Myanmar events, handle 0-km surface-rupture points on log axes without altering tabular values, and added the thin CLI entry point `mmigram plot-mmi-rrup`.
   - Updated `mmigram.seismology.shakemap_exporter.ShakeMapExporter` exact-duplicate media detection to read canonical top-level `sha256` and `provenance.sha256`.

---

## Verification & Remaining Limitations

- **Offline Regression Suite:** 126 passing offline tests (including 6 new Phase I alignment tests with mocked external requests and zero live API calls) plus fresh-wheel build and isolated virtual environment verification.
- **Unchanged Scientific Scope:** Model confidence scores remain uncalibrated (`is_calibrated=False`); visual authenticity indicators cannot prove synthetic origin; AI observation uncertainty ($\sigma$) remains an experimental prior; live video budgeting and automated social media ingestion remain deferred to Phase II.
