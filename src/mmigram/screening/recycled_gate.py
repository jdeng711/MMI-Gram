"""
Recycled Media & Duplicate Detection Gate for MMI-Gram.

Computes cryptographic (SHA-256) and perceptual difference (dHash) hashes to detect
exact duplicate files and visually repeated photographs across the inbound queue.

Attribution:
  Adapted and expanded from Clara Yoon's RecycledMediaGate in QuakeLLMmap (quake_agent/gates/recycled_gate.py).
"""

from __future__ import annotations
import hashlib
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Optional, Dict, Any, Tuple, List, Union
from PIL import Image


@dataclass
class DuplicateCheckResult:
    """Result of duplicate and recycled media detection."""
    status: str = "UNIQUE"  # 'UNIQUE', 'EXACT_DUPLICATE', 'NEAR_DUPLICATE'
    is_unique: bool = True
    duplicate_of: Optional[str] = None
    sha256_hash: Optional[str] = None
    perceptual_hash: Optional[str] = None
    hamming_distance: Optional[int] = None
    reason: str = "Media is unique."

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_dhash(img: Image.Image) -> str:
    """Computes 64-bit difference hash (dHash) as 16-char hex string."""
    return RecycledMediaGate._compute_dhash(img)


def hamming_distance(h1: str, h2: str) -> int:
    """Computes bitwise Hamming distance between two 16-character hex hashes."""
    return RecycledMediaGate._hamming_distance(h1, h2)


class RecycledMediaGate:
    """
    Tracks and checks exact and near-duplicate files using cryptographic
    and perceptual image hashing.

    Excludes shared organizational template assets (e.g., StEER header logos)
    from perceptual hashing so distinct field pages are not falsely linked.
    """

    # Known organizational template XObject stream SHA-256 prefixes (16-char) and dHashes
    DEFAULT_TEMPLATE_STREAM_SHAS = frozenset({
        "57a1121c84a29d83",  # StEER header logo Im0 (300x229)
        "3ab7e1ed45c1ffeb",  # StEER / VAST template badge Im1 (237x237)
    })
    DEFAULT_TEMPLATE_DHASHES = frozenset({
        "8196476545676780",  # StEER header logo dHash
        "8e1737231f49238e",  # StEER / VAST template badge dHash
    })

    def __init__(
        self,
        hamming_threshold: int = 4,
        excluded_template_shas: Optional[set] = None,
        excluded_template_dhashes: Optional[set] = None,
    ):
        self.hamming_threshold = hamming_threshold
        self.excluded_template_shas = set(excluded_template_shas) if excluded_template_shas is not None else set(self.DEFAULT_TEMPLATE_STREAM_SHAS)
        self.excluded_template_dhashes = set(excluded_template_dhashes) if excluded_template_dhashes is not None else set(self.DEFAULT_TEMPLATE_DHASHES)
        # Exact sha256 -> original filename
        self.seen_exact_hashes: Dict[str, str] = {}
        # List of (dhash_hex, filename) across all non-template content images
        self.seen_perceptual_hashes: List[Tuple[str, str]] = []
        # In-memory cache of raw stream/file sha256 prefix -> computed dHash
        self._dhash_cache: Dict[str, str] = {}

    def reset(self):
        """Resets the duplicate registry for a new run."""
        self.seen_exact_hashes.clear()
        self.seen_perceptual_hashes.clear()
        self._dhash_cache.clear()

    def check(self, file_path: Union[str, Path]) -> DuplicateCheckResult:
        """
        Evaluates an input file for exact and near-duplicate matches.
        """
        p = Path(file_path).resolve()
        if not p.exists():
            return DuplicateCheckResult(
                status="UNIQUE",
                is_unique=True,
                reason="File does not exist on disk; duplicate check bypassed.",
            )

        file_name = p.name

        # 1. Exact Cryptographic Hash (SHA-256)
        raw_bytes = p.read_bytes()
        sha256_val = hashlib.sha256(raw_bytes).hexdigest()

        if sha256_val in self.seen_exact_hashes:
            orig = self.seen_exact_hashes[sha256_val]
            return DuplicateCheckResult(
                status="EXACT_DUPLICATE",
                is_unique=False,
                duplicate_of=orig,
                sha256_hash=sha256_val,
                reason=f"Exact duplicate detected (SHA-256 matches '{orig}').",
            )

        # Register exact hash
        self.seen_exact_hashes[sha256_val] = file_name

        # 2. Perceptual Image Hash (dHash) over non-template content images
        content_hashes = self._extract_content_dhashes(p)
        primary_phash: Optional[str] = content_hashes[0][0] if content_hashes else None
        near_match_file: Optional[str] = None
        min_distance: Optional[int] = None

        for phash_val, _area in content_hashes:
            for prev_hash, prev_file in self.seen_perceptual_hashes:
                if prev_file == file_name:
                    continue
                dist = self._hamming_distance(phash_val, prev_hash)
                if dist <= self.hamming_threshold:
                    if min_distance is None or dist < min_distance:
                        min_distance = dist
                        near_match_file = prev_file

        for phash_val, _area in content_hashes:
            self.seen_perceptual_hashes.append((phash_val, file_name))

        if near_match_file is not None and min_distance is not None:
            return DuplicateCheckResult(
                status="NEAR_DUPLICATE",
                is_unique=False,
                duplicate_of=near_match_file,
                sha256_hash=sha256_val,
                perceptual_hash=primary_phash,
                hamming_distance=min_distance,
                reason=(
                    f"Visually near-duplicate content photograph detected (dHash distance {min_distance} "
                    f"<= {self.hamming_threshold} compared to '{near_match_file}')."
                ),
            )

        if not content_hashes and p.suffix.lower() == ".pdf":
            return DuplicateCheckResult(
                status="UNIQUE",
                is_unique=True,
                sha256_hash=sha256_val,
                perceptual_hash=None,
                reason="No non-template content photographs detected on PDF page.",
            )

        return DuplicateCheckResult(
            status="UNIQUE",
            is_unique=True,
            sha256_hash=sha256_val,
            perceptual_hash=primary_phash,
            reason="Observation media is unique.",
        )

    def _extract_content_dhashes(self, path: Path) -> List[Tuple[str, int]]:
        """Extract (dhash, pixel_area) tuples for non-template content images, largest first."""
        ext = path.suffix.lower()
        out: List[Tuple[str, int]] = []
        if ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"):
            try:
                img = Image.open(path).copy()
                dh = self._compute_dhash(img)
                if dh not in self.excluded_template_dhashes:
                    out.append((dh, img.size[0] * img.size[1]))
            except Exception:
                pass
            return out
        elif ext == ".pdf":
            try:
                import pypdf
                import io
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
                                pil_im = Image.open(io.BytesIO(im.data)).copy()
                                dh = self._compute_dhash(pil_im)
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

    def _extract_primary_image(self, path: Path) -> Optional[Image.Image]:
        """Legacy helper returning primary content image for backward compatibility."""
        ext = path.suffix.lower()
        if ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"):
            try:
                return Image.open(path).copy()
            except Exception:
                return None
        elif ext == ".pdf":
            try:
                import pypdf
                import io
                reader = pypdf.PdfReader(str(path))
                for page in reader.pages:
                    for im in page.images:
                        pil_im = Image.open(io.BytesIO(im.data)).copy()
                        if self._compute_dhash(pil_im) not in self.excluded_template_dhashes:
                            return pil_im
            except Exception:
                pass
        return None

    @staticmethod
    def _compute_dhash(img: Image.Image) -> str:
        """
        Computes 64-bit difference hash (dHash).
        Resizes to 9x8 grayscale, evaluates row-wise adjacent intensity gradients.
        """
        resized = img.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        pixels = list(resized.getdata())
        diff = []
        for row in range(8):
            for col in range(8):
                left = pixels[row * 9 + col]
                right = pixels[row * 9 + col + 1]
                diff.append(1 if left > right else 0)
        decimal_val = 0
        for bit in diff:
            decimal_val = (decimal_val << 1) | bit
        return f"{decimal_val:016x}"

    @staticmethod
    def _hamming_distance(h1: str, h2: str) -> int:
        """Computes bitwise Hamming distance between two 16-character hex hashes."""
        return bin(int(h1, 16) ^ int(h2, 16)).count("1")
