# Antigravity Session Record: MMI-Gram Phase II Autonomous Agentic Reconnaissance and URL-Based Inference

## 1. Session Metadata
- **Date:** December 3, 2026
- **Researcher:** Jason Deng (Harvard EPS 55)
- **Collaborator:** Clara Yoon (USGS)
- **Development Branch:** `feature/phase2-social-ingestion` (building cleanly on commit `9fda4c1`; Phase I baseline `main` `7b795d9` / `v0.3.1` `f6d4bc8` / `v0.3.0` `a1d48fe` untouched)
- **Code / Model Modifications:** None (research, architecture design, and PoC planning only)
- **Paid API Calls Executed:** `0` (\$0.00)
- **Platform Automation / Scraping Executed:** None
- **Full Research Deliverable:** `docs/research/phase2_agentic_recon_url_inference.md` (and conversation artifact `phase2_agentic_recon_url_inference.md`)

---

## 2. Exact Archived User Prompt

> # Phase II: Autonomous Agentic Reconnaissance and URL-Based Inference
>
> I would like to clarify the fundamental objective of MMI-Gram Phase II.
>
> Our goal is not necessarily to build a large local database of downloaded social media photographs and videos.
>
> Instead, I envision an autonomous earthquake reconnaissance agent that can discover relevant online sources, navigate to them, examine available visual evidence, and estimate MMI through the existing canonical estimator.
>
> Investigate whether permanent multimedia download and storage can be optional rather than mandatory.
>
> ## 1. Investigate Gemini's native agentic capabilities
>
> Using current official Google documentation, investigate:
>
> - Google Search grounding.
> - URL Context.
> - Direct HTTP/HTTPS media file inputs.
> - Signed media URLs.
> - Gemini Computer Use.
> - Function calling and tool combinations.
> - Direct video URL inference.
> - Gemini Live API, where scientifically relevant.
> - Browser integration using Playwright or comparable tools.
>
> Specifically verify compatibility with our existing Gemini 3.8 Flash model and Google AI Studio provider.
>
> Distinguish ordinary webpage URLs from direct image/video file URLs.
>
> Determine whether the model actually receives visual evidence or only webpage text, captions, thumbnails, and search snippets.
>
> ## 2. Investigate three alternative access architectures
>
> Compare:
>
> A. Conventional API-based media download and local storage.
>
> B. Direct URL-based inference without permanent local media storage.
>
> C. Autonomous browser navigation and transient visual analysis.
>
> For each approach, assess:
>
> - Scientific usefulness.
> - Technical feasibility.
> - Model compatibility.
> - Photograph and video support.
> - Cost and latency.
> - Authentication requirements.
> - Provenance and reproducibility.
> - Platform permissions.
> - Privacy and data-transfer implications.
>
> ## 3. Reassess our four primary platforms
>
> Reevaluate Facebook, Instagram, X, and TikTok in light of the possibility of transient URL-based or browser-based inference.
>
> Investigate whether authorized research access permits an agent to discover and analyze content without permanently exporting or storing multimedia.
>
> Do not assume that transient processing, screenshots, or browser automation automatically bypass platform restrictions.
>
> Distinguish:
>
> - Automated discovery.
> - Authorized viewing.
> - Transient media retrieval.
> - External model processing.
> - Permanent storage.
> - Derived scientific outputs.
>
> Investigate whether a narrower research-access request focused on transient analysis would be feasible.
>
> ## 4. Autonomous reconnaissance agent
>
> Propose a lightweight agentic discovery layer above the existing canonical MMI-Gram estimator.
>
> The intended workflow is:
>
> 1. Accept a USGS earthquake event ID.
> 2. Retrieve earthquake metadata.
> 3. Identify affected geographic regions and relevant local languages.
> 4. Generate suitable search queries.
> 5. Discover candidate social media posts, news reports, and other earthquake evidence.
> 6. Open and inspect accessible sources.
> 7. Identify relevant photographs, videos, captions, and location clues.
> 8. Submit authorized visual evidence to the canonical estimator.
> 9. Record candidate MMI observations and scientific provenance.
> 10. Continue searching within an explicit budget and observation limit.
>
> The agent should be capable of selecting appropriate discovery and evidence-access tools based on the source.
>
> Do not build separate MMI estimators.
>
> Preserve the v0.3.1 Phase I baseline and existing Phase II provenance work.
>
> ## 5. Scientific reproducibility
>
> Investigate how URL-based inference can preserve sufficient provenance without requiring a permanent raw multimedia archive.
>
> Consider source URLs, record IDs, retrieval timestamps, permitted content hashes, evidence descriptions, observed physical effects, and model inference records.
>
> Clearly distinguish actual visual analysis from conclusions based solely on captions or search snippets.
>
> Do not treat unverified event attribution or location clues as established scientific facts.
>
> ## 6. Proposed proof of concept
>
> Propose a small autonomous reconnaissance experiment for the March 28, 2025 Myanmar earthquake.
>
> Initially use publicly accessible, appropriately licensed news photographs, videos, PDFs, or other authorized evidence to test the technical concept independently of restricted social media access.
>
> Compare direct URL inference with the existing local-file inference method using identical evidence and MMI reference definitions.
>
> Assess whether the agent can independently discover relevant sources and return scientifically meaningful candidate observations.
>
> Do not execute paid requests or unauthorized platform automation yet.
>
> ## 7. Deliverables
>
> Provide:
>
> - A comparison of the three access architectures.
> - Verified Gemini capabilities and limitations.
> - A revised four-platform feasibility matrix.
> - A proposed minimal autonomous reconnaissance architecture.
> - Any necessary changes to EvidenceBundle.
> - A bounded proof-of-concept experiment.
> - Estimated costs.
> - Remaining platform permissions and institutional access requirements.
>
> Do not undertake another major architectural refactor or introduce unnecessary verification frameworks.
>
> Archive this prompt and your actual response.
>
> The central objective is autonomous earthquake evidence discovery and analysis, not multimedia archival for its own sake.

---

## 3. Summary of Verified Findings & Recommendations

1. **Permanent Media Storage Can Be Optional, With Two Strict Guardrails:**
   - **Architecture B2 (Transient In-Memory Fetch -> Hash/EXIF -> Submit to Canonical Estimator -> Immediate Purge)** is the strongest default for authorized APIs (especially X API v2) and open web media: it eliminates permanent raw media archives on disk while preserving bit-level `sha256`, perceptual `dhash`, EXIF `DateTimeOriginal`, and dimensions.
   - **Architecture B1 (Direct Server-Fetched `Part.from_uri`)** is uniquely valuable for **public YouTube earthquake videos** (max 1 YouTube URL/request, public only; officially supported by Google without prohibited video downloading) and direct public HTTPS media $\le 15\text{ MiB}$, though it cannot compute local `sha256`/EXIF hashes.
   - **Ordinary Webpage vs. Direct Media URL:** Verified that `google_search` returns text snippets/URLs only and `url_context` (max 20 URLs / 34 MB/URL) extracts HTML text/captions only from ordinary webpages—it does **not** visually inspect embedded `<img>` photos or `<video>` tags. Visual MMI estimation requires explicit direct media URLs, transient media bytes, or rendered visual captures.
   - **Browser Automation (`computer_use` + Playwright) & Live API:** Gemini 3+ natively supports `computer_use` (standard token billing, high 5–15x multi-screenshot cost, static viewport only—unsuitable for shaking videos) and `google_search` + `url_context` + Function Calling combinations; `gemini-3.8-live` is designed for real-time voice/camera dialogue rather than structured asynchronous reconnaissance.
2. **Platform Policy Reality Check (Facebook, Instagram, X, TikTok):**
   - Verified that transient processing, screenshots, and Playwright / Computer Use browser automation **do not bypass** Meta's *Terms of Service* / *Automated Data Collection Terms*, X's *Terms of Service*, or TikTok's *Terms of Service*.
   - **X API v2 + Architecture B2** is the cleanest immediate automated social-platform pilot once the Developer Policy external non-training AI clause is verified in `console.x.com` (zero permanent local X media archive simplifies ~24-hour deletion compliance).
   - **Meta & TikTok:** Narrowing academic proposals to **zero permanent raw media archival (transient inspection + non-training paid-tier inference with `store=False`)** strengthens IRB and privacy posture, while still requiring Harvard faculty PI sponsorship and explicit permission for any external Gemini transfer.
3. **Minimal Autonomous Reconnaissance Agent & `EvidenceBundle` Evolution:**
   - Designed a 10-step lightweight discovery layer above `MMIGramPipeline` (`EventConfig.from_usgs()` + `google_search` + `url_context` + 4 minimal Python tools with deterministic domain allowlist, visual-only verification guard, and hard USD/item caps).
   - Specified 6 minimal optional `EvidenceBundle` additions (`input_mode`, `media_url`, `media_retained_locally`, `visual_evidence_verified`, `retrieval_http_status`, `retrieval_etag`) for future URL-inference implementation without altering `v0.3.1` or `CanonicalMMIEstimator`.
4. **Proposed Bounded Myanmar Proof of Concept (`us7000pn9s`, \$0.35–\$0.60 est., \$1.00 hard cap, subject to separate authorization):**
   - **Track 1:** Paired direct URL (B1) vs. transient in-memory (B2) vs. local-file (A) comparison on 6–8 publicly accessible, appropriately licensed Myanmar photos, ReliefWeb/MIMU PDFs, and 1–2 public YouTube shaking videos.
   - **Track 2:** Bounded open-web autonomous discovery run (15 search queries, 15 pages, <= 10 canonical estimations, strictly excluding restricted social frontends).
