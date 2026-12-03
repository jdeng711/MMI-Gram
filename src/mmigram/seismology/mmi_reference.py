"""
Local versioned MMI reference knowledge base for offline-first seismic estimation.

Provides deterministic, zero-external-dependency access to official Modified Mercalli
Intensity (MMI) scale definitions packaged inside ``mmigram.assets``.
Supports both the USGS 10-level operational scale (I-X) and the 12-level classical scale (I-XII).
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

DEFAULT_ASSET_PATH = Path(__file__).resolve().parents[1] / "assets" / "mmi_scale_definitions.json"


@dataclass
class MMIReferenceDocument:
    """Lightweight stdlib container for a single MMI level definition."""

    page_content: str
    metadata: Dict[str, Any] = field(default_factory=dict)


def validate_scale_completeness(
    docs: List[MMIReferenceDocument],
    expected_levels_count: int = 10,
) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Validate that a collection of MMI reference documents contains exactly
    ``expected_levels_count`` unique, non-empty definitions starting from level 1.
    """
    expected_levels = set(range(1, expected_levels_count + 1))
    seen_levels = set()
    duplicate_levels = set()
    empty_levels = set()

    for doc in docs:
        meta = getattr(doc, "metadata", None) or {}
        level = meta.get("level")
        doc_id = str(meta.get("id", ""))
        if level is None and "-" in doc_id:
            try:
                level = int(doc_id.split("-")[-1])
            except ValueError:
                level = None

        if level is not None and 1 <= level <= expected_levels_count:
            if level in seen_levels:
                duplicate_levels.add(level)
            seen_levels.add(level)
            content = getattr(doc, "page_content", "") or ""
            if not content.strip():
                empty_levels.add(level)

    missing_levels = sorted(expected_levels - seen_levels)
    duplicates = sorted(duplicate_levels)
    empties = sorted(empty_levels)

    is_complete = (
        len(seen_levels) == expected_levels_count
        and not duplicates
        and not empties
        and len(docs) == expected_levels_count
    )

    details = {
        "expected_count": expected_levels_count,
        "actual_count": len(docs),
        "levels_present": sorted(seen_levels),
        "missing_levels": missing_levels,
        "duplicate_levels": duplicates,
        "empty_levels": empties,
        "is_complete": is_complete,
    }

    if is_complete:
        return True, f"Full MMI scale (1-{expected_levels_count}) is complete and verified.", details

    issues = []
    if missing_levels:
        issues.append(f"missing levels {missing_levels}")
    if duplicates:
        issues.append(f"duplicate levels {duplicates}")
    if empties:
        issues.append(f"empty definitions for levels {empties}")
    if len(docs) != expected_levels_count:
        issues.append(f"expected {expected_levels_count} documents but got {len(docs)}")
    return False, f"Incomplete MMI scale: {'; '.join(issues)}.", details


class LocalMMIReference:
    """
    Zero-cloud, zero-LangChain versioned local reference knowledge base for MMI definitions.
    Fails loudly if the packaged JSON reference asset is missing or malformed.
    """

    def __init__(self, asset_path: Optional[Path] = None):
        self.asset_path = Path(asset_path) if asset_path is not None else None
        self._cache: Dict[str, Any] = {}
        self._load_asset()

    def _load_asset(self) -> None:
        raw_text: Optional[str] = None
        source_desc = ""

        if self.asset_path is not None:
            if not self.asset_path.exists():
                raise FileNotFoundError(
                    f"MMI scale definitions asset not found at explicit path: {self.asset_path}"
                )
            raw_text = self.asset_path.read_text(encoding="utf-8")
            source_desc = str(self.asset_path)
        else:
            # Prefer packaged importlib.resources so non-editable wheel installs work reliably
            try:
                asset_ref = resources.files("mmigram.assets").joinpath("mmi_scale_definitions.json")
                raw_text = asset_ref.read_text(encoding="utf-8")
                source_desc = "mmigram.assets/mmi_scale_definitions.json"
            except Exception:
                if DEFAULT_ASSET_PATH.exists():
                    raw_text = DEFAULT_ASSET_PATH.read_text(encoding="utf-8")
                    source_desc = str(DEFAULT_ASSET_PATH)

        if raw_text is None:
            raise FileNotFoundError(
                "Packaged MMI reference asset 'mmi_scale_definitions.json' could not be located. "
                "Verify package installation includes mmigram/assets/mmi_scale_definitions.json."
            )

        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Malformed MMI scale definitions JSON at {source_desc}: {exc}") from exc

        scales = data.get("scales")
        if not isinstance(scales, dict) or not scales:
            raise ValueError(f"MMI scale definitions JSON at {source_desc} contains no valid 'scales' entries.")

        self._cache = scales

    def list_scales(self) -> List[str]:
        return list(self._cache.keys())

    def get_scale_info(self, scale_id: str = "usgs_10level_v1") -> Dict[str, Any]:
        if scale_id not in self._cache:
            raise ValueError(f"Unknown MMI scale '{scale_id}'. Available: {self.list_scales()}")
        scale = self._cache[scale_id]
        return {
            "scale_id": scale_id,
            "version": scale.get("version", "1.0"),
            "authority": scale.get("authority", ""),
            "range": scale.get("range", [1.0, 10.0]),
            "levels_count": scale.get("levels_count", len(scale.get("definitions", []))),
            "description": scale.get("description", ""),
        }

    def retrieve_full_scale(self, scale_id: str = "usgs_10level_v1") -> List[MMIReferenceDocument]:
        """Return all definitions for the requested scale in ascending order (I..X or I..XII)."""
        if scale_id not in self._cache:
            raise ValueError(f"Unknown MMI scale '{scale_id}'. Available: {self.list_scales()}")

        scale = self._cache[scale_id]
        docs: List[MMIReferenceDocument] = []
        for d in sorted(scale.get("definitions", []), key=lambda x: x["level"]):
            parts = [f"MMI {d['level']} ({d.get('label', d.get('roman', ''))}): {d['description']}"]
            if d.get("structural_indicators"):
                parts.append(f"Structural Indicators: {d['structural_indicators']}")
            if d.get("ground_indicators"):
                parts.append(f"Ground Indicators: {d['ground_indicators']}")

            docs.append(
                MMIReferenceDocument(
                    page_content="\n".join(parts),
                    metadata={
                        "id": f"mmi-{d['level']}",
                        "level": d["level"],
                        "mmi": d.get("mmi", float(d["level"])),
                        "roman": d.get("roman", ""),
                        "label": d.get("label", ""),
                        "scale_id": scale_id,
                        "scale_version": scale.get("version", "1.0"),
                        "source": "local_versioned_reference",
                    },
                )
            )
        return docs

    def format_prompt_context(self, scale_id: str = "usgs_10level_v1") -> str:
        """Render the complete scale into a compact prompt block for multimodal grounding."""
        docs = self.retrieve_full_scale(scale_id)
        is_ok, msg, _ = validate_scale_completeness(docs, expected_levels_count=self.get_scale_info(scale_id)["levels_count"])
        if not is_ok:
            raise ValueError(f"MMI reference scale '{scale_id}' failed completeness validation: {msg}")
        return "\n\n".join(doc.page_content for doc in docs)
