# MMI-Gram Phase II: Autonomous Agentic Reconnaissance and URL-Based Inference

**Phase I Baseline:** MMI-Gram `v0.3.1` (`f6d4bc8` on `main`; latest `main` `7b795d9`)  
**Phase II Branch:** `feature/phase2-social-ingestion` (provenance baseline commit `9fda4c1`)  
**Verification Access Date:** December 3, 2026  
**Execution Scope:** Technical and legal feasibility research, architectural design, and bounded proof-of-concept planning only (zero paid API calls, zero unauthorized platform automation, zero code refactors, zero modifications to historical archives).

> [!IMPORTANT]
> **Core Conclusion Up Front:** Permanent local storage of raw social media photographs and videos **can be made optional rather than mandatory**—especially through **transient in-memory / ephemeral-buffer fetch** (computing `sha256`, `dhash`, and EXIF in memory, submitting to Gemini, and immediately purging raw bytes) or **direct HTTPS / YouTube URL inputs (`Part.from_uri`)** for open/authorized assets. However, **two critical boundaries must not be conflated**:
> 1. **Technical boundary:** Passing an ordinary **webpage URL** (news article or social post URL) to Gemini `url_context` or `google_search` gives Gemini **HTML text, captions, and snippets ONLY—not embedded `<img>` photos or `<video>` pixels**. Visual MMI estimation requires explicit direct media URLs, transient media bytes, or rendered visual captures.
> 2. **Legal/ToS boundary:** Transient viewing, screenshots, and Playwright / Computer Use browser automation **do not bypass social platform restrictions** (Meta, X, and TikTok Terms of Service all prohibit unauthorized automated browser access regardless of local storage, and external Gemini API transfer remains governed by platform terms).

---

## 1. Verified Gemini Native Agentic Capabilities (`gemini-3.8-flash` & Google AI Studio)

All capabilities below were verified against current official Google documentation (`ai.google.dev` / `aistudio.google.com/docs/`) and installed official Gemini API skills as of **December 3, 2026**.

| Capability | `gemini-3.8-flash` & Google AI Studio Compatibility | What the Model Actually Receives (Visual vs. Text-Only) | Verified Hard Limits & Pricing | Scientific Relevance to MMI-Gram |
| :--- | :--- | :--- | :--- | :--- |
| **Google Search Grounding (`google_search`)** | **[Verified]** Supported natively on Gemini 3+ (`gemini-3.8-flash`) via Google AI Studio. | **Text snippets, titles, and URLs ONLY (`grounding_chunks`)** — ZERO visual pixel inspection of images or videos. | **[Verified]** Gemini 3+ tier: **5,000 free search queries/month** shared across family, then **\$14 / 1,000 search queries** + standard input/output tokens. | **High for Discovery Radar, Invalid for Visual MMI:** Ideal for discovering candidate news/reconnaissance/YouTube/open-web URLs; must never be used alone to estimate visual MMI. |
| **URL Context (`url_context`)** | **[Verified]** Supported natively on Gemini 3+ via Google AI Studio (`tools=[{"type": "url_context"}]`). | **Format-dependent:**<br>- **Ordinary HTML webpage URL:** HTML text, captions, and structure **ONLY** (does **not** fetch or render embedded `<img>` photos or `<video>` players).<br>- **Direct image URL (PNG/JPEG/WebP/BMP) or PDF URL:** Actual visual pixels / PDF page renderings. | **[Verified]** Max **20 URLs/request**, max **34 MB/URL**; public URLs only (no login walls, no paywalls, no raw video/audio, no Google Workspace). Billed at standard input token rates. | **High for Reading Articles, Captions & Direct PDFs/Photos:** Great for reading news articles to find location clues and captions, or inspecting direct public PDF/image URLs without local download; cannot replace explicit media extraction on HTML pages. |
| **Direct HTTP/HTTPS Media Inputs (`Part.from_uri`)** | **[Verified]** Supported on Google AI Studio (`types.Part.from_uri(file_uri="https://...", mime_type=...)`). | **Actual visual pixels / audio-video frames** fetched directly by Google's servers from the public media URL. | **[Verified]** Max **15 MiB per external HTTP/HTTPS file URL**; URL must serve raw media bytes directly (no HTML wrappers, no login cookies; `403`/`429` if host blocks Google's fetcher). | **High for Zero-Storage Direct Media Inference:** Works cleanly for public news images, Wikimedia/ReliefWeb assets, and direct public MP4s $\le 15\text{ MiB}$, but skips local `sha256`/EXIF checks (see Section 5). |
| **Signed Media URLs (S3 / GCS Presigned)** | **[Verified]** Supported via `Part.from_uri` (AI Studio & Vertex AI; Vertex also supports native `gs://`). | **Actual visual/PDF/video content** fetched transiently using time-limited authorization token. | **[Verified]** Same **15 MiB** external HTTPS limit (unexpired read-only signed URL returning raw binary without HTML redirects). For larger files on AI Studio, use **Files API** (up to **2 GB**, **48-hour auto-purge** or explicit immediate `client.files.delete()`). | **High for Authorized Partner / Transient Pipelines:** Enables passing authorized media from an institutional bucket or short-lived partner URL without permanent local workstation archives. |
| **Direct Video URL Inference (YouTube & Public MP4)** | **[Verified]** Supported on Google AI Studio via `Part.from_uri` for **public YouTube URLs** and direct public `.mp4` URLs. | **Actual sampled video frames (1 FPS, ~263 tok/s) + audio track (~32 tok/s)** = ~295 input tokens/sec. | **[Verified]** **Max 1 YouTube URL per API call**; **public YouTube videos only** (no private/unlisted/age-restricted). Direct non-YouTube `.mp4` HTTPS URLs capped at **15 MiB** (use ephemeral Files API up to 2 GB for larger clips). | **Very High for Proof of Concept & Video MMI:** Passing public YouTube earthquake videos via Google's official Gemini API avoids prohibited YouTube video downloading (`YouTube API ToS`) while benchmarking MMI-Gram's video capability! |
| **Function Calling + Built-in Tool Combinations** | **[Verified]** Gemini 3+ ("tool context circulation") natively combines `google_search` + `url_context` + custom **Function Calling** in one interaction. | Structured tool calls & returned tool outputs circulated cleanly across turns. | **[Verified]** Standard token billing; note that the newer `Interactions API` defaults to `store=True` (55-day paid retention) — pass **`store=False`** (or use stateless `generate_content`) when zero server-side data retention is required. | **Very High (Core Orchestration Backbone):** Enables a tiny, auditable discovery agent above `MMIGramPipeline` without LangGraph or heavyweight multi-agent frameworks. |
| **Gemini Computer Use (`computer_use`) + Playwright** | **[Verified]** GA built-in tool across Gemini 3.x/4 (`tools=[{"type": "computer_use", "environment": "browser"}]`) executed via client-side **Playwright** loop. | **Viewport screenshots** (client captures screenshot -> Gemini outputs `0–999` grid clicks/typing + `intent` -> Playwright executes). **Does NOT natively ingest full-motion video or audio.** | **[Verified]** Standard model token rates (no separate surcharge), but high cumulative token cost (5–15 full-resolution screenshots per browsing task). Includes opt-in prompt-injection screenshot scanning & safety action checks. | **Niche Utility Only (Open Dynamic Sites):** Useful for navigating JavaScript-heavy open public portals (e.g., interactive disaster dashboards/maps) that permit browsing; **unsuitable & ToS-prohibited for automated scraping of Facebook/Instagram/X/TikTok.** |
| **Gemini Live API (`gemini-3.8-live`, `gemini-3.8-live-extended-thinking`)** | **[Verified]** Separate WebSocket streaming models (`client.aio.live.connect`), not `gemini-3.8-flash` unary inference. | Continuous real-time audio/video streams (16 kHz PCM + camera/screen frames) optimized for low-latency spoken dialogue. | **[Verified]** Default ~2 min uncompressed A/V window without context compression/resumption; requires WebSocket session management. | **Low Relevance for Phase II Web Reconnaissance:** Asynchronous structured JSON `CanonicalMMIEstimator` calls with `HIGH` thinking and reproducible logging are far stronger; Live API only fits future real-time field-engineer voice/camera apps. |

---

## 2. Comparison of Three Access Architectures

We distinguish **Architecture B** into two scientifically important sub-modes: **B1 (Opaque Server-Fetched URL via `Part.from_uri`)** and **B2 (Transient In-Memory Fetch -> Hash/EXIF -> Submit -> Immediate Purge)**.

| Dimension | **A. Conventional API Download & Permanent Local Storage** | **B1. Direct Server-Fetched URL (`Part.from_uri` / `url_context`)** | **B2. Transient In-Memory Fetch & Immediate Purge (No Permanent Media Archive)** | **C. Autonomous Browser Navigation (`computer_use` / Playwright) & Transient Visual Analysis** |
| :--- | :--- | :--- | :--- | :--- |
| **Scientific Usefulness** | Highest reproducibility & human visual re-auditability; supports full image/video/EXIF/dHash inspection. | High for open/stable URLs (YouTube, Wikimedia, ReliefWeb); weaker auditability if URL rots or changes server-side. | **Very High (Best Balance):** Full visual/audio fidelity + exact `sha256`/dHash/EXIF verification without keeping raw third-party media archives on disk. | **Low–Medium:** Good for JS-rendered public dashboards/articles; poor for video (static screenshots lose shaking motion & audio) and prone to UI clutter/croppings. |
| **Technical Feasibility** | Proven (`v0.3.1` baseline); straightforward with official APIs. | Simple for direct public media/YouTube URLs; breaks on login walls, short-lived CDN tokens, `>15 MiB` files, or HTML pages with embedded `<img>`. | Very high for any authorized API/open URL returning media bytes (uses existing `Part.from_bytes` or ephemeral Files API + `files.delete()`). | Technically feasible via Playwright + `computer_use`, but brittle against DOM changes, CAPTCHAs, cookie banners, and anti-bot walls. |
| **Model Compatibility (`gemini-3.8-flash`)** | 100% native (`CanonicalMMIEstimator` unchanged). | Native (`Part.from_uri` for direct media/YouTube; `url_context` for PDFs/direct images). | 100% native (`CanonicalMMIEstimator` unchanged; identical bytes as Architecture A). | Native `computer_use` supported, but screenshot loops require multi-turn orchestration outside `CanonicalMMIEstimator`. |
| **Photo & Video Support** | Full photo, PDF, and video (inline + Files API). | Photos & PDFs ($\le 15\text{ MiB}$ / 34 MB); public YouTube (1/call); direct MP4 ($\le 15\text{ MiB}$). | Full photo, PDF, and video (inline or ephemeral Files API purged immediately after inference). | Photos/static pages via viewport screenshots; **cannot properly evaluate shaking videos or audio**. |
| **Cost & Latency** | Lowest per-observation LLM cost (1 Gemini call = ~\$0.01/photo, ~\$0.015/30s clip); adds storage/API download cost. | Lowest local bandwidth & storage cost; 1 Gemini call (~\$0.01–\$0.02); latency depends on Google-side remote fetch. | Identical low LLM cost to A (1 Gemini call = ~\$0.01–\$0.02); zero long-term storage cost. | **Highest cost & latency (5–15x):** Every click/scroll sends another full screenshot + history (~\$0.08–\$0.30+ per single source inspected). |
| **Authentication Requirements** | Official platform API tokens/credits + institutional vetting where required. | Public URLs or unexpired signed URLs only (cannot send user session cookies to Google servers). | Official API tokens / authorized signed URLs handled locally in memory. | Requires authenticated browser sessions for walled platforms — which **explicitly triggers ToS/anti-bot violations** on Meta/X/TikTok. |
| **Provenance & Reproducibility** | Gold standard: immutable local file + SHA-256 + EXIF + prompt/response. | **Weakest bit-level provenance:** No local `sha256` or EXIF check; vulnerable to link rot or silent remote file edits. | **Strong provenance without raw archival:** Computes exact `sha256`, `dhash`, dimensions, and EXIF in memory before purging raw bytes; retains derived metadata + prompt/response. | Weakest visual provenance: viewport screenshots depend on screen resolution, scroll position, overlays, and transient page state; cannot hash original media asset. |
| **Platform Permissions & ToS** | Must comply with retention/deletion sync (X ~24h, TikTok ~15d) and no-redistribution rules. | Permitted for open/CC/YouTube URLs; for X/Meta/TikTok still requires authorized URL discovery and AI-processing compliance. | **Strongest compliance alignment for authorized APIs (e.g., X):** Eliminates permanent raw media storage and dramatically reduces deletion-sync exposure (still requires API authorization & non-training AI compliance). | **Prohibited on Facebook, Instagram, X, and TikTok** without prior written permission (automated browser access & bot scripts explicitly barred in ToS). Only permissible on open/public websites respecting `robots.txt` & terms. |
| **Privacy & Data-Transfer Implications** | Stores potentially sensitive eyewitness media locally (higher PII/deletion burden). | Sends remote URL directly to Google Gemini paid API (zero local PII archive; set `store=False`). | Zero persistent local PII/media storage; paid-tier non-training Gemini API (`store=False`); ideal for IRB data minimization. | High risk if logged into personal accounts (leaks session context/private feed elements into screenshots sent to external API). |

---

## 3. Reassessment of the Four Primary Platforms Under Transient URL / Browser Analysis

> [!WARNING]
> **Critical Policy Finding:** Transient processing, viewport screenshots, and headless browser navigation (Playwright / Computer Use) **do NOT bypass Terms of Service** on Facebook, Instagram, X, or TikTok. Each platform explicitly restricts automated access without written authorization:
> - **Meta:** *Meta Terms of Service* (Section 3.2.3) & *Automated Data Collection Terms* prohibit accessing or collecting data via automated means without prior written permission; *Meta Research Tools Terms* & *Information Sharing Agreement (ISA)* govern Meta Content Library UI and Secure Research Environment (SRE) data handling and prohibit unauthorized external exfiltration.
> - **X:** *X Terms of Service* ("Misuse of the Services") prohibit automated access/scraping of `x.com` outside official API endpoints; *X Developer Agreement & Policy* governs API-retrieved content and bans AI model training/fine-tuning.
> - **TikTok:** *TikTok Terms of Service* prohibit using "automated scripts to collect information from or otherwise interact with" TikTok interfaces; *TikTok Research Tools Terms of Service* govern Research API metadata.

### 3.1 Granular Six-Stage Permission & Feasibility Matrix (Updated for Transient Access)

| Platform | 1. Automated Discovery | 2. Authorized Viewing | 3. Transient Media Retrieval (No Permanent Disk Archive) | 4. External Non-Training Gemini Processing | 5. Permanent Raw Media Storage | 6. Derived Scientific Outputs (MMI, $R_{\text{rup}}$, Aggregates) | Feasibility of a Narrower Transient-Analysis Research Request |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Facebook** | **[Verified]** Permitted **only** via approved Meta Content Library UI/API (Playwright automation on `facebook.com` prohibited). | **[Verified]** Permitted for approved researchers inside Content Library UI & Meta SRE. | **[Verified — API/SRE]:** Raw media cannot leave SRE cleanroom. **[Requires Portal Confirmation — UI]:** Confirm whether approved UI multimedia downloads allow transient local inspection & deletion. | **[Verified — SRE]:** Outbound calls to Google Gemini blocked inside SRE (approved models such as Hugging Face can run inside SRE). **[Requires Portal Confirmation — UI]:** Must explicitly request/verify external non-training Gemini permission under ISA. | Heavily restricted / prohibited via API; restricted via UI. | **[Verified]** Permitted (disclosure-reviewed aggregates, scientific statistics, no PII). | **Moderately Feasible & Worth Pitching:** Emphasizing *zero permanent raw media archival* and *non-training paid-tier inference (`store=False`)* strengthens Harvard IRB & Meta proposal privacy posture, though Meta's cleanroom architecture may still restrict outbound Gemini calls unless UI download ISA permits it or an explicit research partnership exception is granted. |
| **Instagram** | Same as Facebook (Meta Content Library UI/API only; browser automation on `instagram.com` prohibited). | Same as Facebook (UI & Meta SRE). | Same UI vs. SRE distinction as Facebook. | Same SRE outbound block & UI ISA verification as Facebook. | Same as Facebook. | **[Verified]** Permitted (disclosure-reviewed scientific aggregates). | Same as Facebook (covered under one unified Meta Research Tools Manager proposal). |
| **X (formerly Twitter)** | **[Verified]** Permitted via **official X API v2 Pay-Per-Use** (`search/all`, `search/recent`; browser automation on `x.com` prohibited). | **[Verified]** Permitted via returned `media.url` / `variants`. | **[Verified — High Advantage]:** **Architecture B2 shines here!** Fetch official `media.url` / MP4 `variants` transiently in memory -> compute `sha256`/dHash -> submit to Gemini -> **purge bytes immediately**. Eliminates permanent raw X media archives and avoids ~24h stale-media deletion drift! | **[Verified — Training Banned]** LLM training/fine-tuning strictly prohibited. **[Requires Legal/ToS Confirmation]** Confirm transient non-training inference via paid zero-retention Gemini API complies with `docs.x.com/developer-terms/policy`. | Allowed only with ~24h deletion compliance & post-termination purge (avoiding permanent storage is strictly cleaner!). | **[Verified]** Permitted (derived MMI observations + dehydrated Tweet IDs only, no raw media redistribution). | **Immediately Actionable (No Special Committee):** Self-serve Pay-Per-Use with Architecture B2 transient processing is the cleanest automated commercial-platform pilot once the Developer Policy AI clause is verified in `console.x.com`. |
| **TikTok** | **[Verified]** Permitted via **official TikTok Research API** (`/v2/research/video/query/`; Playwright automation on `tiktok.com` prohibited). | **[Verified]** Human researchers can view public videos identified by Research API `id`/`username` in normal browser/app. | **[Verified]** Standard Research API does **not** return downloadable/streamable `.mp4` URLs. Unauthorized script downloaders violate ToS. Requires official TikTok partnership/VRE permission or direct creator/newsroom consent. | **[Verified — Restricted]** Standard Research Tools ToS bars feeding platform datasets into third-party commercial AI pipelines without approval. | Restricted (~15-day deletion refresh compliance). | **[Verified]** Permitted (non-commercial derived scientific statistics & publications). | **Compelling Narrow Pitch:** Framing the TikTok Research API proposal around **metadata discovery + a tightly scoped, zero-storage transient visual-shaking analysis request** (never archiving `.mp4` files, never training models, strictly non-commercial public-safety seismology) is the strongest possible way to inquire about official TikTok research partnership/VRE support alongside creator-permissioned validation clips. |

---

## 4. Proposed Minimal Autonomous Reconnaissance Agent Architecture

Rather than building a monolithic scraper or a second MMI estimator, add a **thin, budgeted discovery orchestrator** strictly *above* the existing canonical `MMIGramPipeline` (`v0.3.1` + Phase II provenance `9fda4c1`):

```mermaid
flowchart TD
    E["1-2. USGS Event ID -> EventConfig.from_usgs (T0, Epicenter, M, Rupture)"] --> P["3-4. Build Event Discovery Profile (Regions, Local Languages, Balanced Queries)"]
    P --> A["5-6. Lightweight Gemini Discovery Loop (google_search + url_context + Function Calling)"]
    A -->|"Open News / ReliefWeb / Wikimedia / YouTube"| T1["Tool: inspect_open_source_media (Extract Direct Media URLs, Verify Public Access)"]
    A -->|"Authorized Official API (e.g., X v2, EMSC, MIMU)"| T2["Tool: query_authorized_api (Bounded Official Endpoint Only)"]
    T1 --> G["7. Guardrail & Budget Gate (Domain Allowlist, Visual-Only Check, SHA-256 Dedupe, USD Cap)"]
    T2 --> G
    G -->|"Authorized Direct Media URL or Transient In-Memory Bytes"| C["8. Existing Canonical MMIGramPipeline (v0.3.1 + canonical_v1.1)"]
    C --> R["9. Record Candidate ObservationRecord + Provenance Manifest (Purge Transient Bytes)"]
    R -->|"10. Budget Remaining & Target Not Met?"| A
```

### How the 10-Step Workflow Operates Without Adding Bloat
1. **Seed from `v0.3.1` USGS Retrieval:** Accept `--event-id <usgs_id>` -> load cached/authorized `EventConfig.from_usgs()` (`origin_time_utc`, epicenter, magnitude, regional bounds, and `rupture.json` when available).
2. **Deterministic Event Profile:** Map epicenter/bounds to affected countries, cities/townships, and local official languages (ISO-639), generating balanced query sets covering **both** low/intermediate shaking & nonstructural cues (MMI III–VI) and structural damage (MMI VI–IX).
3. **Lightweight Tool-Selecting Discovery Loop (`gemini-3.8-flash` with Tool Context Circulation):**
   - Built-in tools: `google_search` (discovery radar) + `url_context` (reading open news/reconnaissance HTML text, captions, and direct PDFs).
   - **Four minimal custom Python function tools** (strictly enforcing authorization and budget in deterministic code, never delegating authorization policy to the LLM!):
     1. `fetch_open_page_media_candidates(page_url)`: Fetches an allowlisted public non-walled webpage (respecting `robots.txt` and excluding restricted social frontends), extracts direct `<img>`/`og:image`/`<a href="*.pdf">` URLs and visible captions, and returns candidate metadata.
     2. `query_authorized_source(source_name, query, window)`: Dispatches ONLY to explicitly enabled, credentialed official adapters (e.g., `emsc`, `reliefweb`, `mimu`, or—once authorized—`x_api_v2`), returning normalized candidate records.
     3. `submit_visual_evidence_to_estimator(media_url, source_url, caption, provenance_fields)`: Executes **Architecture B2** (transient in-memory fetch -> verify valid image/PDF/video MIME + size -> compute exact `sha256`, `dhash`, dimensions, and EXIF in memory -> skip if duplicate -> invoke the **single canonical `MMIGramPipeline`** -> immediately discard raw media bytes unless `--retain-media` is explicitly passed!) OR **Architecture B1** (direct `Part.from_uri` for public YouTube URLs where local download is prohibited!).
     4. `get_budget_and_progress()`: Returns remaining USD budget, remaining estimation slots, and geographic coverage summary so the loop stops deterministically once caps are reached.
4. **Hard Scientific Guardrail Against Snippet-Only Estimation:**
   - The canonical estimator is invoked **ONLY** through `submit_visual_evidence_to_estimator` with verified visual media (direct image/PDF/video bytes or public YouTube `file_uri`). Text-only articles, search snippets, or inaccessible social links are logged as `DISCOVERED_TEXT_ONLY` / `ACCESS_RESTRICTED` candidates and **never** produce a visual MMI estimate!
5. **Zero Estimator Duplication & Zero New Verification Frameworks:**
   - Every candidate observation passes through the exact same `CanonicalMMIEstimator` (`usgs_10level_v1`), `finalize_observation` (`ESTIMATED | ABSTAINED | REVIEW_REQUIRED | REJECTED` + `flags[]`), `HumanReviewQueue`, `MMIRrupPlotter`, and `ShakeMapExporter`.

---

## 5. Scientific Reproducibility Without Permanent Raw Media Storage & Minimal `EvidenceBundle` Additions

### 5.1 Preserving Auditability When Raw Media Is Transient
When permanent raw media storage is disabled (`media_retained_locally=False`), reproducibility is preserved through **tiered provenance**:
- **Tier 1 — Bit-Verified Transient Inference (Architecture B2 — Preferred Default):** Raw media bytes are fetched into RAM (or a short-lived temp file immediately unlinked in a `finally:` block). Before purging the bytes, Stage 1 computes and permanently records:
  - Exact `sha256` cryptographic hash, perceptual `dhash`, `file_size_bytes`, `mime_type`, `width_px`/`height_px`, EXIF `DateTimeOriginal` (if any), and EXIF software-tag forensics.
  - Complete source provenance (`source_platform`, `source_record_id`, `source_url`, `media_url`, `published_timestamp`, `collected_timestamp`, `location_text`, `license_or_terms`, HTTP status / `ETag` / `Last-Modified`).
  - Complete inference audit record (`raw_prompt`, `raw_response_text`, structured `damage_description`, `supporting_evidence`, `structural_vulnerabilities`, `scientific_limitations`, `model_identifier`, `prompt_version`, `scale_id`, `token_usage`).
  - **Scientific benefit:** Even without redistributing or permanently storing third-party photos, any future researcher with access to the same source file can verify exact byte identity via `sha256` and exact perceptual identity via `dhash`.
- **Tier 2 — Server-Fetched Direct URL Inference (Architecture B1 — Required for Public YouTube URLs):** Google's servers fetch `media_url` directly via `Part.from_uri`. Because local code never observes raw file bytes, `sha256` and `file_size_bytes` are recorded honestly as `None` (never fabricated!), `input_mode = "remote_url_direct"`, and reproducibility relies on `(media_url, source_url, source_record_id, collected_timestamp, raw_prompt, raw_response_text)`.
- **Explicit Visual vs. Text-Only Flag:** Record `visual_evidence_verified: bool` explicitly (`True` only when actual image/PDF/video pixels were passed to `CanonicalMMIEstimator`; `False` for text/caption/snippet-only discovery items). Never treat unverified location clues or event attribution as established scientific facts (`coordinates` remains `None` unless deterministically resolved or human-verified).

### 5.2 Minimal Future Changes Needed to `EvidenceBundle` (Design Specification Only — Not Yet Coded)
Building cleanly on our already-implemented 7 Phase II provenance fields (`9fda4c1`), supporting optional zero-storage URL inference requires only **6 minimal optional fields** (all defaulting to preserve 100% backward compatibility with local-file `v0.3.1` calls):

| Proposed Optional Field on `EvidenceBundle` | Type & Default | Purpose |
| :--- | :--- | :--- |
| `input_mode` | `Literal["local_file", "transient_memory_bytes", "remote_url_direct"] = "local_file"` | Explicitly records whether Gemini received a retained local file, transient in-memory bytes (B2), or a Google-fetched remote URL (B1). |
| `media_url` | `Optional[str] = None` | Direct URL of the visual asset (image/PDF/video), strictly distinct from `source_url` (parent webpage or social post URL). |
| `media_retained_locally` | `bool = True` | Explicit boolean indicating whether raw media bytes remain stored on disk (`False` for transient/zero-storage runs). |
| `visual_evidence_verified` | `bool = True` | Explicitly distinguishes actual multimodal pixel/video inference (`True`) from text/caption/snippet-only discovery (`False`). |
| `retrieval_http_status` | `Optional[int] = None` | HTTP status code recorded at retrieval time (for transient/URL audit logs). |
| `retrieval_etag` | `Optional[str] = None` | Optional HTTP `ETag` / `Last-Modified` header for remote asset version tracking when `sha256` is unavailable (B1). |

*(Additionally, `file_path`, `sha256`, and `file_size_bytes` become `Optional` only when `input_mode == "remote_url_direct"`, with checkpoint keys falling back deterministically to `hash(media_url + retrieval_etag + collected_date)` while keeping SHA-256 keying unchanged for all local and B2 transient inputs.)*

---

## 6. Proposed Bounded Proof-of-Concept Experiment (March 28, 2025 Myanmar Earthquake `us7000pn9s`)

**Objective:** Validate autonomous discovery AND direct URL vs. local-file inference equivalence using **exclusively publicly accessible, appropriately licensed sources**—completely independent of restricted social media access—before authorizing any social platform spend.

### Track 1: Controlled Direct URL vs. Local-File Equivalence Benchmark (6–8 Assets)
- **Inputs (Public, Openly Accessible / Appropriately Licensed):**
  - 3–4 publicly accessible CC-licensed / open Myanmar earthquake damage photographs (e.g., Wikimedia Commons / open humanitarian media with direct HTTPS image URLs $\le 15\text{ MiB}$).
  - 2 publicly accessible ReliefWeb / UN OCHA / MIMU rapid situation PDFs (direct HTTPS PDF URLs).
  - 1–2 publicly accessible YouTube earthquake shaking videos from the March 28, 2025 Myanmar / Bangkok shaking (testing `Part.from_uri` direct YouTube video inference with zero local video downloading!).
- **Paired Comparison Protocol:**
  - For each photo and PDF: run **Method A (local file bytes via `v0.3.1` `MMIGramPipeline`)**, **Method B2 (transient in-memory fetch + immediate purge)**, and **Method B1 (direct HTTPS `Part.from_uri`)** using identical `gemini-3.8-flash`, `HIGH` thinking, `usgs_10level_v1`, and `PROMPT_VERSION="canonical_v1.1"`.
  - For the YouTube video(s): run **Method B1 (direct YouTube `Part.from_uri`)** through `CanonicalMMIEstimator` to establish our first live canonical video benchmark!
- **Evaluation Metrics:** `|MMI_url - MMI_local|` agreement, abstention/mechanism consistency, token & latency delta, EXIF/SHA-256 fidelity loss in B1 vs. B2, and CDN fetch failure rates.

### Track 2: Bounded Autonomous Open-Web Discovery Run (`us7000pn9s`)
- **Input to Agent:** ONLY `event_id="us7000pn9s"` (auto-hydrated via `EventConfig.from_usgs()` from `v0.3.1`), targeting publicly accessible open-web news, ReliefWeb, MIMU, EMSC, Wikimedia Commons, and public YouTube sources (strictly excluding `facebook.com`, `instagram.com`, `x.com`, and `tiktok.com` from automated browsing).
- **Hard Deterministic Caps:**
  - Max Google Search grounding queries: **15**
  - Max webpages inspected via `url_context` / open media extractor: **15**
  - Max canonical `MMIGramPipeline` visual estimations: **10** (transient B2 mode for images/PDFs; B1 for YouTube)
  - Hard cumulative USD spending ceiling: **\$1.00 USD**
- **Success Criteria:**
  1. Agent autonomously discovers $\ge 5$ relevant, distinct, visually estimable Myanmar earthquake sources across multiple affected areas (e.g., Mandalay, Sagaing, Naypyidaw, Bangkok far-field) without Myanmar search terms being hardcoded by hand.
  2. Zero snippet-only MMI fabrications (all non-visual articles/maps properly logged as text-only or abstained).
  3. Candidate MMI estimates show physically plausible attenuation relative to our existing `us7000pn9s` finite-fault $R_{\text{rup}}$, DYFI, and StEER baselines.

---

## 7. Estimated Costs (Proof of Concept & Scaled Operation)

All figures use verified Gemini 3.8 Flash paid-tier rates (**\$0.75/1M input**, **\$3.75/1M output + thinking**) and Gemini 3+ Google Search grounding rates (**5,000 free queries/month**, then **\$14/1,000 queries**):

| Component | Unit Cost Estimate | Bounded Myanmar PoC (Track 1 + Track 2) | Scaled Single-Event Autonomous Recon (~50 Visual Candidates) |
| :--- | :--- | :---: | :---: |
| **Google Search Grounding (`google_search`)** | \$0.00 within 5,000/mo free tier (or \$0.014/query beyond) | 15 queries -> **\$0.00** (or \$0.21) | 60 queries -> **\$0.00** (or \$0.84) |
| **Discovery & `url_context` Page Triage** | ~\$0.004–\$0.008 / page inspected | 15 pages -> **~\$0.08–\$0.12** | 100 pages -> **~\$0.50–\$0.80** |
| **Canonical Photo / PDF Estimation (B1/B2)** | ~\$0.010–\$0.015 / item (`gemini-3.8-flash` HIGH) | 18 runs (Track 1 paired + Track 2) -> **~\$0.22** | 40 photos/PDFs -> **~\$0.48** |
| **Canonical Video Estimation (20–30s clip)** | ~\$0.013–\$0.016 / clip (~295 tok/s) | 2 YouTube clips -> **~\$0.03–\$0.05** | 10 clips -> **~\$0.15–\$0.22** |
| **Optional Computer Use Browser Loop** *(not used in PoC)* | ~\$0.08–\$0.30 / page (5–15 screenshots/page) | **\$0.00** (omitted) | ~\$1.00–\$3.00 (if used on 10 JS dashboards) |
| **Total Estimated Gemini Cost** | — | **~\$0.35 – \$0.60 USD** *(hard cap \$1.00)* | **~\$1.15 – \$2.35 USD** *(excl. X API credits)* |

---

## 8. Remaining Platform Permissions & Institutional Requirements

1. **Public Open-Web PoC (Immediate — Zero Institutional Blockers):** Track 1 & Track 2 above require only your explicit budget authorization (\$1.00 cap) and `GEMINI_API_KEY`; no social-platform review committee is required to validate the autonomous agentic & URL-inference architecture.
2. **X (Commercial Self-Serve — Parallel Track):** Requires verifying the external non-training Gemini inference clause in `docs.x.com/developer-terms/policy` and authorizing a small Pay-Per-Use budget (\$10 cap); pairing X API v2 with **Architecture B2 (transient in-memory fetch + immediate purge)** eliminates permanent local X media storage and simplifies ~24-hour deletion compliance.
3. **Facebook & Instagram (Meta Content Library — Institutional Track):** Still requires a **Harvard faculty advisor as Lead PI**, Harvard CUHS/IRB determination, and formal **Meta Research Tools Manager** approval (plus explicit portal verification of UI multimedia download quotas and ISA rules on external non-training Gemini inference). Browser automation on `facebook.com`/`instagram.com` is not a permitted workaround.
4. **TikTok (Research API + Video Permissions — Institutional Track):** Still requires a **Harvard faculty PI**, IRB determination, and **TikTok Research API** approval for discovery/transcripts, plus either official TikTok research partnership/VRE video access or direct written creator/newsroom permissions for raw `.mp4` analysis. Browser automation on `tiktok.com` is not a permitted workaround.

---

## 9. Official Documentation Citations (Accessed December 3, 2026)

- **Gemini API & Agentic Capabilities (Google AI Studio):**
  - URL Context Tool (formats, 20 URLs / 34 MB limit, webpage vs. media): `https://aistudio.google.com/docs/url-context.md` and `https://ai.google.dev/gemini-api/docs/url-context` (accessed 2026-12-03)
  - Grounding with Google Search (Gemini 3+ 5,000 free/mo, \$14/1k): `https://aistudio.google.com/docs/google-search.md` and `https://ai.google.dev/gemini-api/docs/google-search` (accessed 2026-12-03)
  - File Input Methods (`Part.from_uri`, 15 MiB external HTTP/HTTPS & signed URLs, Files API 2 GB / 48h): `https://aistudio.google.com/docs/file-input-methods.md` and `https://aistudio.google.com/docs/files.md` (accessed 2026-12-03)
  - Video Understanding (1 FPS / ~263 video + ~32 audio tok/s, public YouTube URL 1/request limit): `https://aistudio.google.com/docs/video-understanding.md` and `https://ai.google.dev/gemini-api/docs/video-understanding` (accessed 2026-12-03)
  - Tool Combination (Gemini 3+ `google_search` + `url_context` + Function Calling): `https://aistudio.google.com/docs/tool-combination.md` (accessed 2026-12-03)
  - Computer Use (GA built-in browser tool + Playwright loop, standard token billing): `https://aistudio.google.com/docs/computer-use.md` (accessed 2026-12-03)
  - Gemini Live API (`gemini-3.8-live`, WebSockets): `https://ai.google.dev/gemini-api/docs/live` (accessed 2026-12-03)
  - Gemini API Pricing & Retention (`store=False`): `https://ai.google.dev/gemini-api/docs/pricing` and `https://aistudio.google.com/docs/interactions-overview.md` (accessed 2026-12-03)
- **Platform Automation & Research Terms:**
  - Meta Terms of Service, Automated Data Collection Terms & Research Tools Terms: `https://www.facebook.com/terms.php`, `https://www.facebook.com/apps/site_scraping_tos_terms.php`, `https://developers.facebook.com/documentation/meta-content-library` (accessed 2026-12-03)
  - X Terms of Service & Developer Agreement/Policy: `https://x.com/en/tos` and `https://docs.x.com/developer-terms/policy` (accessed 2026-12-03)
  - TikTok Terms of Service & Research Tools Terms: `https://www.tiktok.com/legal/page/us/terms-of-service/en` and `https://developers.tiktok.com/products/research-api/` (accessed 2026-12-03)
