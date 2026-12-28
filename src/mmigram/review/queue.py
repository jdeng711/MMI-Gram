"""
Human-in-the-Loop Review Queue for Seismic Observations.

Allows expert seismologists to audit, approve, reject, or override AI estimates.
Design invariants:
  - Re-enqueuing an identical observation preserves active expert decisions.
  - Changing scientifically relevant evidence or inference provenance (event_id, sha256,
    mmi_estimation, model_identifier, prompt_version, coordinates) archives the prior
    decision into ``decision_history`` and invalidates active approval -> UNREVIEWED.
  - Coordinate overrides recompute dependent distances when a RrupCalculator is supplied,
    or explicitly invalidate stale distances when recomputation is unavailable.
  - Corrupt JSON fails loudly (ReviewQueueCorruptionError); persistence uses atomic fsync.
  - MMI overrides are strictly validated in [1.0, 10.0] or None; coordinate overrides
    reject Null Island (0, 0), NaN/Inf, and out-of-range coordinates.
"""

from __future__ import annotations

import copy
import datetime
import hashlib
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


def extract_review_provenance(state: Dict[str, Any]) -> Dict[str, Any]:
    """Extract scientifically relevant provenance fields used to detect material changes."""
    if not isinstance(state, dict):
        return {}
    prov = state.get("provenance") if isinstance(state.get("provenance"), dict) else {}
    seis = state.get("seismic_intensity") if isinstance(state.get("seismic_intensity"), dict) else {}
    est = state.get("estimation") if isinstance(state.get("estimation"), dict) else {}
    geo = state.get("geographic_resolution") if isinstance(state.get("geographic_resolution"), dict) else {}
    coords = geo.get("coordinates") if isinstance(geo.get("coordinates"), dict) else None
    coord_tuple = (
        [round(float(coords["latitude"]), 6), round(float(coords["longitude"]), 6)]
        if coords and coords.get("latitude") is not None and coords.get("longitude") is not None
        else None
    )
    mmi = seis.get("mmi_estimation") if "mmi_estimation" in seis else est.get("mmi_value")
    return {
        "event_id": state.get("event_id") or prov.get("event_id"),
        "sha256": state.get("sha256") or prov.get("sha256") or (state.get("document_extraction") or {}).get("sha256_hash"),
        "model_identifier": state.get("model_identifier") or prov.get("model_identifier"),
        "prompt_version": prov.get("prompt_version") or state.get("prompt_version"),
        "mmi_estimation": mmi,
        "coordinates": coord_tuple,
    }


def compute_provenance_fingerprint(state: Dict[str, Any]) -> str:
    """Compute a deterministic hash over scientifically relevant observation provenance."""
    summary = extract_review_provenance(state)
    canonical = json.dumps(summary, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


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
        provenance_fingerprint: Optional[str] = None,
        provenance_summary: Optional[Dict[str, Any]] = None,
        decision_history: Optional[List[Dict[str, Any]]] = None,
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
        self.provenance_summary = (
            dict(provenance_summary) if provenance_summary is not None else extract_review_provenance(data)
        )
        self.provenance_fingerprint = (
            provenance_fingerprint if provenance_fingerprint is not None else compute_provenance_fingerprint(data)
        )
        self.decision_history: List[Dict[str, Any]] = list(decision_history or [])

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
            "provenance_fingerprint": self.provenance_fingerprint,
            "provenance_summary": self.provenance_summary,
            "decision_history": self.decision_history,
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
            provenance_fingerprint=d.get("provenance_fingerprint"),
            provenance_summary=d.get("provenance_summary"),
            decision_history=d.get("decision_history", []),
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

    def _archive_active_decision(self, item: ReviewItem, reason: str) -> None:
        """Archive the active expert decision into decision_history before invalidating."""
        if item.status in REVIEWED_STATUSES:
            item.decision_history.append(
                {
                    "status": item.status,
                    "reviewer_id": item.reviewer_id,
                    "reviewer_notes": item.reviewer_notes,
                    "reviewed_at_utc": item.reviewed_at_utc,
                    "overridden_mmi": item.overridden_mmi,
                    "mmi_override_applied": item.mmi_override_applied,
                    "overridden_coordinates": copy.deepcopy(item.overridden_coordinates),
                    "provenance_fingerprint": item.provenance_fingerprint,
                    "provenance_summary": copy.deepcopy(item.provenance_summary),
                    "superseded_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    "superseded_reason": reason,
                }
            )

    def check_and_enqueue(
        self,
        item_id: str,
        state: Dict[str, Any],
        force: bool = False,
        force_reset: bool = False,
    ) -> Optional[ReviewItem]:
        """
        Evaluate observation against review triggers and enqueue if necessary.

        - If the item was already reviewed and its scientific provenance is UNCHANGED,
          preserve the active expert decision.
        - If scientifically relevant provenance changed (e.g., event_id, sha256,
          mmi_estimation, model_identifier, prompt_version, coordinates), archive the
          historical decision into ``decision_history`` and invalidate active approval
          back to ``UNREVIEWED``.
        """
        triggers: List[str] = []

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

        new_summary = extract_review_provenance(state)
        new_fp = compute_provenance_fingerprint(state)
        existing = self.items.get(item_id)

        if existing is not None and existing.status in REVIEWED_STATUSES and not force_reset:
            if new_fp == existing.provenance_fingerprint:
                # Same evidence & inference provenance: strictly preserve expert decision
                existing.data = sanitize_payload(state)
                self._save()
                return existing

            # Scientifically relevant provenance changed (e.g., event_id, model, MMI, coords):
            # Preserve historical decision in decision_history, but invalidate active approval!
            changed_fields = [
                k for k in new_summary if new_summary.get(k) != existing.provenance_summary.get(k)
            ]
            reason = f"Scientific provenance changed ({', '.join(changed_fields) or 'provenance_fingerprint'})"
            self._archive_active_decision(existing, reason=reason)
            existing.status = "UNREVIEWED"
            existing.reviewer_id = None
            existing.reviewer_notes = None
            existing.reviewed_at_utc = None
            existing.overridden_mmi = None
            existing.mmi_override_applied = False
            existing.overridden_coordinates = None
            existing.data = sanitize_payload(state)
            existing.provenance_summary = new_summary
            existing.provenance_fingerprint = new_fp
            existing.triggers = list(
                dict.fromkeys(triggers + [f"Prior expert decision invalidated: {reason}."])
            )
            self._save()
            return existing

        if triggers or force:
            history = list(existing.decision_history) if existing is not None else []
            item = ReviewItem(
                item_id=item_id,
                data=state,
                triggers=triggers,
                provenance_fingerprint=new_fp,
                provenance_summary=new_summary,
                decision_history=history,
            )
            self.items[item_id] = item
            self._save()
            return item

        return None

    def record_processing_failure(self, item_id: str, failure_record: Dict[str, Any]) -> ReviewItem:
        """
        Record a failed inference/processing item visibly in the review queue without
        fabricating an MMI estimate. Never overwrites an already-completed observation.
        """
        existing = self.items.get(item_id)
        if existing is not None and existing.status != "PROCESSING_FAILED":
            return existing

        err_msg = str(failure_record.get("error") or "Unknown processing error")
        err_type = str(failure_record.get("error_type") or "Error")
        reason_code = failure_record.get("reason_code")
        trigger = (
            f"Processing failure [{reason_code}] ({err_type}): {err_msg}"
            if reason_code
            else f"Processing failure ({err_type}): {err_msg}"
        )
        sanitized = sanitize_payload(dict(failure_record))
        sanitized["record_type"] = "PROCESSING_FAILURE"
        item = ReviewItem(
            item_id=item_id,
            data=sanitized,
            triggers=[trigger],
            status="PROCESSING_FAILED",
            provenance_fingerprint=None,
            provenance_summary={"event_id": str(failure_record.get("event_id") or "unknown")},
        )
        self.items[item_id] = item
        self._save()
        return item

    def import_batch(
        self,
        inputs: Any,
        *,
        event_id: Optional[str] = None,
        include_abstained: bool = False,
        allow_mixed_events: bool = False,
    ) -> Dict[str, Any]:
        """
        Populate or update this review queue offline from one or more completed batch
        directories, single observation JSON files, or aggregated JSON collections.
        Preserves existing expert decisions unless underlying observation provenance changes.
        """
        from ..workflow.observation_loader import load_observations

        load_res = load_observations(
            inputs,
            event_id=event_id,
            allow_mixed_events=allow_mixed_events,
        )

        enqueued = 0
        preserved = 0
        skipped_abstained = 0
        failures_recorded = 0

        for obs in load_res.observations:
            status = str(obs.get("status") or "").upper()
            hitl = obs.get("human_in_the_loop") if isinstance(obs.get("human_in_the_loop"), dict) else {}
            review_req = bool(hitl.get("review_required", False))
            if status == "ABSTAINED" and not include_abstained and not review_req:
                skipped_abstained += 1
                continue

            prov = obs.get("provenance") if isinstance(obs.get("provenance"), dict) else {}
            sha = str(obs.get("sha256") or prov.get("sha256") or "")
            item_id = str(obs.get("observation_id") or (sha[:16] if sha else obs.get("file_name") or "unknown"))

            prev = self.items.get(item_id)
            prev_reviewed = prev is not None and prev.status in REVIEWED_STATUSES
            prev_fp = prev.provenance_fingerprint if prev is not None else None

            item = self.check_and_enqueue(item_id=item_id, state=obs, force=True)
            if item is not None:
                if prev_reviewed and item.status in REVIEWED_STATUSES and item.provenance_fingerprint == prev_fp:
                    preserved += 1
                else:
                    enqueued += 1

        for fail in load_res.failed_records:
            f_sha = str(fail.get("sha256") or "")
            f_id = (f_sha[:16] if f_sha else str(fail.get("item_key") or fail.get("file_name") or "failed"))
            prev = self.items.get(f_id)
            if prev is not None and prev.status != "PROCESSING_FAILED":
                continue
            self.record_processing_failure(f_id, fail)
            failures_recorded += 1

        return {
            "queue_file": str(self.persistence_file) if self.persistence_file else ":memory:",
            "enqueued_or_updated": enqueued,
            "preserved_expert_decisions": preserved,
            "skipped_abstained": skipped_abstained,
            "processing_failures_recorded": failures_recorded,
            "total_queue_items": len(self.items),
            "loader_summary": load_res.summary(),
        }

    def get_pending(self) -> List[ReviewItem]:
        """Return all items awaiting review."""
        return [item for item in self.items.values() if item.status == "UNREVIEWED"]

    def get_processing_failures(self) -> List[ReviewItem]:
        """Return all failed processing items recorded in the queue."""
        return [item for item in self.items.values() if item.status == "PROCESSING_FAILED"]

    def get_item(self, item_id: str) -> Optional[ReviewItem]:
        return self.items.get(item_id)

    def approve(self, item_id: str, reviewer_id: str, notes: str = "") -> ReviewItem:
        """Approve an observation as scientifically acceptable."""
        item = self._require_item(item_id)
        if item.status == "PROCESSING_FAILED":
            raise ValueError(
                f"Cannot approve '{item_id}': item is a PROCESSING_FAILED record without an observation. "
                "Reprocess the source input first (e.g., 'mmigram batch --retry-failed')."
            )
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
        if item.status == "PROCESSING_FAILED":
            raise ValueError(
                f"Cannot override MMI on '{item_id}': item is a PROCESSING_FAILED record without an observation."
            )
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
        if item.status == "PROCESSING_FAILED":
            raise ValueError(
                f"Cannot override coordinates on '{item_id}': item is a PROCESSING_FAILED record without an observation."
            )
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
        rrup_calculator: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """
        Return a copy of ``observation`` with any persisted expert review decision applied.

        - If scientifically relevant provenance (e.g., event_id or evidence sha256) no longer
          matches the reviewed item, active approval is invalidated rather than silently applied.
        - If coordinates are overridden, dependent distances (rrup_km, rtrace_km, repi_km,
          rhypo_km) are recomputed using ``rrup_calculator`` when provided, or explicitly
          invalidated to ``None`` with ``distance_source="invalidated_after_coordinate_override"``.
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

        obs_prov = extract_review_provenance(updated)
        rev_prov = review_item.provenance_summary or {}

        # Detect event/evidence/inference/estimate provenance mismatch before applying approval
        mismatches = [
            k
            for k in ("event_id", "sha256", "model_identifier", "prompt_version", "mmi_estimation", "coordinates")
            if rev_prov.get(k) is not None
            and obs_prov.get(k) is not None
            and rev_prov.get(k) != obs_prov.get(k)
        ]
        # Also detect when MMI or coordinates appeared or disappeared since review
        for k in ("mmi_estimation", "coordinates"):
            if (rev_prov.get(k) is None) != (obs_prov.get(k) is None) and k not in mismatches:
                mismatches.append(k)
        if mismatches and review_item.status in REVIEWED_STATUSES:
            hitl = updated.setdefault("human_in_the_loop", {})
            hitl["review_status"] = "INVALIDATED_PROVENANCE_MISMATCH"
            hitl["review_required"] = True
            hitl["override_applied"] = False
            hitl["invalidation_reason"] = (
                f"Active review decision ({review_item.status}) invalidated due to provenance mismatch: "
                f"{', '.join(mismatches)}"
            )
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

            lat_new = review_item.overridden_coordinates["latitude"]
            lon_new = review_item.overridden_coordinates["longitude"]
            if rrup_calculator is not None and hasattr(rrup_calculator, "calculate_distances"):
                new_dist = rrup_calculator.calculate_distances(lat_new, lon_new)
                updated["distances"] = new_dist
                geo["rrup_km"] = new_dist.get("rrup_km")
                geo["rtrace_km"] = new_dist.get("rtrace_km")
                geo["repi_km"] = new_dist.get("repi_km")
                geo["rhypo_km"] = new_dist.get("rhypo_km")
                geo["distances_recomputed_after_override"] = True
            else:
                # Explicitly invalidate pre-override distances so stale values cannot leak downstream
                updated["distances"] = {
                    "rrup_km": None,
                    "rtrace_km": None,
                    "repi_km": None,
                    "rhypo_km": None,
                    "primary_distance_km": None,
                    "primary_distance_type": "none",
                    "distance_source": "invalidated_after_coordinate_override",
                    "distances_stale_after_override": True,
                }
                geo["rrup_km"] = None
                geo["rtrace_km"] = None
                geo["repi_km"] = None
                geo["rhypo_km"] = None
                geo["distances_recomputed_after_override"] = False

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
