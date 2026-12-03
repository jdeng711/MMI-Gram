"""
Input normalization for Stage 1 (Prepare observation).

Normalizes PDFs, photographs, and videos into a single canonical EvidenceBundle with
cryptographic SHA-256 provenance and explicit preservation of unknown metadata as None.
"""

from __future__ import annotations

import hashlib
import mimetypes
from pathlib import Path
from typing import Optional, Union

from PIL import Image

from ..core.models import EvidenceBundle, MediaType
from .pdf_extractor import extract_pdf_content

IMAGE_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif"})
VIDEO_EXTENSIONS = frozenset({".mp4", ".mov", ".webm", ".avi", ".mkv"})
PDF_EXTENSIONS = frozenset({".pdf"})

MIME_OVERRIDES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".tiff": "image/tiff",
    ".tif": "image/tiff",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".webm": "video/webm",
}


def detect_media_type_and_mime(path: Path) -> tuple[MediaType, str]:
    ext = path.suffix.lower()
    mime = MIME_OVERRIDES.get(ext) or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
    if ext in PDF_EXTENSIONS or mime == "application/pdf":
        return "pdf", "application/pdf"
    if ext in IMAGE_EXTENSIONS or mime.startswith("image/"):
        return "image", mime
    if ext in VIDEO_EXTENSIONS or mime.startswith("video/"):
        return "video", mime
    raise ValueError(
        f"Unsupported media file extension '{ext}' for '{path.name}'. "
        f"Supported types: PDF, images ({sorted(IMAGE_EXTENSIONS)}), videos ({sorted(VIDEO_EXTENSIONS)})."
    )


def normalize_input(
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
) -> EvidenceBundle:
    """Normalize a local PDF, photograph, or video into an immutable EvidenceBundle."""
    p = Path(file_path).resolve()
    if not p.exists():
        raise FileNotFoundError(f"Observation media file not found: {p}")
    if not p.is_file():
        raise IsADirectoryError(f"Expected a file path, got directory: {p}")

    raw_bytes = p.read_bytes()
    if not raw_bytes:
        raise ValueError(f"Observation media file is empty (0 bytes): {p}")

    sha256 = hashlib.sha256(raw_bytes).hexdigest()
    media_type, mime_type = detect_media_type_and_mime(p)

    extracted_text = ""
    extracted_links: list[str] = []
    page_count = 1
    image_count = 0
    width_px: Optional[int] = None
    height_px: Optional[int] = None

    if media_type == "pdf":
        pdf_info = extract_pdf_content(p)
        extracted_text = pdf_info.get("extracted_text", "") or ""
        extracted_links = list(pdf_info.get("extracted_links") or [])
        page_count = int(pdf_info.get("page_count", 1) or 1)
        image_count = int(pdf_info.get("image_count", 0) or 0)
    elif media_type == "image":
        image_count = 1
        try:
            with Image.open(p) as im:
                width_px, height_px = im.size
        except Exception:
            pass
    elif media_type == "video":
        image_count = 0

    return EvidenceBundle(
        file_path=str(p),
        file_name=p.name,
        media_type=media_type,
        mime_type=mime_type,
        sha256=sha256,
        file_size_bytes=len(raw_bytes),
        extracted_text=extracted_text,
        extracted_links=extracted_links,
        page_count=page_count,
        image_count=image_count,
        width_px=width_px,
        height_px=height_px,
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
