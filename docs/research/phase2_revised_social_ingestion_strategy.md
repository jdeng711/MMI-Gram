# MMI-Gram Phase II: Revised Social Media Research Priorities and Access Strategy

**Phase I Baseline:** MMI-Gram `v0.3.1` (`f6d4bc8ba19b3720c7b96e281aed974246ee6c2d` on `main`; latest `main` `7b795d9`)  
**Development Branch:** `feature/phase2-social-ingestion`  
**Verification Access Date:** December 3, 2026  
**Execution Scope:** Feasibility research, access strategy, application drafting, and minimal backward-compatible `EvidenceBundle` provenance implementation only (zero paid API calls, zero credit purchases, zero live Gemini inference, zero scraping, zero platform connectors implemented).

> [!IMPORTANT]
> **Verification Discipline:** All platform capabilities below distinguish **[Verified — Dec 3, 2026]** (directly corroborated via official documentation and indexed policy references) from **[Requires Direct Portal Confirmation]** (items requiring sign-in to Meta Research Tools Manager, X Developer Console, or TikTok Research Portal to verify exact account-level quotas, dates, or legal clauses before execution). Publicly visible content is never assumed to authorize automated downloading, archival, redistribution, or external AI processing.

---

## 1. Revised Comparative Feasibility Matrix: Scientific Value vs. Engineering Accessibility

Research priorities are driven by **scientific macroseismic usefulness**, separating **scientific value** from **engineering/API accessibility**.

### 1.1 Primary Research Platforms (Tier 1) & Complementary Scientific Sources

| Platform / Source | Priority Role | Scientific Value for MMI-Gram | Engineering & Access Difficulty | Official Access Path & Current Status | Primary Evidence & MMI Range Strength | Key Operational / Policy Constraints |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Facebook** | **Primary (Clara's Top Priority)** | **Very High** — Dominant public community, regional newsroom, and local-language damage-photo network in developing regions (especially Myanmar). | **High** — Institutional vetting + cleanroom/UI download rules. | **[Verified]** **Meta Content Library & API** via **Meta Research Tools Manager** (post-Dec 8, 2025 direct portal intake; CASD vetting in EU; Meta SRE / SOMAR VDE for API). | Community & newsroom damage photos, Burmese-language captions, township/city location clues (**MMI V–IX**). | Undergrads cannot be Lead PI; API confined to cleanroom (no raw bulk export or outbound Gemini calls); UI downloads restricted to approved accounts/public subsets & quotas; regional state exclusions (e.g., IL/TX). |
| **Instagram** | **Primary** | **High** — Geotagged/location-tagged photographs, carousels, and Reels showing both structural and nonstructural damage in urban areas. | **High** — Same Meta Content Library & API governance as Facebook. | **[Verified]** **Meta Content Library & API** (covers Facebook, Instagram, and Threads under one approved research program). | High-res exterior/interior photos, Reels, hashtags, place tags (**MMI IV–IX**). | Same Meta UI-vs-API download and cleanroom constraints as Facebook; EXIF stripped on upload; private accounts excluded. |
| **X (formerly Twitter)** | **Primary (Fastest Automated Pilot Track)** | **High** — Rapid eyewitness reporting, global seismology/OSINT signal, historical full-archive coverage back to 2006 (includes March 28, 2025 Myanmar). | **Low–Medium** — Self-serve commercial Pay-Per-Use credits; no academic free track. | **[Verified]** **X API v2 Pay-Per-Use** (`console.x.com`): `/2/tweets/search/recent` + **Full-Archive `/2/tweets/search/all`** at **\$0.005/post read** (3M reads/mo cap). | Rapid photos, short videos (`media.fields=variants`), multilingual text, immediate post-$T_0$ timelines (**MMI IV–IX**). | No free Academic tier; strict ~24h deletion compliance; no bulk raw redistribution; ban on LLM training/fine-tuning (confirm non-training external Gemini inference clause in Developer Agreement before bulk run). |
| **TikTok** | **Primary (Key Video & Low/Mid-MMI Target)** | **Very High (Unique Video Niche)** — Eyewitness shaking videos capturing active motion, swinging lamps, falling objects, CCTV, and human reactions where structural damage is absent. | **High** — PI-led academic review (~3–4 weeks) + metadata-only standard API. | **[Verified]** **TikTok Research API** (`POST /v2/research/video/query/`, `research.data.basic`, \$0 fee for accredited US/EEA/UK/CH universities/non-profits). | Short-form videos, `voice_to_text` transcripts, captions, hashtags, regional codes (**MMI III–VIII**, uniquely strong for **MMI III–VI**). | Standard API returns metadata & transcripts, **not** bulk downloadable `.mp4` files; ~15-day deletion refresh mandate; non-commercial & AI/redistribution restrictions; requires permitted video access pathway beyond raw API metadata. |
| **EMSC / LastQuake** | **Complementary Scientific** | **High (Benchmark & Eyewitness Anchor)** — Seismology-native felt reports, event-linked coordinates, comments, and LastQuake user photos. | **Low** — Open REST/WebSocket (`seismicportal.eu`), CC BY 4.0, \$0. | **[Verified]** `testimonies-ws` + FDSN Event + EventID API (no auth); direct EMSC collaboration if high-res photos require partner access. | Felt intensities, geotagged testimonies, comments, eyewitness photos (**MMI II–VIII**). | Public `testimonies-ws` ZIP photo inclusion requires live endpoint verification; photo volume varies strongly by region. |
| **MIMU (`themimu.info`)** | **Complementary Scientific (Myanmar)** | **High (Myanmar Contextual & Field Products)** — Township baselines, emergency dashboards, maps, and rapid damage reports. | **Low** — Free personal Bearer API key (`/api/v1`), attribution terms. | **[Verified]** MIMU Data Portal REST API (`data.themimu.info/api/v1`). | Maps, PDFs, township geospatial layers, humanitarian assessments. | Single-country (Myanmar) scope; must strictly separate direct damage observations from modeled hazard maps and aggregated humanitarian tables. |
| **ReliefWeb (UN OCHA)** | **Complementary Scientific (Global)** | **High (Rapid Global PDFs/Maps)** — Situation reports and damage maps published hours to days after major earthquakes globally. | **Low** — Free `appname` registration (`api.reliefweb.int/v2`), 1k req/day. | **[Verified]** ReliefWeb API v2 (`/v2/reports`, `/v2/disasters`, PDF `download_url`). | Humanitarian & field assessment PDFs, maps, infographics (**MMI V–IX**). | Individual PDFs carry original publisher licenses/attribution requirements; fewer raw street-level photos than social platforms. |
| **Reddit / Bluesky** | **Secondary (Deferred)** | **Low–Medium** — Useful auxiliary signal in Western/Japanese markets, weak in Myanmar/Global South. | Low (Bluesky) / High (Reddit RFR). | Bluesky open XRPC; Reddit requires formal **Reddit for Researchers (RFR)** approval. | Auxiliary eyewitness photos/discussions. | Explicitly deprioritized; do **not** implement a Bluesky connector merely for API ease. |

### 1.2 Permitted Action Matrix Across the Four Primary Platforms

| Platform | Discover & Search | View Media in Portal / App | Download Media Bytes Locally | Local Retention & Deletion Rule | Submit to External Non-Training Gemini API | Publish Derived Research Results |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Facebook (Meta Content Library)** | **[Verified]** Yes (UI & API; public Pages, public Groups, public profiles). | **[Verified]** Yes (photos, videos, Reels viewable in Content Library UI & SRE). | **[Verified / Nuanced]** **API (SRE/VDE):** Raw bulk media export **prohibited**. **Web UI:** Restricted public-data subset/CSV download permitted *only* with explicit download approval & ISA (account thresholds + IL/TX exclusions apply). **[Requires Portal Confirmation]** Exact UI multimedia download quota & whether raw image files vs. metadata/URLs are included. | **[Verified]** Governed by Meta Research Tools Terms & Information Sharing Agreement (ISA); strict project-scope & security controls. | **[Verified — API/SRE]:** Outbound calls to external commercial APIs blocked inside SRE (approved models such as Hugging Face may run *inside* SRE). **[Requires Portal Confirmation — UI]:** Whether UI-downloaded subset items may be processed via external non-training Gemini API under ISA. | **[Verified]** Yes — aggregate tables, charts, statistics, and disclosure-reviewed outputs (no raw personal data or media redistribution). |
| **Instagram (Meta Content Library)** | **[Verified]** Yes (UI & API; public creator/business/public accounts, captions, hashtags, Reels). | **[Verified]** Yes (images, carousels, Reels viewable in UI & SRE). | Same UI vs. API distinction as Facebook above. | Same Meta Research Tools Terms & ISA governance. | Same SRE isolation & UI ISA verification requirement as Facebook. | **[Verified]** Yes — aggregate/disclosure-reviewed scientific results only. |
| **X (API v2 Pay-Per-Use)** | **[Verified]** Yes (`search/recent` 7d + `search/all` back to 2006 at \$0.005/post read). | **[Verified]** Yes via returned `media.url` / `preview_image_url` / video `variants`. | **[Verified]** Official API returns downloadable CDN URLs for attached photos and MP4 video `variants` (`expansions=attachments.media_keys`). | **[Verified]** Strict deletion/modification sync (~24h window); delete cached content on termination; no raw bulk redistribution (share dehydrated post IDs only). | **[Verified — Ban on Training]:** Training/fine-tuning AI/LLMs strictly prohibited. **[Requires Legal/ToS Confirmation]:** Confirm non-training inference via third-party paid Gemini API (zero-data-retention) under `docs.x.com/developer-terms/policy`. | **[Verified]** Yes — derived scientific metrics (MMI estimates, aggregate curves, dehydrated post IDs per Developer Policy). |
| **TikTok (Research API)** | **[Verified]** Yes (`POST /v2/research/video/query/`, 30-day windows, historical & recent with indexing lag). | **[Verified]** Video IDs + `username` identify public videos viewable in browser/app; API itself is metadata + `voice_to_text`. | **[Verified]** Standard Research API does **not** return bulk downloadable `.mp4` files. Unauthorized downloaders/scraping violate ToS. Accessing raw `.mp4` requires official research partnership/exception or explicit creator/newsroom permission. | **[Verified]** Strict periodic refresh & deletion of removed/private videos (~15-day compliance cycle); secure storage required. | **[Verified — Restricted]:** Standard Research Tools ToS restricts transferring platform datasets to third-party commercial AI pipelines; requires explicit permission or curated creator-licensed pilot for Gemini video inference. | **[Verified]** Yes — aggregated/derived academic findings and statistical tables complying with non-commercial Terms & privacy rules. |

---

## 2. Facebook and Instagram: Updated Meta Content Library Access Strategy

### 2.1 Independently Verified December 2026 Governance & Environment Updates
1. **Application Intake Transition:** **[Verified]** Effective **December 8, 2025**, Meta transitioned new Content Library & API applications directly into **Meta Research Tools Manager** (`developers.facebook.com/documentation/meta-content-library/get-access`), rather than initiating new applications exclusively through SOMAR/ICPSR. Independent proposal vetting continues via institutional partners such as **CASD** (*Centre d'Accès Sécurisé aux Données*, primarily EU/international frameworks) and Meta's independent review channels.
2. **SOMAR VDE vs. Meta Secure Research Environment (SRE):**
   - **[Verified]** SOMAR (ICPSR / University of Michigan) introduced recurring Virtual Data Enclave (VDE) user fees (reported at ~\$371/month plus onboarding), whereas **Meta's native Secure Research Environment (SRE)** runs Jupyter on Amazon WorkSpaces at **\$0 compute cost** to approved researchers.
   - **[Requires Direct Portal Confirmation]** Regarding the reported **December 30, 2026** closure of Meta Content Library API access via SOMAR: public web search did not surface the verbatim December 30, 2026 closure notice text; however, because new applications already route through Meta Research Tools Manager and Meta SRE avoids SOMAR's \$371/month VDE charge, **applying directly through Meta Research Tools Manager for Meta Content Library UI + Meta SRE is strictly preferable regardless of SOMAR's exact sunset date**. Confirm the exact cutover notice inside the live portal upon account creation.
3. **Web UI Downloads & Multimedia Quotas vs. API Cleanroom:**
   - **[Verified]** General search access to Content Library UI does **not** automatically grant download rights; researchers must request download approval during vetting and execute Meta's *Research Tools Terms and Conditions* and *Information Sharing Agreement (ISA)*.
   - **[Verified]** Approved UI exports are constrained to eligible public subsets (such as widely-known accounts/Pages meeting follower thresholds), exclude multimedia from certain US states (e.g., Illinois and Texas), and count against rolling 7-day researcher query budgets (60 sync queries/min; ~500,000 records/7-day rolling cap; separate tight weekly multimedia query allowances).
   - **[Requires Direct Portal Confirmation]** Verify directly inside `developers.facebook.com/documentation/meta-content-library/content-library` after login: (a) the exact current **multimedia download quota**, (b) whether UI multimedia downloads supply actual image/video binaries versus URLs/thumbnails/CSV metadata, and (c) whether the ISA explicitly allows or prohibits submitting UI-downloaded public photos to a zero-retention external AI API (Google AI Studio / Vertex AI Gemini) for non-training scientific inference.
   - **[Verified — Cleanroom Alternative Inside SRE]:** Meta SRE supports loading approved open-weights ML/vision models (e.g., via Hugging Face integration inside SRE) for internal visual screening/triage, while blocking raw bulk exfiltration. Note that running a separate VLM inside SRE would not replace MMI-Gram's canonical Gemini estimator, so **UI discovery + permitted download/curated permission verification** is the primary path to evaluate first for Gemini compatibility.

### 2.2 Eligibility & Lead Researcher Structure (Harvard + USGS)
- **[Verified]** **Undergraduate students are NOT eligible** to serve as Lead Researcher (PI) on Meta Content Library applications (exception applies only to EU DSA systemic-risk projects).
- **[Verified]** Eligible institutions are accredited, not-for-profit degree-granting universities (**Harvard University qualifies**) and qualified not-for-profit scientific/public-interest research institutions. Standard government agencies may face additional vetting friction as Lead Institution compared to a research university.
- **Recommended Governance Structure:**
  - **Lead Researcher (Principal Investigator):** A **Harvard University faculty member** (e.g., EPS 55 / Department of Earth and Planetary Sciences faculty advisor).
  - **Named Collaborators:** **Jason Deng** (Harvard undergraduate researcher, institutional `@college.harvard.edu` affiliation) and **Clara Yoon** (USGS Research Geophysicist; verify during portal setup whether USGS qualifies as a collaborating research entity or if Clara should be listed under an institutional collaborator/adjunct affiliation).

### 2.3 Search & Discovery Capabilities (Myanmar 2025 & Near-Real-Time)
- **[Verified]** Historical search covers public Facebook Pages, public Groups, public profiles, and public Instagram accounts/Reels—including the **March 28, 2025 M7.7 Myanmar earthquake** (`us7000pn9s`)—with keyword, hashtag, language (including Burmese script), date-range, and Page/account filters, plus near-real-time monitoring of newly published public posts.
- **[Requires Portal Confirmation]** Verify exact Content Library coverage of regional Burmese-language newsrooms (e.g., *Myanmar Now*, *Mizzima*, *DVB*, *Eleven Media*, *Irrawaddy*, local Mandalay/Sagaing community Pages) and exact Instagram place-tag search granularity once UI access is granted.

### 2.4 Meta Academic-Access Application Checklist

| Step | Action Item | Owner | Status / Notes |
| :--- | :--- | :--- | :--- |
| 1 | Confirm Harvard EPS faculty sponsor willing to serve as **Lead Researcher (PI)** and sign institutional data-use commitments. | **Jason + Harvard Faculty** | Required; undergrads cannot be PI. |
| 2 | Confirm Clara Yoon's collaborator affiliation listing (USGS institutional email vs. academic/research partner entry in Research Tools Manager). | **Clara + Jason** | Check portal collaborator rules before submission. |
| 3 | Submit Harvard IRB / Committee on the Use of Human Subjects (CUHS) determination request (public post-disaster structural damage imagery; non-interventional; no PII publication or user profiling). | **Jason + Harvard Faculty** | Obtain formal "Exempt / Not Human Subjects Research" letter or IRB approval number. |
| 4 | Log in to **Meta Research Tools Manager** (`developers.facebook.com/documentation/meta-content-library/get-access`) to confirm exact Dec 2026 UI multimedia download quota, SRE onboarding rules, and ISA language on non-training external inference. | **Harvard Faculty + Jason** | Zero-cost verification step before submitting. |
| 5 | Finalize 1–2 page research proposal, data security/storage plan, and explicit request for **Content Library UI + UI Download Permissions + Meta SRE API access**. | **Jason + Clara + Faculty** | Use Draft Research-Use Description in Section 2.5 below. |
| 6 | Obtain Harvard institutional signatory approval for Meta Research Tools Terms & Information Sharing Agreement (ISA) (via Harvard Office for Sponsored Programs / Legal as required). | **Harvard Faculty / OSP** | Institutional review can take 2–6+ weeks; start in parallel with X pilot. |
| 7 | Track vetting review (typical ~3–8 weeks; \$0 Meta fee; avoid paid SOMAR VDE unless required). | **All** | Do not initiate automated collection prior to written approval. |

### 2.5 Draft Research-Use Description (Meta Content Library — For Discussion with Clara & Faculty Sponsor)

> **Project Title:** Evaluating Rapid Macroseismic Intensity Estimation from Public Post-Earthquake Visual Media to Support Seismic Hazard Mapping  
> **Lead Institution:** Department of Earth and Planetary Sciences, Harvard University (in scientific collaboration with the U.S. Geological Survey)  
> **Public-Interest Research Objective:** Following major earthquakes—particularly in regions with sparse seismic instrumentation and limited "Did You Feel It?" (DYFI) participation, such as the March 28, 2025 Mw 7.7 Mandalay, Myanmar earthquake—timely spatial observations of physical shaking intensity (Modified Mercalli Intensity, MMI) are critical for post-earthquake situational awareness and hazard modeling (e.g., USGS ShakeMap). Public posts from regional news organizations, civil-defense pages, and community groups on Facebook and Instagram often contain the earliest geographically distributed photographic and video observations of structural and nonstructural earthquake effects.  
> **Methodology & Safeguards:** This non-commercial academic study will use the Meta Content Library (and Meta Secure Research Environment) to search and evaluate public posts, captions, and visual damage evidence published in the immediate aftermath of significant earthquakes (starting with the March 28, 2025 Myanmar earthquake and selected recent M >= 6.0 earthquakes). Specifically, we will measure (1) temporal latency and geographic coverage of public visual earthquake reports relative to existing USGS DYFI and engineering reconnaissance (StEER) baselines, (2) prevalence of duplicate, recycled, or location-ambiguous posts, and (3) scientific consistency of human-reviewed macroseismic intensity assessments derived from physical building and nonstructural cues against finite-fault rupture distance ($R_{\text{rup}}$) and ShakeMap attenuation models.  
> **Privacy, Security & Non-Redistribution:** No private accounts, personal profiles of non-public individuals, or user profiling will be conducted. No raw media files, usernames, or personally identifiable information will be redistributed, published, or used to train or fine-tune any AI/ML model. All research outputs will consist strictly of aggregated scientific tables, intensity-vs-distance plots, methodological validation statistics, and anonymized site-level macroseismic evaluations compliant with Meta's Research Tools Terms, Information Sharing Agreement, and Harvard IRB oversight.

---

## 3. X (formerly Twitter): Developer Access, Queries & Cost Model

X is the strongest candidate for our **first bounded commercial-API collection pilot** while Meta and TikTok academic applications undergo review in parallel.

### 3.1 Independently Verified Capabilities & Policy Constraints (`2026-12-03`)
- **[Verified] Pay-Per-Use Model & Full-Archive Search:** Self-serve accounts use prepaid credits via `console.x.com` with no monthly subscription fee. Both **Recent Search (`GET /2/tweets/search/recent`, 7-day window)** and **Full-Archive Search (`GET /2/tweets/search/all`, back to March 2006)** are available to Pay-Per-Use accounts at **\$0.005 per post read** (hard self-serve cap of **3 million post reads/month**; `search/all` rate limit of **1 request/second** plus 15-minute window caps).
- **[Verified] Pre-Flight Sizing Endpoint & Spending Controls:** `GET /2/tweets/counts/all` costs **\$0.010 per request** (and `/counts/recent` **\$0.005/request**) and returns matching post counts *without* pulling or paying for post reads! Always run `counts/all` first to verify volume before pulling posts, and configure a **hard account spending cap** in `console.x.com`. Introductory starter credits or first-recharge matching incentives may be offered when adding a payment method (**[Requires Console Confirmation]** exact current offer).
- **[Verified] Media Retrieval via Official API Expansions:** Passing `expansions=attachments.media_keys` with `media.fields=url,preview_image_url,type,variants,duration_ms,width,height,alt_text` returns direct HTTPS URLs for photographs (`url`) and MP4 streaming bitrates (`variants`) for videos.
  - **Billing Nuance:** Post reads are **\$0.005/post**; requesting `expansions=author_id` incurs **\$0.010/user read** (avoid expanding author profiles unless genuinely required!); media-metadata endpoint calls carry fractional charges (\$0.005) — **[Requires Console Confirmation]** verify in the live X Developer Console billing breakdown whether `attachments.media_keys` inline expansion adds per-media charges beyond the \$0.005 post read, and verify whether `place_country:` / `bounding_box:` geo operators are enabled on Pay-Per-Use (note: <1–2% of posts carry exact GPS coordinates regardless, so place-name keywords remain essential).
- **[Verified] Retention, Deletion & AI Policy:**
  - **Deletion compliance:** Developers must honor user deletions/modifications (~24-hour sync window) and delete cached X content upon agreement termination; bulk redistribution of raw posts/media is prohibited (only dehydrated Tweet IDs may be shared per Developer Policy).
  - **AI/LLM Clause:** The X Developer Agreement strictly prohibits using X API/Content to **train or fine-tune** foundation models or LLMs. **[Requires Legal/ToS Confirmation]** Before executing paid Gemini inference on downloaded X images/videos, review the verbatim text of `docs.x.com/developer-terms/policy` and the Developer Agreement in `console.x.com` to confirm that sending transient X media to a paid, zero-training Google AI Studio / Vertex AI Gemini endpoint solely for non-training scientific inference is compliant.

### 3.2 X Developer-Access Checklist
1. Register/sign in at `console.x.com` under a dedicated research app (non-posting, read-only OAuth 2.0 App-Only Bearer Token; never store keys in Git).
2. Review and record the exact effective date and clauses of the **X Developer Agreement & Developer Policy** (`docs.x.com/developer-terms/policy`), specifically checking external non-training AI inference and media caching terms.
3. Configure a **hard monthly spending limit** (e.g., **\$10.00 USD** for the initial pilot) before funding credits (note any free starter credits first; do **not** purchase credits until authorized).
4. Verify in the live console that `GET /2/tweets/counts/all` and `GET /2/tweets/search/all` are enabled for the account and inspect per-resource billing rates for `attachments.media_keys` expansions.
5. Run `counts/all` (~10–20 queries = **\$0.10–\$0.20**) *before* fetching a single post to tune query precision and ensure expected post volume fits inside the pilot cap.

### 3.3 Realistic Multilingual Search Queries (Myanmar `us7000pn9s` & Recent Event Template)

**Target Event 1: March 28, 2025 Mw 7.7 Myanmar Earthquake (`us7000pn9s`, $T_0 = \text{2025-03-28T06:20:52Z}$)**

- **Query Set A — Immediate Shaking & Eyewitness Video/Photos (Burmese + English, Window 1: `2025-03-28T06:20:00Z` to `2025-03-28T12:30:00Z`, includes lower/intermediate shaking, not only collapses):**
  - *Burmese shaking + media:* `(ငလျင် OR မြေငလျင်) (မန္တလေး OR စစ်ကိုင်း OR နေပြည်တော် OR ရန်ကုန် OR ပျော်ဘွယ် OR ကျောက်ဆည်) (has:images OR has:videos) -is:retweet`
  - *English eyewitness shaking/damage + media:* `("Myanmar earthquake" OR #MyanmarEarthquake OR #SagaingEarthquake OR (earthquake (Mandalay OR Sagaing OR Naypyidaw OR Yangon))) (has:images OR has:videos) -is:retweet lang:en`
  - *Bangkok/Thailand far-field intermediate shaking (MMI IV–VI + tall-building sway):* `(earthquake OR แผ่นดินไหว) (Bangkok OR กรุงเทพ OR Chiang Mai) (has:images OR has:videos) -is:retweet`
- **Query Set B — Daylight Damage Reconnaissance (Window 2: `2025-03-28T12:30:00Z` to `2025-03-31T06:20:00Z`):**
  - *Burmese structural & nonstructural effects:* `(ငလျင်) (ပြိုကျ OR အက်ကွဲ OR ပျက်စီး OR တံတား OR အဆောက်အဦ OR ဘုရား) (မန္တလေး OR စစ်ကိုင်း OR နေပြည်တော် OR အင်းဝ OR ပျော်ဘွယ်) has:images -is:retweet`
  - *English structural/nonstructural damage:* `(earthquake OR quake) (Mandalay OR Sagaing OR Naypyidaw OR Pyawbwe OR Inwa OR Ava) (damage OR collapse OR crack OR bridge OR building OR pagoda OR wall) has:images -is:retweet`

**Target Event 2: Reusable Recent Earthquake Template (selected at pilot execution, $M \ge 5.5\text{--}6.5$ land event within 7 days via `search/recent` or `search/all`):**
- `(<local_quake_word> OR earthquake OR quake) (<city_1> OR <city_2> OR <region_name> OR #<EventHashtag>) (has:images OR has:videos) -is:retweet` (run across Window 1 $[T_0, T_0+6\text{h}]$ for shaking/reactions and Window 2 $[T_0+6\text{h}, T_0+72\text{h}]$ for daylight structural & nonstructural effects).

### 3.4 Itemized Cost Estimates (X Collection vs. Subsequent Selective Gemini Inference)

Assumptions clearly stated:
- **X Post Reads:** \$0.005/post (verified rate card).
- **X Pre-Flight Counts:** 10 calls to `/2/tweets/counts/all` at \$0.01/call = \$0.10.
- **X Optional Author Expansion (`author_id`):** \$0.010/unique user (shown as \$0 when omitted, or estimated assuming ~60% unique authors if enabled; **recommendation: omit `author_id` expansion during discovery** unless needed!).
- **X Media Download:** Fetching image/MP4 bytes directly from returned CDN `media.url` / `variants` URLs incurs \$0 API read cost; if X bills per-media-object expansion (\$0.005/media), add a conservative upper-bound allowance (`+1.0x` post read cost — verify in console).
- **Subsequent Selective Gemini 3.8 Flash Inference (STRICTLY SEPARATE, NOT AUTOMATIC):** Assuming deduplication + human triage selects **~15%** of collected posts as unique, non-duplicate candidate observations (80% photos at ~\$0.010/photo, 20% 25-second videos at ~\$0.014/clip under Gemini 3.8 Flash \$0.75/M input, \$3.75/M output+thoughts):

| Pilot Scale (Posts Read) | X Post Reads (\$0.005/post) | X `counts/all` Pre-Sizing (10 calls) | Optional Media/User Expansion Upper Bound\* | **Total X API Collection Cost (Base / Upper)** | Selected Unique Items for Human-Approved Gemini (~15%) | **Separate Gemini 3.8 Flash Inference Cost** | **Combined End-to-End Estimate** |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **100 posts** | \$0.50 | \$0.10 | +\$0.00 to +\$1.10 | **\$0.60 / \$1.70** | ~15 items (12 photos, 3 clips) | ~\$0.16 | **\$0.76 – \$1.86** |
| **500 posts** | \$2.50 | \$0.10 | +\$0.00 to +\$5.50 | **\$2.60 / \$8.10** | ~75 items (60 photos, 15 clips) | ~\$0.81 | **\$3.41 – \$8.91** |
| **1,000 posts** | \$5.00 | \$0.10 | +\$0.00 to +\$11.00 | **\$5.10 / \$16.10** | ~150 items (120 photos, 30 clips) | ~\$1.62 | **\$6.72 – \$17.72** |
| **5,000 posts** | \$25.00 | \$0.10 | +\$0.00 to +\$55.00 | **\$25.10 / \$80.10** | ~750 items (600 photos, 150 clips) | ~\$8.10 | **\$33.20 – \$88.20** |

*\*Upper bound conservatively assumes both 1:1 media expansion billing (\$0.005) AND 60% unique author expansion (\$0.010). Omitting `author_id` expansion and confirming zero surcharge on inline `media.fields` keeps X collection right near the base column.*

---

## 4. TikTok: Academic Access, Video Science & Gemini Video Analysis

### 4.1 Independently Verified Academic Access & Video-Access Realities (`2026-12-03`)
- **[Verified] Eligibility & Governance:** Open to accredited academic universities and non-profit research organizations in the **US, EEA, UK, and Switzerland** (Harvard University qualifies; \$0 API fee; commercial entities ineligible). Requires a **Principal Investigator (PI)** affiliated with the qualifying institution who can add up to ~9 project collaborators (Harvard faculty advisor as PI + Jason Deng & Clara Yoon as collaborators). Manual proposal review typically takes **~3–4+ weeks** and requires ethics/IRB alignment and funding disclosure.
- **[Verified] Search & Discovery Endpoint:** `POST https://open.tiktokapis.com/v2/research/video/query/` (`research.data.basic` scope), supporting boolean conditions (`and`/`or`/`not`), keyword, hashtag, `region_code` (ISO country code, e.g., `MM` for Myanmar, `TH` for Thailand), `start_date`/`end_date` (max **30-day window per query** — directly supporting historical search of March 28–April 27, 2025 for Myanmar!), and daily quotas (~1,000 requests/day, up to ~100,000 records/day). Recent posts experience indexing lag (not a sub-second stream).
- **[Verified] Returned Data vs. Raw Video Files:** Standard endpoints return `id`, `video_description`, `create_time`, `region_code`, `hashtag_names`, `username`, `voice_to_text` (speech transcripts!), `video_duration`, `view_count`, `like_count`, `share_count`, `comment_count`, `effect_ids`, and `music_id` — **NOT bulk downloadable `.mp4` binaries**. Terms also enforce periodic deletion/privacy refresh (~15 days) and prohibit unauthorized scraping, third-party downloaders, or commercial/unapproved third-party AI transfer.
- **Permitted Pathways Beyond Metadata-Only API (No Circumvention):**
  1. **Phase 1 (Official Research API Discovery + Transcripts):** Use the official Research API to discover candidate earthquake videos, extract `voice_to_text` transcripts/captions/timestamps/regions, and quantify temporal/spatial density of TikTok shaking reports.
  2. **Phase 2 (Official Partnership / Permission-Based Video Access):**
     - Inquire during TikTok Research API onboarding about **official research partnerships or TikTok Virtual Research Environment (VRE) video-analysis access** for public-interest earthquake safety research.
     - For a small scientific validation pilot (10–20 videos), obtain **direct written permission from original video creators, local newsrooms, or verified public-domain/CC-licensed CCTV/eyewitness contributors** (discovered via official search/outreach) to download and analyze those specific clips with Gemini!
     - *(EU DSA Article 40 "Vetted Researcher" access applies specifically to EU systemic-risk research via an EU Digital Services Coordinator, so it is not the primary path for US-led global seismology unless partnered with an EU research institution.)*

### 4.2 TikTok Academic-Access Application Checklist & Draft Research-Use Description
- **Checklist:**
  1. Harvard EPS faculty advisor agrees to act as **Principal Investigator (PI)** and create the TikTok Developer / Research API application account.
  2. Prepare Harvard IRB / CUHS determination (public video metadata & non-identifying physical shaking cues; no human-subject profiling).
  3. Disclose all project funding sources (e.g., Harvard departmental / EPS 55 / USGS collaboration — mandatory in TikTok's application).
  4. Document local data-security plan and automated **15-day deletion-refresh script** design (re-querying saved `video_id`s and purging deleted/private metadata records).
  5. Submit proposal (`developers.tiktok.com/products/research-api/`) requesting `research.data.basic` scope and explicitly inquiring about permitted academic pathways for visual shaking-intensity analysis of selected public clips.
- **Draft Research-Use Description (TikTok Research API — For Discussion with Clara & Faculty Sponsor):**
  > **Project Title:** Discovering and Evaluating Eyewitness Earthquake Shaking Videos for Low-to-Intermediate Macroseismic Intensity Assessment  
  > **Research Team:** Harvard University Department of Earth and Planetary Sciences (Faculty PI + Undergraduate Researcher Jason Deng) in collaboration with Clara Yoon (USGS).  
  > **Public-Interest Objective:** Conventional post-earthquake engineering reconnaissance focuses heavily on severe structural collapse (MMI VII–X), leaving lower and intermediate shaking intensities (MMI III–VI) poorly documented in regions with sparse seismic stations. Short-form public videos posted during and immediately after earthquakes capture dynamic physical indicators—such as swinging lights, sloshing liquids, rattling or falling shelf contents, stationary CCTV oscillation, and human behavioral responses—that directly correspond to USGS Modified Mercalli Intensity definitions.  
  > **Planned Use of TikTok Research API:** We will query public video metadata (`video_description`, `create_time`, `region_code`, `hashtag_names`, `voice_to_text`, `video_duration`, engagement counts) for historical and recent M >= 5.5 earthquakes (including the March 28, 2025 Mw 7.7 Myanmar earthquake) to characterize the timeliness, regional distribution, language diversity, and descriptive content of eyewitness shaking reports. All data will be stored securely in non-public institutional storage, synchronized regularly to purge deleted or private records in compliance with TikTok Research Tools Terms of Service, and never redistributed or used for commercial purposes or AI model training. Any visual analysis of individual clips will proceed strictly through TikTok-approved research mechanisms or direct creator permission.

### 4.3 Scientific Video-Analysis Opportunities, Confounders & Gemini 3.8 Flash Video Costing

#### Macroseismic Video Signal by Intensity Band
- **MMI III–IV (Weak–Light Shaking; uniquely enabled by video):** Gentle swinging of hanging lamps/ceiling fans, rippling water in glasses/pools, audible rattling of windows/dishes/blinds, stationary security-camera micro-oscillation, surprised indoor human reactions.
- **MMI V–VI (Moderate–Strong Shaking):** Vigorous swinging of chandeliers, small objects/bottles/books toppling from shelves, picture frames shifting, liquids spilling, unsteady walking, people evacuating indoors outdoors, light plaster flaking or hairline nonstructural cracks.
- **MMI VII–IX (Very Strong–Violent Shaking):** Furniture overturning, heavy ceiling-tile/facade shedding, visible structural frame racking/sway, audible structural groaning/glass shattering/car alarms, exterior masonry collapse and dust plumes.

#### Critical Video Confounders (Must Be Captured in Canonical Limitations / Human Review)
- **Handheld camera shake** mimicking or amplifying ground motion (stationary tripod/CCTV footage is vastly higher reliability than handheld running video).
- **Electronic/optical image stabilization (EIS/OIS)** artificially suppressing true shaking amplitude.
- **Editing, slow-motion/time-lapse speed changes, jump cuts, and overlaid audio/music** distorting perceived frequency, duration, and acoustic cues.
- **Recycled or misattributed footage** (clips from prior earthquakes reposted with new hashtags — addressed by our new `published_timestamp` vs. capture-time contract!) and **missing/unverified geolocation** (city-level tags vs. site-specific coordinates).

#### Integration with Canonical `MMIGramPipeline` & Gemini 3.8 Flash Video Cost Model
MMI-Gram's canonical pipeline **already normalizes `.mp4`/`.mov`/`.webm` into `EvidenceBundle`** and submits video bytes directly to `CanonicalMMIEstimator` (zero estimator redesign needed; for clips >20 MB, thin upload via Gemini Files API—2 GB limit, 48h auto-purge—can be added when live video testing begins).

Using **[Verified]** Gemini video tokenization (**~263 video tokens/sec at 1 FPS + ~32 audio tokens/sec = ~295 input tokens/sec**) and Gemini 3.8 Flash standard paid pricing (**\$0.75/1M input**, **\$3.75/1M output + thinking tokens**):

| Clip Duration | Video + Audio Tokens (~295/s) | Prompt + MMI Ref Tokens | Total Input Tokens | Est. Output + Thinking Tokens | **Est. Cost / Clip (USD)** |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **15 seconds** | ~4,425 | ~2,200 | ~6,625 (\$0.0050) | ~1,500 (\$0.0056) | **~\$0.011** |
| **30 seconds** | ~8,850 | ~2,200 | ~11,050 (\$0.0083) | ~1,800 (\$0.0068) | **~\$0.015** |
| **60 seconds** | ~17,700 | ~2,200 | ~19,900 (\$0.0149) | ~2,000 (\$0.0075) | **~\$0.022** |

*A 10-clip authorized video benchmark pilot (mix of stationary CCTV + handheld clips spanning MMI III–VIII, averaging 20–30s each) is estimated at **\$0.15–\$0.25 USD** total Gemini inference cost.*

---

## 5. Complementary Scientific Sources (EMSC, MIMU, ReliefWeb)

- **EMSC / LastQuake (`seismicportal.eu`):** Retain as an open (CC BY 4.0, \$0) seismology-native benchmark providing event-linked felt testimonies, coordinates, and comments (`testimonies-ws` + EventID API). First low-cost technical check: inspect live `testimonies-ws` ZIP payloads on `us7000pn9s` and 1 recent felt event to verify whether LastQuake photo binaries/URLs appear publicly; if eyewitness photos require partner access, initiate a direct scientific collaboration email from Clara/Harvard to EMSC.
- **MIMU (`themimu.info` / `data.themimu.info/api/v1`):** Retain for Myanmar baseline geospatial layers, township names (feeding our Burmese/English discovery gazetteer!), and post-earthquake situational PDFs/maps. **Strict scientific boundary:** never feed MIMU modeled hazard maps or township-aggregated humanitarian casualty tables into `CanonicalMMIEstimator` as direct building-level MMI observations; preserve clear separation between *directly observed physical damage*, *modeled hazard*, and *aggregated humanitarian assessments*.
- **ReliefWeb API v2 (`api.reliefweb.int/v2`):** Retain for rapid global post-earthquake humanitarian PDFs/maps (free `appname` registration, 1,000 req/day). Always inspect and store each individual PDF's publishing-organization license in `EvidenceBundle.license_or_terms` before archival or reuse.
- **Secondary Platforms (Reddit & Bluesky):** Explicitly deferred; no Bluesky or Reddit connector will be built ahead of our four primary targets.

---

## 6. Shared Lightweight Event-Based Discovery Strategy (All 4 Primary Platforms)

All four primary platforms consume a single lightweight **Event Discovery Profile** generated deterministically from USGS ComCat metadata (`EventConfig.from_usgs()`, restored in `v0.3.1`):

1. **Authoritative Seismic Seed:** USGS `event_id`, `origin_time_utc` ($T_0$), `epicenter`, `magnitude`, `rupture_geojson` (when published), dynamic search radius $R(M_w)$, affected country/state/city/township gazetteer (including MIMU township names for Myanmar), and local official language codes (ISO-639).
2. **Balanced Multilingual Query Profiles (Covering Low, Intermediate & High MMI):**
   - **Hazard core:** English (`earthquake`, `quake`, `shaking`, `aftershock`) + local-script equivalents (`ငလျင်`, `မြေငလျင်`, `แผ่นดินไหว`, `deprem`, `地震`, `terremoto`/`sismo`, `gempa`).
   - **Geographic anchors:** Affected cities, townships, neighborhoods, landmarks, and local event hashtags.
   - **Tier 1 (Shaking & Nonstructural — MMI III–VI):** `shaking`, `lights swinging`, `CCTV`, `felt`, `dishes`, `shelves`, `swaying` + local equivalents (prevents high-MMI collapse-only bias!).
   - **Tier 2 (Structural Damage — MMI VI–IX):** `damage`, `cracks`, `collapse`, `bridge`, `wall`, `pagoda`, `building` + local equivalents.
   - **Platform media filters:** Applied natively where supported (`has:images`/`has:videos` on X; photo/Reels filter in Meta Content Library; video-native on TikTok).
3. **Three Post-Event Collection Windows:**
   - **Window 1 ($[T_0, T_0 + 6\text{h}]$):** Immediate shaking videos (TikTok/X/Reels), CCTV clips, indoor nonstructural effects, and rapid eyewitness posts.
   - **Window 2 ($[T_0 + 6\text{h}, T_0 + 72\text{h}]$):** Daylight exterior/interior damage photographs across Facebook community/newsroom Pages, Instagram, and X.
   - **Window 3 ($[T_0 + 3\text{d}, T_0 + 14\text{d}]$):** Regional engineering/news follow-ups, ReliefWeb/MIMU field assessments, and geotagged reconnaissance posts.
4. **Epistemic Discipline:** All social media fields (`published_timestamp`, `location_text`, captions, hashtags) are persisted as **uncertain provenance evidence**, never promoted silently to verified capture times or verified site coordinates.

---

## 7. Minimal Provenance Implementation & Decoupled Architecture

Implemented minimally on **`feature/phase2-social-ingestion`** (zero new screening gates, zero estimator redesign, **`131 passed`** offline):

- **`EvidenceBundle` ([models.py](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/src/mmigram/core/models.py#L120-L150)) & `normalize_input` ([normalizer.py](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/src/mmigram/ingestion/normalizer.py#L54-L140)):** Added all 7 approved optional provenance fields defaulting to `None` (`published_timestamp`, `collected_timestamp`, `source_platform`, `source_record_id`, `source_language`, `location_text`, `license_or_terms`).
- **Publication vs. Capture Timestamp Semantics ([temporal.py](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/src/mmigram/preprocess/temporal.py#L141-L255)):**
  - Preserves `exif_capture_timestamp_utc`, `reported_capture_timestamp_utc`, and `published_timestamp_utc` strictly separately.
  - Never populates `observed_timestamp_utc` from `published_timestamp`.
  - Post-event `published_timestamp` without independent capture info -> `status = "UNKNOWN"`, `is_capture_time = False`.
  - Reliable pre-event `published_timestamp` (`published < T_0 - drift`) -> `status = "CONTRADICTS_EVENT_TIME"` (explicitly noting platform timestamp and record-version uncertainty).
- **Location Text Separation & Provenance ([validator.py](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/src/mmigram/validation/validator.py#L325-L378)):** Preserves `location_text` separately in `geographic_resolution["location_text"]` and `provenance` without ever promoting it to numeric `coordinates`.
- **Prompt Versioning & Checkpoint Identity ([estimator.py](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/src/mmigram/inference/estimator.py#L34-L190), [batch_runner.py](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/src/mmigram/workflow/batch_runner.py#L127-L185)):** Bumped `PROMPT_VERSION = "canonical_v1.1"` to surface optional social provenance context explicitly labeled with uncertainty (`NOT verified capture time`, `NOT verified numeric coordinates`), and updated `_context_fingerprint()` so checkpoint keys distinguish scientifically relevant social provenance while staying 100% backward-compatible when omitted.
- **Repository Hygiene & Deletion Governance ([.gitignore](file:///Users/jasondeng/Downloads/Files/Harvard/F26/EPS%2055/Final%20Project/MMI-Gram-Clean/.gitignore#L21-L27)):** Added `data/collections/` and `data/geocoding_cache.json` to `.gitignore`. **Governance rule:** MMI-Gram's immutable archive protection (`PROTECTED_ARCHIVE_DIRS`) applies *only* to completed historical research archives (`data/events/us7000pn9s/...`, `data/runs/canonical_smoke_2026_12_02/`) and must **never** prevent deleting raw third-party social media records in `data/collections/` to satisfy platform deletion obligations (X ~24h, TikTok ~15d, Meta ISA).

---

## 8. Proposed Bounded Collection Pilots (Per Primary Platform — Subject to Separate Authorization)

| Platform | Target Event(s) | Bounded Pilot Scope | Prerequisite Gate Before Execution | Est. Direct API Cost |
| :--- | :--- | :--- | :--- | :---: |
| **X (Pilot A — Earliest)** | 1) Myanmar `us7000pn9s` (historical `search/all`)<br>2) 1 recent $M \ge 6.0$ land quake (`search/recent`) | Pre-size via `counts/all` (10–20 calls), then pull **<= 500 posts** per event -> local manifest + SHA-256/dHash dedupe -> human review selects **<= 20 unique items** for optional Gemini test. | Developer Console verification of `search/all` billing, hard spend cap (\$10), & external non-training Gemini policy confirmation. | **\$3–\$8** (X) + ~\$0.25 (optional Gemini) |
| **Facebook (Pilot B)** | Myanmar `us7000pn9s` (public Burmese newsrooms & community Pages) | Search & curate **<= 50 public posts** across Mandalay, Sagaing, Naypyidaw, and Pyawbwe via approved Content Library UI; evaluate overlap & spatial complementarity vs. StEER/DYFI. | Approved Meta Research Tools Manager application (Harvard Faculty PI + IRB + ISA) & confirmation of UI download/Gemini terms. | **\$0** (Meta UI/SRE) + ~\$0.25 (if Gemini permitted) |
| **Instagram (Pilot C)** | 1) Myanmar `us7000pn9s` + Bangkok far-field<br>2) 1 recent urban $M \ge 6.0$ quake | Same approved Meta Content Library program; curate **<= 30 public photo/Reel posts** with place tags/hashtags spanning both nonstructural (MMI IV–VI) and structural (MMI VII–VIII) cues. | Same Meta Research Tools Manager approval as Facebook. | **\$0** (Meta UI/SRE) |
| **TikTok (Pilot D — Video)** | 1) Myanmar `us7000pn9s` + Thailand far-field (`MM`/`TH`)<br>2) 1 recent felt quake | Step 1: Official Research API metadata + `voice_to_text` discovery (**<= 500 video records**, 15-day deletion sync).<br>Step 2: Curated **10-clip video inference pilot** (stationary CCTV + handheld, MMI III–VIII) sourced strictly via TikTok-approved research path or direct creator/newsroom written permission. | Approved TikTok Research API application (Harvard Faculty PI + IRB) + permitted video sourcing for the 10 clips + separate \$0.50 Gemini budget approval. | **\$0** (TikTok API) + **~\$0.15–\$0.25** (10-clip Gemini 3.8 Flash) |

---

## 9. Recommended Parallel Next Steps & Decisions Needed

1. **Harvard Faculty Sponsor & IRB (Week 1 — Unblocks Meta & TikTok in Parallel):**
   - **Jason & Clara:** Identify a Harvard EPS faculty advisor to serve as **Lead Researcher (PI)** on both the Meta Content Library and TikTok Research API applications, and confirm Clara's collaborator institutional listing.
   - **Jason & Faculty Advisor:** Submit a concise Harvard CUHS/IRB determination request covering public post-earthquake visual media analysis.
2. **Meta & TikTok Portal Verification (Week 1–2, \$0):**
   - Sign into **Meta Research Tools Manager** to verify the exact current UI multimedia download quota, the reported Dec 30, 2026 SOMAR cutover notice, and ISA rules on external non-training Gemini inference, then submit the Meta application using Section 2.5.
   - Submit the **TikTok Research API** application in parallel using Section 4.2, including an explicit inquiry on permitted academic video-analysis access.
3. **X Developer Console Pre-Flight Check (Week 1, \$0):**
   - **Jason:** Create/inspect the X Developer Console app, verify `counts/all` + `search/all` billing for `attachments.media_keys`, confirm non-training Gemini inference compliance under `docs.x.com/developer-terms/policy`, and decide whether to authorize a **\$10 hard-capped Pilot A** on `us7000pn9s`.
4. **Complementary Zero-Cost Checks (Optional Parallel):**
   - Inspect live EMSC `testimonies-ws` payload schema for `us7000pn9s` (and evaluate direct EMSC outreach if photos require collaboration), and register a free ReliefWeb `appname` / MIMU portal key.

---

## 10. Official Documentation Citations (Accessed December 3, 2026)

- **Meta Content Library & Secure Research Environment:**
  - Overview: `https://developers.facebook.com/documentation/meta-content-library` (accessed 2026-12-03)
  - Eligibility & Application (Meta Research Tools Manager / CASD): `https://developers.facebook.com/documentation/meta-content-library/get-access` (accessed 2026-12-03)
  - Content Library Web Interface, Quotas & Downloads: `https://developers.facebook.com/documentation/meta-content-library/content-library` (accessed 2026-12-03)
  - Meta Secure Research Environment (SRE): `https://developers.facebook.com/documentation/secure-research-environment` (accessed 2026-12-03)
  - ICPSR SOMAR Meta Transition & VDE Updates: `https://somar.icpsr.umich.edu/` (accessed 2026-12-03)
- **X (formerly Twitter) API v2:**
  - Posts Search Introduction (`search/recent` & `search/all`): `https://docs.x.com/x-api/posts/search/introduction` (accessed 2026-12-03)
  - Pay-Per-Use Pricing & Rate Card: `https://docs.x.com/x-api/getting-started/pricing` (accessed 2026-12-03)
  - Developer Agreement & Policy: `https://docs.x.com/developer-terms/policy` (accessed 2026-12-03)
  - X Developer Console: `https://console.x.com/` (accessed 2026-12-03)
- **TikTok Research API:**
  - Research API Product Overview & Eligibility: `https://developers.tiktok.com/products/research-api/` (accessed 2026-12-03)
  - Research API Getting Started & Query Endpoint (`/v2/research/video/query/`): `https://developers.tiktok.com/doc/research-api-get-started` (accessed 2026-12-03)
  - TikTok for Developers Portal: `https://developers.tiktok.com/` (accessed 2026-12-03)
- **Gemini Video Understanding & Pricing:**
  - Gemini Video Understanding (1 FPS / ~263 video + ~32 audio tokens/sec, Files API 2 GB / 48h): `https://ai.google.dev/gemini-api/docs/video-understanding` (accessed 2026-12-03)
  - Gemini API Pricing (Gemini 3.8 Flash standard paid tier): `https://ai.google.dev/gemini-api/docs/pricing` (accessed 2026-12-03)
- **Complementary Scientific Sources:**
  - EMSC SeismicPortal & Web Services: `https://www.seismicportal.eu/`, `http://www.seismicportal.eu/testimonies-ws/`, `https://github.com/emsc-csem/webservices101` (accessed 2026-12-03)
  - MIMU Data Portal & API: `https://themimu.info/`, `https://data.themimu.info/` (accessed 2026-12-03)
  - ReliefWeb API v2 (UN OCHA): `https://apidoc.reliefweb.int/` (accessed 2026-12-03)
  - USGS ComCat FDSN Event API: `https://earthquake.usgs.gov/fdsnws/event/1/` (accessed 2026-12-03)
