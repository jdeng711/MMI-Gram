"""
Strict deterministic geographic coordinate parsing and resolution.

Fixes all independent-audit coordinate defects:
  - Never parses arbitrary adjacent integers ("Unit 21 95 had cracks" -> None).
  - Enforces valid DMS ranges (minutes < 60, seconds < 60; rejects 21°75'10"N).
  - Anchors numeric boundaries so leading digits are never dropped (rejects 121.88035° N
    instead of silently slicing it to 21.88035° N).
  - Requires explicit coordinate context/labels or map URLs rather than matching arbitrary
    unlabeled decimal pairs in data tables ("Table values 21.12345, 95.54321" -> None).
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional, Tuple

from ..core.state import Coordinates
from ..geolocation.validator import validate_coordinates

_NUM_PREFIX = r"(?<![\d.\-+])"
_NUM_SUFFIX = r"(?!\d)"


def _valid_lat_lon(lat: float, lon: float) -> bool:
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return False
    if abs(lat) < 1e-5 and abs(lon) < 1e-5:
        return False
    return True


def parse_dms(text: str) -> Optional[Tuple[float, float, str]]:
    """
    Parse Degrees-Minutes-Seconds or Degrees-Minutes coordinates with strict range checks.
    Rejects minutes >= 60, seconds >= 60, |lat| > 90, or |lon| > 180.
    """
    if not text:
        return None

    dms_re = re.compile(
        _NUM_PREFIX
        + r"(\d{1,3})\s*°\s*(\d{1,2})\s*['′]\s*(\d{1,2}(?:\.\d+)?)\s*(?:[\"″]|'')?\s*([NSns])"
        + r"\s*[,;\s/|]+\s*"
        + r"(\d{1,3})\s*°\s*(\d{1,2})\s*['′]\s*(\d{1,2}(?:\.\d+)?)\s*(?:[\"″]|'')?\s*([EWew])"
        + r"\b"
    )
    for m in dms_re.finditer(text):
        lat_d, lat_m, lat_s, lat_dir, lon_d, lon_m, lon_s, lon_dir = m.groups()
        ld, lm, ls = float(lat_d), float(lat_m), float(lat_s)
        od, om, os_ = float(lon_d), float(lon_m), float(lon_s)
        if lm >= 60.0 or ls >= 60.0 or om >= 60.0 or os_ >= 60.0:
            continue
        lat = ld + lm / 60.0 + ls / 3600.0
        lon = od + om / 60.0 + os_ / 3600.0
        if lat_dir.upper() == "S":
            lat = -lat
        if lon_dir.upper() == "W":
            lon = -lon
        if _valid_lat_lon(lat, lon):
            return round(lat, 6), round(lon, 6), m.group(0)

    dm_re = re.compile(
        _NUM_PREFIX
        + r"(\d{1,3})\s*°\s*(\d{1,2}(?:\.\d+)?)\s*['′]\s*([NSns])"
        + r"\s*[,;\s/|]+\s*"
        + r"(\d{1,3})\s*°\s*(\d{1,2}(?:\.\d+)?)\s*['′]\s*([EWew])"
        + r"\b"
    )
    for m in dm_re.finditer(text):
        lat_d, lat_m, lat_dir, lon_d, lon_m, lon_dir = m.groups()
        ld, lm = float(lat_d), float(lat_m)
        od, om = float(lon_d), float(lon_m)
        if lm >= 60.0 or om >= 60.0:
            continue
        lat = ld + lm / 60.0
        lon = od + om / 60.0
        if lat_dir.upper() == "S":
            lat = -lat
        if lon_dir.upper() == "W":
            lon = -lon
        if _valid_lat_lon(lat, lon):
            return round(lat, 6), round(lon, 6), m.group(0)

    return None


def parse_directional_decimal(text: str) -> Optional[Tuple[float, float, str]]:
    """
    Parse decimal degrees with explicit cardinal directions (N/S, E/W).
    Uses strict numeric prefix anchors so invalid values like '121.88035° N' are
    rejected rather than truncated to '21.88035° N'.
    """
    if not text:
        return None

    # Lat first: e.g., 21.88035° N, 95.98488° E
    lat_first = re.compile(
        _NUM_PREFIX
        + r"(\d{1,3}(?:\.\d+)?)\s*°?\s*([NSns])(?![A-Za-z])"
        + r"\s*[,;\s/|]+\s*"
        + r"(\d{1,3}(?:\.\d+)?)\s*°?\s*([EWew])(?![A-Za-z])"
    )
    for m in lat_first.finditer(text):
        lat_v, lat_dir, lon_v, lon_dir = m.groups()
        lat = float(lat_v) if lat_dir.upper() == "N" else -float(lat_v)
        lon = float(lon_v) if lon_dir.upper() == "E" else -float(lon_v)
        if _valid_lat_lon(lat, lon):
            return round(lat, 6), round(lon, 6), m.group(0)

    # Lon first: e.g., 95.98488° E, 21.88035° N
    lon_first = re.compile(
        _NUM_PREFIX
        + r"(\d{1,3}(?:\.\d+)?)\s*°?\s*([EWew])(?![A-Za-z])"
        + r"\s*[,;\s/|]+\s*"
        + r"(\d{1,3}(?:\.\d+)?)\s*°?\s*([NSns])(?![A-Za-z])"
    )
    for m in lon_first.finditer(text):
        lon_v, lon_dir, lat_v, lat_dir = m.groups()
        lat = float(lat_v) if lat_dir.upper() == "N" else -float(lat_v)
        lon = float(lon_v) if lon_dir.upper() == "E" else -float(lon_v)
        if _valid_lat_lon(lat, lon):
            return round(lat, 6), round(lon, 6), m.group(0)

    return None


def parse_labeled_coordinate_pairs(text: str) -> Optional[Tuple[float, float, str]]:
    """
    Parse explicitly labeled or bracketed coordinate pairs only.
    Intentionally does NOT match bare unlabeled decimal pairs in tables.
    """
    if not text:
        return None

    # 1. Explicit key-value: "Lat: 21.88035, Lon: 95.98488"
    kv_re = re.compile(
        r"\blat(?:itude)?\s*[:=]\s*([+-]?\d{1,3}\.\d{3,8})"
        r"[^\n\r]{0,30}?"
        r"\blon(?:gitude)?\s*[:=]\s*([+-]?\d{1,3}\.\d{3,8})" + _NUM_SUFFIX,
        re.IGNORECASE,
    )
    for m in kv_re.finditer(text):
        lat, lon = float(m.group(1)), float(m.group(2))
        if _valid_lat_lon(lat, lon):
            return round(lat, 6), round(lon, 6), m.group(0)

    # 2. Explicit coordinate section prefix: "Geolocation: 21.88035, 95.98488" / "GPS: ..." / "Coordinates: ..."
    sec_re = re.compile(
        r"\b(?:geolocation|coordinates?|gps|location)\b[^\n\r:]{0,30}:\s*"
        r"[^\n\r]{0,60}?"
        + _NUM_PREFIX
        + r"([+-]?\d{1,3}\.\d{3,8})\s*,\s*([+-]?\d{1,3}\.\d{3,8})"
        + _NUM_SUFFIX,
        re.IGNORECASE,
    )
    for m in sec_re.finditer(text):
        lat, lon = float(m.group(1)), float(m.group(2))
        if _valid_lat_lon(lat, lon):
            return round(lat, 6), round(lon, 6), m.group(0)

    # 3. Explicitly bracketed [lat, lon] or (lat, lon) with coordinate-grade precision (>= 4 decimals)
    bracket_re = re.compile(
        r"[\[\(]\s*([+-]?\d{1,3}\.\d{4,8})\s*,\s*([+-]?\d{1,3}\.\d{4,8})\s*[\]\)]"
    )
    for m in bracket_re.finditer(text):
        lat, lon = float(m.group(1)), float(m.group(2))
        if _valid_lat_lon(lat, lon):
            return round(lat, 6), round(lon, 6), m.group(0)

    return None


def parse_map_url_coordinates(text: str) -> Optional[Tuple[float, float, str, str]]:
    """
    Offline extraction of explicit coordinates embedded in Google Maps / OSM URLs.
    Distinguishes exact pin coordinates from approximate viewport centers.
    Returns (lat, lon, precision_level, raw_match) or None.
    """
    if not text or "http" not in text.lower():
        return None

    # Exact pin query: ?q=lat,lon or ll=lat,lon or !3dLAT!4dLON
    pin_patterns = [
        r"!3d([+-]?\d{1,3}\.\d{3,8})!4d([+-]?\d{1,3}\.\d{3,8})",
        r"[?&](?:q|query|ll)=([+-]?\d{1,3}\.\d{3,8})(?:,|%2C)([+-]?\d{1,3}\.\d{3,8})",
    ]
    for pat in pin_patterns:
        m = re.search(pat, text)
        if m:
            lat, lon = float(m.group(1)), float(m.group(2))
            if _valid_lat_lon(lat, lon):
                return round(lat, 6), round(lon, 6), "map_pin", m.group(0)

    # Viewport center: /@lat,lon,15z (explicitly marked approximate, not site-specific!)
    vp_m = re.search(r"/@([+-]?\d{1,3}\.\d{3,8}),([+-]?\d{1,3}\.\d{3,8}),\d+(?:\.\d+)?z", text)
    if vp_m:
        lat, lon = float(vp_m.group(1)), float(vp_m.group(2))
        if _valid_lat_lon(lat, lon):
            return round(lat, 6), round(lon, 6), "approximate_viewport_center", vp_m.group(0)

    return None


def parse_coordinates_from_text(text: str) -> Optional[Tuple[float, float, str, str]]:
    """
    Extract coordinates from text using strict deterministic rules.
    Returns ``(lat, lon, precision_level, raw_match)`` or ``None``.
    """
    if not text:
        return None

    dms = parse_dms(text)
    if dms is not None:
        return dms[0], dms[1], "site_dms", dms[2]

    directional = parse_directional_decimal(text)
    if directional is not None:
        return directional[0], directional[1], "site_decimal", directional[2]

    labeled = parse_labeled_coordinate_pairs(text)
    if labeled is not None:
        return labeled[0], labeled[1], "site_decimal", labeled[2]

    url_hit = parse_map_url_coordinates(text)
    if url_hit is not None:
        return url_hit

    return None


def resolve_coordinates(
    user_latitude: Optional[float] = None,
    user_longitude: Optional[float] = None,
    text: Optional[str] = None,
    source_url: Optional[str] = None,
    region_bounds: Optional[Dict[str, float]] = None,
    source_label: str = "document_parsed",
) -> Tuple[Optional[Dict[str, Any]], str]:
    """
    Deterministically resolve and validate coordinates without ever inventing missing locations.
    Returns ``(validated_coords_dict_or_None, provenance_label)``.
    """
    if user_latitude is not None and user_longitude is not None:
        raw = Coordinates(
            latitude=float(user_latitude),
            longitude=float(user_longitude),
            source="user_provided",
            confidence=1.0,
            is_authoritative=False,
            precision_level="user_supplied_point",
        )
        checked = validate_coordinates(raw, region_bounds=region_bounds)
        return checked.to_dict(), "USER_PROVIDED"

    combined_text = "\n".join(part for part in (source_url, text) if part)
    parsed = parse_coordinates_from_text(combined_text)
    if parsed is not None:
        lat, lon, precision, raw_match = parsed
        raw = Coordinates(
            latitude=lat,
            longitude=lon,
            source=source_label,
            confidence=0.9 if precision != "approximate_viewport_center" else 0.4,
            is_authoritative=False,
            precision_level=precision,
        )
        checked = validate_coordinates(raw, region_bounds=region_bounds)
        d = checked.to_dict()
        d["raw_match"] = raw_match
        return d, source_label.upper()

    return None, "UNKNOWN"
