"""
Canonical data models for MMI-Gram's 3-stage scientific inference workflow:
  1. Prepare observation  -> EvidenceBundle, PreparedObservation
  2. Analyze observation  -> ModelAssessment
  3. Finalize observation -> ObservationRecord
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

ObservationStatus = Literal["ESTIMATED", "ABSTAINED", "REVIEW_REQUIRED", "REJECTED"]
MediaType = Literal["pdf", "image", "video"]


@dataclass
class EventConfig:
    """
    Explicit earthquake event context.
    Never silently assumes Myanmar or any other event when unspecified.
    """

    event_id: str = "unknown"
    origin_time_utc: Optional[str] = None
    region_bounds: Optional[Dict[str, float]] = None
    epicenter: Optional[Tuple[float, float, Optional[float]]] = None  # (lat, lon, depth_km)
    rupture_geojson: Optional[Dict[str, Any]] = None
    rupture_path: Optional[Path] = None

    def load_rupture(self) -> Optional[Dict[str, Any]]:
        if self.rupture_geojson is not None:
            return self.rupture_geojson
        if self.rupture_path is not None and Path(self.rupture_path).exists():
            self.rupture_geojson = json.loads(Path(self.rupture_path).read_text(encoding="utf-8"))
            return self.rupture_geojson
        return None

    @classmethod
    def from_usgs(
        cls,
        event_id: str,
        *,
        cache_dir: Optional[Path] = None,
        allow_live_download: bool = False,
        rupture_path: Optional[Path] = None,
        origin_time_utc: Optional[str] = None,
        region_bounds: Optional[Dict[str, float]] = None,
        region_margin_deg: float = 5.0,
        provider: Optional[Any] = None,
    ) -> EventConfig:
        """
        Hydrate an event-independent EventConfig from cached (or explicitly authorized)
        USGS ComCat event metadata and ShakeMap rupture geometry.
        Defaults strictly to offline cache lookup (allow_live_download=False).
        """
        from ..seismology.usgs_products import USGSProductProvider

        usgs = provider or USGSProductProvider(
            cache_dir=cache_dir,
            allow_live_download=allow_live_download,
        )
        meta = usgs.get_event_metadata(event_id)
        resolved_origin = origin_time_utc or (meta.get("origin_time_utc") if meta else None)
        epicenter: Optional[Tuple[float, float, Optional[float]]] = None
        derived_bounds = region_bounds

        if meta and meta.get("latitude") is not None and meta.get("longitude") is not None:
            lat0 = float(meta["latitude"])
            lon0 = float(meta["longitude"])
            depth0 = float(meta["depth_km"]) if meta.get("depth_km") is not None else None
            epicenter = (lat0, lon0, depth0)
            if derived_bounds is None:
                derived_bounds = {
                    "lat_min": max(-90.0, round(lat0 - region_margin_deg, 4)),
                    "lat_max": min(90.0, round(lat0 + region_margin_deg, 4)),
                    "lon_min": max(-180.0, round(lon0 - region_margin_deg, 4)),
                    "lon_max": min(180.0, round(lon0 + region_margin_deg, 4)),
                }

        resolved_rupture_path: Optional[Path] = Path(rupture_path) if rupture_path else None
        if resolved_rupture_path is None:
            cached_rup = usgs.get_product_path(event_id, "rupture.json")
            if cached_rup is not None and cached_rup.exists():
                resolved_rupture_path = cached_rup

        return cls(
            event_id=event_id,
            origin_time_utc=resolved_origin,
            region_bounds=derived_bounds,
            epicenter=epicenter,
            rupture_path=resolved_rupture_path,
        )

    @classmethod
    def myanmar_2025(cls, rupture_path: Optional[Path] = None) -> EventConfig:
        """Explicit opt-in configuration for the 2025-03-28 M7.7 Myanmar earthquake (us7000pn9s)."""
        return cls(
            event_id="us7000pn9s",
            origin_time_utc="2025-03-28T06:20:52Z",
            region_bounds={
                "lat_min": 9.0,
                "lat_max": 29.0,
                "lon_min": 91.0,
                "lon_max": 102.0,
            },
            epicenter=(22.011, 95.9363, 10.0),
            rupture_path=rupture_path,
        )


@dataclass
class EvidenceBundle:
    """Normalized multimodal observation input with cryptographic provenance."""

    file_path: str
    file_name: str
    media_type: MediaType
    mime_type: str
    sha256: str
    file_size_bytes: int
    extracted_text: str = ""
    extracted_links: List[str] = field(default_factory=list)
    page_count: int = 1
    image_count: int = 0
    width_px: Optional[int] = None
    height_px: Optional[int] = None
    case_id: Optional[str] = None
    caption: Optional[str] = None
    source_url: Optional[str] = None
    source_attribution: Optional[str] = None
    reported_timestamp: Optional[str] = None
    published_timestamp: Optional[str] = None
    collected_timestamp: Optional[str] = None
    source_platform: Optional[str] = None
    source_record_id: Optional[str] = None
    source_language: Optional[str] = None
    location_text: Optional[str] = None
    license_or_terms: Optional[str] = None
    user_latitude: Optional[float] = None
    user_longitude: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class PreparedObservation:
    """Stage 1 output: normalized evidence plus strictly deterministic metadata."""

    evidence: EvidenceBundle
    duplicate: Dict[str, Any] = field(default_factory=dict)
    coordinates: Optional[Dict[str, Any]] = None
    coordinate_provenance: str = "UNKNOWN"
    timestamp: Dict[str, Any] = field(default_factory=dict)
    metadata_forensics: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ModelAssessment:
    """Stage 2 output: structured multimodal Gemini assessment (or SHA-256 offline replay)."""

    authenticity_assessment: str = "UNCERTAIN"  # AUTHENTIC_CANDIDATE | SUSPICIOUS_SYNTHETIC | UNCERTAIN
    authenticity_reasoning: str = ""
    authenticity_indicators: List[str] = field(default_factory=list)
    relevance_decision: str = "REVIEW_REQUIRED"  # ESTIMABLE | NOT_ESTIMABLE | REVIEW_REQUIRED
    relevance_reasoning: str = ""
    abstained: bool = True
    abstention_reason: Optional[str] = None
    damage_description: str = ""
    damage_mechanism: str = "unknown"  # shaking | ground_failure | surface_faulting | mixed | none | unknown
    mmi_estimation: Optional[float] = None
    raw_uncalibrated_confidence: Optional[float] = None
    supporting_evidence: List[str] = field(default_factory=list)
    structural_vulnerabilities: List[str] = field(default_factory=list)
    building_type: Optional[str] = None
    building_materials: Optional[str] = None
    location_clue_text: Optional[str] = None
    model_inferred_coordinates: Optional[List[float]] = None
    scientific_limitations: List[str] = field(default_factory=list)
    reasoning: str = ""

    # Immutable provenance
    provider: str = "ai_studio"
    model_identifier: str = "unknown"
    thinking_level: Optional[str] = None
    scale_id: str = "usgs_10level_v1"
    prompt_version: str = "canonical_v1.1"
    execution_mode: str = "offline"  # live | offline_replay | dry_run
    token_usage: Dict[str, Any] = field(default_factory=dict)
    inference_config: Dict[str, Any] = field(default_factory=dict)
    raw_prompt: Optional[str] = None
    raw_response_text: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class ObservationRecord:
    """
    Stage 3 output: finalized, validated scientific observation ready for review and export.

    Note on ``export_eligible``:
      Indicates pre-review technical completeness (valid numeric MMI, site-specific
      in-bounds coordinates, and no validation flags). It does NOT constitute human
      expert approval for scientific ShakeMap assimilation; scientific exports still
      require explicit expert approval in ``HumanReviewQueue`` (``require_expert_approval=True``).
    """

    observation_id: str
    event_id: str
    file_name: str
    sha256: str
    media_type: MediaType
    status: ObservationStatus
    flags: List[str] = field(default_factory=list)
    export_eligible: bool = False  # Pre-review technical candidate completeness (NOT expert approval)
    model_identifier: str = "unknown"

    prepared: Dict[str, Any] = field(default_factory=dict)
    analysis: Dict[str, Any] = field(default_factory=dict)
    seismic_intensity: Dict[str, Any] = field(default_factory=dict)
    geographic_resolution: Dict[str, Any] = field(default_factory=dict)
    distances: Dict[str, Any] = field(default_factory=dict)
    validation: Dict[str, Any] = field(default_factory=dict)
    human_in_the_loop: Dict[str, Any] = field(default_factory=dict)
    provenance: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
