"""
Canonical 3-Stage MMI-Gram Pipeline.

Replaces the four legacy parallel inference workflows (GeneralSteerPipeline,
ManualSocialMediaWorkflow, SteerOfflinePipeline/MMIGramWorkflow, and server/services/crag.py)
with one consistent scientific workflow for PDFs, photographs, and videos:

  1. prepare_observation  — normalize input, compute SHA-256 & content dHash, parse
                            coordinates & timestamps, inspect file metadata.
  2. analyze_observation  — run the single CanonicalMMIEstimator (Gemini grounded in
                            versioned local MMI definitions, or SHA-256 offline replay).
  3. finalize_observation — validate structured output, compute finite-fault Rrup/Repi,
                            emit clear warnings, and determine review/export eligibility.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable, Dict, Optional, Union

from ..core.models import (
    EventConfig,
    ModelAssessment,
    ObservationRecord,
    PreparedObservation,
)
from ..geolocation.geocoding_adapter import GoogleMapsGeocodingAdapter
from ..inference.estimator import CanonicalMMIEstimator
from ..inference.gemini_provider import DEFAULT_MODEL, DEFAULT_PROVIDER, DEFAULT_THINKING_LEVEL
from ..ingestion.normalizer import normalize_input
from ..preprocess.coordinates import resolve_coordinates
from ..preprocess.hashing import DuplicateTracker
from ..preprocess.metadata_forensics import inspect_file_metadata
from ..preprocess.temporal import extract_timestamp
from ..review.queue import HumanReviewQueue
from ..seismology.mmi_reference import LocalMMIReference
from ..seismology.rrup_calculator import RrupCalculator
from ..validation.validator import finalize_observation


class MMIGramPipeline:
    """
    Single canonical scientific inference pipeline for unstructured multimedia observations.
    """

    def __init__(
        self,
        *,
        event: Optional[EventConfig] = None,
        allow_live_api: bool = False,
        model_name: str = DEFAULT_MODEL,
        thinking_level: str = DEFAULT_THINKING_LEVEL,
        provider: str = DEFAULT_PROVIDER,
        scale_id: str = "usgs_10level_v1",
        offline_replay: Optional[Dict[str, Dict[str, Any]]] = None,
        custom_invoker: Optional[Callable[[str, PreparedObservation], tuple[str, Dict[str, Any]]]] = None,
        review_queue: Optional[HumanReviewQueue] = None,
        duplicate_tracker: Optional[DuplicateTracker] = None,
        mmi_reference: Optional[LocalMMIReference] = None,
        geocoding_adapter: Optional[GoogleMapsGeocodingAdapter] = None,
        allow_live_geocoding: bool = False,
        allow_url_expansion: bool = False,
    ):
        self.event = event or EventConfig()
        self.allow_live_api = allow_live_api
        self.allow_live_geocoding = bool(allow_live_geocoding)
        self.allow_url_expansion = bool(allow_url_expansion)
        self.geocoding_adapter = geocoding_adapter or (
            GoogleMapsGeocodingAdapter(allow_live_geocoding=True) if allow_live_geocoding else None
        )
        self.review_queue = review_queue
        self.duplicate_tracker = duplicate_tracker or DuplicateTracker()
        self.estimator = CanonicalMMIEstimator(
            model_name=model_name,
            thinking_level=thinking_level,
            provider=provider,
            scale_id=scale_id,
            allow_live_api=allow_live_api,
            offline_replay=offline_replay,
            custom_invoker=custom_invoker,
            mmi_reference=mmi_reference,
        )

        rupture = self.event.load_rupture()
        self.rrup_calculator: Optional[RrupCalculator] = (
            RrupCalculator(rupture_geojson=rupture, epicenter=self.event.epicenter)
            if (rupture or self.event.epicenter)
            else None
        )

    # ── Stage 1: Prepare observation ─────────────────────────────────────────
    def prepare_observation(
        self,
        file_path: Union[str, Path],
        *,
        case_id: Optional[str] = None,
        caption: Optional[str] = None,
        source_url: Optional[str] = None,
        source_attribution: Optional[str] = None,
        reported_timestamp: Optional[str] = None,
        published_timestamp: Optional[str] = None,
        collected_timestamp: Optional[str] = None,
        source_platform: Optional[str] = None,
        source_record_id: Optional[str] = None,
        source_language: Optional[str] = None,
        location_text: Optional[str] = None,
        license_or_terms: Optional[str] = None,
        user_latitude: Optional[float] = None,
        user_longitude: Optional[float] = None,
    ) -> PreparedObservation:
        """Normalize input media and compute strictly deterministic provenance & metadata."""
        evidence = normalize_input(
            file_path,
            case_id=case_id,
            caption=caption,
            source_url=source_url,
            source_attribution=source_attribution,
            reported_timestamp=reported_timestamp,
            published_timestamp=published_timestamp,
            collected_timestamp=collected_timestamp,
            source_platform=source_platform,
            source_record_id=source_record_id,
            source_language=source_language,
            location_text=location_text,
            license_or_terms=license_or_terms,
            user_latitude=user_latitude,
            user_longitude=user_longitude,
        )

        dup = self.duplicate_tracker.check(evidence.file_path, sha256_hash=evidence.sha256).to_dict()

        text_for_coords = evidence.extracted_text if evidence.media_type == "pdf" else (evidence.caption or "")
        coord_source = "document_parsed" if evidence.media_type == "pdf" else "caption_parsed"
        coords, coord_prov = resolve_coordinates(
            user_latitude=evidence.user_latitude,
            user_longitude=evidence.user_longitude,
            text=text_for_coords,
            source_url=evidence.source_url,
            region_bounds=self.event.region_bounds,
            source_label=coord_source,
            links=evidence.extracted_links,
            geocoding_adapter=self.geocoding_adapter,
            allow_live_geocoding=self.allow_live_geocoding,
            allow_url_expansion=self.allow_url_expansion,
        )

        timestamp_info = extract_timestamp(
            file_path=evidence.file_path,
            reported_timestamp=evidence.reported_timestamp,
            origin_time_utc=self.event.origin_time_utc,
            published_timestamp=evidence.published_timestamp,
        )

        meta_forensics = inspect_file_metadata(evidence.file_path)

        return PreparedObservation(
            evidence=evidence,
            duplicate=dup,
            coordinates=coords,
            coordinate_provenance=coord_prov,
            timestamp=timestamp_info,
            metadata_forensics=meta_forensics,
        )

    # ── Stage 2: Analyze observation ─────────────────────────────────────────
    def analyze_observation(self, prepared: PreparedObservation) -> ModelAssessment:
        """Run canonical multimodal assessment grounded in versioned MMI definitions."""
        return self.estimator.analyze(prepared, event=self.event)

    # ── Stage 3: Finalize observation ────────────────────────────────────────
    def finalize_observation(
        self,
        prepared: PreparedObservation,
        assessment: ModelAssessment,
    ) -> ObservationRecord:
        """Validate output, calculate finite-fault distances, emit warnings, and enqueue review if needed."""
        record = finalize_observation(
            prepared,
            assessment,
            event=self.event,
            rrup_calculator=self.rrup_calculator,
        )
        if self.review_queue is not None and (
            record.human_in_the_loop.get("review_required") or record.status == "ESTIMATED"
        ):
            item = self.review_queue.check_and_enqueue(
                item_id=record.observation_id,
                state=record.to_dict(),
                force=True,
            )
            if item is not None:
                record.human_in_the_loop["review_status"] = item.status
                record.human_in_the_loop["reviewer_id"] = item.reviewer_id
        return record

    # ── End-to-End Convenience Entrypoint ────────────────────────────────────
    def process(
        self,
        file_path: Union[str, Path],
        *,
        case_id: Optional[str] = None,
        caption: Optional[str] = None,
        source_url: Optional[str] = None,
        source_attribution: Optional[str] = None,
        reported_timestamp: Optional[str] = None,
        published_timestamp: Optional[str] = None,
        collected_timestamp: Optional[str] = None,
        source_platform: Optional[str] = None,
        source_record_id: Optional[str] = None,
        source_language: Optional[str] = None,
        location_text: Optional[str] = None,
        license_or_terms: Optional[str] = None,
        user_latitude: Optional[float] = None,
        user_longitude: Optional[float] = None,
    ) -> ObservationRecord:
        """Execute Prepare -> Analyze -> Finalize for any supported PDF, photograph, or video."""
        prepared = self.prepare_observation(
            file_path,
            case_id=case_id,
            caption=caption,
            source_url=source_url,
            source_attribution=source_attribution,
            reported_timestamp=reported_timestamp,
            published_timestamp=published_timestamp,
            collected_timestamp=collected_timestamp,
            source_platform=source_platform,
            source_record_id=source_record_id,
            source_language=source_language,
            location_text=location_text,
            license_or_terms=license_or_terms,
            user_latitude=user_latitude,
            user_longitude=user_longitude,
        )
        assessment = self.analyze_observation(prepared)
        return self.finalize_observation(prepared, assessment)
