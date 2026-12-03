# MMI-Gram Architecture Reference (v0.3.1)

## Overview

MMI-Gram is organized around a single canonical 3-stage scientific inference pipeline (`mmigram.workflow.pipeline.MMIGramPipeline`) that processes PDFs, photographs, and videos uniformly without duplicating estimation logic.

### Stage 1: Prepare Observation
- **Normalization (`mmigram.ingestion.normalizer`, `pdf_extractor`)**: Computes SHA-256, MIME type, file size, image dimensions, or PDF text/page/image counts into an `EvidenceBundle`. Unknown fields remain `None`.
- **Deterministic Preprocessing (`mmigram.preprocess`)**:
  - `hashing.py`: Exact SHA-256 and logo-excluded content-image perceptual hashing (`dHash`).
  - `coordinates.py`: Strict deterministic parsing of DMS (enforcing minutes/seconds `< 60`), anchored directional decimals (preventing leading-digit truncation), explicitly labeled coordinate pairs, and map URLs, validated via `mmigram.geolocation.validator`.
  - `temporal.py`: Reads EXIF capture time strictly from Exif sub-IFD `0x8769` tag `36867` (`DateTimeOriginal`), distinguishes edit-only IFD0 tag `306` (`ModifyDate`), converts explicit ISO-8601 timezone offsets to UTC, and avoids narrative date false positives.
  - `metadata_forensics.py`: Deterministic EXIF/PNG/PDF software-tag inspection (`EXIF_INDICATOR_FOUND`, `NO_INDICATORS_DETECTED`, `METADATA_ABSENT`).

### Stage 2: Analyze Observation
- **Reference Grounding (`mmigram.seismology.mmi_reference`)**: Pure-stdlib loader for packaged `mmigram/assets/mmi_scale_definitions.json` (`usgs_10level_v1` and `full_12level_v1`), failing loudly if missing or malformed.
- **Unified Multimodal Estimator (`mmigram.inference.estimator`, `gemini_provider`)**: Embeds all 10 USGS MMI definitions directly into the multimodal Gemini prompt (removing Pinecone, LangChain, LangGraph, and multi-hop CRAG infrastructure). Outputs structured JSON covering visual authenticity assessment, relevance/estimability, damage description, structural vulnerabilities, damage mechanism (`shaking`, `ground_failure`, `surface_faulting`, `mixed`), reference-grounded MMI (`1.0–10.0` or explicit `None` abstention), and uncalibrated confidence. Offline replay is keyed strictly by SHA-256.

### Stage 3: Finalize Observation
- **Scientific & Schema Validation (`mmigram.validation.validator`)**: Validates MMI range/abstention, dual coordinate reconciliation (`document_coordinates` vs. `model_coordinates`), regional bounds, finite-fault `Rrup`/`Repi`/`Rhypo` (`rrup_calculator.py`, supporting triangulated fault surfaces and `LineString` traces with degenerate-triangle guards), and a non-coercive `Rrup`-only physics warning. Emits one status (`ESTIMATED`, `ABSTAINED`, `REVIEW_REQUIRED`, or `REJECTED`) and an explicit `flags` list.
- **Batch Persistence (`mmigram.workflow.batch_runner`)**: Keyed by `(sha256, model_id, mode)`, strictly separating live and dry-run checkpoints, honoring custom pricing, charging failed live calls conservatively, checking budget before every individual attempt, and retrying only transient errors.
- **Human Review & ShakeMap Export (`mmigram.review.queue`, `mmigram.seismology.shakemap_exporter`)**: Crash-safe atomic `HumanReviewQueue` preserving existing expert decisions, validating MMI/coordinate overrides, and flowing approved/overridden observations directly into ShakeMap 4.5 `agent_mmi_dat.json` (`nresp=None`, 64-bit observation codes).

## Historical Recovery of Retired Components

The legacy FastAPI server (`server/`), React frontend (`src/client/`), CRAG/Pinecone services, keyword screening gates (`screening/`), arbitrary-score QC (`qc/`), legacy parser (`geolocation/parser.py`), stub `MMIGramWorkflow` (`workflow/graph.py`), and `RedditConnector` (`ingestion/reddit_connector.py`) were retired in `refactor/canonical-mmi-gram` and remain preserved in Git history at commits `10b3714` (`presentation/eps55-final-prep`) and `aefb6a0` (`feature/quake-agent-integration`):

```bash
git show 10b3714:server/app.py
git show 10b3714:src/mmigram/ingestion/reddit_connector.py
```
