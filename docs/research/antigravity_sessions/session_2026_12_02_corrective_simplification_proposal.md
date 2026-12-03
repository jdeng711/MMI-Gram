# Antigravity Session Record: MMI-Gram Corrective Development & Architectural Simplification Proposal

## 1. Session Metadata
- **Date:** December 2, 2026
- **Researcher:** Jason Deng (Harvard EPS 55)
- **Branch Baseline:** `presentation/eps55-final-prep` (`10b3714`; `aefb6a0` on `feature/quake-agent-integration` and `main` preserved untouched)
- **Inputs Reviewed:** Independent Claude audit (`01_Claude_Audit.md`), consolidated ChatGPT audit (`02_ChatGPT_Audit.md`), `probe.py` / `probe.log` (23 reproduced failure scenarios), `pytest.log`, and current repository source modules (`~15,910` LOC across `src/mmigram/` and `server/`).
- **Paid API Calls Executed:** `0` ($0.00)
- **Code / Research Data Modified:** None (proposal-only milestone; all Myanmar and two-photo live outputs untouched).

---

## 2. Archived User Prompt

> # MMI-Gram Corrective Development and Architectural Simplification
>
> Now that the EPS 55 presentation is complete, I want to return to improving MMI-Gram before expanding into automated social media ingestion.
>
> However, after reflecting on the previous development stages, I believe we may have overengineered several screening, quality-control, and verification components.
>
> The primary research objective remains straightforward: estimate macroseismic intensity from unstructured multimedia evidence using Gemini and investigate its potential contribution to ShakeMap.
>
> We should not unnecessarily transform MMI-Gram into an elaborate rule-based verification platform.
>
> ## Development philosophy
>
> Favor simplicity, maintainability, scientific correctness, and a single canonical inference workflow.
>
> Use deterministic Python for tasks with objectively computable answers, such as coordinate parsing, timestamp parsing, duplicate hashing, rupture distance, schema validation, data persistence, cost accounting, and ShakeMap integration.
>
> Use Gemini for semantic and visual interpretation, including evidence relevance, damage interpretation, potential synthetic imagery, structural vulnerability, damage mechanism, and reference-grounded MMI estimation.
>
> Preserve human review for scientific decisions that cannot be reliably automated.
>
> Do not use model judgments as proof of authenticity or scientific accuracy.
>
> ## Stage 1: Audit and simplification plan
>
> Start from the latest presentation branch, preserving all integration and presentation milestones.
>
> Review the attached independent Claude and ChatGPT audits.
>
> For every existing module and reported issue, recommend one of four actions:
> - KEEP: Necessary functionality that is already appropriately implemented.
> - FIX: Necessary functionality with demonstrated defects.
> - SIMPLIFY: Useful functionality whose current implementation is unnecessarily complex.
> - RETIRE: Redundant, obsolete, or unnecessary functionality.
>
> In particular, assess: RelevanceGate, AuthenticityGate, TemporalGate, RecycledMediaGate, SpatialGate, CompositeScreener, Coordinate validation and resolution, PhysicsCritic, QC checker and scoring, Human review queue, GeneralSteerPipeline, Social photograph workflow, Legacy MMIGramWorkflow, CRAG implementation, Server-side inference, Local MMI reference retrieval.
>
> Identify duplicated responsibilities and inconsistent inference paths. Do not assume every existing abstraction needs to survive.
>
> ## Stage 2: Propose a simpler canonical architecture
>
> Design one consistent scientific inference workflow that can accept PDFs, photographs, videos, and eventually social media posts. Separate ingestion-specific functionality from the scientific estimator.
>
> The proposed architecture should roughly follow:
> 1. Input normalization and provenance.
> 2. Lightweight deterministic preprocessing.
> 3. Multimodal Gemini assessment grounded in versioned MMI reference knowledge.
> 4. Necessary scientific and schema validation.
> 5. Structured observation output.
> 6. Human review and ShakeMap export.
>
> Reconsider the extensive keyword-based relevance gate (85 documents deferred). Reconsider overly complex authenticity and temporal heuristics. Retain simple and meaningful scientific statuses while avoiding overlapping QC scores and redundant classifications. Evaluate whether the current CRAG architecture remains necessary for the standard local full-scale MMI workflow.
>
> ## Stage 3: Essential corrective maintenance
>
> Address: arbitrary local-file access and server security vulnerabilities; unsafe remote fetching and cross-user result disclosure; batch checkpoint collisions and live/dry-run contamination; failed-request accounting and budget enforcement; incorrect coordinate parsing and regional validation; incorrect timestamp handling; degenerate rupture geometry and Rrup/Repi confusion; loss of expert decisions and invalid overrides; fabricated fallback scientific outputs; missing package dependencies and reference assets; unreliable installation and test discovery.
>
> ## Stage 4: Preserve scientific results
>
> Preserve all existing Myanmar inference results and the completed two-photo demonstration. Do not overwrite historical raw Gemini outputs. Correct deterministic metadata separately and document changes. Do not execute paid API calls, rerun the Myanmar dataset, or perform additional ShakeMap experiments without authorization.
>
> ## Stage 5: Deliver an implementation proposal
>
> Before undertaking a broad rewrite, provide:
> 1. A concise assessment of where MMI-Gram is overengineered.
> 2. A KEEP/FIX/SIMPLIFY/RETIRE table for existing components.
> 3. A proposed canonical architecture.
> 4. The expected repository structure.
> 5. A mapping from every independent audit finding to its proposed resolution.
> 6. A migration strategy preserving current research functionality.
> 7. A focused testing strategy based on scientific invariants and reproduced failures.
> 8. A proposal for updating SKILL.md after implementation.
>
> Do not introduce additional agents, gates, verification layers, abstractions, or infrastructure unless they solve a clearly demonstrated problem. Do not start automated social media ingestion yet. Archive this prompt and your response.

---

## 3. Archived Implementation Proposal Summary

The complete 8-section Stage 1–5 Implementation Proposal (including Mermaid architecture diagram, full 22-row KEEP/FIX/SIMPLIFY/RETIRE component matrix, exhaustive audit-finding-to-resolution mapping covering all Claude, ChatGPT, and 23 `probe.py` items, phased migration plan, invariant testing strategy, and `SKILL.md` update plan) was delivered in the reviewable artifact `implementation_proposal.md`.

### Core Architectural Decisions Proposed
1. **Collapse 4 parallel inference paths into 1 canonical 6-stage `MMIGramPipeline`** (`ingestion → preprocess → inference → validation → workflow/batch → review/seismology`) supporting PDFs, photos, videos, and future social bundles uniformly.
2. **Retire overengineered rule-based screening & legacy CRAG/server stacks:**
   - **RETIRE:** `RelevanceGate` (439 LOC; deferred 85 Myanmar PDFs on keyword misses), `SpatialGate` (redundant with `validator.py`), `CompositeScreener`, legacy `geolocation/parser.py`, `workflow/graph.py` (hardcoded `MMI 5.0` stub), `workflow/steer_offline_pipeline.py`, `workflow/social_demo.py` (absorbed into canonical estimator), `adapters/crag_adapter.py`, and the unauthenticated legacy `server/` inference routes (`crag.py`, `MMIRetriever.py`, `manage_model.py`, `analyzeMedia.py`, `userUpload.py`, `test_pipeline.py`) so all server RCE/LFI/SSRF/CORS/collision/fallback paths become permanently unreachable.
   - **SIMPLIFY:** `AuthenticityGate` → metadata-only EXIF inspector; `TemporalGate` → fixed `DateTimeOriginal` (sub-IFD `36867`) + timezone-aware UTC parser; `RecycledMediaGate` → logo-excluded hashing utility; `PhysicsCritic` → `Rrup`-only distance plausibility flag (no regex faulting, no `Repi` threshold misuse); `qc/` → single 4-state scientific validator (`ESTIMATED` / `ABSTAINED` / `REVIEW_REQUIRED` / `REJECTED` + `flags[]`, no arbitrary `qc_score`).
   - **FIX & KEEP:** `batch_runner.py` (SHA-256 keying, dry/live isolation, per-request failed-call cost accounting, transient-only retries, custom pricing), `review/queue.py` (preserve approvals, loud corrupt-JSON & I/O errors, strict override validation, wired into `ShakeMapExporter`), `geolocation/unified_resolver.py` & `validator.py` (strict DMS `<60`, no leading-digit truncation, no bare table numbers, proper `is_within_regional_bounds=False`), `rrup_calculator.py` (degenerate triangle guard + true `LineString` segment distance), `mmi_reference.py` (zero `langchain`, wheel-bundled JSON asset), `pyproject.toml` (complete deps, remove `pinecone-client`, `testpaths = ["tests"]`).
3. **Preserve All Scientific Milestones:** Branch from `presentation/eps55-final-prep` (`10b3714`); keep `aefb6a0`, `10b3714`, all Myanmar raw outputs, P-02 ShakeMap runs, and the two-photo demo completely immutable.

### Key Open Decisions Awaiting Researcher Approval
1. **Legacy Web Server (`server/` & `src/client/`):** Confirm whether to completely retire `server/` and archive `src/client/` for now (recommended to minimize security & maintenance surface), or keep a minimal localhost-only FastAPI wrapper around the canonical pipeline.
2. **Reddit Connector (`ingestion/reddit_connector.py`):** Confirm whether to quarantine/remove until social media ingestion is authorized, or keep as a fixed offline-only reference stub.
3. **Proceed to Phase A–D Implementation:** Upon approval, create a new branch (e.g., `refactor/canonical-mmi-gram`) from `presentation/eps55-final-prep` (`10b3714`) and execute Phases A through D with zero paid API calls.
