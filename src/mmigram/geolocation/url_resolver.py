"""
Mapping URL parsing, place extraction, and SSRF-safe short-link expansion.

Supports:
- Zero-network extraction of embedded coordinates from Google Maps, OpenStreetMap,
  Apple Maps, Bing Maps, and geo: URIs.
- Extraction of place/address queries from Google Maps /place/ and search URLs.
- Distinction between site-specific pins (url_poi_marker, url_query_pin) and
  approximate map viewports (approximate_viewport_center).
- Optional shortened mapping URL expansion (maps.app.goo.gl, goo.gl/maps) guarded by
  domain allowlisting, DNS/IP SSRF blocking, and offline-by-default execution.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Dict, Iterable, List, Optional

from ..core.state import Coordinates

ALLOWED_MAP_HOSTS = frozenset({
    "maps.app.goo.gl",
    "goo.gl",
    "maps.google.com",
    "www.google.com",
    "google.com",
    "openstreetmap.org",
    "www.openstreetmap.org",
    "maps.apple.com",
    "bing.com",
    "www.bing.com",
})

_COORD_ONLY_RE = re.compile(r"^\s*[+-]?\d{1,3}\.\d+\s*,\s*[+-]?\d{1,3}\.\d+\s*$")


def _valid_lat_lon(lat: float, lon: float) -> bool:
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return False
    if abs(lat) < 1e-5 and abs(lon) < 1e-5:
        return False
    return True


@dataclass
class MapURLExtraction:
    """Structured result of parsing a mapping URL."""

    url: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    provider: str = "unknown"
    coordinate_type: str = "unknown"
    place_name: Optional[str] = None
    is_valid: bool = False
    validation_error: Optional[str] = None
    precision_level: str = "unknown"
    is_site_specific: bool = False

    def to_coordinates(self) -> Optional[Coordinates]:
        if not self.is_valid or self.latitude is None or self.longitude is None:
            return None
        conf = (
            0.95
            if self.coordinate_type == "url_poi_marker"
            else (0.90 if self.coordinate_type == "url_query_pin" else 0.45)
        )
        return Coordinates(
            latitude=self.latitude,
            longitude=self.longitude,
            source="url_embedded",
            is_valid=True,
            confidence=conf,
            is_authoritative=False,
            precision_level=self.precision_level,
        )


class MapURLResolver:
    """Parser and SSRF-safe resolver for mapping links in reconnaissance inputs."""

    _mock_redirects: Dict[str, str] = {}

    @classmethod
    def register_mock_redirect(cls, short_url: str, expanded_url: str) -> None:
        """Register a deterministic mock redirect for offline testing."""
        cls._mock_redirects[short_url.strip()] = expanded_url.strip()

    @classmethod
    def clear_mock_redirects(cls) -> None:
        """Clear all registered mock redirects."""
        cls._mock_redirects.clear()

    @classmethod
    def is_supported_map_url(cls, url: str) -> bool:
        """Return True if the URL belongs to a supported mapping service or geo: URI."""
        if not url:
            return False
        clean = url.strip()
        if clean.lower().startswith("geo:"):
            return True
        parsed = urllib.parse.urlparse(clean)
        host = (parsed.hostname or "").lower()
        path = (parsed.path or "").lower()
        if host == "maps.app.goo.gl":
            return True
        if host == "goo.gl" and path.startswith("/maps"):
            return True
        if host.startswith("maps.google."):
            return True
        if (host in ("google.com", "www.google.com") or host.endswith(".google.com")) and path.startswith("/maps"):
            return True
        if host in ("openstreetmap.org", "www.openstreetmap.org", "maps.apple.com"):
            return True
        if host in ("bing.com", "www.bing.com") and path.startswith("/maps"):
            return True
        return False

    @classmethod
    def is_shortened_map_url(cls, url: str) -> bool:
        """Return True for shortened Google Maps links that require redirect expansion."""
        if not url:
            return False
        parsed = urllib.parse.urlparse(url.strip())
        host = (parsed.hostname or "").lower()
        path = (parsed.path or "").lower()
        return host == "maps.app.goo.gl" or (host == "goo.gl" and path.startswith("/maps"))

    @classmethod
    def extract_mapping_urls(
        cls,
        text: Optional[str] = None,
        extra_links: Optional[Iterable[str]] = None,
    ) -> List[str]:
        """
        Extract supported mapping URLs and geo: URIs from both explicit link lists
        (e.g., PDF hyperlink annotations or source_url) and visible document text.
        """
        urls: List[str] = []
        seen: set[str] = set()

        def _add(candidate: str) -> None:
            clean = candidate.strip().rstrip(".,;:)")
            if clean and clean not in seen and cls.is_supported_map_url(clean):
                seen.add(clean)
                urls.append(clean)

        if extra_links:
            for link in extra_links:
                if link:
                    _add(str(link))

        if text:
            patterns = (
                r"https?://(?:maps\.app\.goo\.gl|goo\.gl/maps|maps\.google\.[a-z.]+|[a-z0-9.-]*google\.[a-z.]+/maps)[^\s<>\"')]*",
                r"https?://(?:www\.)?openstreetmap\.org[^\s<>\"')]*",
                r"https?://maps\.apple\.com[^\s<>\"')]*",
                r"https?://(?:www\.)?bing\.com/maps[^\s<>\"')]*",
                r"geo:[+-]?\d+\.\d+,[+-]?\d+\.\d+[^\s<>\"')]*",
            )
            for pat in patterns:
                for m in re.finditer(pat, text, re.IGNORECASE):
                    _add(m.group(0))

        return urls

    @classmethod
    def extract_place_name(cls, url: str) -> Optional[str]:
        """
        Extract a human-readable place or address query from a Google Maps URL:
          - /maps/place/<Place+Name>/
          - /maps/search/<Query>/
          - ?q=<Place+Name> or ?query=<Place+Name> (when not a raw coordinate pair)
        """
        if not url:
            return None
        clean_url = url.strip()

        m_place = re.search(r"/(?:place|search)/([^/@?&]+)", clean_url)
        if m_place:
            name = urllib.parse.unquote(m_place.group(1).replace("+", " ")).strip()
            if name and not _COORD_ONLY_RE.match(name):
                return name

        parsed = urllib.parse.urlparse(clean_url)
        qs = urllib.parse.parse_qs(parsed.query)
        for key in ("query", "q"):
            vals = qs.get(key)
            if vals:
                candidate = vals[0].strip()
                if candidate and not _COORD_ONLY_RE.match(candidate) and not candidate.lower().startswith("loc:"):
                    return candidate

        return None

    @classmethod
    def parse_embedded_coordinates(cls, url: str) -> Optional[MapURLExtraction]:
        """
        Parse latitude and longitude directly from a mapping URL with zero network calls.
        Distinguishes site-specific pins from approximate viewport centers.
        """
        if not url:
            return None

        clean_url = url.strip()
        place_name = cls.extract_place_name(clean_url)

        # 1. Google Maps POI marker: !3dLAT!4dLON
        m_poi = re.search(r"!3d([+-]?\d{1,3}\.\d+)!4d([+-]?\d{1,3}\.\d+)", clean_url)
        if m_poi:
            lat, lon = float(m_poi.group(1)), float(m_poi.group(2))
            if _valid_lat_lon(lat, lon):
                return MapURLExtraction(
                    url=clean_url,
                    latitude=round(lat, 6),
                    longitude=round(lon, 6),
                    provider="google_maps",
                    coordinate_type="url_poi_marker",
                    place_name=place_name,
                    is_valid=True,
                    precision_level="url_poi_marker",
                    is_site_specific=True,
                )

        # 2. Google Maps query/pin coordinates: ?q=lat,lon | ?query=lat,lon | ?ll=lat,lon | loc:lat,lon
        m_q = re.search(
            r"[?&](?:q|query|ll)=(?:loc:)?([+-]?\d{1,3}\.\d+)(?:,|%2C)([+-]?\d{1,3}\.\d+)",
            clean_url,
            re.IGNORECASE,
        )
        if m_q:
            lat, lon = float(m_q.group(1)), float(m_q.group(2))
            if _valid_lat_lon(lat, lon):
                provider = "apple_maps" if "maps.apple.com" in clean_url.lower() else "google_maps"
                return MapURLExtraction(
                    url=clean_url,
                    latitude=round(lat, 6),
                    longitude=round(lon, 6),
                    provider=provider,
                    coordinate_type="url_query_pin",
                    place_name=place_name,
                    is_valid=True,
                    precision_level="url_query_pin",
                    is_site_specific=True,
                )

        # 3. OpenStreetMap explicit marker: ?mlat=lat&mlon=lon
        m_osm_pin = re.search(
            r"[?&]mlat=([+-]?\d{1,3}\.\d+)&mlon=([+-]?\d{1,3}\.\d+)",
            clean_url,
            re.IGNORECASE,
        )
        if m_osm_pin:
            lat, lon = float(m_osm_pin.group(1)), float(m_osm_pin.group(2))
            if _valid_lat_lon(lat, lon):
                return MapURLExtraction(
                    url=clean_url,
                    latitude=round(lat, 6),
                    longitude=round(lon, 6),
                    provider="openstreetmap",
                    coordinate_type="url_query_pin",
                    is_valid=True,
                    precision_level="url_query_pin",
                    is_site_specific=True,
                )

        # 4. Apple Maps sll=lat,lon
        m_apple = re.search(
            r"[?&]sll=([+-]?\d{1,3}\.\d+)(?:,|%2C)([+-]?\d{1,3}\.\d+)",
            clean_url,
            re.IGNORECASE,
        )
        if m_apple:
            lat, lon = float(m_apple.group(1)), float(m_apple.group(2))
            if _valid_lat_lon(lat, lon):
                return MapURLExtraction(
                    url=clean_url,
                    latitude=round(lat, 6),
                    longitude=round(lon, 6),
                    provider="apple_maps",
                    coordinate_type="url_query_pin",
                    is_valid=True,
                    precision_level="url_query_pin",
                    is_site_specific=True,
                )

        # 5. geo:lat,lon URI
        m_geo = re.search(r"geo:([+-]?\d{1,3}\.\d+),([+-]?\d{1,3}\.\d+)", clean_url, re.IGNORECASE)
        if m_geo:
            lat, lon = float(m_geo.group(1)), float(m_geo.group(2))
            if _valid_lat_lon(lat, lon):
                return MapURLExtraction(
                    url=clean_url,
                    latitude=round(lat, 6),
                    longitude=round(lon, 6),
                    provider="geo_uri",
                    coordinate_type="url_query_pin",
                    is_valid=True,
                    precision_level="url_query_pin",
                    is_site_specific=True,
                )

        # 6. Google Maps viewport center: /@lat,lon,zoom (APPROXIMATE, NOT site-specific)
        m_at = re.search(r"/@([+-]?\d{1,3}\.\d+),([+-]?\d{1,3}\.\d+)", clean_url)
        if m_at:
            lat, lon = float(m_at.group(1)), float(m_at.group(2))
            if _valid_lat_lon(lat, lon):
                return MapURLExtraction(
                    url=clean_url,
                    latitude=round(lat, 6),
                    longitude=round(lon, 6),
                    provider="google_maps",
                    coordinate_type="url_viewport_center",
                    place_name=place_name,
                    is_valid=True,
                    precision_level="approximate_viewport_center",
                    is_site_specific=False,
                )

        # 7. OpenStreetMap viewport center: #map=zoom/lat/lon (APPROXIMATE)
        m_osm_vp = re.search(
            r"#map=\d+/([+-]?\d{1,3}\.\d+)/([+-]?\d{1,3}\.\d+)",
            clean_url,
            re.IGNORECASE,
        )
        if m_osm_vp:
            lat, lon = float(m_osm_vp.group(1)), float(m_osm_vp.group(2))
            if _valid_lat_lon(lat, lon):
                return MapURLExtraction(
                    url=clean_url,
                    latitude=round(lat, 6),
                    longitude=round(lon, 6),
                    provider="openstreetmap",
                    coordinate_type="url_viewport_center",
                    is_valid=True,
                    precision_level="approximate_viewport_center",
                    is_site_specific=False,
                )

        # 8. Bing Maps center point: ?cp=lat~lon (APPROXIMATE)
        m_bing = re.search(r"[?&]cp=([+-]?\d{1,3}\.\d+)~([+-]?\d{1,3}\.\d+)", clean_url, re.IGNORECASE)
        if m_bing:
            lat, lon = float(m_bing.group(1)), float(m_bing.group(2))
            if _valid_lat_lon(lat, lon):
                return MapURLExtraction(
                    url=clean_url,
                    latitude=round(lat, 6),
                    longitude=round(lon, 6),
                    provider="bing_maps",
                    coordinate_type="url_viewport_center",
                    is_valid=True,
                    precision_level="approximate_viewport_center",
                    is_site_specific=False,
                )

        return None

    @staticmethod
    def is_private_or_reserved_ip(ip_str: str) -> bool:
        """Return True if an IP address is loopback, private, link-local, or reserved."""
        try:
            ip = ipaddress.ip_address(ip_str)
            return bool(
                ip.is_private
                or ip.is_loopback
                or ip.is_link_local
                or ip.is_multicast
                or ip.is_reserved
                or ip.is_unspecified
            )
        except ValueError:
            return True

    @classmethod
    def is_safe_redirect_host(cls, hostname: str) -> bool:
        """
        SSRF protection for shortened mapping link expansion.
        Requires an allowlisted mapping host AND public DNS resolution.
        """
        if not hostname:
            return False

        h_lower = hostname.lower().strip()
        if (
            h_lower in ("localhost", "127.0.0.1", "::1", "0.0.0.0")
            or h_lower.endswith(".local")
            or h_lower.endswith(".internal")
        ):
            return False

        # Reject bare IP literals immediately
        try:
            ipaddress.ip_address(h_lower)
            return False
        except ValueError:
            pass

        is_whitelisted = (
            h_lower in ALLOWED_MAP_HOSTS
            or h_lower.endswith(".google.com")
            or h_lower.endswith(".goo.gl")
        )
        if not is_whitelisted:
            return False

        try:
            addr_info = socket.getaddrinfo(h_lower, None)
            if not addr_info:
                return False
            for item in addr_info:
                ip_addr = item[4][0]
                if cls.is_private_or_reserved_ip(ip_addr):
                    return False
        except (socket.gaierror, socket.herror, OSError):
            return False

        return True

    @classmethod
    def resolve_shortened_url(
        cls,
        url: str,
        *,
        allow_network: bool = False,
        timeout: float = 3.0,
        custom_resolver: Optional[Callable[[str], Optional[str]]] = None,
    ) -> Optional[str]:
        """
        Expand shortened Google Maps links (maps.app.goo.gl, goo.gl/maps).
        Strictly offline by default (allow_network=False) unless a mock or custom_resolver
        is provided. Enforces SSRF host & IP validation on every redirect hop.
        """
        if not url:
            return None

        clean_url = url.strip()

        if clean_url in cls._mock_redirects:
            return cls._mock_redirects[clean_url]

        if custom_resolver is not None:
            return custom_resolver(clean_url)

        if not allow_network:
            return None

        parsed = urllib.parse.urlparse(clean_url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return None
        if not cls.is_safe_redirect_host(parsed.hostname):
            return None

        current_url = clean_url
        max_redirects = 5

        class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None

        opener = urllib.request.build_opener(_NoRedirectHandler)

        for _ in range(max_redirects):
            curr_parsed = urllib.parse.urlparse(current_url)
            if curr_parsed.scheme not in ("http", "https") or not curr_parsed.hostname:
                return None
            if not cls.is_safe_redirect_host(curr_parsed.hostname):
                return None

            req = urllib.request.Request(
                current_url,
                headers={"User-Agent": "MMI-Gram/0.3.1 (Harvard EPS 55 Research)"},
                method="HEAD",
            )
            try:
                with opener.open(req, timeout=timeout):
                    return current_url
            except urllib.error.HTTPError as exc:
                if exc.code in (301, 302, 303, 307, 308) and exc.headers.get("Location"):
                    next_url = urllib.parse.urljoin(current_url, exc.headers["Location"])
                    next_parsed = urllib.parse.urlparse(next_url)
                    if next_parsed.scheme not in ("http", "https") or not next_parsed.hostname:
                        return None
                    if not cls.is_safe_redirect_host(next_parsed.hostname):
                        return None
                    current_url = next_url
                else:
                    return None
            except Exception:
                return None

        return current_url
