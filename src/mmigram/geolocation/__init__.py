"""Deterministic coordinate validation, mapping URL resolution, and optional geocoding."""

from .geocoding_adapter import GeocodedResult, GoogleMapsGeocodingAdapter
from .url_resolver import ALLOWED_MAP_HOSTS, MapURLExtraction, MapURLResolver
from .validator import (
    CITY_CENTROIDS,
    MYANMAR_BOUNDS,
    compare_coordinates,
    haversine_distance_km,
    validate_coordinates,
)

__all__ = [
    "ALLOWED_MAP_HOSTS",
    "CITY_CENTROIDS",
    "MYANMAR_BOUNDS",
    "GeocodedResult",
    "GoogleMapsGeocodingAdapter",
    "MapURLExtraction",
    "MapURLResolver",
    "compare_coordinates",
    "haversine_distance_km",
    "validate_coordinates",
]
