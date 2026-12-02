# Antigravity Session Record: Live Two-Photo Social Media Blind Demonstration

## 1. Session Metadata
- **Date:** December 2, 2026
- **Researcher:** Jason Deng (Harvard EPS 55)
- **Model (Agent):** Gemini 4 Hydrogen (High)
- **Inference Model:** Google AI Studio (`ai_studio`) `gemini-3.8-flash` with `GEMINI_THINKING_LEVEL=HIGH`
- **Branch:** `presentation/eps55-final-prep` (commit `aefb6a0` on `feature/quake-agent-integration` and `main` preserved untouched)
- **Authorized Spend:** **$0.020803 USD** across 2 API calls (11,009 total tokens) vs. $1.00 authorized ceiling
- **Tests Executed:** `PYTHONPATH="src:server:.clean_venv/lib/python3.13/site-packages" /opt/anaconda3/bin/pytest tests/` -> **237 passed, 1 skipped** in 16.06s

---

## 2. Objective & Experimental Protocol
Execute a blind live demonstration on two user-selected social media photographs (`data/social_demo/photo_01.jpeg` and `data/social_demo/photo_02.jpeg`) using the identical inference prompt and model configuration, zero filename or expected-class leakage, no assumed Myanmar origin, explicit provenance separation between deterministic screening rules and Gemini visual assessment, and complete retention of prompts, raw responses, checksums, and token/cost telemetry.

---

## 3. Outcomes Summary

| Case | File SHA-256 | Deterministic Metadata Gate | Gemini Visual Authenticity | Gemini Relevance | MMI / Decision | Raw Confidence | Tokens & Cost |
| :--- | :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| `PHOTO-01` | `afa1d0d24a0cf717...e074c` | `NO_INDICATORS_DETECTED` | `AUTHENTIC_CANDIDATE` | `ESTIMABLE` | **`MMI 5.2`** | `0.78` (uncalibrated) | 5,391 tok ($0.009989) |
| `PHOTO-02` | `f33e23c55fc84165...fffb5` | `NO_INDICATORS_DETECTED` | **`SUSPICIOUS_SYNTHETIC`** | `NOT_ESTIMABLE` | **Explicit `ABSTAINED`** | `N/A` (`null`) | 5,618 tok ($0.010814) |

---

## 4. Presentation Assets Produced
- `presentation_assets/social_demo_live/social_demo_results.json` (retains full 9,747-char prompt, raw Gemini responses, SHA-256 checksums, token usage, cost, and deterministic vs. visual screening provenance)
- `presentation_assets/social_demo_live/social_demo_comparison_slide.png` (300 DPI side-by-side presentation slide)
- `presentation_assets/social_demo_live/social_demo_comparison.md`
- `presentation_assets/social_demo_live/social_demo_report.md`
- `presentation_assets/social_demo_live/social_demo_report.html`
