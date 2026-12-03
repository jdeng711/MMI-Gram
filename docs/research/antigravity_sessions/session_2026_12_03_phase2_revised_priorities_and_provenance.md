# Antigravity Session Record: MMI-Gram Phase II Revised Social Media Priorities, Access Strategy, and Minimal Provenance Contract

## 1. Session Metadata
- **Date:** December 3, 2026
- **Researcher:** Jason Deng (Harvard EPS 55)
- **Collaborator:** Clara Yoon (USGS)
- **Development Branch:** `feature/phase2-social-ingestion` (branched from `main` at `7b795d9`; Phase I baseline tags `v0.3.0` at `a1d48fe` and `v0.3.1` at `f6d4bc8` preserved untouched)
- **Paid API Calls Executed:** `0` (\$0.00)
- **Platform Credits Purchased / Applications Submitted / Scraping Executed:** None
- **Offline Regression Suite:** `131 passed in 3.12s` (5 new Phase II provenance tests + 126 preserved Phase I tests)
- **Primary Strategy Deliverable:** `docs/research/phase2_revised_social_ingestion_strategy.md` (and conversation artifact `phase2_revised_social_ingestion_strategy.md`)

---

## 2. Exact Archived User Prompt

> Baseline update before proceeding:
>
> MMI-Gram v0.3.1 has been successfully released and tagged at commit `f6d4bc8ba19b3720c7b96e281aed974246ee6c2d`. The latest main commit is `7b795d9`, including the release session archive.
>
> Clara's November 9 Phase I requirements have been addressed separately, including optional Google Maps geocoding, PDF hyperlink extraction, event-independent USGS product retrieval, MMI versus Rrup plotting, and canonical ShakeMap export compatibility.
>
> Use v0.3.1 and the latest verified main branch as the Phase II development baseline.
>
> Create `feature/phase2-social-ingestion` from the updated main branch.
>
> Preserve and reuse the restored Phase I functionality. Do not repeat the Phase I requirements-alignment exercise or undertake further architectural refactoring.
>
> MMI-Gram Phase II: Revised Social Media Research Priorities and Access Strategy
> Thank you for the initial Phase II feasibility report.
> I would like to revise our priorities based on the scientific objectives of this research rather than primarily on ease of API access.
> Facebook is a particular priority for Clara. Personally, I also believe Instagram, X, and TikTok offer substantial potential for obtaining useful earthquake-related photographs and videos.
> Our four primary research platforms are:
> Facebook
> Instagram
> X (formerly Twitter)
> TikTok
> All four should receive serious investigation. Do not deprioritize a platform solely because its API is more difficult to access.
> EMSC, MIMU, and ReliefWeb should remain complementary scientific sources. Reddit, Bluesky, and other platforms are secondary priorities for now.
> 1. Research objectives
> The objective of Phase II is to discover and collect earthquake-related multimedia evidence that can be analyzed by the existing canonical MMI-Gram estimator.
> Different platforms offer different scientific opportunities:
> Facebook: Local communities, regional news organizations, eyewitness reports, and geographically distributed damage photographs, particularly in regions such as Myanmar.
> Instagram: Photographs, reels, captions, hashtags, and location-associated evidence of structural and nonstructural damage.
> X: Rapid eyewitness reporting, event-driven discovery, historical search, and photographs and videos published shortly after earthquakes.
> TikTok: Eyewitness videos that may capture active shaking, moving objects, falling contents, structural movement, and human reactions rather than exclusively post-earthquake damage.
> TikTok and other video sources are particularly valuable because they may provide evidence of lower and intermediate shaking intensities where substantial structural damage is absent.
> Our research priorities should be determined by the scientific usefulness of the evidence, not simply by API accessibility.
> 2. Facebook and Instagram research access
> Reinvestigate Facebook and Instagram using the latest official Meta Content Library and API documentation, including any December 2026 changes.
> Relevant sources:
> https://developers.facebook.com/documentation/meta-content-library
> https://developers.facebook.com/documentation/meta-content-library/get-access
> https://developers.facebook.com/documentation/meta-content-library/content-library
> https://developers.facebook.com/documentation/secure-research-environment
> Recent documentation reportedly indicates that approved researchers can download a restricted subset of public data through the Content Library web interface, although API data exports remain restricted. It also describes a separate multimedia download quota.
> Independently verify these capabilities rather than relying on the previous feasibility report or assuming all Meta research access is confined to a non-exportable cleanroom.
> Investigate:
> Academic access
> Current application procedures through Meta Research Tools Manager and CASD.
> Eligibility for a Harvard undergraduate researcher collaborating with a USGS scientist.
> Whether Clara or a Harvard faculty member should serve as the lead researcher.
> Institutional affiliation, research proposal, ethics, and IRB-related requirements.
> Application review times and associated costs.
> The reported transition from SOMAR VDE to Meta Secure Research Environment, including the scheduled December 30, 2026 closure of Meta Content Library API access through SOMAR.
> Search and discovery
> Historical search capabilities for the March 28, 2025 Myanmar earthquake.
> Near-real-time earthquake content discovery.
> Keyword, hashtag, language, geographic, and temporal filtering.
> Coverage of public Burmese-language Pages, Groups, profiles, and regional news organizations.
> Availability of Instagram captions, hashtags, location tags, photographs, reels, and other multimedia.
> Multimedia access and permitted use
> The precise downloadable Facebook and Instagram data subsets.
> Whether downloads contain actual image/video files, media URLs, thumbnails, or metadata only.
> Applicable download quotas.
> Differences between Content Library UI downloads and API access.
> Whether downloaded multimedia may be stored locally.
> Whether non-training inference using Google AI Studio or Vertex AI Gemini is permitted.
> Applicable retention, deletion, privacy, and redistribution requirements.
> Whether approved research partnerships or explicit permissions could support the intended workflow.
> Distinguish clearly between what can be discovered, viewed, downloaded, stored, and submitted to Gemini.
> Do not assume that publicly visible material is automatically authorized for automated collection or external AI processing.
> Prepare a practical Meta academic-access application checklist and draft research-use description for discussion with Clara.
> 3. X research access and automated collection
> Investigate X as a potential first automated commercial-platform collection pilot while academic access applications for Meta and TikTok proceed in parallel.
> The latest official X documentation reportedly confirms that full-archive search is available to pay-per-use customers. Independently verify current availability, pricing, and account-specific restrictions.
> Relevant documentation:
> https://docs.x.com/x-api/posts/search/introduction
> https://docs.x.com/x-api/getting-started/pricing
> https://docs.x.com/developer-terms/policy
> https://console.x.com/
> Investigate:
> Developer account registration and application requirements.
> Recent-search and full-archive search access.
> Current pay-per-use pricing and any free-credit incentives.
> Account-level spending controls and rate limits.
> Media retrieval through official API expansions.
> Photograph and video availability.
> Historical earthquake content discovery.
> Multilingual keyword queries.
> Image and video filtering.
> Geographic metadata availability and limitations.
> Publication-time filtering.
> Retention and deletion compliance.
> Whether non-training external Gemini inference is permitted under the applicable developer agreement.
> Develop a proposed small collection pilot using:
> The March 28, 2025 Myanmar earthquake (us7000pn9s).
> One recent earthquake selected at the time of pilot execution.
> Prepare realistic English and local-language search queries, including Burmese queries for Myanmar.
> Estimate collection costs for:
> 100 posts
> 500 posts
> 1,000 posts
> 5,000 posts
> Distinguish post-read costs from media retrieval, other API resource charges, and subsequent Gemini inference costs.
> Do not purchase credits or execute paid requests yet.
> 4. TikTok research access and video evidence
> Treat TikTok as a primary research target alongside Facebook, Instagram, and X.
> Do not indefinitely defer TikTok solely because its standard Research API may provide metadata rather than downloadable video files.
> Relevant documentation:
> https://developers.tiktok.com/products/research-api/
> https://developers.tiktok.com/doc/research-api-get-started
> https://developers.tiktok.com/
> Investigate:
> Academic access
> Official Research API access and eligibility.
> Application procedures for a Harvard undergraduate researcher collaborating with a USGS scientist.
> Institutional affiliation and principal investigator requirements.
> Research proposal, ethics, and IRB-related requirements.
> Review times, rate limits, and costs.
> Whether Clara or a Harvard faculty member should lead the application.
> Search and discovery
> Historical and recent earthquake video discovery.
> Keyword and hashtag search.
> Language, geographic, and temporal filtering.
> Availability of regional and local-language earthquake content.
> Historical coverage of the 2025 Myanmar earthquake.
> Near-real-time discovery capabilities and indexing delays.
> Video access and permitted use
> Availability of actual video files, thumbnails, captions, transcripts, and metadata.
> Whether official endpoints provide playable or downloadable video URLs.
> Whether approved research partnerships or explicit permissions provide access to video evidence beyond standard API metadata.
> Permitted local storage and retention.
> Deletion and synchronization requirements.
> Whether non-training inference through an external Gemini API is allowed.
> Any restrictions on processing, redistribution, or publishing derived research results.
> Investigate officially permitted alternative research-access arrangements where standard APIs are insufficient.
> Do not circumvent access restrictions, automate unauthorized scraping, or assume that third-party download tools are permitted.
> Scientific video-analysis opportunities
> Assess how TikTok video evidence could contribute to MMI estimation through:
> Active ground shaking.
> Swinging suspended objects.
> Movement or overturning of furniture.
> Falling shelf contents.
> Structural oscillation and failure.
> Human reactions to shaking.
> CCTV and stationary-camera footage.
> Nonstructural damage.
> Also identify confounding factors, including handheld camera movement, editing, replay speed, stabilization, unrelated motion, recycled footage, and uncertain observation locations.
> Evaluate integration with MMI-Gram's existing video input capability, which has not yet been live-benchmarked.
> Investigate expected Gemini video processing costs, duration limits, frame sampling, audio interpretation, and relevant model capabilities.
> Propose a small video collection and inference pilot, subject to separate authorization.
> Do not create a separate video MMI estimator or redesign the canonical workflow.
> 5. Complementary scientific sources
> Retain the following sources as complementary components of the research.
> EMSC / LastQuake
> Investigate event-linked testimonies and eyewitness photographs.
> Verify whether public endpoints include photo binaries or URLs.
> Investigate direct scientific collaboration if photographs require additional access.
> Evaluate how EMSC observations could support comparison and independent scientific assessment.
> MIMU
> Investigate the availability of Myanmar earthquake-related damage reports, maps, photographs, and geospatial information.
> Preserve distinctions between directly observed damage, modeled hazards, and aggregated humanitarian assessments.
> ReliefWeb
> Investigate rapid post-earthquake humanitarian reports, reconnaissance materials, photographs, and relevant PDF documents.
> Verify individual source licensing and permitted research use.
> Reddit and Bluesky remain secondary priorities.
> Do not implement a Bluesky connector simply because its API is easier to access. Our principal research targets remain Facebook, Instagram, X, and TikTok.
> 6. Event-based discovery strategy
> Develop a common, lightweight discovery strategy that can be adapted to the four primary platforms.
> Start from authoritative earthquake event metadata, including:
> USGS event ID.
> Origin time in UTC.
> Epicenter.
> Magnitude.
> Rupture geometry, when available.
> Affected geographic regions.
> Relevant local languages and place names.
> Develop search profiles using:
> Earthquake-related terminology.
> Local-language equivalents.
> City, township, and regional names.
> Relevant hashtags.
> Optional damage-related keywords.
> Platform-supported multimedia filters.
> Avoid restricting discovery exclusively to dramatic structural damage. Lower-intensity shaking and nonstructural observations are also scientifically valuable.
> Consider distinct post-event collection windows:
> Immediate shaking and eyewitness reports.
> Early daylight damage reconnaissance.
> Subsequent field reports and assessments.
> Treat publication time, location tags, captions, and other social media metadata as evidence with uncertainty, not independently verified observation facts.
> 7. Minimal provenance contract
> I approve the seven proposed optional additions to the existing EvidenceBundle:
> published_timestamp
> collected_timestamp
> source_platform
> source_record_id
> source_language
> location_text
> license_or_terms
> I also approve correcting the distinction between publication time and observation/capture time.
> A photograph or video published after an earthquake may have been captured before that earthquake.
> Requirements:
> Do not populate observation/capture timestamps directly from social media publication timestamps.
> Preserve explicitly reported capture times separately from metadata-derived capture times.
> Post-event publication without independent capture information must not establish post-event capture.
> Reliable pre-event publication of the same evidence should be treated as contradictory to attribution to that earthquake, subject to timestamp and record-version uncertainty.
> Preserve unknown values rather than inventing timestamps or coordinates.
> Retain location text separately from verified numeric coordinates.
> Record platform-specific licensing and data-handling restrictions.
> Preserve backward compatibility where possible.
> Include scientifically relevant new context in checkpoint compatibility and inference provenance.
> Version the inference prompt appropriately if supplied context or instructions change its behavior.
> Implement these changes minimally, using the existing canonical architecture.
> Do not introduce additional screening gates, scoring systems, agents, or verification frameworks.
> Add focused offline regression tests for publication-versus-capture timestamp behavior and provenance preservation.
> 8. Collection and inference architecture
> Keep discovery, collection, and inference separate.
> The intended workflow is:
> Platform-specific discovery.
> Authorized retrieval of relevant media and metadata.
> Normalization into the existing EvidenceBundle contract.
> Local collection manifest and basic deduplication.
> Researcher selection or explicitly authorized batch inference.
> Existing canonical MMI-Gram estimator.
> Candidate macroseismic observations.
> Collection must not automatically trigger paid Gemini inference.
> Do not create independent estimators for Facebook, Instagram, X, or TikTok.
> Platform-specific adapters should handle only the differences genuinely required by their source.
> Avoid prematurely developing a complicated universal connector framework.
> Third-party social media media files, personal metadata, API credentials, and restricted research datasets must not be accidentally committed to the public repository.
> Respect platform-specific retention and deletion requirements. Do not apply the historical research artifact immutability policy in a manner that conflicts with legitimate content deletion obligations.
> 9. Development branch and documentation
> Create a new development branch:
> feature/phase2-social-ingestion
> Preserve main and the v0.3.0 release as the established Phase I baseline.
> Commit the original feasibility report and session archive to the new branch, followed by the revised feasibility findings and minimal provenance changes.
> Archive this exact prompt and your actual responses using the existing research session documentation protocol.
> Update README and SKILL.md only where necessary to reflect actual supported behavior.
> Do not describe planned platform connectors as already implemented.
> 10. Deliverables
> Provide:
> A revised comparative feasibility matrix treating Facebook, Instagram, X, and TikTok as the four primary platforms.
> A clear distinction between scientific value and engineering accessibility.
> Updated academic-access strategies for Meta and TikTok.
> Draft research-use descriptions suitable for academic access applications.
> Application checklists and identification of requirements involving me, Clara, or a Harvard faculty member.
> An X developer-access checklist, realistic historical earthquake queries, and estimated collection costs.
> A TikTok video-evidence research strategy and proposed small pilot.
> A shared event-based discovery strategy covering all four platforms.
> Minimal EvidenceBundle provenance implementation and offline regression tests.
> Explicit platform-specific findings concerning discovery, media access, local retention, deletion, external AI inference, and research publication.
> A proposed bounded collection pilot for each platform, subject to separate authorization.
> Recommended next steps and decisions requiring my or Clara's involvement.
> Official documentation citations, access dates, and clear distinctions between verified capabilities and unresolved assumptions.
> For every significant access restriction, identify the exact applicable documentation or policy rather than relying on generalized claims.
> Where standard platform APIs are insufficient, investigate permitted academic partnerships, institutional research access, direct permissions, and researcher-curated evidence collection.
> 11. Implementation boundaries
> At this stage, do not:
> Make paid API requests or purchase platform credits.
> Execute live Gemini inference.
> Initiate unauthorized scraping or circumvent platform restrictions.
> Submit academic access applications without my approval.
> Begin large-scale automated collection.
> Implement broad platform-specific connector infrastructure before access feasibility is established.
> Redesign the canonical MMI-Gram estimator.
> Reintroduce unnecessary screening gates or verification frameworks.
> Modify historical Myanmar, ShakeMap, presentation, or smoke-test artifacts.
> Merge into main.
> The objective is to establish practical and scientifically valuable access strategies for Facebook, Instagram, X, and TikTok while preparing the minimum necessary engineering foundation for subsequent ingestion.
> We should pursue academic access to Meta and TikTok in parallel with investigating X's developer API, rather than waiting for one platform's approval before researching another.
> Ultimately, I want MMI-Gram to obtain useful earthquake evidence from the platforms most relevant to our research, not simply the platforms with the easiest APIs.

---

## 3. Summary of Actions, Research Findings & Engineering Verification

1. **Branching & Commit History (`feature/phase2-social-ingestion`):**
   - Branched cleanly from `main` (`7b795d9`, with `v0.3.1` at `f6d4bc8` and `v0.3.0` at `a1d48fe` untouched).
   - Commit 1 (`a1539b5`): Archived original feasibility report (`docs/research/phase2_initial_feasibility_report.md`) and initial session record (`docs/research/antigravity_sessions/session_2026_12_03_phase2_social_ingestion_feasibility.md`).
   - Commit 2: Added revised primary-platform research strategy (`docs/research/phase2_revised_social_ingestion_strategy.md`) and this session archive (`docs/research/antigravity_sessions/session_2026_12_03_phase2_revised_priorities_and_provenance.md`).
   - Commit 3: Implemented minimal backward-compatible `EvidenceBundle` provenance contract, publication-vs-capture timestamp semantics, `PROMPT_VERSION="canonical_v1.1"`, checkpoint context fingerprinting, `.gitignore` collection exclusions (`data/collections/`, `data/geocoding_cache.json`), minimal `README.md`/`SKILL.md` updates, and 5 focused offline regression tests (`tests/test_phase2_provenance.py`).
2. **Core Research Outcomes (Detailed in `docs/research/phase2_revised_social_ingestion_strategy.md`):**
   - **Facebook & Instagram (Meta):** Verified post-Dec 8, 2025 Meta Research Tools Manager intake, CASD vetting, Meta SRE (\$0 compute vs. SOMAR VDE ~\$371/month), undergraduate PI ineligibility (recommend Harvard faculty PI + Jason + Clara), UI-vs-API download boundaries, and exact portal verification items (Dec 30, 2026 SOMAR notice, exact UI multimedia download quota, ISA external Gemini inference rules). Produced practical application checklist and draft research-use description.
   - **X (Pay-Per-Use):** Verified `GET /2/tweets/search/all` (full archive back to March 2006) available on Pay-Per-Use at \$0.005/post read (3M/mo cap, 1 req/sec), pre-sizing via `/2/tweets/counts/all` (\$0.01/call), media URL & video `variants` via `attachments.media_keys`, and itemized 100 / 500 / 1,000 / 5,000 post + selective Gemini 3.8 Flash cost estimates alongside realistic English & Burmese Myanmar queries.
   - **TikTok (Research API + Video Science):** Verified `POST /v2/research/video/query/` (`research.data.basic`, 30-day max window, ~1,000 req/day, PI + up to ~9 collaborators, `voice_to_text` + metadata, no bulk `.mp4` download, ~15-day deletion refresh), drafted application checklist + research-use description, documented MMI III–IX video cues & confounders, and modeled Gemini 3.8 Flash video inference (~295 tokens/sec -> ~\$0.011/15s, ~\$0.015/30s, ~\$0.022/60s -> ~\$0.15–\$0.25 for a 10-clip authorized pilot).
   - **Complementary Sources:** Documented EMSC/LastQuake, MIMU (strictly separating observed damage vs. modeled hazard vs. humanitarian aggregates), and ReliefWeb per-source licensing; kept Reddit and Bluesky deferred as secondary.
3. **Offline Verification:**
   - Full test suite: **`131 passed in 3.12s`** (0 failures, 0 errors, 0 live calls).
   - Historical artifacts check: `git diff --stat main -- data/ presentation_assets/` -> empty (0 files modified).
