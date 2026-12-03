"""
Optional Google Maps Geocoding API adapter with offline safeguards and caching.

Design & Safety Guarantees:
- Disabled by default (`allow_live_geocoding=False`); zero network requests in offline mode.
- Reads `GOOGLE_MAPS_API_KEY` from argument, environment, or `.env` without logging secrets.
- In-memory and optional atomic disk caching (`data/geocoding_cache.json`) to prevent repeat charges.
- Preserves Google `location_type` precision hierarchy:
    * ROOFTOP            -> geocoded_rooftop          (site-specific)
    * RANGE_INTERPOLATED -> geocoded_interpolated     (site-specific)
    * GEOMETRIC_CENTER   -> geocoded_geometric_center (approximate, NOT ShakeMap-exportable)
    * APPROXIMATE        -> city_centroid_approximate (approximate, NOT ShakeMap-exportable)
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Union

from ..core.state import Coordinates

DEFAULT_CACHE_PATH = Path("data/geocoding_cache.json")


@dataclass
class GeocodedResult:
    """Structured result returned by Google Maps Geocoding."""

    query: str
    latitude: float
    longitude: float
    formatted_address: str
    location_type: str  # ROOFTOP | RANGE_INTERPOLATED | GEOMETRIC_CENTER | APPROXIMATE
    precision_level: str  # geocoded_rooftop | geocoded_interpolated | geocoded_geometric_center | city_centroid_approximate
    partial_match: bool = False
    place_id: Optional[str] = None
    confidence: float = 0.90
    from_cache: bool = False

    @property
    def is_site_specific(self) -> bool:
        return self.precision_level in ("geocoded_rooftop", "geocoded_interpolated")

    def to_coordinates(self) -> Coordinates:
        conf = self.confidence if self.is_site_specific else min(self.confidence, 0.55)
        return Coordinates(
            latitude=round(self.latitude, 6),
            longitude=round(self.longitude, 6),
            source="geocoded",
            is_valid=True,
            confidence=conf,
            is_authoritative=False,
            precision_level=self.precision_level,
        )

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class GoogleMapsGeocodingAdapter:
    """
    Guarded, cached adapter for the Google Maps Geocoding API.
    Live paid API calls are strictly disabled unless ``allow_live_geocoding=True``.
    """

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        allow_live_geocoding: bool = False,
        cache_path: Optional[Union[str, Path]] = DEFAULT_CACHE_PATH,
        custom_fetcher: Optional[Callable[[Dict[str, str]], Optional[Dict[str, Any]]]] = None,
    ):
        self._api_key = api_key
        self.allow_live_geocoding = bool(allow_live_geocoding)
        self.cache_path: Optional[Path] = Path(cache_path) if cache_path is not None else None
        self.custom_fetcher = custom_fetcher

        self._memory_cache: Dict[str, Dict[str, Any]] = {}
        self._mock_responses: Dict[str, Dict[str, Any]] = {}

        self.api_call_count: int = 0
        self.cache_hit_count: int = 0
        self.offline_blocked_count: int = 0

        self._load_disk_cache()

    def get_api_key(self) -> Optional[str]:
        """Safely load GOOGLE_MAPS_API_KEY without printing or logging secrets."""
        if self._api_key:
            return self._api_key

        env_key = os.getenv("GOOGLE_MAPS_API_KEY")
        if env_key:
            cleaned = env_key.strip().strip('"').strip("'")
            if cleaned and not cleaned.startswith("your-"):
                return cleaned

        for candidate in (Path(".env"), Path("../.env")):
            if candidate.exists():
                try:
                    for raw_line in candidate.read_text(encoding="utf-8", errors="ignore").splitlines():
                        line = raw_line.strip()
                        if line.startswith("GOOGLE_MAPS_API_KEY=") and not line.startswith("#"):
                            _, val = line.split("=", 1)
                            cleaned = val.strip().strip('"').strip("'")
                            if cleaned and not cleaned.startswith("your-"):
                                return cleaned
                except Exception:
                    pass
        return None

    @staticmethod
    def _normalize_query(query: str) -> str:
        q = query.lower().strip()
        q = re.sub(r"[\s,;:.]+", " ", q)
        return q.strip()

    def _load_disk_cache(self) -> None:
        if self.cache_path and self.cache_path.exists():
            try:
                data = json.loads(self.cache_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self._memory_cache.update(data)
            except Exception:
                pass

    def _save_disk_cache(self) -> None:
        if not self.cache_path:
            return
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                dir=str(self.cache_path.parent),
                prefix=f".{self.cache_path.name}.",
                suffix=".tmp",
            )
            tmp_path = Path(tmp_name)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    json.dump(self._memory_cache, f, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp_path, self.cache_path)
            except Exception:
                tmp_path.unlink(missing_ok=True)
                raise
        except Exception:
            pass

    def register_mock_response(self, query: str, response_payload: Dict[str, Any]) -> None:
        """Register a deterministic Google Maps Geocoding result payload for offline testing."""
        self._mock_responses[self._normalize_query(query)] = response_payload

    def clear_mock_responses(self) -> None:
        self._mock_responses.clear()

    @staticmethod
    def map_location_type(raw_type: str) -> str:
        """
        Map Google Maps geometry.location_type to explicit scientific precision levels.
        """
        raw_upper = (raw_type or "").upper()
        if raw_upper == "ROOFTOP":
            return "geocoded_rooftop"
        if raw_upper == "RANGE_INTERPOLATED":
            return "geocoded_interpolated"
        if raw_upper == "GEOMETRIC_CENTER":
            return "geocoded_geometric_center"
        return "city_centroid_approximate"

    def _parse_api_result(
        self,
        query: str,
        result_dict: Dict[str, Any],
        *,
        from_cache: bool = False,
    ) -> Optional[GeocodedResult]:
        try:
            geometry = result_dict.get("geometry", {})
            loc = geometry.get("location", {})
            lat = float(loc["lat"])
            lon = float(loc["lng"])
            loc_type = str(geometry.get("location_type", "APPROXIMATE")).upper()
            precision = self.map_location_type(loc_type)
            formatted_addr = str(result_dict.get("formatted_address", query))
            partial = bool(result_dict.get("partial_match", False))
            place_id = result_dict.get("place_id")

            if loc_type == "ROOFTOP":
                conf = 0.95
            elif loc_type == "RANGE_INTERPOLATED":
                conf = 0.85
            else:
                conf = 0.55
            if partial:
                conf = min(conf, 0.70)

            return GeocodedResult(
                query=query,
                latitude=lat,
                longitude=lon,
                formatted_address=formatted_addr,
                location_type=loc_type,
                precision_level=precision,
                partial_match=partial,
                place_id=place_id,
                confidence=conf,
                from_cache=from_cache,
            )
        except (ValueError, TypeError, KeyError):
            return None

    def geocode(self, query: str, *, timeout: float = 5.0) -> Optional[GeocodedResult]:
        """
        Resolve a place name or address query using cache, offline mocks, or authorized live API.
        """
        if not query or not query.strip():
            return None

        clean_q = query.strip()
        norm_q = self._normalize_query(clean_q)

        # 1. Cache lookup (zero network, zero cost)
        if norm_q in self._memory_cache:
            self.cache_hit_count += 1
            return self._parse_api_result(clean_q, self._memory_cache[norm_q], from_cache=True)

        # 2. Offline test mock registry
        if norm_q in self._mock_responses:
            mock_item = self._mock_responses[norm_q]
            self._memory_cache[norm_q] = mock_item
            return self._parse_api_result(clean_q, mock_item, from_cache=False)

        # 3. Injectable custom fetcher (offline tests / custom transport)
        if self.custom_fetcher is not None:
            self.api_call_count += 1
            fetched = self.custom_fetcher({"address": clean_q})
            if fetched:
                self._memory_cache[norm_q] = fetched
                self._save_disk_cache()
                return self._parse_api_result(clean_q, fetched, from_cache=False)
            return None

        # 4. Strict offline guard
        if not self.allow_live_geocoding:
            self.offline_blocked_count += 1
            return None

        # 5. Live Google Maps Geocoding API request (explicitly authorized)
        api_key = self.get_api_key()
        if not api_key:
            return None

        params = urllib.parse.urlencode({"address": clean_q, "key": api_key})
        endpoint = f"https://maps.googleapis.com/maps/api/geocode/json?{params}"
        req = urllib.request.Request(
            endpoint,
            headers={"User-Agent": "MMI-Gram/0.3.1 (Harvard EPS 55 Research)"},
        )

        try:
            self.api_call_count += 1
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if data.get("status") == "OK" and data.get("results"):
                top_result = data["results"][0]
                self._memory_cache[norm_q] = top_result
                self._save_disk_cache()
                return self._parse_api_result(clean_q, top_result, from_cache=False)
            return None
        except Exception:
            return None

    def get_telemetry(self) -> Dict[str, Any]:
        return {
            "api_call_count": self.api_call_count,
            "cache_hit_count": self.cache_hit_count,
            "offline_blocked_count": self.offline_blocked_count,
            "cached_entries_count": len(self._memory_cache),
            "allow_live_geocoding": self.allow_live_geocoding,
        }
