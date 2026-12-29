"""
Stage 3 (Finalize observation): Structured Validation, Rupture Distance, Warnings, and Eligibility.

Design principles:
  - Single transparent scientific status: ESTIMATED | ABSTAINED | REVIEW_REQUIRED | REJECTED.
  - Explicit list of deterministic flags; NO arbitrary numeric qc_score.
  - Rejects basic internal contradictions and schema/range violations cleanly:
      * confidence outside [0.0, 1.0] or non-finite -> REJECTED
      * relevance_decision == NOT_ESTIMABLE paired with numeric MMI or abstained=False -> REJECTED
      * abstained=True paired with numeric MMI -> REJECTED
      * invalid schema enum values -> REJECTED
  - Simple, non-coercive physics warning applied STRICTLY when 3D finite-fault surface Rrup
    is available (NEVER applied to 1D LineString trace distance or Repi).
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from ..core.models import (
    EventConfig,
    ModelAssessment,
    ObservationRecord,
    ObservationStatus,
    PreparedObservation,
)
from ..core.state import Coordinates
from ..geolocation.validator import compare_coordinates, validate_coordinates
from ..seismology.rrup_calculator import RrupCalculator

SITE_SPECIFIC_PRECISIONS = frozenset({
    "user_supplied_point",
    "site_dms",
    "site_decimal",
    "map_pin",
    "url_poi_marker",
    "url_query_pin",
    "geocoded_rooftop",
    "geocoded_interpolated",
    "expert_verified_point",
})

VALID_AUTHENTICITY = frozenset({"AUTHENTIC_CANDIDATE", "SUSPICIOUS_SYNTHETIC", "UNCERTAIN"})
VALID_RELEVANCE = frozenset({"ESTIMABLE", "NOT_ESTIMABLE", "REVIEW_REQUIRED"})
VALID_MECHANISM = frozenset({"shaking", "ground_failure", "surface_faulting", "mixed", "none", "unknown"})


def _dict_to_coords(d: Optional[Dict[str, Any]]) -> Optional[Coordinates]:
    if not d or d.get("latitude") is None or d.get("longitude") is None:
        return None
    return Coordinates.from_dict(d)


def finalize_observation(
    prepared: PreparedObservation,
    assessment: ModelAssessment,
    *,
    event: Optional[EventConfig] = None,
    rrup_calculator: Optional[RrupCalculator] = None,
    confidence_threshold: float = 0.75,
    max_mmi: float = 10.0,
) -> ObservationRecord:
    """
    Validate model output and prepared metadata, compute finite-fault distances,
    emit concise scientific warnings, and produce a canonical ObservationRecord.
    """
    ev = prepared.evidence
    active_event = event or EventConfig()
    flags: List[str] = []
    fatal_errors: List[str] = []
    warnings: List[str] = []

    # 0. Straightforward schema enum & internal consistency checks
    if assessment.authenticity_assessment not in VALID_AUTHENTICITY:
        flags.append("INVALID_SCHEMA_ENUM")
        fatal_errors.append(f"Invalid authenticity_assessment: {assessment.authenticity_assessment!r}")
    if assessment.relevance_decision not in VALID_RELEVANCE:
        flags.append("INVALID_SCHEMA_ENUM")
        fatal_errors.append(f"Invalid relevance_decision: {assessment.relevance_decision!r}")
    if assessment.damage_mechanism not in VALID_MECHANISM:
        flags.append("INVALID_SCHEMA_ENUM")
        fatal_errors.append(f"Invalid damage_mechanism: {assessment.damage_mechanism!r}")

    raw_mmi = assessment.mmi_estimation
    raw_conf = assessment.raw_uncalibrated_confidence
    abstained = bool(assessment.abstained)

    # Reject contradictory NOT_ESTIMABLE + numeric MMI / non-abstained output
    if assessment.relevance_decision == "NOT_ESTIMABLE" and (raw_mmi is not None or not abstained):
        flags.append("INCONSISTENT_NOT_ESTIMABLE_WITH_MMI")
        fatal_errors.append(
            "Contradictory model output: relevance_decision is NOT_ESTIMABLE but output did not abstain with null MMI."
        )

    # Reject contradictory abstained=True + numeric MMI
    if abstained and raw_mmi is not None:
        flags.append("INCONSISTENT_ABSTAINED_WITH_MMI")
        fatal_errors.append("Contradictory model output: abstained=True with non-null mmi_estimation.")

    # Validate confidence range [0.0, 1.0] whenever supplied
    conf: Optional[float] = None
    if raw_conf is not None:
        try:
            c_val = float(raw_conf)
        except (TypeError, ValueError):
            c_val = float("nan")
        if not math.isfinite(c_val) or not (0.0 <= c_val <= 1.0):
            flags.append("INVALID_CONFIDENCE_RANGE")
            fatal_errors.append(f"Confidence {raw_conf!r} outside valid range [0.0, 1.0].")
        else:
            conf = c_val

    # 1. Validate MMI value (explicit abstention vs valid numeric vs fatal invalid range)
    mmi: Optional[float] = None
    if not abstained and raw_mmi is not None:
        try:
            m_val = float(raw_mmi)
        except (TypeError, ValueError):
            m_val = float("nan")
        if not math.isfinite(m_val) or not (1.0 <= m_val <= max_mmi):
            flags.append("INVALID_MMI_RANGE")
            fatal_errors.append(f"MMI {raw_mmi!r} outside valid operational scale [1.0, {max_mmi}].")
        else:
            mmi = round(m_val, 2)
            if mmi >= 9.0:
                flags.append("HIGH_INTENSITY_ANOMALY")
                warnings.append(f"High intensity (MMI {mmi} >= 9.0) requires expert review.")
            if conf is None or conf < confidence_threshold:
                flags.append("LOW_CONFIDENCE")
                warnings.append(f"Uncalibrated confidence ({conf}) below threshold ({confidence_threshold:.2f}).")
    else:
        mmi = None
        abstained = True
        flags.append("UNESTIMATED_INTENSITY")

    if assessment.relevance_decision == "REVIEW_REQUIRED":
        flags.append("MODEL_REQUESTED_REVIEW")
        warnings.append("Model relevance assessment requested human review.")

    # 2. Validate damage evidence substance (for non-abstained numerical estimates)
    if not abstained and len((assessment.damage_description or "").strip()) < 20:
        flags.append("SPARSE_DAMAGE_EVIDENCE")
        warnings.append("Damage description is sparse (< 20 characters); requires review.")

    # 3. Authenticity & metadata indicators (never treated as proof)
    if assessment.authenticity_assessment == "SUSPICIOUS_SYNTHETIC":
        flags.append("SUSPICIOUS_SYNTHETIC")
        warnings.append("Gemini visual assessment flagged potential synthetic/AI imagery.")
    elif assessment.authenticity_assessment == "UNCERTAIN" and not abstained:
        flags.append("AUTHENTICITY_UNCERTAIN")

    if (prepared.metadata_forensics or {}).get("status") == "EXIF_INDICATOR_FOUND":
        flags.append("EXIF_SYNTHETIC_INDICATOR")
        warnings.append("File metadata contains a known synthetic-generator software tag.")

    # 4. Duplicate & temporal checks from Stage 1
    dup = prepared.duplicate or {}
    if not dup.get("is_unique", True):
        flags.append("DUPLICATE_MEDIA")
        warnings.append(str(dup.get("reason", "Duplicate or near-duplicate media detected.")))

    ts = prepared.timestamp or {}
    if ts.get("status") == "CONTRADICTS_EVENT_TIME":
        flags.append("TEMPORAL_CONTRADICTION")
        warnings.append(str(ts.get("reason", "Observation timestamp predates event origin time.")))

    # 5. Damage mechanism warning (non-coercive)
    if assessment.damage_mechanism in ("surface_faulting", "ground_failure"):
        flags.append("NON_SHAKING_MECHANISM")
        warnings.append(
            f"Primary damage mechanism assessed as '{assessment.damage_mechanism}'; "
            "verify whether macroseismic shaking MMI is appropriate."
        )

    # 6. Coordinate reconciliation (preserve prepared/document vs model coordinates separately)
    doc_coords = _dict_to_coords(prepared.coordinates)
    if doc_coords is not None:
        doc_coords = validate_coordinates(doc_coords, region_bounds=active_event.region_bounds)

    model_coords: Optional[Coordinates] = None
    if (
        isinstance(assessment.model_inferred_coordinates, (list, tuple))
        and len(assessment.model_inferred_coordinates) >= 2
        and assessment.model_inferred_coordinates[0] is not None
        and assessment.model_inferred_coordinates[1] is not None
    ):
        try:
            raw_mc = Coordinates(
                latitude=float(assessment.model_inferred_coordinates[0]),
                longitude=float(assessment.model_inferred_coordinates[1]),
                source="model_inferred_unverified",
                confidence=0.5,
                is_authoritative=False,
                precision_level="model_visual_guess",
            )
            model_coords = validate_coordinates(raw_mc, region_bounds=active_event.region_bounds)
        except (TypeError, ValueError):
            model_coords = None

    comp_status, coords_disagree, disc_km, disc_details = compare_coordinates(doc_coords, model_coords)

    active_coords = doc_coords if doc_coords is not None else model_coords
    if active_coords is None:
        flags.append("COORDINATES_UNKNOWN")
    else:
        if active_coords.validation_error and "null island" in active_coords.validation_error.lower():
            flags.append("NULL_ISLAND_COORDINATES")
            fatal_errors.append("Null Island (0, 0) coordinates rejected.")
        elif not active_coords.is_within_regional_bounds and active_event.region_bounds is not None:
            flags.append("COORDINATES_OUT_OF_REGION")
            warnings.append(active_coords.validation_error or "Coordinates outside event regional bounds.")
        elif not active_coords.is_valid:
            flags.append("INVALID_COORDINATES")
            fatal_errors.append(active_coords.validation_error or "Invalid geographic coordinates.")

    if coords_disagree:
        flags.append("COORDINATE_DISCREPANCY")
        if disc_details:
            warnings.append(disc_details)

    precision_level = active_coords.precision_level if active_coords else "unknown"
    has_site_coords = bool(
        active_coords is not None
        and active_coords.is_valid
        and active_coords.is_within_regional_bounds
        and precision_level in SITE_SPECIFIC_PRECISIONS
    )
    if active_coords is not None and active_coords.is_valid and not has_site_coords:
        flags.append("APPROXIMATE_COORDINATES")

    # 7. Finite-fault Rrup (3D surface) / Rtrace (1D trace) / Repi / Rhypo calculation
    calc = rrup_calculator
    if calc is None and (active_event.rupture_geojson or active_event.rupture_path or active_event.epicenter):
        rupture = active_event.load_rupture()
        if rupture or active_event.epicenter:
            calc = RrupCalculator(rupture_geojson=rupture, epicenter=active_event.epicenter)

    if calc is not None and active_coords is not None and active_coords.is_valid:
        distances = calc.calculate_distances(active_coords.latitude, active_coords.longitude)
    else:
        distances = {
            "rrup_km": None,
            "rtrace_km": None,
            "repi_km": None,
            "rhypo_km": None,
            "primary_distance_km": None,
            "primary_distance_type": "none",
            "distance_source": "unavailable",
            "has_finite_fault": bool(calc.has_rupture_mesh) if calc is not None else False,
            "has_fault_trace": bool(calc.has_fault_trace) if calc is not None else False,
            "triangle_count": len(calc.triangles_enu) if calc is not None else 0,
            "segment_count": len(calc.segments_enu) if calc is not None else 0,
        }

    # Apply finite-surface Rrup thresholds STRICTLY when 3D finite-fault surface Rrup exists
    # (NEVER apply finite-surface thresholds to 1D LineString trace distance or Repi!)
    rrup_km = distances.get("rrup_km")
    if (
        mmi is not None
        and rrup_km is not None
        and distances.get("distance_source") == "finite_fault_mesh"
        and distances.get("has_finite_fault") is True
    ):
        if (mmi >= 9.0 and rrup_km > 80.0) or (mmi >= 8.0 and rrup_km > 150.0):
            flags.append("PHYSICS_RRUP_ANOMALY")
            warnings.append(
                f"High intensity MMI {mmi} at finite-fault surface distance Rrup={rrup_km:.1f} km "
                "(check for basin amplification, liquefaction, or coordinate error)."
            )

    # 8. Determine single canonical scientific status
    unique_flags = list(dict.fromkeys(flags))
    review_flags = [f for f in unique_flags if f not in ("UNESTIMATED_INTENSITY",)]

    if fatal_errors:
        status: ObservationStatus = "REJECTED"
    elif abstained:
        status = "ABSTAINED"
    elif review_flags:
        status = "REVIEW_REQUIRED"
    else:
        status = "ESTIMATED"

    review_required = status in ("REVIEW_REQUIRED", "REJECTED") or (
        status == "ABSTAINED" and assessment.relevance_decision == "REVIEW_REQUIRED"
    )

    export_eligible = bool(
        status == "ESTIMATED"
        and mmi is not None
        and has_site_coords
        and not coords_disagree
    )

    obs_id = ev.sha256[:16]

    return ObservationRecord(
        observation_id=obs_id,
        event_id=active_event.event_id,
        file_name=ev.file_name,
        sha256=ev.sha256,
        media_type=ev.media_type,
        status=status,
        flags=unique_flags,
        export_eligible=export_eligible,
        model_identifier=assessment.model_identifier,
        prepared=prepared.to_dict(),
        analysis=assessment.to_dict(),
        seismic_intensity={
            "mmi_estimation": mmi,
            "confidence": round(float(conf), 3) if conf is not None else None,
            "is_calibrated": False,
            "abstained": abstained,
            "abstention_reason": assessment.abstention_reason,
            "damage_description": assessment.damage_description,
            "damage_mechanism": assessment.damage_mechanism,
            "supporting_evidence": assessment.supporting_evidence,
            "structural_vulnerabilities": assessment.structural_vulnerabilities,
            "reasoning": assessment.reasoning,
            "scale_id": assessment.scale_id,
        },
        geographic_resolution={
            "coordinates": active_coords.to_dict() if active_coords else None,
            "document_coordinates": doc_coords.to_dict() if doc_coords else None,
            "model_coordinates": model_coords.to_dict() if model_coords else None,
            "coordinate_provenance": prepared.coordinate_provenance,
            "comparison_status": comp_status,
            "coordinates_disagree": coords_disagree,
            "discrepancy_distance_km": disc_km,
            "discrepancy_details": disc_details,
            "precision_level": precision_level,
            "has_exportable_site_coordinates": has_site_coords,
            "location_text": ev.location_text,
            "location_clue_text": assessment.location_clue_text,
            "rrup_km": distances.get("rrup_km"),
            "rtrace_km": distances.get("rtrace_km"),
            "repi_km": distances.get("repi_km"),
            "rhypo_km": distances.get("rhypo_km"),
        },
        distances=distances,
        validation={
            "status": status,
            "flags": unique_flags,
            "warnings": warnings,
            "fatal_errors": fatal_errors,
            "export_eligible": export_eligible,
            "technical_export_candidate": export_eligible,
            "requires_expert_approval_for_scientific_export": True,
        },
        human_in_the_loop={
            "review_required": review_required,
            "review_status": "UNREVIEWED" if review_required else "NOT_ENQUEUED",
            "triggers": warnings + fatal_errors,
        },
        provenance={
            "sha256": ev.sha256,
            "event_id": active_event.event_id,
            "media_type": ev.media_type,
            "mime_type": ev.mime_type,
            "provider": assessment.provider,
            "model_identifier": assessment.model_identifier,
            "thinking_level": assessment.thinking_level,
            "execution_mode": assessment.execution_mode,
            "scale_id": assessment.scale_id,
            "prompt_version": assessment.prompt_version,
            "token_usage": assessment.token_usage,
            "inference_config": assessment.inference_config,
            "source_platform": ev.source_platform,
            "source_record_id": ev.source_record_id,
            "source_language": ev.source_language,
            "location_text": ev.location_text,
            "published_timestamp": ev.published_timestamp,
            "collected_timestamp": ev.collected_timestamp,
            "license_or_terms": ev.license_or_terms,
        },
    )
