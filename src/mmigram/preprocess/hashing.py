"""
Deterministic exact (SHA-256) and content-image perceptual (dHash) duplicate detection.

Excludes shared organizational logos, transparent report watermarks/backgrounds,
small UI icons/badges, and batch-wide repeated PDF template XObjects so distinct
field reconnaissance pages sharing a report template are not falsely linked while
legitimate duplicate reconnaissance photographs are preserved.
"""

from __future__ import annotations

import hashlib
import io
import math
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Union

from PIL import Image


@dataclass
class DuplicateResult:
    status: str = "UNIQUE"  # UNIQUE | EXACT_DUPLICATE | NEAR_DUPLICATE
    is_unique: bool = True
    duplicate_of: Optional[str] = None
    sha256_hash: Optional[str] = None
    perceptual_hash: Optional[str] = None
    hamming_distance: Optional[int] = None
    reason: str = "Media is unique."

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_dhash(img: Image.Image) -> str:
    """Compute 64-bit difference hash (dHash) as a 16-character hex string."""
    resized = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    pixels = (
        list(resized.get_flattened_data())
        if hasattr(resized, "get_flattened_data")
        else list(resized.getdata())
    )
    decimal_val = 0
    for row in range(8):
        for col in range(8):
            bit = 1 if pixels[row * 9 + col] > pixels[row * 9 + col + 1] else 0
            decimal_val = (decimal_val << 1) | bit
    return f"{decimal_val:016x}"


def hamming_distance(h1: str, h2: str) -> int:
    """Compute bitwise Hamming distance between two 16-character hex hashes."""
    return bin(int(h1, 16) ^ int(h2, 16)).count("1")


def is_template_or_icon_image(
    img: Image.Image,
    *,
    min_dim_px: int = 100,
    min_area_px: int = 20_000,
    alpha_transparent_fraction_threshold: float = 0.20,
) -> bool:
    """
    Identify non-photographic PDF overlay/template assets:
      1. Small UI icons, badges, or arrows (min dimension < 100 px or area < 20,000 px^2).
      2. Transparent/semi-transparent logos, watermarks, and slide template overlays
         where >= 20% of alpha-channel pixels have alpha < 250. Real field photographs
         are opaque (RGB or RGBA with ~0% transparent pixels).
    """
    w, h = img.size
    if min(w, h) < min_dim_px or (w * h) < min_area_px:
        return True

    bands = img.getbands()
    if "A" in bands:
        alpha = img.getchannel("A")
        hist = alpha.histogram()
        total = sum(hist)
        if total > 0:
            transparent_frac = sum(hist[:250]) / float(total)
            if transparent_frac >= alpha_transparent_fraction_threshold:
                return True
    return False


class DuplicateTracker:
    """Tracks exact SHA-256 and template-excluded content-image dHash matches within a session."""

    DEFAULT_TEMPLATE_STREAM_SHAS = frozenset({
        "57a1121c84a29d83",  # StEER 2025 header logo Im0 (300x229)
        "3ab7e1ed45c1ffeb",  # StEER 2025 / VAST template badge Im1 (237x237)
    })
    DEFAULT_TEMPLATE_DHASHES = frozenset({
        "8196476545676780",  # StEER 2025 logo
        "8e1737231f49238e",  # StEER 2025 VAST badge
        "c3c3c3c1c3c180a0",  # StEER 2026 slide template watermark (1722x1731 RGBA)
    })

    def __init__(
        self,
        hamming_threshold: int = 4,
        excluded_template_shas: Optional[Set[str]] = None,
        excluded_template_dhashes: Optional[Set[str]] = None,
    ):
        self.hamming_threshold = hamming_threshold
        self.excluded_template_shas = (
            set(excluded_template_shas)
            if excluded_template_shas is not None
            else set(self.DEFAULT_TEMPLATE_STREAM_SHAS)
        )
        self.excluded_template_dhashes = (
            set(excluded_template_dhashes)
            if excluded_template_dhashes is not None
            else set(self.DEFAULT_TEMPLATE_DHASHES)
        )
        self.seen_exact_hashes: Dict[str, str] = {}
        self.seen_perceptual_hashes: List[Tuple[str, str]] = []
        # img_sha16 -> (dhash, pixel_area, is_template_or_icon)
        self._dhash_cache: Dict[str, Tuple[str, int, bool]] = {}
        self.calibrated_batch_template_shas: Set[str] = set()

    def reset(self) -> None:
        self.seen_exact_hashes.clear()
        self.seen_perceptual_hashes.clear()
        self._dhash_cache.clear()
        self.calibrated_batch_template_shas.clear()

    def calibrate_batch_templates(
        self,
        file_paths: Sequence[Union[str, Path]],
        *,
        min_pdf_count: int = 5,
        min_page_fraction: float = 0.25,
    ) -> Set[str]:
        """
        Scan a batch of PDFs offline to detect shared embedded template/background/logo
        image XObjects (including opaque JPEG slide backgrounds) that appear identically
        across >= max(min_pdf_count, ceil(min_page_fraction * N)) distinct PDFs.

        Legitimate duplicate reconnaissance photographs typically appear on 2-3 slides
        and are never suppressed by this threshold.
        """
        pdf_paths = [Path(p) for p in file_paths if Path(p).suffix.lower() == ".pdf" and Path(p).exists()]
        if len(pdf_paths) < min_pdf_count:
            return set()

        try:
            import pypdf
        except ImportError:
            return set()

        threshold = max(min_pdf_count, math.ceil(len(pdf_paths) * min_page_fraction))
        stream_doc_counts: Counter = Counter()

        for p in pdf_paths:
            seen_in_pdf: Set[str] = set()
            try:
                reader = pypdf.PdfReader(str(p))
                for page in reader.pages:
                    xobj = page.get("/Resources", {}).get("/XObject", {})
                    if hasattr(xobj, "get_object"):
                        xobj = xobj.get_object()
                    for _name, ref in xobj.items():
                        try:
                            obj = ref.get_object()
                            if obj.get("/Subtype") != "/Image":
                                continue
                            raw_sha16 = hashlib.sha256(obj._data).hexdigest()[:16]
                            seen_in_pdf.add(raw_sha16)
                        except Exception:
                            pass
            except Exception:
                continue
            for sha16 in seen_in_pdf:
                stream_doc_counts[sha16] += 1

        discovered = {sha16 for sha16, cnt in stream_doc_counts.items() if cnt >= threshold}
        if discovered:
            self.excluded_template_shas.update(discovered)
            self.calibrated_batch_template_shas.update(discovered)
        return discovered

    def check(self, file_path: Union[str, Path], sha256_hash: Optional[str] = None) -> DuplicateResult:
        p = Path(file_path).resolve()
        if not p.exists():
            return DuplicateResult(
                status="UNIQUE",
                is_unique=True,
                reason="File does not exist on disk; duplicate check skipped.",
            )

        file_name = p.name
        sha256_val = sha256_hash or hashlib.sha256(p.read_bytes()).hexdigest()

        if sha256_val in self.seen_exact_hashes:
            orig = self.seen_exact_hashes[sha256_val]
            return DuplicateResult(
                status="EXACT_DUPLICATE",
                is_unique=False,
                duplicate_of=orig,
                sha256_hash=sha256_val,
                reason=f"Exact duplicate detected (SHA-256 matches '{orig}').",
            )

        self.seen_exact_hashes[sha256_val] = file_name

        content_hashes = self._extract_content_dhashes(p)
        primary_phash: Optional[str] = content_hashes[0][0] if content_hashes else None
        near_match_file: Optional[str] = None
        min_distance: Optional[int] = None

        for phash_val, _area in content_hashes:
            for prev_hash, prev_file in self.seen_perceptual_hashes:
                if prev_file == file_name:
                    continue
                dist = hamming_distance(phash_val, prev_hash)
                if dist <= self.hamming_threshold:
                    if min_distance is None or dist < min_distance:
                        min_distance = dist
                        near_match_file = prev_file

        for phash_val, _area in content_hashes:
            self.seen_perceptual_hashes.append((phash_val, file_name))

        if near_match_file is not None and min_distance is not None:
            return DuplicateResult(
                status="NEAR_DUPLICATE",
                is_unique=False,
                duplicate_of=near_match_file,
                sha256_hash=sha256_val,
                perceptual_hash=primary_phash,
                hamming_distance=min_distance,
                reason=(
                    f"Visually near-duplicate content image detected (dHash distance {min_distance} "
                    f"<= {self.hamming_threshold} vs '{near_match_file}')."
                ),
            )

        return DuplicateResult(
            status="UNIQUE",
            is_unique=True,
            sha256_hash=sha256_val,
            perceptual_hash=primary_phash,
            reason="Observation media is unique.",
        )

    def _extract_content_dhashes(self, path: Path) -> List[Tuple[str, int]]:
        ext = path.suffix.lower()
        out: List[Tuple[str, int]] = []
        if ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"):
            try:
                with Image.open(path) as img:
                    dh = compute_dhash(img)
                    if dh not in self.excluded_template_dhashes:
                        out.append((dh, img.size[0] * img.size[1]))
            except Exception:
                pass
            return out

        if ext == ".pdf":
            try:
                import pypdf

                reader = pypdf.PdfReader(str(path))
                for page in reader.pages:
                    xobj = page.get("/Resources", {}).get("/XObject", {})
                    if hasattr(xobj, "get_object"):
                        xobj = xobj.get_object()
                    candidate_names = set()
                    for name, ref in xobj.items():
                        try:
                            obj = ref.get_object()
                            if obj.get("/Subtype") != "/Image":
                                continue
                            raw_sha16 = hashlib.sha256(obj._data).hexdigest()[:16]
                            if raw_sha16 in self.excluded_template_shas:
                                continue
                            candidate_names.add(name.lstrip("/"))
                        except Exception:
                            pass
                    if not candidate_names:
                        continue
                    for im in page.images:
                        base_name = im.name.split(".")[0]
                        if base_name not in candidate_names:
                            continue
                        try:
                            img_sha16 = hashlib.sha256(im.data).hexdigest()[:16]
                            if img_sha16 in self.excluded_template_shas:
                                continue
                            if img_sha16 in self._dhash_cache:
                                dh, area, is_tpl = self._dhash_cache[img_sha16]
                            else:
                                with Image.open(io.BytesIO(im.data)) as pil_im:
                                    is_tpl = is_template_or_icon_image(pil_im)
                                    area = pil_im.size[0] * pil_im.size[1]
                                    dh = compute_dhash(pil_im) if not is_tpl else ""
                                self._dhash_cache[img_sha16] = (dh, area, is_tpl)
                            if is_tpl or not dh or dh in self.excluded_template_dhashes:
                                continue
                            out.append((dh, area))
                        except Exception:
                            pass
            except Exception:
                pass

        out.sort(key=lambda item: item[1], reverse=True)
        return out
