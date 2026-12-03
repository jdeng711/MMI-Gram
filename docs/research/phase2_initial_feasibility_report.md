# MMI-Gram Phase II: Social Media Ingestion Feasibility Research

**Baseline Reference:** MMI-Gram `v0.3.0` (`a1d48fec9b5b83bd44eb3f2f45df6a9b15e655ec` on `main`)  
**Date:** December 3, 2026  
**Scope:** Feasibility study only (zero code modifications, zero connectors implemented, zero paid API calls, zero scraping)

> [!IMPORTANT]
> **Evidence Discipline:** Throughout this report, capabilities documented in official platform/agency documentation as of late 2026 are labeled **[Verified]**. Capabilities whose exact operational behavior, endpoint tier inclusion, or media-payload completeness cannot be confirmed without live account/portal access are explicitly labeled **[Requires Portal/Endpoint Verification]** or **[Assumption]**. Public visibility of a post in a web browser is never assumed to authorize automated collection, local archival, redistribution, or transfer to third-party AI APIs.

---

## 1. Comparative Platform Feasibility Matrix

### 1.1 Primary Target Platforms & Authoritative Sources

| Source | Official API & Permitted Access | Research Program & Academic Eligibility | Authentication | Financial Cost & Rate Limits | Historical vs. Near-Real-Time Search | Keyword, Multilingual & Geo/Time Filtering | Multimedia & Metadata Availability | Media Retrieval, Retention & Third-Party AI Restrictions | Earthquake Reconnaissance Suitability |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **EMSC / LastQuake (SeismicPortal)** | **[Verified]** Open REST APIs (`seismicportal.eu/fdsnws/event/1/`, `testimonies-ws/api/search`, EventID API) + real-time WebSocket (`ws://www.seismicportal.eu/standing_order/websocket`). | **[Verified]** Open scientific infrastructure; no commercial gating. Direct EMSC scientific collaboration possible for extended/bulk media datasets. | **[Verified]** None required for public FDSN, EventID, WebSocket, and `testimonies-ws` endpoints. | **[Verified]** \$0 USD. Standard polite-use limits; `testimonies-ws` returns ZIP archives per query. | **[Verified]** Both historical archive (by `unid` / date) and near-real-time (WebSocket + polling). | **[Verified]** Query by EMSC event `unid`, bounding box, radius, time window, min/max intensity. Comments are multilingual (user-submitted free text). | **[Verified]** Structured felt intensities, lat/lon, timestamps, free-text comments. **[Requires Endpoint Verification]** Confirm whether user-uploaded LastQuake photo binaries/URLs are included in public `testimonies-ws` ZIP payloads or require EMSC research agreement. | **[Verified]** Public SeismicPortal datasets distributed under **CC BY 4.0** (attribution to EMSC required). No third-party LLM inference prohibition documented for CC BY 4.0 data; user privacy/dignity guidelines apply to photos. | **Very High (Authoritative Anchor):** Seismology-native, geotagged, event-linked, rapid (minutes). Photo volume varies strongly by region/event; highest in Europe/Mediterranean and active LastQuake regions. |
| **MIMU (`themimu.info`)** | **[Verified]** Read-only REST API (`/api/v1/datasets`, `/api/v1/dataset/{uuid}`, `/api/files/{path}`) on MIMU Data Portal (`data.themimu.info`). | **[Verified]** Free for humanitarian, development, and academic research use. | **[Verified]** Personal API key from free MIMU portal account (`Authorization: Bearer <key>` or `x-api-key`). | **[Verified]** \$0 USD. **[Requires Portal Verification]** Exact per-minute/daily rate caps not publicly enumerated in summary docs. | **[Verified]** Historical repository + rapid emergency dashboards/maps published post-event (hours to days). | **[Verified]** Dataset catalog & metadata filtering; Myanmar-specific township/admin taxonomy. English and Myanmar (Burmese) products. | **[Verified]** Situation maps, PDFs, baseline/damage tables, geospatial layers. Limited raw street-level eyewitness photos compared to social platforms. | **[Verified]** Free operational/research use with mandatory MIMU & source-agency attribution; third-party layers inside maps may carry source-specific terms. Local storage and PDF analysis via Gemini permitted for attributed research use (verify per-file source license). | **High for Myanmar Only:** Essential baseline & rapid PDF/map source for Myanmar (`us7000pn9s` and future Sagaing events), but single-country scope. |
| **X (formerly Twitter)** | **[Verified]** X API v2 (`console.x.com`). Legacy free Academic Research track permanently discontinued; legacy flat Basic (\$200/mo) and Pro (\$5,000/mo) tiers replaced by **Pay-Per-Use** credits for self-serve accounts. | **[Verified]** No free Academic Research program. Researchers use commercial self-serve Pay-Per-Use credits or custom Enterprise contracts. | **[Verified]** OAuth 2.0 Bearer Token / User Context via X Developer Console + credit card/prepaid credits. | **[Verified]** Pay-Per-Use rate card: **\$0.005/post read**, \$0.010/user read, \$0.005–\$0.010/post-count call; 3M post reads/mo self-serve cap; hard spend caps configurable. | **[Verified]** `GET /2/tweets/search/recent` (7-day window). **[Requires Portal Verification]** Confirm whether `GET /2/tweets/search/all` (full archive) is unlocked on Pay-Per-Use accounts without Enterprise tier. | **[Verified]** Rich boolean keyword + `lang:` + `has:images`/`has:media` + `start_time`/`end_time`. **[Requires Portal Verification]** Geo operators (`bounding_box:`, `place_country:`) historically required higher/Enterprise tiers; fewer than 1–2% of posts carry exact GPS coordinates. | **[Verified]** Post text, creation timestamp (`created_at`), author metadata, attached image/video URLs via `expansions=attachments.media_keys`. EXIF stripped on upload. | **[Verified]** Developer Agreement **strictly prohibits using X API/Content to train or fine-tune LLMs/foundation models** and mandates rapid deletion/modification compliance (~24h) and post-termination deletion. No bulk raw content redistribution (dehydrated post IDs only). **[Requires Legal/ToS Verification]** Confirm whether transient non-training inference via third-party Gemini API is compliant under current Developer Agreement. | **High Signal, Medium-High Compliance Friction:** Fastest global eyewitness photo/video stream after earthquakes, with affordable targeted burst cost (\$5–\$25/event under Pay-Per-Use), but strict deletion compliance, EXIF stripping, high repost/recycled-media noise, and AI-clause ambiguity. |
| **Instagram (Meta)** | **[Verified]** Public Graph API only covers a developer's own Business/Creator accounts (no general keyword/location search of third-party posts). Research access is exclusively via **Meta Content Library & API**. | **[Verified]** Accredited non-profit academic researchers (Harvard qualifies) via independent vetting through **ICPSR / SOMAR** (typically requires faculty PI; multi-week review). | **[Verified]** Institutional vetting + Meta/SOMAR credentials inside a secure cleanroom (**SOMAR Virtual Data Enclave [VDE]** or Meta Secure Research Environment [SRE]). | **[Verified]** \$0 USD API fee, but significant institutional/administrative lead time and cleanroom compute constraints. | **[Verified]** Historical + near-real-time public posts from public/creator accounts and Pages (excludes private accounts). | **[Verified]** Keyword, hashtag, date range, language, and account/page filtering inside MCL/API. Exact user GPS rare; location tags exist on subset of posts. | **[Verified]** Captions, timestamps, engagement, media viewable inside environment. | **[Verified — Critical Blocker]** **Raw data and bulk media export out of the SOMAR VDE/SRE is strictly prohibited.** Only aggregate tables/figures passing manual disclosure review may leave the enclave. Outbound transmission of raw images to external APIs (Google AI Studio / Vertex AI Gemini) is incompatible with VDE isolation. | **Operationally Incompatible with External Gemini Pipeline:** Strong visual damage signal globally, especially in urban areas, but cleanroom lock-in prevents feeding collected media to MMI-Gram's canonical Gemini estimator. |
| **Facebook (Meta)** | **[Verified]** Same as Instagram: general third-party search is unavailable via Graph API; restricted to **Meta Content Library & API** (public Pages, public Groups, public profiles). | **[Verified]** Same ICPSR / SOMAR vetting (accredited non-profit academic researchers, institutional affiliation, faculty PI typically required). | **[Verified]** SOMAR VDE / Meta SRE cleanroom authentication. | **[Verified]** \$0 USD API fee; high approval latency. | **[Verified]** Historical + ongoing public Page/Group posts inside MCL. | **[Verified]** Keyword, language, date, and public Page/Group filters inside MCL. High local-language coverage (critical in Myanmar/SE Asia). | **[Verified]** Photos, videos, text posts, timestamps viewable inside cleanroom; EXIF stripped. | **[Verified — Critical Blocker]** Same as Instagram: **no raw media export from VDE/SRE**, strict disclosure review on outputs, and prohibition on re-identification or transferring raw platform media to unapproved external third-party APIs. | **High Signal in Developing Regions, Blocked by VDE:** Dominant public platform in Myanmar and much of the Global South, but cannot legally or technically feed MMI-Gram's local Gemini pipeline via official API. |
| **TikTok** | **[Verified]** **TikTok Research API** (`/v2/video/query/`, `/v2/video/comment/list/`). No general commercial search API for third-party content. | **[Verified]** Accredited US, EEA, UK, and Switzerland academic & non-profit researchers (Harvard qualifies). Manual review takes ~3–4 weeks; non-commercial public-interest scope; institutional/ethics alignment required. | **[Verified]** OAuth 2.0 client credentials granted only after Research API application approval. | **[Verified]** \$0 USD. Default quota ~1,000 requests/day (up to 100,000 records/day; 600 req/min sliding window). | **[Verified]** Historical + recent public videos (with indexing lag; not a true real-time WebSocket stream). | **[Verified]** Keyword, hashtag, `region_code`, `create_date` (UTC date range), video duration. No fine-grained GPS bounding box. | **[Verified]** Returns structured video metadata, descriptions, hashtags, voice-to-text transcripts (when available), and statistics. Does **not** provide permanent raw `.mp4` download files; CDN links are short-lived/token-gated. | **[Verified — Major Blocker]** Strict deletion refresh mandate (~every 15 days) requiring purging of deleted/private videos (conflicts with reproducible archives). Prohibits feeding Research API data into commercial/third-party AI systems or unauthorized scraping of raw video files. | **Low Practical Suitability for MMI-Gram:** High eyewitness shaking-video volume, but metadata-only official endpoints, short-lived CDN tokens, 15-day purge rules, and third-party AI transfer prohibitions conflict directly with MMI-Gram's video/image pipeline. |

### 1.2 Other Promising Rapidly Available Public Earthquake-Information Sources

| Source | Official API & Permitted Access | Auth & Cost | Latency After Earthquake | Search, Geo & Temporal Filtering | Available Evidence Types | Licensing & Third-Party AI Compatibility | Practical Suitability for MMI-Gram |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **USGS ComCat GeoJSON & DYFI API** | **[Verified]** Public REST API (`earthquake.usgs.gov/fdsnws/event/1/query`) + ShakeMap/DYFI/Finite-Fault products. Already integrated in [usgs_products.py](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/src/mmigram/seismology/usgs_products.py). | **[Verified]** No auth; \$0 USD. | **[Verified]** Minutes (origin/magnitude) to 15–60 min (initial DYFI/ShakeMap). | **[Verified]** Full historical + real-time; `starttime`, `endtime`, `minmagnitude`, bounding box, radius. | **[Verified]** Event parameters, PAGER alerts, DYFI macroseismic intensities, ShakeMap grids. No eyewitness photographs. | **[Verified]** US Federal public domain (USGS attribution). Fully compatible. | **Essential Trigger & Benchmark (Not a Media Source):** Use as the authoritative event-discovery trigger and validation ground truth, not as a photograph source. |
| **ReliefWeb API v2 (UN OCHA)** | **[Verified]** Structured REST API (`api.reliefweb.int/v2/reports`, `/v2/disasters`). Returns report metadata + direct PDF/map `download_url`. | **[Verified]** Pre-approved `appname` query parameter (free request to ReliefWeb); \$0 USD; ~1,000 req/day, 1,000 records/call. | **[Verified]** Hours (initial flash updates / AHA Centre / OCHA sitreps) to days (sector damage assessments). | **[Verified]** Full historical (since 1981) + near-real-time; filter by GLIDE disaster ID, country, ISO date, disaster type (`EQ`), format (`Map`, `Situation Report`, `Assessment`). | **[Verified]** Rapid humanitarian **PDF reports, damage maps, infographics, and field assessment summaries** — directly compatible with MMI-Gram's PDF modality. | **[Verified]** API is free public service; individual PDFs retain original publisher IP/attribution (typically UN/NGO open humanitarian licenses). Check source license before redistribution. | **Very High (Immediate Global PDF/Map Complement):** Bridges the gap between social posts and formal StEER engineering reports (which take weeks), especially in data-sparse developing countries like Myanmar. |
| **Bluesky (AT Protocol)** | **[Verified]** Open XRPC API (`public.api.bsky.app/xrpc/app.bsky.feed.searchPosts`) + **Jetstream** real-time JSON WebSocket (`jetstream*.bsky.network`). | **[Verified]** Public `searchPosts` works unauthenticated (or optional free Bearer session); \$0 USD; ~3,000 req / 5 min per IP. | **[Verified]** Seconds (Jetstream) to minutes (`searchPosts` indexing). | **[Verified]** Full historical + real-time; native `q`, `since`, `until`, `lang`, `tag`, `sort=latest`. No native GPS bounding box (must filter via text/place names). | **[Verified]** Captions, alt text, `createdAt`, embedded high-res image blobs via public CDN, video embeds. EXIF stripped. | **[Verified]** Open federated protocol; public posts broadcast on public firehose/Jetstream. No VDE cleanroom or AI-inference ban documented in AT Protocol specs; respect author privacy, rate limits, and do not redistribute bulk personal data. | **High Engineering Feasibility, Moderate Regional Coverage:** The cleanest, zero-cost open social media testbed for building and testing MMI-Gram's social-media ingestion adapter; strongest coverage in North America, Europe, Japan, Brazil, and seismology/OSINT networks, weaker in Myanmar/SE Asia. |
| **HDX / HDX HAPI (UN OCHA)** | **[Verified]** CKAN REST API (`data.humdata.org`) + standardized Humanitarian API (HAPI). | **[Verified]** Free app identifier / API token; \$0 USD. | **[Verified]** Hours to days post-disaster. | **[Verified]** Country, crisis tag, date, organization filters. | **[Verified]** Tabular impact/damage datasets, admin boundaries, rapid assessment files (some PDFs/CSVs/GeoJSONs), minimal raw ground photos. | **[Verified]** Dataset-level open humanitarian licenses (typically CC BY / CC BY-IGO). | **Medium (Contextual & Tabular Complement):** Useful alongside MIMU/ReliefWeb for place-name gazetteers and rapid impact summaries, less direct for visual MMI estimation. |
| **Copernicus EMS Rapid Mapping API** | **[Verified]** OpenAPI REST API (`mapping.emergency.copernicus.eu/activations/api/activations/`) + ArcGIS REST / grading map downloads. | **[Verified]** No auth for public activations; \$0 USD. | **[Verified]** 24–72 hours after activation for major earthquakes. | **[Verified]** Historical + near-real-time by activation code (`EMSR*`), hazard type, country, WKT footprint. | **[Verified]** Overhead satellite damage-grading maps (PDF/GeoTIFF/vector footprints). | **[Verified]** Copernicus open data policy (free, full, open with attribution). | **Low-Medium for Canonical MMI Estimator:** Overhead satellite grading maps do not directly map to street-level USGS MMI indicators without methodological adaptation; best used as spatial context rather than direct MMI input. |
| **Reddit Data API** | **[Verified]** OAuth2 API governed by Reddit's **Responsible Builder Policy** (manual approval required; unauthenticated `.json` scraping blocked/prohibited). | **[Verified]** Manual developer approval (weeks); academic researchers explicitly directed to **Reddit for Researchers (RFR)** rather than standard dev keys. | **[Verified]** Minutes to hours (subreddits like `r/earthquakes`, local city/country subs). | **[Verified]** Keyword, subreddit, time sorting; no native GPS filter; poor historical search completeness via standard search endpoint. | **[Verified]** Posts, images, captions, comments. EXIF stripped. | **[Verified]** Strict deletion compliance; commercial use & AI training barred; academic use requires RFR channel. | **Low Priority (Keep Legacy Connector Retired):** High administrative friction for academic compliance and lower eyewitness-photo density than X/EMSC; do not revive legacy connector without RFR approval. |
| **YouTube Data API v3** | **[Verified]** Official REST API (`googleapis.com/youtube/v3/search`, `videos`) returns metadata only. | **[Verified]** Google Cloud API key; \$0 USD up to 10,000 quota units/day (`search.list` = 100 units -> max 100 searches/day). | **[Verified]** Minutes to hours (eyewitness shaking & CCTV clips). | **[Verified]** Keyword, `publishedAfter`/`publishedBefore`, `relevanceLanguage`, `location` + `locationRadius` (rarely populated by uploaders). | **[Verified]** Titles, descriptions, thumbnails, upload timestamps. **No downloadable video bytes via official API.** | **[Verified — Hard Blocker]** YouTube API Services ToS explicitly prohibits downloading, caching, or storing copies of audiovisual content without prior written permission. | **Unsuitable for Automated Video Download:** Metadata discovery only; downloading video streams via third-party tools (`yt-dlp`, etc.) violates ToS and must not be automated. |
| **Telegram (Bot API vs. MTProto)** | **[Verified]** Official Bot API cannot search or read arbitrary public channels unless added as admin. MTProto client API requires user-account credentials. | **[Verified]** Phone number + `api_id`/`api_hash` for MTProto; \$0 USD. | **[Verified]** Seconds to minutes in curated public crisis channels. | **[Verified]** Channel-specific history only; no global geo-search or open public-network keyword search without manual channel curation. | **[Verified]** High-resolution photos, videos, captions, timestamps. | **[Requires Legal/ToS Verification]** Automated user-bot scraping via MTProto triggers anti-abuse bans and raises severe privacy/redistribution concerns; public channel content lacks standardized open licensing. | **Defer:** High crisis signal in specific regions (e.g., Myanmar, Ukraine, Turkey), but lacks a clean, non-scraping global discovery API. |

---

## 2. Recommendation for the First Platform or Source to Implement

### Primary Recommendation: Start with **EMSC SeismicPortal (`testimonies-ws`) + ReliefWeb API v2** (Authoritative Rapid Track), paired with **Bluesky (`app.bsky.feed.searchPosts`)** as the First Open Social Media Adapter

Rather than attempting a fragile or legally constrained commercial-platform integration first, Phase II should begin with **one narrow, zero-cost, ToS-clean ingestion adapter** that exercises the exact `EvidenceBundle` normalization contract without cleanroom lock-in or paid API risk:

1. **First Single Adapter to Build (Milestone 2.1): EMSC SeismicPortal (`testimonies-ws` + EventID API)**
   - **Why first:**
     - **Seismology-native:** Every record is already linked to a verified earthquake (`unid`), mapped to USGS event IDs via SeismicPortal's EventID API, geotagged with respondent coordinates, and licensed under **CC BY 4.0**.
     - **Zero cost and zero approval wait:** No credit card, no 4-week committee review, no cleanroom VDE, and no 15-day purge requirement that breaks scientific reproducibility.
     - **Direct scientific alignment:** Enables testing the full collection-to-`EvidenceBundle`-to-human-triage workflow on genuine eyewitness felt testimonies and any embedded LastQuake photographs before introducing open-web social media noise.
   - **First Empirical Gate (before writing full adapter code):** Run a single read-only inspection of live `testimonies-ws` ZIP responses for 2–3 earthquakes to verify the exact JSON schema and confirm whether eyewitness photo binaries/URLs are populated in public responses or restricted to EMSC scientific partners.

2. **Immediate Companion Sources (Milestone 2.2 — Choose Based on Research Focus):**
   - **If prioritizing open social media eyewitness photographs (global testbed):** Implement **Bluesky (`app.bsky.feed.searchPosts`)** first among general social networks. It is the *only* mainstream-style microblogging network offering a free, officially documented, non-cleanroom API with keyword, language (`lang`), and UTC time-window (`since`/`until`) search plus direct image blob retrieval. It allows building and validating the exact social-media normalization, deduplication, and `published_timestamp` vs. `observed_timestamp` pipeline with zero financial or VDE risk.
   - **If prioritizing rapid damage PDFs/maps in developing regions (e.g., Myanmar, Indonesia, Nepal):** Implement **ReliefWeb API v2** (global, free with approved `appname`, direct PDF/map `download_url` within hours of major earthquakes) and optionally **MIMU Data Portal API** for Myanmar-specific follow-up. These feed directly into MMI-Gram's already-proven PDF modality while delivering data days to weeks faster than StEER reports.

3. **Explicit Deferral Rationale for Major Commercial Social Platforms:**
   - **Instagram & Facebook:** Defer indefinitely for automated Gemini ingestion unless Meta/SOMAR lifts raw-media cleanroom export restrictions (currently architecturally incompatible with external Gemini API calls).
   - **TikTok:** Defer due to metadata-only official endpoints, 15-day mandatory deletion sync, and third-party AI transfer prohibitions.
   - **X (Pay-Per-Use):** Position as a **strictly gated optional Phase IIb pilot** *only after* the minimal collection workflow is validated on zero-cost sources, **and** only after confirming in the X Developer Console: (a) which search endpoints (`recent` vs. `all`) and geo operators are enabled on Pay-Per-Use, (b) exact media-caching/deletion compliance workflow, and (c) that transient non-training inference via Gemini complies with the current X Developer Agreement.

---

## 3. Practical Event-Based Discovery Strategy

Collection should be **event-driven, bounded, and time-windowed**, never an unbounded background scraper:

1. **Deterministic Event Trigger (Authoritative Seismic Catalog):**
   - Query **USGS ComCat FDSN Event API** (`minmagnitude=5.5`, land or near-shore filter, or PAGER alert $\ge$ Yellow) and cross-reference **EMSC EventID API** to obtain canonical event identifiers (`usgs_id`, `emsc_unid`), origin time $T_0$ (UTC), epicenter $(\text{lat}_0, \text{lon}_0, \text{depth})$, magnitude $M_w$, and dynamic search radius $R(M_w)$ (e.g., 100 km for $M 5.5\text{--}6.4$, 300 km for $M 6.5\text{--}7.4$, 500+ km for $M \ge 7.5$).
   - Instantiate MMI-Gram's existing `EventConfig` directly from the ComCat metadata so discovery and downstream analysis share one authoritative `origin_time_utc` and `region_bounds`.

2. **Structured Event Discovery Profile (Deterministic JSON):**
   - Derive affected country/province/major city names within $R(M_w)$ from a lightweight local gazetteer (e.g., GeoNames/Natural Earth cities or USGS place strings) plus the local official language codes (ISO-639).
   - Construct compact multilingual query templates combining:
     - **Hazard terms:** English (`earthquake`, `quake`, `aftershock`) + local-script equivalents (e.g., Burmese `ငလျင်`, Japanese `地震`, Turkish `deprem`, Spanish `terremoto`/`sismo`, Indonesian `gempa`).
     - **Impact/damage terms (optional precision tier):** `damage`, `collapse`, `cracks`, `building`, `bridge`, `road`, `landslide` + local equivalents.
     - **Geographic anchors:** Top affected city/region/township names (essential on platforms like Bluesky or X where <2% of posts carry native GPS coordinates).
     - **Media constraint:** Restrict to posts carrying visual attachments (`embed.images` on Bluesky; `has:images` on X; `format=Map|Situation Report|Assessment` on ReliefWeb) before downloading media.

3. **Three Staged Post-Event Collection Windows:**
   - **Window 1 — Rapid Onset ($[T_0, T_0 + 6\text{ h}]$):** Capture immediate EMSC felt testimonies/photos and early eyewitness social posts while shaking memories and immediate exterior damage photos are posted.
   - **Window 2 — Daylight & Initial Response ($[T_0 + 6\text{ h}, T_0 + 72\text{ h}]$):** Capture daylight structural damage photographs (critical when $T_0$ occurs at night) plus early ReliefWeb/OCHA/MIMU flash updates and situation maps.
   - **Window 3 — Early Reconnaissance ($[T_0 + 3\text{ d}, T_0 + 14\text{ d}]$):** Capture initial ReliefWeb/MIMU field assessment PDFs and verified engineering summaries.

---

## 4. Proposed Minimal Collection and Storage Workflow

Collection remains **strictly separated from Gemini inference**. No new MMI estimator, no pre-Gemini rule-based verification platform, and no automatic LLM invocation per post.

```mermaid
flowchart LR
    T["USGS / EMSC Event Trigger (T0, Bounds, M)"] --> D["Thin Source Adapter (Query Official API)"]
    D --> R["Local Immutable Collection Store (raw JSON + candidates.jsonl + media/)"]
    R --> H["Deterministic Dedupe & Human Triage (SHA-256 / dHash / Metadata Table)"]
    H -->|"Explicitly Selected Subset + USD Budget Cap"| P["Existing Canonical MMIGramPipeline (v0.3.0)"]
```

### Minimal Three-Step Collection Architecture

1. **Step A — Bounded Official-API Collection (Thin Adapter, ~150–250 LOC per source):**
   - Accepts an `EventConfig` + `window_start_utc` + `window_end_utc` + hard caps (`max_posts`, `max_media_files`, `max_bytes`, `max_api_cost_usd`).
   - Persists verbatim API payloads (`raw_api_pages/*.json`) and request logs (`collection_manifest.json`) for scientific traceability.
   - Downloads permitted media bytes into `media/` only for items passing basic deterministic checks (supported MIME type, non-empty, within file-size cap, not already seen by SHA-256).

2. **Step B — Local Provenance-Preserving Storage Layout:**
   - Store under `data/collections/<event_id>/<source_platform>/<collection_run_id>/`:
     - `collection_manifest.json` — event ID, query parameters, API endpoint/version, UTC start/end timestamps, request count, rate-limit headers, API cost (USD), and explicit `license_or_terms`.
     - `candidates.jsonl` — one normalized JSON record per candidate media item containing every field required to construct an `EvidenceBundle` (including `sha256`, `dhash`, `published_timestamp`, `observed_timestamp` [strictly `null` unless EXIF or explicit eyewitness capture time exists], `collected_timestamp`, `source_platform`, `source_record_id`, `source_url`, `caption`, `location_text`, `user_latitude`/`user_longitude` only when numerically supplied by the source, and `license_or_terms`).
     - `media/<sha256_12>_<source_record_id>.<ext>` — immutable downloaded files.
   - **Git & Redistribution Guardrail:** Add `data/collections/` to `.gitignore` by default so third-party social media binaries and personal user metadata are **never** accidentally pushed to public Git repositories; only aggregate statistics or explicitly open-licensed (e.g., CC BY 4.0) metadata summaries may be committed if needed.

3. **Step C — Deterministic Deduplication & Human Selection Gate (Zero Gemini Calls):**
   - Reuse MMI-Gram's existing [hashing.py](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/src/mmigram/preprocess/hashing.py) (`DuplicateTracker`) to cluster exact byte duplicates (SHA-256) and near-duplicate reposts (dHash) — social media disaster feeds routinely exhibit 40–70% repost duplication.
   - Emit a lightweight `triage_summary.csv` / JSON listing unique candidates with thumbnail path, caption, language, `published_timestamp`, `location_text`, coordinates (if any), and duplicate cluster size.
   - Researcher inspects the deduplicated shortlist and exports an explicit selection manifest (`selected_for_inference.jsonl`) to feed into the existing `BatchRunner` + `MMIGramPipeline` with an explicit USD spending cap.

---

## 5. Identification of Necessary Changes to `EvidenceBundle` (and `temporal.py`)

Inspection of `v0.3.0` [models.py](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/src/mmigram/core/models.py#L58-L83), [normalizer.py](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/src/mmigram/ingestion/normalizer.py#L54-L119), and [temporal.py](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/src/mmigram/preprocess/temporal.py#L141-L210) reveals **one critical scientific gap** and **seven minimal, 100% backward-compatible optional fields** needed before social-media ingestion begins:

### 5.1 Critical Temporal Finding in `v0.3.0`
In [temporal.py](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/src/mmigram/preprocess/temporal.py#L172-L179), `extract_timestamp()` treats `EvidenceBundle.reported_timestamp` as a verified capture time (`is_capture_time = True`), marking any post-origin value as `POST_EVENT`.

- **The hazard:** Social platforms strip EXIF metadata on upload, leaving only post creation time (`created_at`). If an adapter naively maps a post's publication timestamp into `reported_timestamp`, a **recycled photograph from a 2015 earthquake reposted 10 minutes after a 2026 earthquake would be falsely certified as `POST_EVENT` with `is_capture_time = True`**.
- **The minimal fix (when Phase II implementation begins):**
  - Keep `reported_timestamp` strictly for **verified or explicitly stated observation/capture time** (never populated from social post creation time).
  - Add `published_timestamp: Optional[str] = None` to `EvidenceBundle` and pass it into `extract_timestamp()` with asymmetric, scientifically honest logic:
    - If `published_timestamp < origin_time_utc - clock_drift` -> **`CONTRADICTS_EVENT_TIME`** (a photo published *before* the earthquake cannot depict shaking damage from that earthquake).
    - If `published_timestamp >= origin_time_utc - clock_drift` and no EXIF/explicit capture time exists -> **`UNKNOWN`** (with `timestamp_source = "published_timestamp_only"`, `is_capture_time = False`, and explicit note that post-event publication does not prove post-event capture).

### 5.2 Minimal Backward-Compatible Additions to `EvidenceBundle`
All new fields default to `None`, preserving 100% compatibility with existing `v0.3.0` tests, checkpoints, and CLI callers:

| Proposed Optional Field | Type & Default | Purpose |
| :--- | :--- | :--- |
| `published_timestamp` | `Optional[str] = None` | Platform post/upload/report publication time (ISO-8601 UTC), strictly distinct from `reported_timestamp` (observation/capture time). |
| `collected_timestamp` | `Optional[str] = None` | UTC timestamp when the ingestion adapter retrieved the record/media. |
| `source_platform` | `Optional[str] = None` | Canonical source identifier (e.g., `"emsc"`, `"reliefweb"`, `"mimu"`, `"bluesky"`, `"x"`, `"manual"`). |
| `source_record_id` | `Optional[str] = None` | Platform-native immutable post/testimony/report ID for deduplication, audit provenance, and deletion compliance. |
| `source_language` | `Optional[str] = None` | Platform-supplied ISO-639 language code, if available. |
| `location_text` | `Optional[str] = None` | Platform place tag, township, or location string kept strictly separate from numeric `user_latitude`/`user_longitude` (never silently geocoded). |
| `license_or_terms` | `Optional[str] = None` | Explicit data license/restriction marker (e.g., `"CC-BY-4.0"`, `"MIMU-attribution"`, `"platform-restricted"`). |

**Prompt & Pipeline Impact:** Zero redesign of `CanonicalMMIEstimator`. Stage 1 (`prepare_observation`) passes these optional provenance fields straight through `normalize_input()` into `EvidenceBundle`, and `CanonicalMMIEstimator` only exposes non-sensitive context (`location_text`, `published_timestamp` explicitly labeled as *publication time, not capture time*) if present — keeping `canonical_v1` behavior completely unchanged when these fields are `None`.

---

## 6. Small Pilot Collection Proposal

**Goal:** Empirically measure real-world earthquake evidence yield, metadata completeness, EXIF survival, duplicate rates, and media schema quality at **\$0.00 API cost** and **zero Gemini calls** before writing generalized ingestion infrastructure.

### Proposed Two-Track \$0 Pilot (Read-Only Collection + Human Triage Only)

- **Target Events (2 events, small bounded windows):**
  1. **Historical benchmark event:** 2025-03-28 M7.7 Myanmar earthquake (`us7000pn9s`) — enables direct comparison of rapid ReliefWeb/MIMU/EMSC/Bluesky yield against our existing StEER + ShakeMap Myanmar baseline.
  2. **One recent global felt earthquake ($M \ge 5.5\text{--}6.5$ land event within the past 7–14 days at execution time):** Tests near-real-time availability across EMSC LastQuake, ReliefWeb, and Bluesky.

- **Bounded Collection Quotas (Hard Caps):**
  - **EMSC SeismicPortal:** Query `eventid` + `testimonies-ws` for both events; inspect raw ZIP schema, count testimonies with comments, and verify empirically whether photo URLs/binaries appear in public payloads.
  - **ReliefWeb API v2** (after registering a free Harvard research `appname`): Fetch up to **15** earthquake situation reports/maps within $[T_0, T_0 + 72\text{ h}]$ for `us7000pn9s` (and recent event if activated).
  - **MIMU Data Portal API** (free portal account key): Fetch up to **10** Myanmar earthquake situational products/maps for `us7000pn9s`.
  - **Bluesky (`app.bsky.feed.searchPosts`):** Query up to **100 candidate posts** per event using localized + English earthquake keywords within $[T_0, T_0 + 72\text{ h}]$, downloading at most **25 unique image files** per event after SHA-256 deduplication.

- **Quantitative Pilot Metrics to Report:**
  - Candidate yield by source and time window ($0\text{--}6\text{h}$, $6\text{--}72\text{h}$).
  - Fraction containing ground-level damage photographs vs. maps/infographics/irrelevant media.
  - Exact (SHA-256) and near-duplicate (dHash) rate.
  - Coordinate availability rate (explicit lat/lon vs. text place clue vs. none).
  - EXIF capture-timestamp survival rate vs. `published_timestamp`-only rate.
  - End-to-end engineering simplicity and any ToS/licensing friction encountered.

- **Inference Boundary:** **Zero paid Gemini calls during the collection pilot.** Only after human triage reviews the pilot report would a separate, explicitly budgeted (~5–10 selected observations, <\$0.50 USD) `MMIGramPipeline` evaluation be proposed.

---

## 7. Expected Access Requirements, Costs, and Limitations

### 7.1 Access & Approval Lead Times

| Source | Access Mechanism | Expected Lead Time | Direct API Cost |
| :--- | :--- | :--- | :--- |
| **USGS ComCat / DYFI** | Public REST API (no auth) | Immediate | \$0 |
| **EMSC SeismicPortal** | Public REST + WebSocket (no auth) | Immediate (weeks if requesting custom photo partnership) | \$0 |
| **Bluesky (AT Protocol)** | Public AppView + Jetstream (optional free account) | Immediate | \$0 |
| **MIMU Data Portal** | Free user registration -> API key | Same day | \$0 |
| **ReliefWeb API v2** | Free `appname` registration via ReliefWeb | Days (~1–5 business days) | \$0 |
| **X API v2 (Pay-Per-Use)** | Developer Console account + prepaid credit card | Immediate to days (depends on review) | \$0.005/post read (est. \$5–\$25 per targeted 1k–5k post event pilot) |
| **TikTok Research API** | Accredited academic application + ethics/IRB docs | ~3–4+ weeks | \$0 (but metadata-only & AI-transfer restricted) |
| **Meta Content Library (FB/IG)** | ICPSR/SOMAR academic vetting (faculty PI typically required) | Weeks to months | \$0 (but VDE cleanroom blocks external Gemini API) |
| **Reddit for Researchers** | Formal RFR academic program application | Weeks | \$0 (restricted channel) |

### 7.2 Legal, Ethical, and Scientific Limitations
- **Privacy & IRB / Human Subjects Considerations:** Even public eyewitness posts may contain faces, license plates, private residences, or vulnerable disaster victims. Local collection stores must be excluded from Git (`.gitignore`), never redistributed as raw social media bundles, and aligned with Harvard IRB/research-ethics norms (especially if expanding to personal social accounts or applying to SOMAR/TikTok/RFR).
- **Platform AI & Deletion Compliance:** X, Meta, TikTok, and Reddit prohibit training/fine-tuning AI models on platform data and enforce strict deletion compliance or cleanroom boundaries. Even though MMI-Gram performs **inference only** (no model training or fine-tuning), sending platform-hosted photographs to a third-party commercial AI endpoint (Google AI Studio / Vertex AI) must be verified against each platform's exact terms before ingesting commercial social platforms. Open-licensed sources (EMSC CC BY 4.0, ReliefWeb/MIMU attributed humanitarian products, USGS public domain) avoid this legal ambiguity.
- **Pervasive EXIF Stripping & Temporal Ambiguity:** Virtually all social media CDNs strip EXIF capture timestamps and GPS tags upon upload. Post publication time is **not** capture time; recycled disaster imagery from prior events is a major contamination vector requiring explicit provenance separation and human/model scrutiny.
- **Sampling & Geographic Bias:** Social media density strongly favors wealthy, urban, high-connectivity areas and specific platform demographics (e.g., Bluesky skews Western/Japanese/OSINT; Facebook dominates Myanmar; X skews news/urban; LastQuake skews regions with high app adoption). Moreover, dramatic structural collapses are over-shared relative to intact structures (severe high-MMI selection bias), which must be accounted for in any future ShakeMap assimilation study.

---

## 8. Relevant Official Documentation and Sources

- **EMSC / SeismicPortal:**
  - SeismicPortal Web Services & Data Portal: `https://www.seismicportal.eu/`
  - EMSC Testimonies Web Service: `http://www.seismicportal.eu/testimonies-ws/`
  - Official EMSC Web Services Tutorials & Schemas: `https://github.com/emsc-csem/webservices101`
  - EMSC LastQuake / Citizen Seismology Info: `https://www.emsc-csem.org/`
- **USGS ComCat & DYFI:**
  - USGS FDSN Event Web Service Documentation: `https://earthquake.usgs.gov/fdsnws/event/1/`
  - USGS ComCat GeoJSON Summary Format & DYFI Products: `https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php`
- **MIMU, ReliefWeb, HDX & Copernicus EMS:**
  - Myanmar Information Management Unit (MIMU) Portal & Data API: `https://themimu.info/` and `https://data.themimu.info/`
  - UN OCHA ReliefWeb API v2 Documentation: `https://apidoc.reliefweb.int/`
  - UN OCHA Humanitarian Data Exchange (HDX) & HAPI: `https://data.humdata.org/`
  - Copernicus EMS Rapid Mapping Activations API: `https://mapping.emergency.copernicus.eu/activations/api/activations/`
- **Bluesky / AT Protocol:**
  - Bluesky API & Lexicon Documentation (`app.bsky.feed.searchPosts`): `https://docs.bsky.app/`
  - AT Protocol Specification & Jetstream Overview: `https://atproto.com/`
- **X (formerly Twitter):**
  - X API v2 Documentation & Developer Console: `https://docs.x.com/` and `https://console.x.com/`
  - X Developer Agreement & Policy: `https://developer.x.com/en/developer-terms/agreement-and-policy`
- **Meta (Facebook & Instagram):**
  - Meta Content Library & API Overview: `https://transparency.meta.com/researchtools/meta-content-library/`
  - Meta Content Library Documentation: `https://developers.facebook.com/docs/content-library-and-api/`
  - ICPSR / SOMAR Application & Virtual Data Enclave (VDE): `https://somar.icpsr.umich.edu/`
- **TikTok:**
  - TikTok Research API Documentation & Eligibility: `https://developers.tiktok.com/products/research-api/`
- **Reddit & YouTube:**
  - Reddit Data API Terms & Responsible Builder Policy / Reddit for Researchers: `https://support.reddithelp.com/hc/en-us/articles/14945211791892-Developer-Platform-Accessing-Reddit-Data`
  - YouTube Data API v3 & API Services Terms of Service: `https://developers.google.com/youtube/v3` and `https://developers.google.com/youtube/terms/api-services-terms-of-service`
