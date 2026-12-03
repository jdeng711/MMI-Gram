"""
Deterministic exact (SHA-256) and content-image perceptual (dHash) duplicate detection.

Excludes known organizational template assets (e.g., StEER header logos) so distinct
field reconnaissance pages sharing a report header are not falsely linked.
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union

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


class DuplicateTracker:
    """Tracks exact SHA-256 and logo-excluded content-image dHash matches within a session."""

    DEFAULT_TEMPLATE_STREAM_SHAS = frozenset({
        "57a1121c84a29d83",  # StEER header logo Im0 (300x229)
        "3ab7e1ed45c1ffeb",  # StEER / VAST template badge Im1 (237x237)
    })
    DEFAULT_TEMPLATE_DHASHES = frozenset({
        "8196476545676780",
        "8e1737231f49238e",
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
        self._dhash_cache: Dict[str, str] = {}

    def reset(self) -> None:
        self.seen_exact_hashes.clear()
        self.seen_perceptual_hashes.clear()
        self._dhash_cache.clear()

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
                            if img_sha16 in self._dhash_cache:
                                dh = self._dhash_cache[img_sha16]
                                area = 1
                            else:
                                with Image.open(io.BytesIO(im.data)) as pil_im:
                                    dh = compute_dhash(pil_im)
                                    area = pil_im.size[0] * pil_im.size[1]
                                self._dhash_cache[img_sha16] = dh
                            if dh not in self.excluded_template_dhashes:
                                out.append((dh, area))
                        except Exception:
                            pass
            except Exception:
                pass

        out.sort(key=lambda item: item[1], reverse=True)
        return out
