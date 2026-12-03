"""
Human-in-the-Loop Review Queue for Seismic Observations.

Allows expert seismologists to audit, approve, reject, or override AI estimates.
Design invariants:
  - Re-enqueuing a previously reviewed item NEVER resets expert decisions or metadata.
  - Corrupt JSON files fail loudly (ReviewQueueCorruptionError) instead of silently resetting.
  - Persistence uses atomic write + fsync and propagates I/O errors loudly.
  - MMI overrides are strictly validated in [1.0, 10.0] (or None for explicit abstention).
  - Coordinate overrides reject Null Island (0, 0), NaN/Inf, and out-of-range coordinates.
  - Approved and overridden decisions can be deterministically applied before ShakeMap export.
"""

from __future__ import annotations

import copy
import datetime
import json
import math
import os
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from ..core.state import Coordinates
from ..geolocation.validator import validate_coordinates
from ..telemetry.tracer import redact_sensitive_strings, sanitize_payload

REPO_ROOT = Path(__file__).resolve().parents[3] if len(Path(__file__).resolve().parents) > 3 else Path.cwd()
DEFAULT_PERSISTENCE_PATH = REPO_ROOT / "data" / "review_queue.json"

REVIEWED_STATUSES = frozenset({"APPROVED", "OVERRIDDEN", "REJECTED"})


class ReviewQueueCorruptionError(ValueError):
    """Raised when the persisted human review queue JSON is corrupt or structurally invalid."""


class ReviewItem:
    """A single observation queued for human expert review."""

    def __init__(
        self,
        item_id: str,
        data: Dict[str, Any],
        triggers: List[str],
        status: str = "UNREVIEWED",
        reviewer_id: Optional[str] = None,
        reviewer_notes: Optional[str] = None,
        reviewed_at_utc: Optional[str] = None,
        overridden_mmi: Optional[float] = None,
        overridden_coordinates: Optional[Dict[str, Any]] = None,
        mmi_override_applied: bool = False,
    ):
        self.item_id = item_id
        self.data = sanitize_payload(data)
        self.triggers = [redact_sensitive_strings(str(t)) for t in triggers]
        self.status = status
        self.reviewer_id = reviewer_id
        self.reviewer_notes = reviewer_notes
        self.reviewed_at_utc = reviewed_at_utc
        self.overridden_mmi = overridden_mmi
        self.overridden_coordinates = overridden_coordinates
        self.mmi_override_applied = mmi_override_applied or (overridden_mmi is not None)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "item_id": self.item_id,
            "data": self.data,
            "triggers": self.triggers,
            "status": self.status,
            "reviewer_id": self.reviewer_id,
            "reviewer_notes": self.reviewer_notes,
            "reviewed_at_utc": self.reviewed_at_utc,
            "overridden_mmi": self.overridden_mmi,
            "mmi_override_applied": self.mmi_override_applied,
            "overridden_coordinates": self.overridden_coordinates,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> ReviewItem:
        if not isinstance(d, dict) or "item_id" not in d:
            raise ReviewQueueCorruptionError("ReviewItem record must be a JSON object with 'item_id'.")
        return cls(
            item_id=str(d["item_id"]),
            data=d.get("data", {}),
            triggers=list(d.get("triggers", [])),
            status=str(d.get("status", "UNREVIEWED")),
            reviewer_id=d.get("reviewer_id"),
            reviewer_notes=d.get("reviewer_notes"),
            reviewed_at_utc=d.get("reviewed_at_utc"),
            overridden_mmi=d.get("overridden_mmi"),
            overridden_coordinates=d.get("overridden_coordinates"),
            mmi_override_applied=bool(d.get("mmi_override_applied", d.get("overridden_mmi") is not None)),
        )


class HumanReviewQueue:
    """
    Crash-safe persistent queue managing observations requiring expert seismological review.
    """

    def __init__(self, persistence_file: Optional[Union[str, Path]] = None):
        if persistence_file and str(persistence_file) != ":memory:":
            self.persistence_file: Optional[Path] = Path(persistence_file)
        else:
            self.persistence_file = None

        self.items: Dict[str, ReviewItem] = {}
        if self.persistence_file and self.persistence_file.exists():
            if self.persistence_file.is_dir():
                raise IsADirectoryError(
                    f"Review queue persistence path is a directory, not a file: {self.persistence_file}"
                )
            self.load()

    def check_and_enqueue(
        self,
        item_id: str,
        state: Dict[str, Any],
        force: bool = False,
        force_reset: bool = False,
    ) -> Optional[ReviewItem]:
        """
        Evaluate observation against review trigger criteria and enqueue if necessary.
        Existing expert decisions (APPROVED, OVERRIDDEN, REJECTED) are strictly preserved
        unless ``force_reset=True`` is explicitly passed.
        """
        triggers: List[str] = []

        # Collect flags from both canonical validation and legacy QC structures
        flags: List[str] = []
        if isinstance(state.get("validation"), dict):
            flags.extend(state["validation"].get("flags", []))
        if isinstance(state.get("qc"), dict):
            flags.extend(state["qc"].get("qc_flags", []))
        if isinstance(state.get("quality_control"), dict):
            flags.extend(state["quality_control"].get("flags", []))

        flag_set = set(flags)
        if "UNESTIMATED_INTENSITY" in flag_set or "INVALID_MMI_RANGE" in flag_set:
            triggers.append("Model output is missing, abstained, or outside valid MMI range.")
        if "COORDINATE_DISCREPANCY" in flag_set:
            triggers.append("Coordinate discrepancy detected between document and model output.")
        if "HIGH_INTENSITY_ANOMALY" in flag_set:
            triggers.append("High seismic intensity (MMI >= 9.0) requires expert verification.")
        if "LOW_CONFIDENCE" in flag_set:
            triggers.append("Model confidence is below review threshold (< 0.75).")
        if "COORDINATES_OUT_OF_REGION" in flag_set:
            triggers.append("Coordinates are outside target regional bounding box.")
        if "SUSPICIOUS_SYNTHETIC" in flag_set:
            triggers.append("Visual assessment flagged potential synthetic/AI media.")
        if "PHYSICS_RRUP_ANOMALY" in flag_set:
            triggers.append("Estimated intensity is high relative to finite-fault distance Rrup.")

        # Inspect direct estimation values if present
        est = state.get("estimation") or state.get("seismic_intensity") or {}
        mmi = est.get("mmi_value") if "mmi_value" in est else est.get("mmi_estimation")
        conf = est.get("confidence") if "confidence" in est else est.get("raw_uncalibrated_confidence")

        if mmi is None and not any("missing" in t.lower() for t in triggers):
            triggers.append("Missing seismic intensity estimation (requires human review).")
        elif mmi is not None and (mmi < 1.0 or mmi > 10.0) and not any("valid MMI range" in t for t in triggers):
            triggers.append(f"Reported MMI {mmi} is outside operational USGS scale (1.0 - 10.0).")
        elif mmi is not None and mmi >= 9.0 and not any("MMI >= 9.0" in t or "9.0" in t for t in triggers):
            triggers.append(f"Reported MMI {mmi} >= 9.0 requires expert scrutiny.")

        if conf is not None and conf < 0.75 and not any("0.75" in t for t in triggers):
            triggers.append(f"Low confidence ({conf:.2f} < 0.75).")

        existing = self.items.get(item_id)
        if existing is not None and existing.status in REVIEWED_STATUSES and not force_reset:
            # Preserve expert decision, reviewer identity, notes, timestamp, and overrides!
            existing.data = sanitize_payload(state)
            self._save()
            return existing

        if triggers or force:
            item = ReviewItem(item_id=item_id, data=state, triggers=triggers)
            self.items[item_id] = item
            self._save()
            return item

        return None

    def get_pending(self) -> List[ReviewItem]:
        """Return all items awaiting review."""
        return [item for item in self.items.values() if item.status == "UNREVIEWED"]

    def get_item(self, item_id: str) -> Optional[ReviewItem]:
        return self.items.get(item_id)

    def approve(self, item_id: str, reviewer_id: str, notes: str = "") -> ReviewItem:
        """Approve an observation as scientifically acceptable."""
        item = self._require_item(item_id)
        item.status = "APPROVED"
        item.reviewer_id = reviewer_id
        item.reviewer_notes = notes
        item.reviewed_at_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self._save()
        return item

    def reject(self, item_id: str, reviewer_id: str, reason: str) -> ReviewItem:
        """Reject an observation as invalid or erroneous."""
        item = self._require_item(item_id)
        item.status = "REJECTED"
        item.reviewer_id = reviewer_id
        item.reviewer_notes = reason
        item.reviewed_at_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self._save()
        return item

    def override_mmi(
        self,
        item_id: str,
        reviewer_id: str,
        new_mmi: Optional[float],
        notes: str,
        max_mmi: float = 10.0,
    ) -> ReviewItem:
        """
        Override estimated MMI value with an expert-verified value in [1.0, max_mmi],
        or ``None`` for explicit expert abstention.
        """
        if new_mmi is not None:
            try:
                val = float(new_mmi)
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid MMI override value: {new_mmi!r}") from exc
            if not math.isfinite(val) or not (1.0 <= val <= max_mmi):
                raise ValueError(
                    f"MMI override {val} is outside valid physical scale [1.0, {max_mmi}]."
                )
            validated_mmi: Optional[float] = round(val, 2)
        else:
            validated_mmi = None

        item = self._require_item(item_id)
        item.status = "OVERRIDDEN"
        item.reviewer_id = reviewer_id
        item.overridden_mmi = validated_mmi
        item.mmi_override_applied = True
        item.reviewer_notes = notes
        item.reviewed_at_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self._save()
        return item

    def override_coordinates(
        self,
        item_id: str,
        reviewer_id: str,
        latitude: float,
        longitude: float,
        notes: str,
        region_bounds: Optional[Dict[str, float]] = None,
    ) -> ReviewItem:
        """
        Override coordinates with expert-verified coordinates.
        Strictly validates global bounds, rejects Null Island (0, 0), and enforces
        optional regional bounds before saving.
        """
        try:
            lat = float(latitude)
            lon = float(longitude)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid coordinate override values: ({latitude!r}, {longitude!r})") from exc

        if not (math.isfinite(lat) and math.isfinite(lon)):
            raise ValueError(f"Coordinate override must be finite numbers, got ({lat}, {lon}).")

        candidate = Coordinates(
            latitude=lat,
            longitude=lon,
            source="manual_override",
            confidence=1.0,
            is_authoritative=True,
            precision_level="expert_verified_point",
        )
        checked = validate_coordinates(candidate, region_bounds=region_bounds, allow_null_island=False)
        if not checked.is_valid:
            raise ValueError(f"Invalid coordinate override ({lat}, {lon}): {checked.validation_error}")

        item = self._require_item(item_id)
        item.status = "OVERRIDDEN"
        item.reviewer_id = reviewer_id
        item.overridden_coordinates = {
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "source": "manual_override",
            "is_valid": True,
            "is_authoritative": True,
            "is_within_regional_bounds": checked.is_within_regional_bounds,
            "precision_level": "expert_verified_point",
            "confidence": 1.0,
        }
        item.reviewer_notes = notes
        item.reviewed_at_utc = datetime.datetime.now(datetime.timezone.utc).isoformat()
        self._save()
        return item

    def apply_to_observation(
        self,
        observation: Dict[str, Any],
        item_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Return a copy of ``observation`` with any persisted expert review decision
        (APPROVED, REJECTED, or OVERRIDDEN MMI/coordinates) applied cleanly while
        preserving original AI outputs under provenance fields.
        """
        updated = copy.deepcopy(observation)
        candidate_keys = [
            k
            for k in (
                item_id,
                updated.get("observation_id"),
                updated.get("sha256"),
                (updated.get("document_extraction") or {}).get("sha256_hash"),
                updated.get("file_name"),
            )
            if k
        ]
        review_item: Optional[ReviewItem] = None
        for key in candidate_keys:
            if key in self.items:
                review_item = self.items[key]
                break

        if review_item is None:
            return updated

        hitl = updated.setdefault("human_in_the_loop", {})
        hitl["review_status"] = review_item.status
        hitl["reviewer_id"] = review_item.reviewer_id
        hitl["reviewer_notes"] = review_item.reviewer_notes
        hitl["reviewed_at_utc"] = review_item.reviewed_at_utc
        hitl["override_applied"] = review_item.status == "OVERRIDDEN"

        if review_item.status in ("APPROVED", "OVERRIDDEN"):
            hitl["review_required"] = False

        if review_item.mmi_override_applied:
            seis = updated.setdefault("seismic_intensity", {})
            seis.setdefault("original_ai_mmi_estimation", seis.get("mmi_estimation"))
            seis["mmi_estimation"] = review_item.overridden_mmi
            seis["expert_overridden"] = True

        if review_item.overridden_coordinates is not None:
            geo = updated.setdefault("geographic_resolution", {})
            geo.setdefault("original_coordinates", geo.get("coordinates"))
            geo["coordinates"] = copy.deepcopy(review_item.overridden_coordinates)
            geo["precision_level"] = review_item.overridden_coordinates.get(
                "precision_level", "expert_verified_point"
            )
            geo["has_exportable_site_coordinates"] = True
            geo["coordinates_disagree"] = False
            geo["expert_overridden"] = True

        return updated

    def _require_item(self, item_id: str) -> ReviewItem:
        if item_id not in self.items:
            raise KeyError(f"Item '{item_id}' not found in review queue.")
        return self.items[item_id]

    def _save(self) -> None:
        if not self.persistence_file:
            return
        if self.persistence_file.exists() and self.persistence_file.is_dir():
            raise IsADirectoryError(
                f"Cannot save review queue: '{self.persistence_file}' is a directory."
            )
        self.persistence_file.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps([item.to_dict() for item in self.items.values()], indent=2)
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.persistence_file.parent),
            prefix=f".{self.persistence_file.name}.",
            suffix=".tmp",
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.persistence_file)
        except Exception:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            raise

    def load(self) -> None:
        if not self.persistence_file or not self.persistence_file.exists():
            self.items = {}
            return
        try:
            raw = self.persistence_file.read_text(encoding="utf-8")
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ReviewQueueCorruptionError(
                f"Corrupt review queue JSON at '{self.persistence_file}': {exc}"
            ) from exc
        if not isinstance(data, list):
            raise ReviewQueueCorruptionError(
                f"Invalid review queue JSON at '{self.persistence_file}': expected top-level list."
            )
        self.items = {str(d["item_id"]): ReviewItem.from_dict(d) for d in data}
