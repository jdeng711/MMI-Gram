# Side-by-Side Comparison: Blind Social Media Earthquake Photo Demonstration

**Model Configuration:** Google AI Studio (`ai_studio`) | `gemini-3.8-flash` (`GEMINI_THINKING_LEVEL=HIGH`)  
**Reference Grounding:** 10 local USGS MMI definitions (`usgs_10level_v1`)  
**Inference Protocol:** Identical 9,747-character blind prompt applied to both photographs with zero filename hints, zero expected classifications, and zero event/location assumptions (`Event=UNREPORTED`, `Timestamp=UNREPORTED`, `Coordinates=UNKNOWN`).  
**Total Live Spend:** **$0.020803 USD** across 2 API calls (11,009 total tokens) against authorized $1.00 ceiling.

---

| Dimension | `PHOTO-01` (`photo_01.jpeg`) | `PHOTO-02` (`photo_02.jpeg`) |
| :--- | :--- | :--- |
| **Dimensions & SHA-256** | `1140×760 px` \| `afa1d0d24a0cf717...e074c` | `800×800 px` \| `f33e23c55fc84165...fffb5` |
| **Deterministic Rules (`RecycledMediaGate`, `AuthenticityGate`, `TemporalGate`)** | `UNIQUE` media \| `NO_INDICATORS_DETECTED` (stripped EXIF; no text/EXIF AI software tags) \| `EVENT_AND_TIME_UNREPORTED` \| `QC=REJECTED` (`INVALID_COORDINATES`) | `UNIQUE` media \| `NO_INDICATORS_DETECTED` (stripped EXIF; deterministic metadata alone missed synthetic nature!) \| `EVENT_AND_TIME_UNREPORTED` \| `QC=REJECTED` |
| **Gemini Visual Authenticity** | **`AUTHENTIC_CANDIDATE`** — coherent interior lighting, realistic spilled-liquid reflections, legible Traditional Chinese (`服務台`) and Korean packaging labels, natural worker posture. | **`SUSPICIOUS_SYNTHETIC`** — smoke/dust rising from a central road fissure *during heavy rain*, hurricane-bent background trees vs. calm foreground hair/clothing, garbled emergency vehicle markings, neatly placed isolated bricks on wet asphalt. |
| **Gemini Relevance Screening** | **`ESTIMABLE`** (`is_earthquake_relevant: true`) — non-structural retail contents disturbance. | **`NOT_ESTIMABLE`** (`is_earthquake_relevant: false`) — generative AI synthetic disaster rendering. |
| **Damage Interpretation** | Multiple glass condiment bottles shaken from unrestrained retail shelves onto polished floor with breakage and spilled liquid; majority of shelf stock upright; shelves/building structurally plumb. | Synthetic jagged street fissure, neat scattered bricks, left awning/masonry cracking amidst contradictory weather tropes. |
| **MMI Decision / Abstention** | **`MMI 5.2`** (consistent with MMI V: unanchored objects overturned, some glassware/bottles broken, no structural damage). | **Explicit `ABSTAINED`** (`mmi_estimation: null`) — withheld to prevent synthetic data contamination. |
| **Raw Uncalibrated Confidence** | **`0.78`** (`is_calibrated: false`) | **`N/A`** (`null`) |
| **Coordinates & Timestamp** | `UNKNOWN (not invented)` \| `UNREPORTED` | `UNKNOWN (not invented)` \| `UNREPORTED` |
| **Tokens & Cost** | 3,409 prompt + 789 cand + 1,193 thoughts = **5,391 tokens** (**$0.009989**) | 3,418 prompt + 735 cand + 1,465 thoughts = **5,618 tokens** (**$0.010814**) |

---

## Key Research Takeaway for EPS 55 Presentation

1. **Deterministic Metadata Alone Is Insufficient:** Stripped JPEGs remove generative software EXIF tags (`NO_INDICATORS_DETECTED` on both photos via deterministic rules).
2. **Multimodal Reasoning Bridges the Gap:** Under a strictly blind identical prompt, **Gemini 3.8 Flash (`HIGH` thinking)** accurately separated an authentic indoor shaking observation (`MMI 5.2`, raw confidence `0.78`) from a synthetic AI disaster scene via physical and atmospheric consistency checks (`SUSPICIOUS_SYNTHETIC` → explicit abstention).
3. **Provenance & Abstention Discipline:** Missing geolocation and timestamps were preserved as `UNKNOWN` / `UNREPORTED` (never inferred or defaulted to Myanmar `us7000pn9s`), and `QC` correctly flagged unverified missing coordinates rather than allowing ShakeMap ingestion.
