# MMI-Gram Scientific Reference, Prompt & Validation Methodology

This document clarifies the boundary between runtime scientific knowledge, model instructions, developer guidelines, and validation semantics in MMI-Gram (`v0.3.0`).

---

## 1. Three Distinct Knowledge Layers

MMI-Gram strictly separates three artifacts that serve completely different roles:

| Artifact | Location | Used at Runtime? | Role |
| :--- | :--- | :---: | :--- |
| **MMI Reference Knowledge** | `src/mmigram/assets/mmi_scale_definitions.json` (loaded by `mmigram.seismology.mmi_reference.LocalMMIReference`) | **Yes** | Packaged, versioned text definitions of each Modified Mercalli Intensity level embedded directly into every Gemini request. |
| **Canonical Inference Prompt** | `CanonicalMMIEstimator.build_prompt()` (`PROMPT_VERSION = "canonical_v1"` in `src/mmigram/inference/estimator.py`) | **Yes** | Structured 4-step seismological instruction template and JSON schema shared identically across PDFs, photographs, and videos. |
| **Developer Agent Skill** | `.agents/skills/mmi-gram-workflow/SKILL.md` | **No** | Engineering and scientific-integrity guidelines for human/AI code maintainers; never transmitted to Gemini during inference. |

---

## 2. MMI Reference Scales: Provenance & Limitations

The packaged JSON asset (`src/mmigram/assets/mmi_scale_definitions.json`) contains two versioned scales:

1. **`usgs_10level_v1` (Default Operational Scale, MMI I–X):**
   - **Provenance:** Reflects the operational 10-level Modified Mercalli Intensity scale conventionally used by USGS ShakeMap and "Did You Feel It?" (DYFI), capping operational macroseismic structural damage indicators at Intensity X.
   - **Runtime Use:** All 10 definitions (~2 KB) are validated for completeness (`validate_scale_completeness`) and injected verbatim into every multimodal Gemini prompt. Embedding the entire scale inline eliminates vector-store retrieval errors, missing-level truncation, and external database dependencies (Pinecone/LangChain).
   - **Limitations:** Macroseismic scales were historically designed for aggregated community observations rather than single photographs. A single damaged structure (especially a vulnerable soft-story or unreinforced masonry building) can overstate community-wide intensity; conversely, an indoor shelf photograph cannot rule out stronger structural shaking elsewhere in the neighborhood.

2. **`full_12level_v1` (Classical Reference Scale, MMI I–XII):**
   - **Provenance:** Reflects the classical Wood & Neumann (1931) / Richter (1958) 12-level scale including extreme and cataclysmic levels XI–XII.
   - **Limitations:** Retained for comparative historical reference; USGS ShakeMap operational intensity fields cap standard macroseismic assignments at X (`usgs_10level_v1`).

---

## 3. Epistemic Semantics & Validation Rules

### Uncalibrated Model Confidence
- `raw_uncalibrated_confidence` (`[0.0, 1.0]` or `None`) is an **uncalibrated self-reported model judgment**, never an empirical probability or formal standard error.
- `seismic_intensity.is_calibrated` is always `False` on raw model outputs.
- Values below `0.75` trigger `LOW_CONFIDENCE` and route the observation to `REVIEW_REQUIRED`. Values outside `[0.0, 1.0]` are rejected as schema/range violations (`REJECTED`).

### Explicit Abstention & Authenticity Screening
- When visual evidence is synthetic/manipulated, non-seismic, purely modeled (e.g., ShakeMap PGA contours), or insufficient for macroseismic grading, Gemini is instructed to abstain (`abstained=True`, `mmi_estimation=None`, `raw_uncalibrated_confidence=None`).
- Offline runs without a matching SHA-256 replay record also abstain cleanly (`status="ABSTAINED"`, `mmi_estimation=None`) rather than fabricating fallback numbers.
- Neither EXIF/software metadata checks (`preprocess/metadata_forensics.py`) nor Gemini visual assessments (`AUTHENTIC_CANDIDATE` / `SUSPICIOUS_SYNTHETIC` / `UNCERTAIN`) constitute definitive forensic proof; they serve strictly as transparent screening signals for human adjudication.

### Technical Completeness vs. Scientific Export Approval
- `ObservationRecord.export_eligible` (mirrored as `validation.technical_export_candidate`) indicates **pre-review technical completeness only**: valid numeric MMI in `[1.0, 10.0]`, site-specific in-bounds coordinates, and zero validation flags.
- It does **not** mean an observation is scientifically approved for USGS ShakeMap assimilation.
- `ShakeMapExporter.export_observations(..., require_expert_approval=True)` enforces:
  1. Explicit expert approval or override in `HumanReviewQueue` (`APPROVED` or `OVERRIDDEN`, invalidated automatically if observation provenance changes),
  2. Strict `event_id` consistency, and
  3. Live execution provenance (blocking dry-run, simulated, mocked, and `offline_replay` records from scientific exports).

### Finite-Fault Surface `Rrup` vs. Fault Trace `rtrace_km` vs. `Repi`
- `rrup_km` is computed **only** when a 3D finite-fault rupture surface (`Polygon` / `MultiPolygon` mesh in USGS `rupture.json`) is available (`distance_source="finite_fault_mesh"`).
- `rtrace_km` is computed via exact 3D point-to-segment distance when only a 1D fault trace (`LineString` / `MultiLineString`) is supplied (`distance_source="fault_trace_linestring"`).
- `repi_km` and `rhypo_km` use Haversine / slant distance to the event epicenter/hypocenter (`distance_source="hypocenter_alternative"`).
- The non-coercive distance warning `PHYSICS_RRUP_ANOMALY` is applied **strictly** to 3D finite-fault surface `rrup_km`, never to 1D trace distance `rtrace_km` or epicentral distance `repi_km`.
