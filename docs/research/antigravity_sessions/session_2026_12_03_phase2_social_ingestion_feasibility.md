# Antigravity Session Record: MMI-Gram Phase II Social Media Ingestion Feasibility Research

## 1. Session Metadata
- **Date:** December 3, 2026
- **Researcher:** Jason Deng (Harvard EPS 55)
- **Repository Baseline:** `main` at `554ab9b` (annotated release tag `v0.3.0` at `a1d48fec9b5b83bd44eb3f2f45df6a9b15e655ec`)
- **Code / Model Modifications:** None (`v0.3.0` preserved intact; no connectors implemented)
- **Paid API Calls Executed:** `0` (\$0.00)
- **Scraping / Data Collection Performed:** None
- **Detailed Feasibility Report Artifact:** `phase2_social_ingestion_feasibility.md` (stored in conversation artifact directory)

---

## 2. Exact Archived User Prompt

> # MMI-Gram Phase II: Social Media Ingestion Feasibility Research
>
> MMI-Gram v0.3.0 has been successfully merged into main and tagged at commit `a1d48fec9b5b83bd44eb3f2f45df6a9b15e655ec`.
>
> The architectural simplification, corrective maintenance, and repository consolidation phases are complete.
>
> We will now begin research into automated social media ingestion.
>
> ## Objective
>
> Develop practical methods for discovering and collecting earthquake-related multimedia evidence that can be analyzed by the existing canonical MMI-Gram estimator.
>
> Do not redesign the estimator.
>
> ## Initial research scope
>
> Investigate the feasibility of collecting evidence from:
>
> - X
> - Instagram
> - Facebook
> - TikTok
> - EMSC
> - MIMU
> - Other promising publicly accessible earthquake-information sources that are rapidly availible after earthquake
>
> For each source, investigate:
>
> - Official APIs and permitted access methods.
> - Research access programs and eligibility.
> - Authentication requirements.
> - Financial costs and rate limits.
> - Historical search capabilities.
> - Near-real-time search capabilities.
> - Keyword and multilingual search.
> - Geographic and temporal filtering.
> - Availability of photographs, videos, captions, and source metadata.
> - Media retrieval and retention restrictions.
> - Terms of service, licensing, and research-data limitations.
> - Practical suitability for earthquake reconnaissance.
>
> Use current official documentation wherever possible. Clearly distinguish verified capabilities from assumptions.
>
> Do not assume that a publicly visible post can necessarily be collected, stored, or redistributed through automated means.
>
> ## Integration philosophy
>
> Collection should remain separate from inference.
>
> Future ingestion adapters should normalize collected evidence into the existing EvidenceBundle contract.
>
> Do not implement separate MMI estimators for different platforms.
>
> Do not automatically invoke Gemini for every collected post.
>
> Preserve source provenance, and distinguish publication time from observation time.
>
> Avoid unnecessary abstraction, additional screening gates, and premature multiplatform infrastructure.
>
> ## Initial deliverables
>
> Provide:
>
> 1. A comparative platform feasibility matrix.
> 2. A recommendation for the first platform or source to implement.
> 3. A practical event-based discovery strategy.
> 4. A proposed minimal collection and storage workflow.
> 5. Identification of any necessary changes to the existing EvidenceBundle contract.
> 6. A small pilot collection proposal.
> 7. Expected access requirements, costs, and limitations.
> 8. Relevant official documentation and sources.
>
> Do not implement connectors, make paid API calls, scrape platforms, or begin large-scale collection during this initial feasibility stage.
>
> Preserve v0.3.0 as the stable research baseline.
>
> Archive this prompt and your response using the existing research session documentation protocol.

---

## 3. Summary of Feasibility Research Findings & Recommendations

### 3.1 Platform Feasibility Conclusions
- **EMSC / LastQuake (SeismicPortal):** Verified open scientific APIs (`fdsnws/event/1`, `testimonies-ws/api/search`, EventID API, real-time WebSocket), \$0 cost, no auth required, CC BY 4.0 licensing, native event IDs and coordinates. **Endpoint verification item before building:** empirically inspect live `testimonies-ws` ZIP payloads to verify whether eyewitness photo binaries/URLs are directly returned in public responses or require a direct EMSC research partnership.
- **MIMU (`themimu.info`):** Verified read-only Data Portal REST API (`/api/v1/datasets`, `/api/files/{path}`), \$0 cost with free personal Bearer API key, attribution-based open humanitarian terms. High value for Myanmar baseline/event PDFs and maps; single-country scope.
- **ReliefWeb API v2 (UN OCHA) & HDX:** Verified global free APIs (ReliefWeb requires free pre-approved `appname`, ~1,000 req/day, 1,000 entries/call) returning rapid post-earthquake situation reports, maps, and PDF `download_url` attachments within hours of major events — directly compatible with MMI-Gram's PDF modality in regions where formal StEER reports take weeks.
- **Bluesky (AT Protocol):** Verified free open search API (`public.api.bsky.app/xrpc/app.bsky.feed.searchPosts`, ~3,000 req / 5 min per IP) with `q`, `since`, `until`, `lang`, `tag` filters plus Jetstream real-time JSON WebSockets and direct image blob retrieval. Cleanest zero-cost open social-media testbed, though geographic user density is weaker in developing regions (e.g., Myanmar) than in North America, Europe, Japan, and Brazil.
- **X API v2:** Free Academic Research tier is permanently discontinued; self-serve accounts moved from fixed monthly tiers (\$200 Basic / \$5,000 Pro) to **Pay-Per-Use** credits (\$0.005/post read, \$0.010/user read, 3M post reads/mo cap, configurable spend caps). Developer Agreement strictly prohibits training/fine-tuning AI models on X content and mandates ~24h deletion compliance and no raw bulk redistribution. **Portal/legal verification items before any paid test:** confirm whether `search/all` and geo operators (`bounding_box:`) are enabled on Pay-Per-Use and whether non-training inference via third-party Gemini API complies with current Developer Agreement terms.
- **Instagram & Facebook (Meta Content Library & API):** Accredited academic access is vetted via ICPSR/SOMAR (typically requiring a faculty PI) and locked inside the **SOMAR Virtual Data Enclave (VDE) / Meta Secure Research Environment (SRE)**, where **raw data and bulk media export are strictly prohibited**. Architecturally incompatible with sending raw images to MMI-Gram's external Gemini API pipeline.
- **TikTok Research API:** Free for accredited US/EEA/UK/CH academic researchers (3–4 week review, ethics/IRB alignment), ~1,000 req/day (up to 100k records/day), but returns metadata rather than permanent downloadable video files, requires ~15-day deletion synchronization conflicting with reproducible archival, and prohibits transferring platform data to third-party AI pipelines.
- **Other Sources Evaluated:** USGS ComCat/DYFI (essential zero-auth event trigger and benchmark), Copernicus EMS Rapid Mapping API (open 24–72h overhead satellite grading maps; contextual rather than street-level MMI), Reddit Data API (Responsible Builder Policy + Reddit for Researchers restriction; keep legacy connector retired), YouTube Data API v3 (metadata-only; ToS strictly prohibits downloading video files), Telegram (Bot API cannot search arbitrary public channels; MTProto user-bot scraping carries abuse/privacy risks).

### 3.2 First-Source Recommendation
1. **Milestone 2.1 (First Adapter — \$0, Seismology-Native):** **EMSC SeismicPortal (`testimonies-ws` + EventID API)** paired with **USGS ComCat** event discovery.
2. **Milestone 2.2 (Immediate Companion — \$0):** **Bluesky (`app.bsky.feed.searchPosts`)** for open social-media photographs/captions, and/or **ReliefWeb API v2** (+ **MIMU** for Myanmar) for rapid post-event humanitarian damage PDFs/maps.
3. **Optional Phase IIb (Gated Commercial Pilot):** Strictly capped **X Pay-Per-Use** test (\$5–\$10, ~500–1,000 posts) only after the decoupled collection workflow is proven on \$0 sources and console/ToS compliance checks pass.

### 3.3 Critical `EvidenceBundle` & `temporal.py` Contract Finding
Inspection of `src/mmigram/core/models.py` (lines 58–83) and `src/mmigram/preprocess/temporal.py` (lines 141–210) showed that `extract_timestamp()` treats `EvidenceBundle.reported_timestamp` as a verified capture timestamp (`is_capture_time = True`). Passing social media post creation time into `reported_timestamp` would therefore misclassify recycled pre-earthquake photos posted after $T_0$ as `POST_EVENT`.

**Proposed minimal, 100% backward-compatible additions to `EvidenceBundle` (all optional, defaulting to `None`):**
- `published_timestamp: Optional[str] = None` (asymmetric check in `temporal.py`: `published < T0 - drift` => `CONTRADICTS_EVENT_TIME`; `published >= T0 - drift` without EXIF/explicit capture time => `UNKNOWN` with `is_capture_time = False`)
- `collected_timestamp: Optional[str] = None`
- `source_platform: Optional[str] = None`
- `source_record_id: Optional[str] = None`
- `source_language: Optional[str] = None`
- `location_text: Optional[str] = None` (kept strictly separate from numeric `user_latitude`/`user_longitude`)
- `license_or_terms: Optional[str] = None`

### 3.4 Minimal Collection Workflow & \$0 Pilot Proposal
- **Decoupled 3-step collection layer upstream of `MMIGramPipeline`:** (1) Thin bounded official-API adapter -> (2) immutable local store (`data/collections/<event_id>/<platform>/<run_id>/`, gitignored by default) with `collection_manifest.json`, `candidates.jsonl`, and `media/` -> (3) deterministic SHA-256/dHash deduplication (`DuplicateTracker`) + human triage shortlist before any explicitly budgeted handoff to `BatchRunner` / `MMIGramPipeline`.
- **Small \$0 Pilot Proposal:** Run bounded, read-only collections with **zero Gemini calls** on `us7000pn9s` (historical benchmark) plus 1 recent $M \ge 5.5$ land earthquake across EMSC SeismicPortal, ReliefWeb (up to 15 docs), MIMU (up to 10 docs), and Bluesky (up to 100 posts / 25 unique images) to measure empirical photo yield, duplicate rates, location clues, and EXIF survival.

---

## 4. Files Created / Modified
- **Created:** `docs/research/antigravity_sessions/session_2026_12_03_phase2_social_ingestion_feasibility.md` (this session archive)
- **Created (Conversation Artifact):** `phase2_social_ingestion_feasibility.md`
- **Modified in `src/`, `tests/`, `data/`, `pyproject.toml`:** None (`v0.3.0` completely preserved)
