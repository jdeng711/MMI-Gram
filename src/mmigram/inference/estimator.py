"""
Canonical Multimodal MMI Estimator for Stage 2 (Analyze observation).

A single consistent estimator shared by PDFs, photographs, and videos:
  - Uses one versioned local USGS 10-level MMI reference scale (embedded inline; ~2 KB,
    no Pinecone, LangChain, LangGraph, or multi-hop CRAG loops required).
  - Uses one core scientific assessment prompt and structured JSON output schema.
  - Allows modality-specific context (e.g., extracted PDF text or photo caption) without
    ever duplicating MMI estimation logic across modalities.
  - Supports explicit SHA-256-keyed offline replay for deterministic, zero-cost testing.
  - Never fabricates fallback MMI values or confidence scores.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from ..core.models import EventConfig, ModelAssessment, PreparedObservation
from ..seismology.mmi_reference import LocalMMIReference
from .gemini_provider import (
    DEFAULT_MAX_OUTPUT_TOKENS,
    DEFAULT_MODEL,
    DEFAULT_PROVIDER,
    DEFAULT_THINKING_LEVEL,
    generate_content_with_telemetry,
    load_local_media_part,
    set_active_provider,
    validate_provider_configuration,
)

PROMPT_VERSION = "canonical_v1.1"

CANONICAL_ASSESSMENT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "authenticity_assessment": {
            "type": "string",
            "enum": ["AUTHENTIC_CANDIDATE", "SUSPICIOUS_SYNTHETIC", "UNCERTAIN"],
        },
        "authenticity_reasoning": {"type": "string"},
        "authenticity_indicators": {"type": "array", "items": {"type": "string"}},
        "relevance_decision": {
            "type": "string",
            "enum": ["ESTIMABLE", "NOT_ESTIMABLE", "REVIEW_REQUIRED"],
        },
        "relevance_reasoning": {"type": "string"},
        "abstained": {"type": "boolean"},
        "abstention_reason": {"type": ["string", "null"]},
        "damage_description": {"type": "string"},
        "damage_mechanism": {
            "type": "string",
            "enum": ["shaking", "ground_failure", "surface_faulting", "mixed", "none", "unknown"],
        },
        "mmi_estimation": {"type": ["number", "null"]},
        "raw_uncalibrated_confidence": {"type": ["number", "null"], "minimum": 0.0, "maximum": 1.0},
        "supporting_evidence": {"type": "array", "items": {"type": "string"}},
        "structural_vulnerabilities": {"type": "array", "items": {"type": "string"}},
        "building_type": {"type": ["string", "null"]},
        "building_materials": {"type": ["string", "null"]},
        "location_clue_text": {"type": ["string", "null"]},
        "model_inferred_coordinates": {
            "type": ["array", "null"],
            "items": {"type": "number"},
        },
        "scientific_limitations": {"type": "array", "items": {"type": "string"}},
        "reasoning": {"type": "string"},
    },
    "required": [
        "authenticity_assessment",
        "authenticity_reasoning",
        "authenticity_indicators",
        "relevance_decision",
        "relevance_reasoning",
        "abstained",
        "damage_description",
        "damage_mechanism",
        "mmi_estimation",
        "raw_uncalibrated_confidence",
        "supporting_evidence",
        "structural_vulnerabilities",
        "scientific_limitations",
        "reasoning",
    ],
}


def parse_json_payload(raw_text: str) -> Dict[str, Any]:
    """Parse JSON response strictly without fabricating missing keys."""
    if not raw_text or not raw_text.strip():
        raise ValueError("Empty model response text; cannot parse structured MMI assessment.")
    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw_text, re.DOTALL)
        if not match:
            raise ValueError(f"Model response did not contain valid JSON: {raw_text[:240]}")
        parsed = json.loads(match.group())
    if not isinstance(parsed, dict):
        raise ValueError(f"Expected JSON object from model, got {type(parsed).__name__}")
    return parsed


class CanonicalMMIEstimator:
    """
    Unified multimodal macroseismic intensity estimator for PDFs, photographs, and videos.
    """

    def __init__(
        self,
        *,
        model_name: str = DEFAULT_MODEL,
        thinking_level: str = DEFAULT_THINKING_LEVEL,
        provider: str = DEFAULT_PROVIDER,
        scale_id: str = "usgs_10level_v1",
        prompt_version: str = PROMPT_VERSION,
        max_output_tokens: int = DEFAULT_MAX_OUTPUT_TOKENS,
        allow_live_api: bool = False,
        offline_replay: Optional[Dict[str, Dict[str, Any]]] = None,
        custom_invoker: Optional[Callable[[str, PreparedObservation], tuple[str, Dict[str, Any]]]] = None,
        mmi_reference: Optional[LocalMMIReference] = None,
    ):
        self.model_name = model_name
        self.thinking_level = thinking_level
        self.provider = provider
        self.scale_id = scale_id
        self.prompt_version = prompt_version
        self.max_output_tokens = int(max_output_tokens)
        self.allow_live_api = allow_live_api
        self.offline_replay = offline_replay or {}
        self.custom_invoker = custom_invoker
        self.mmi_reference = mmi_reference or LocalMMIReference()
        self.mmi_reference_context = self.mmi_reference.format_prompt_context(self.scale_id)

    def build_prompt(
        self,
        prepared: PreparedObservation,
        event: Optional[EventConfig] = None,
    ) -> str:
        """
        Build the single canonical scientific assessment prompt shared by all modalities.
        Avoids leaking filenames as classification hints; injects modality-specific text/caption
        and explicit known metadata without inventing unknown fields.
        """
        ev = prepared.evidence
        event_str = event.event_id if (event and event.event_id != "unknown") else "UNREPORTED (do not assume any specific earthquake)"
        origin_str = (event.origin_time_utc if (event and event.origin_time_utc) else "UNREPORTED")

        coords = prepared.coordinates
        if coords and coords.get("latitude") is not None and coords.get("longitude") is not None:
            coord_str = f"{coords['latitude']}, {coords['longitude']} (source: {prepared.coordinate_provenance})"
        else:
            coord_str = "UNREPORTED (do not invent)"

        ts_info = prepared.timestamp or {}
        ts_str = ts_info.get("observed_timestamp_utc") or ev.reported_timestamp or "UNREPORTED (do not invent)"

        modality_context_lines = [
            f"- Media Modality: {ev.media_type} ({ev.mime_type})",
            f"- Event ID: {event_str}",
            f"- Event Origin UTC: {origin_str}",
            f"- Known Coordinates: {coord_str}",
            f"- Known Capture Timestamp: {ts_str}",
            f"- Source Attribution: {ev.source_attribution or 'UNREPORTED'}",
            f"- File Metadata Check: {(prepared.metadata_forensics or {}).get('status', 'METADATA_ABSENT')}",
        ]
        if ev.source_platform:
            modality_context_lines.append(f"- Source Platform: {ev.source_platform}")
        if ev.published_timestamp:
            modality_context_lines.append(
                f"- Source Publication Timestamp (NOT verified capture time; media may be recycled): {ev.published_timestamp}"
            )
        if ev.source_language:
            modality_context_lines.append(f"- Reported Source Language: {ev.source_language}")
        if ev.location_text:
            modality_context_lines.append(
                f"- Unverified Location Text (NOT verified numeric coordinates): {ev.location_text}"
            )
        if ev.caption:
            modality_context_lines.append(f"- Accompanying Caption: {ev.caption}")
        if ev.media_type == "pdf" and ev.extracted_text:
            clipped = ev.extracted_text[:6000]
            modality_context_lines.append(f"- Extracted PDF Page Text:\n{clipped}")

        context_block = "\n".join(modality_context_lines)

        return (
            "You are a rigorous earthquake reconnaissance analyst and seismologist evaluating "
            "a single unstructured multimedia observation without filename hints.\n\n"
            "Perform ALL FOUR scientific assessment steps based strictly on the visual media and supplied metadata:\n\n"
            "1. AUTHENTICITY ASSESSMENT (Visual screening; never claim proof):\n"
            "   - Inspect for generative AI, CGI, or manipulation artifacts (inconsistent illumination/weather physics,\n"
            "     garbled signs/plates, distorted faces/hands, physically implausible fractures/debris).\n"
            "   - Set 'authenticity_assessment' to 'AUTHENTIC_CANDIDATE', 'SUSPICIOUS_SYNTHETIC', or 'UNCERTAIN'.\n\n"
            "2. RELEVANCE & ESTIMABILITY:\n"
            "   - Determine whether the media provides usable physical evidence of earthquake shaking, structural damage,\n"
            "     or macroseismic effects vs. title slides, regional ShakeMap/GMPE model contours, unrelated scenes, or\n"
            "     synthetic media.\n"
            "   - Set 'relevance_decision' to 'ESTIMABLE', 'NOT_ESTIMABLE', or 'REVIEW_REQUIRED'.\n\n"
            "3. DAMAGE, VULNERABILITY & MECHANISM INTERPRETATION:\n"
            "   - Describe observed structural/non-structural/ground effects objectively.\n"
            "   - Identify structural vulnerabilities (e.g., URM, soft-story, unrestrained shelving, poor detailing).\n"
            "   - Classify 'damage_mechanism' as 'shaking', 'ground_failure' (liquefaction/landslide), 'surface_faulting',\n"
            "     'mixed', 'none', or 'unknown'. Do NOT conflate pure fault rupture or liquefaction with shaking MMI.\n\n"
            "4. REFERENCE-GROUNDED MMI ESTIMATION OR EXPLICIT ABSTENTION:\n"
            "   - Do NOT assume any specific earthquake event or invent missing coordinates/timestamps.\n"
            "   - If evidence is 'SUSPICIOUS_SYNTHETIC', 'NOT_ESTIMABLE', purely regional model contours, or insufficient\n"
            "     for macroseismic intensity, YOU MUST ABSTAIN: set 'abstained': true, 'mmi_estimation': null,\n"
            "     'raw_uncalibrated_confidence': null, and explain in 'abstention_reason'.\n"
            "   - Only when supported by the versioned USGS MMI definitions below, provide a numeric 'mmi_estimation'\n"
            "     in [1.0, 10.0] and an explicit uncalibrated 'raw_uncalibrated_confidence' in [0.0, 1.0].\n\n"
            f"SUPPLIED CONTEXT:\n{context_block}\n\n"
            f"VERSIONED MMI REFERENCE DEFINITIONS ({self.scale_id}):\n{self.mmi_reference_context}\n\n"
            "Respond ONLY with a single valid JSON object conforming to this schema:\n"
            f"{json.dumps(CANONICAL_ASSESSMENT_SCHEMA, indent=2)}"
        )

    def _payload_to_assessment(
        self,
        payload: Dict[str, Any],
        *,
        prompt: str,
        raw_response_text: str,
        execution_mode: str,
        token_usage: Dict[str, Any],
    ) -> ModelAssessment:
        abstained = bool(payload.get("abstained", False))
        raw_mmi = payload.get("mmi_estimation")
        mmi_val: Optional[float] = None
        if not abstained and raw_mmi is not None:
            try:
                mmi_val = float(raw_mmi)
            except (TypeError, ValueError):
                mmi_val = None

        raw_conf = payload.get("raw_uncalibrated_confidence")
        conf_val: Optional[float] = None
        if not abstained and raw_conf is not None:
            try:
                conf_val = float(raw_conf)
            except (TypeError, ValueError):
                conf_val = None

        if mmi_val is None and not abstained:
            # Explicit abstention rather than fabricated numeric default
            abstained = True

        return ModelAssessment(
            authenticity_assessment=str(payload.get("authenticity_assessment") or "UNCERTAIN"),
            authenticity_reasoning=str(payload.get("authenticity_reasoning") or ""),
            authenticity_indicators=list(payload.get("authenticity_indicators") or []),
            relevance_decision=str(payload.get("relevance_decision") or "REVIEW_REQUIRED"),
            relevance_reasoning=str(payload.get("relevance_reasoning") or ""),
            abstained=abstained,
            abstention_reason=payload.get("abstention_reason"),
            damage_description=str(payload.get("damage_description") or ""),
            damage_mechanism=str(payload.get("damage_mechanism") or "unknown"),
            mmi_estimation=mmi_val,
            raw_uncalibrated_confidence=conf_val,
            supporting_evidence=list(payload.get("supporting_evidence") or []),
            structural_vulnerabilities=list(payload.get("structural_vulnerabilities") or []),
            building_type=payload.get("building_type"),
            building_materials=payload.get("building_materials"),
            location_clue_text=payload.get("location_clue_text"),
            model_inferred_coordinates=payload.get("model_inferred_coordinates"),
            scientific_limitations=list(payload.get("scientific_limitations") or []),
            reasoning=str(payload.get("reasoning") or ""),
            provider=self.provider,
            model_identifier=self.model_name if execution_mode == "live" else f"{self.model_name}:{execution_mode}",
            thinking_level=self.thinking_level if execution_mode == "live" else None,
            scale_id=self.scale_id,
            prompt_version=self.prompt_version,
            execution_mode=execution_mode,
            token_usage=token_usage,
            raw_prompt=prompt,
            raw_response_text=raw_response_text,
        )

    def analyze(
        self,
        prepared: PreparedObservation,
        event: Optional[EventConfig] = None,
    ) -> ModelAssessment:
        """
        Execute Stage 2 analysis via SHA-256 offline replay, injected invoker (tests), or
        explicitly authorized live Gemini API.
        """
        prompt = self.build_prompt(prepared, event=event)
        sha256 = prepared.evidence.sha256

        # 1. Explicit SHA-256-keyed offline replay (never filename-keyed)
        if sha256 in self.offline_replay:
            payload = self.offline_replay[sha256]
            raw_text = json.dumps(payload, indent=2)
            return self._payload_to_assessment(
                payload,
                prompt=prompt,
                raw_response_text=raw_text,
                execution_mode="offline_replay",
                token_usage={"calls": 0, "prompt_tokens": 0, "candidates_tokens": 0, "thoughts_tokens": 0, "total_tokens": 0, "estimated_cost_usd": 0.0},
            )

        # 2. Custom invoker (for deterministic mock/unit testing)
        if self.custom_invoker is not None:
            raw_text, telemetry = self.custom_invoker(prompt, prepared)
            payload = parse_json_payload(raw_text)
            return self._payload_to_assessment(
                payload,
                prompt=prompt,
                raw_response_text=raw_text,
                execution_mode="live" if self.allow_live_api else "offline_replay",
                token_usage=telemetry,
            )

        # 3. Live Gemini API (requires explicit allow_live_api=True)
        if not self.allow_live_api:
            # Offline mode without matching SHA-256 fixture -> explicit abstention, NEVER fabricated MMI!
            return ModelAssessment(
                authenticity_assessment="UNCERTAIN",
                authenticity_reasoning="Offline mode without matching SHA-256 replay fixture; live Gemini API disabled.",
                relevance_decision="REVIEW_REQUIRED",
                relevance_reasoning="Live multimodal inference not authorized (--live required).",
                abstained=True,
                abstention_reason="Offline mode: no SHA-256 replay record available and live API is disabled.",
                damage_description="",
                damage_mechanism="unknown",
                mmi_estimation=None,
                raw_uncalibrated_confidence=None,
                scientific_limitations=["Live Gemini inference was disabled; no intensity estimated."],
                reasoning="Abstained cleanly in offline mode without fabricating an estimate.",
                provider=self.provider,
                model_identifier="offline-no-fixture",
                scale_id=self.scale_id,
                prompt_version=self.prompt_version,
                execution_mode="offline",
                token_usage={"calls": 0, "prompt_tokens": 0, "candidates_tokens": 0, "thoughts_tokens": 0, "total_tokens": 0, "estimated_cost_usd": 0.0},
                raw_prompt=prompt,
                raw_response_text=None,
            )

        set_active_provider(self.provider)
        ok, missing = validate_provider_configuration(self.provider)
        if not ok:
            raise RuntimeError(f"Gemini provider '{self.provider}' is not configured: {missing}")

        from google.genai import types

        media_part = load_local_media_part(Path(prepared.evidence.file_path), mime_type=prepared.evidence.mime_type)
        contents = [types.Part.from_text(text=prompt), media_part]
        raw_text, telemetry = generate_content_with_telemetry(
            contents,
            model_name=self.model_name,
            thinking_level=self.thinking_level,
            max_output_tokens=self.max_output_tokens,
            json_mode=True,
        )
        payload = parse_json_payload(raw_text)
        return self._payload_to_assessment(
            payload,
            prompt=prompt,
            raw_response_text=raw_text,
            execution_mode="live",
            token_usage=telemetry,
        )
