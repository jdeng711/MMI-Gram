"""
MMI-Gram: Canonical Framework for Earthquake Macroseismic Intensity (MMI) Estimation
and USGS ShakeMap Integration.

Lightweight package exports — zero eager cloud SDK or plotting imports.
"""

__version__ = "0.3.0"
__author__ = "Jason Deng"

from .core.models import (
    EventConfig,
    EvidenceBundle,
    ModelAssessment,
    ObservationRecord,
    PreparedObservation,
)
from .core.state import Coordinates
from .geolocation.validator import haversine_distance_km, validate_coordinates
from .review.queue import HumanReviewQueue, ReviewItem, ReviewQueueCorruptionError
from .workflow.pipeline import MMIGramPipeline

__all__ = [
    "__version__",
    "Coordinates",
    "EventConfig",
    "EvidenceBundle",
    "PreparedObservation",
    "ModelAssessment",
    "ObservationRecord",
    "MMIGramPipeline",
    "HumanReviewQueue",
    "ReviewItem",
    "ReviewQueueCorruptionError",
    "validate_coordinates",
    "haversine_distance_km",
]
