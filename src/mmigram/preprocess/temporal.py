"""
Deterministic timestamp extraction and event-time comparison.

Fixes all independent-audit temporal defects:
  - Reads EXIF capture time strictly from Exif sub-IFD (0x8769) tag 36867 (DateTimeOriginal)
    or tag 36868 (DateTimeDigitized), NEVER mislabeling IFD0 tag 306 (ModifyDate) as capture time.
  - Parses explicit ISO-8601 timezone offsets accurately into UTC before comparing against T0.
  - Never rejects documents based on historical earthquake dates mentioned in narrative prose.
  - Emits simple, honest statuses: POST_EVENT, CONTRADICTS_EVENT_TIME, or UNKNOWN.
"""

from __future__ import annotations

import datetime
import re
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

from PIL import Image

EXIF_SUB_IFD_TAG = 0x8769  # 34665
EXIF_TAG_DATETIME_ORIGINAL = 36867
EXIF_TAG_DATETIME_DIGITIZED = 36868
EXIF_TAG_OFFSET_ORIGINAL = 36881
EXIF_TAG_IFD0_MODIFY_DATE = 306


def parse_iso_timestamp_utc(ts_str: str) -> Optional[datetime.datetime]:
    """
    Parse an ISO-8601 or EXIF timestamp string into a timezone-aware UTC datetime.
    Preserves and converts explicit timezone offsets (e.g., '+08:00' -> UTC).
    """
    if not ts_str or not isinstance(ts_str, str):
        return None
    s = ts_str.strip()
    if not s:
        return None

    # EXIF format: "YYYY:MM:DD HH:MM:SS"
    exif_m = re.fullmatch(r"(\d{4}):(\d{2}):(\d{2})[ T](\d{2}):(\d{2}):(\d{2})(.*)", s)
    if exif_m:
        y, mo, d, h, mi, sec, tz_tail = exif_m.groups()
        s = f"{y}-{mo}-{d}T{h}:{mi}:{sec}{tz_tail.strip()}"

    # PDF date format: "D:20250401123000+06'30'" or "D:20250401123000Z"
    if s.startswith("D:"):
        pdf_m = re.match(
            r"D:(\d{4})(\d{2})(\d{2})(\d{2})?(\d{2})?(\d{2})?([Zz]|[+-]\d{2}'?\d{2}'?)?",
            s,
        )
        if pdf_m:
            y, mo, d, h, mi, sec, tz = pdf_m.groups()
            iso = f"{y}-{mo}-{d}T{h or '00'}:{mi or '00'}:{sec or '00'}"
            if tz:
                tz_clean = tz.replace("'", "")
                if tz_clean.upper() == "Z":
                    iso += "+00:00"
                elif len(tz_clean) == 5:
                    iso += f"{tz_clean[:3]}:{tz_clean[3:]}"
            s = iso

    if s.endswith(("Z", "z")):
        s = s[:-1] + "+00:00"

    try:
        dt = datetime.datetime.fromisoformat(s)
    except ValueError:
        return None

    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


def _extract_image_exif_timestamp(path: Path) -> Tuple[Optional[datetime.datetime], str, bool, Optional[str]]:
    """
    Extract capture timestamp from image EXIF.
    Returns (dt_utc, source_label, is_capture_time, note).
    """
    try:
        with Image.open(path) as img:
            exif = img.getexif()
            if not exif:
                return None, "none", False, "No EXIF metadata present."

            sub_ifd = exif.get_ifd(EXIF_SUB_IFD_TAG) or {}
            offset_str = sub_ifd.get(EXIF_TAG_OFFSET_ORIGINAL)

            for tag_id, label in (
                (EXIF_TAG_DATETIME_ORIGINAL, "exif_datetime_original"),
                (EXIF_TAG_DATETIME_DIGITIZED, "exif_datetime_digitized"),
            ):
                raw_val = sub_ifd.get(tag_id)
                if raw_val:
                    combined = f"{raw_val}{offset_str}" if offset_str else str(raw_val)
                    dt = parse_iso_timestamp_utc(combined)
                    if dt is not None:
                        note = (
                            "Parsed EXIF DateTimeOriginal with offset."
                            if offset_str
                            else "Parsed EXIF DateTimeOriginal (no timezone offset in EXIF; assumed UTC)."
                        )
                        return dt, label, True, note

            # IFD0 DateTime (306) is file modification time, NOT capture time!
            modify_val = exif.get(EXIF_TAG_IFD0_MODIFY_DATE)
            if modify_val:
                dt_mod = parse_iso_timestamp_utc(str(modify_val))
                return (
                    dt_mod,
                    "exif_modify_only",
                    False,
                    "Only EXIF IFD0 ModifyDate (tag 306) present; file edit time does not establish photo capture time.",
                )
    except Exception:
        pass
    return None, "none", False, "No EXIF timestamp available."


def _extract_pdf_creation_timestamp(path: Path) -> Tuple[Optional[datetime.datetime], str, bool, Optional[str]]:
    try:
        import pypdf

        reader = pypdf.PdfReader(str(path))
        meta = reader.metadata or {}
        creation = meta.get("/CreationDate") or meta.get("/ModDate")
        if creation:
            dt = parse_iso_timestamp_utc(str(creation))
            if dt is not None:
                return (
                    dt,
                    "pdf_creation_metadata",
                    False,
                    "PDF document creation/modification metadata (not original photograph capture time).",
                )
    except Exception:
        pass
    return None, "none", False, "No PDF creation timestamp metadata."


def extract_timestamp(
    file_path: Optional[Union[str, Path]] = None,
    reported_timestamp: Optional[str] = None,
    origin_time_utc: Optional[str] = None,
    clock_drift_minutes: float = 5.0,
    published_timestamp: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Deterministically extract observation/capture timestamp metadata and compare against
    ``origin_time_utc`` while strictly distinguishing publication time from capture time.

    Scientific rules:
      - EXIF capture time (DateTimeOriginal/DateTimeDigitized) and explicitly reported
        capture times are preserved separately.
      - Social media or web ``published_timestamp`` is NEVER promoted to capture time:
          * Post-event publication without independent capture info -> ``UNKNOWN``.
          * Reliable pre-event publication (``published < origin - clock_drift``) ->
            ``CONTRADICTS_EVENT_TIME`` (subject to platform timestamp/record-version uncertainty).
      - Unknown timestamps remain ``None`` / ``UNKNOWN``; values are never invented.
    """
    obs_dt: Optional[datetime.datetime] = None
    exif_capture_dt: Optional[datetime.datetime] = None
    reported_capture_dt: Optional[datetime.datetime] = None
    pub_dt: Optional[datetime.datetime] = parse_iso_timestamp_utc(published_timestamp) if published_timestamp else None

    source = "none"
    is_capture_time = False
    note = "No observation timestamp available."

    # 1. Highest priority: explicit EXIF capture time (DateTimeOriginal / DateTimeDigitized)
    if file_path:
        p = Path(file_path)
        if p.exists():
            ext = p.suffix.lower()
            if ext in (".jpg", ".jpeg", ".png", ".webp", ".tiff", ".tif"):
                obs_dt, source, is_capture_time, note = _extract_image_exif_timestamp(p)
                if is_capture_time and obs_dt is not None:
                    exif_capture_dt = obs_dt
            elif ext == ".pdf":
                obs_dt, source, is_capture_time, note = _extract_pdf_creation_timestamp(p)

    # 2. Explicit structured reported capture timestamp (preserved separately from EXIF)
    if reported_timestamp:
        rep_dt = parse_iso_timestamp_utc(reported_timestamp)
        if rep_dt is not None:
            reported_capture_dt = rep_dt
            if not is_capture_time:
                obs_dt = rep_dt
                source = "reported_timestamp"
                is_capture_time = True
                note = "Parsed explicit reported observation/capture timestamp (normalized to UTC)."

    origin_dt = parse_iso_timestamp_utc(origin_time_utc) if origin_time_utc else None
    drift = datetime.timedelta(minutes=clock_drift_minutes)

    status = "UNKNOWN"
    reason = note

    # 3. Pre-event publication check (reliable upper bound on capture time)
    if pub_dt is not None and origin_dt is not None and pub_dt < (origin_dt - drift):
        status = "CONTRADICTS_EVENT_TIME"
        if source == "none":
            source = "published_timestamp_only"
        reason = (
            f"Publication timestamp ({pub_dt.isoformat()}) predates event origin "
            f"({origin_dt.isoformat()}) by more than {clock_drift_minutes:.1f} minutes; "
            "contradicts attribution to this earthquake (subject to platform timestamp "
            "and record-version uncertainty)."
        )
    elif obs_dt is not None and origin_dt is not None and is_capture_time:
        if obs_dt < (origin_dt - drift):
            status = "CONTRADICTS_EVENT_TIME"
            reason = (
                f"Observation capture timestamp ({obs_dt.isoformat()}, source={source}) predates event "
                f"origin ({origin_dt.isoformat()}) by more than {clock_drift_minutes:.1f} minutes."
            )
        else:
            status = "POST_EVENT"
            reason = f"Observation capture timestamp ({obs_dt.isoformat()}, source={source}) post-dates event origin."
    elif pub_dt is not None and not is_capture_time:
        if source == "none":
            source = "published_timestamp_only"
        status = "UNKNOWN"
        if origin_dt is not None:
            reason = (
                f"Publication timestamp ({pub_dt.isoformat()}) post-dates event origin, "
                "but post-event publication does not establish post-event capture time; treated as UNKNOWN."
            )
        else:
            reason = (
                f"Only publication timestamp ({pub_dt.isoformat()}) is available; "
                "capture time and event origin time are UNKNOWN."
            )
    elif obs_dt is not None and not is_capture_time:
        status = "UNKNOWN"
        reason = f"{note} Treated as UNKNOWN capture time."
    elif obs_dt is not None and origin_dt is None:
        status = "UNKNOWN"
        reason = f"Observation timestamp extracted ({obs_dt.isoformat()}, source={source}), but event origin time is unknown."

    return {
        "status": status,
        "observed_timestamp_utc": obs_dt.isoformat() if obs_dt else None,
        "exif_capture_timestamp_utc": exif_capture_dt.isoformat() if exif_capture_dt else None,
        "reported_capture_timestamp_utc": reported_capture_dt.isoformat() if reported_capture_dt else None,
        "published_timestamp_utc": pub_dt.isoformat() if pub_dt else None,
        "timestamp_source": source,
        "is_capture_time": is_capture_time,
        "event_origin_utc": origin_dt.isoformat() if origin_dt else None,
        "reason": reason,
    }
