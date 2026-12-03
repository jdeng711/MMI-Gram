"""
Lightweight deterministic file-metadata forensics (EXIF / PNG chunks / PDF producer tags).

Reports only objectively observable file metadata without claiming certainty or
assigning arbitrary uncalibrated heuristic scores. Visual synthetic-media assessment
is performed by Gemini in Stage 2 (Analyze observation).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from PIL import Image

KNOWN_SYNTHETIC_SOFTWARE_TAGS = (
    "midjourney",
    "dall-e",
    "dalle",
    "stable diffusion",
    "stablediffusion",
    "comfyui",
    "automatic1111",
    "invokeai",
    "novelai",
    "adobe firefly",
    "flux.1",
)


def inspect_file_metadata(file_path: Optional[Union[str, Path]]) -> Dict[str, Any]:
    """
    Inspect image EXIF/PNG info chunks or PDF metadata headers for explicit synthetic
    generator software tags.

    Statuses:
      - ``EXIF_INDICATOR_FOUND``: Explicit generator/software metadata tag detected.
      - ``NO_INDICATORS_DETECTED``: Metadata present with no known generator tags.
      - ``METADATA_ABSENT``: No inspectable metadata present (common for social media JPEGs).
    """
    if not file_path:
        return {
            "status": "METADATA_ABSENT",
            "indicators": [],
            "reason": "No file provided for metadata inspection.",
        }

    p = Path(file_path)
    if not p.exists():
        return {
            "status": "METADATA_ABSENT",
            "indicators": [],
            "reason": "File not found on disk.",
        }

    ext = p.suffix.lower()
    indicators: List[str] = []
    has_metadata = False

    if ext in (".jpg", ".jpeg", ".png", ".webp", ".tiff", ".tif"):
        try:
            with Image.open(p) as img:
                exif = img.getexif()
                if exif and len(exif) > 0:
                    has_metadata = True
                    for tag_id, val in exif.items():
                        val_lower = str(val).lower()
                        for marker in KNOWN_SYNTHETIC_SOFTWARE_TAGS:
                            if marker in val_lower:
                                indicators.append(f"EXIF tag {tag_id} mentions '{marker}'")
                info = getattr(img, "info", {}) or {}
                text_keys = [k for k in info.keys() if k.lower() in ("parameters", "prompt", "workflow", "software", "comment", "description")]
                if text_keys:
                    has_metadata = True
                    for k in text_keys:
                        val_lower = str(info[k]).lower()
                        if k.lower() in ("parameters", "workflow") and ("steps:" in val_lower or "sampler" in val_lower or "cfg scale" in val_lower):
                            indicators.append(f"PNG metadata chunk '{k}' contains diffusion generation parameters")
                        for marker in KNOWN_SYNTHETIC_SOFTWARE_TAGS:
                            if marker in val_lower:
                                indicators.append(f"Image metadata '{k}' mentions '{marker}'")
        except Exception:
            pass
    elif ext == ".pdf":
        try:
            import pypdf

            reader = pypdf.PdfReader(str(p))
            meta = reader.metadata or {}
            if meta:
                has_metadata = True
                for k, v in meta.items():
                    val_lower = str(v).lower()
                    for marker in KNOWN_SYNTHETIC_SOFTWARE_TAGS:
                        if marker in val_lower:
                            indicators.append(f"PDF metadata '{k}' mentions '{marker}'")
        except Exception:
            pass

    if indicators:
        return {
            "status": "EXIF_INDICATOR_FOUND",
            "indicators": indicators,
            "reason": "Explicit synthetic-generator metadata tag detected (requires human verification).",
        }
    if not has_metadata:
        return {
            "status": "METADATA_ABSENT",
            "indicators": [],
            "reason": "No EXIF or software metadata present (common for stripped social media uploads; proves neither authenticity nor synthesis).",
        }
    return {
        "status": "NO_INDICATORS_DETECTED",
        "indicators": [],
        "reason": "File metadata present with no synthetic-generator software indicators detected (does not prove authenticity).",
    }
