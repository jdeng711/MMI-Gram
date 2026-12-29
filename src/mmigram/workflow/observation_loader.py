"""
Shared Canonical Observation Loader for Batch Aggregation, Review, Plotting, and Export.

Supports loading canonical ObservationRecord JSON objects from:
  - A single observation JSON file (e.g., ``observation.json`` or ``page-001_<hash>_result.json``)
  - One or more completed batch output directories
  - An aggregated canonical JSON collection (list of records, or dict with
    ``observations`` / ``documents`` / ``completed_pages``)

Enforces:
  - Strict recognition of canonical ObservationRecord payloads (excluding execution
    inventories, checkpoints, review queues, budget ledgers, ShakeMap exports, and manifests)
  - Transparent reporting of failed processing records extracted from batch checkpoints/inventories
  - Exact duplicate deduplication and explicit conflict detection across merged batches
  - Event consistency checking to prevent accidental mixing of unrelated earthquakes
  - Clear reporting of malformed or unreadable JSON files
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

EXCLUDED_BASENAMES = frozenset({
    "review_queue.json",
    "budget_ledger.json",
    "excluded_observations.json",
    "agent_mmi_dat.json",
    "manifest.json",
    "event_summary.json",
    "rupture.json",
    "stationlist.json",
    "attenuation_curves.json",
    "info.json",
    "geocoding_cache.json",
    "recovery_manifest.json",
})


def is_canonical_observation(obj: Any) -> bool:
    """Return True if ``obj`` is a canonical ObservationRecord (or compatible observation) dict."""
    if not isinstance(obj, dict):
        return False
    # Explicitly exclude raw failure records and dry-run metadata shells without seismic_intensity
    if obj.get("record_type") == "PROCESSING_FAILURE":
        return False
    if "error" in obj and "seismic_intensity" not in obj:
        return False
    has_seismic = isinstance(obj.get("seismic_intensity"), dict)
    has_geo = isinstance(obj.get("geographic_resolution"), dict)
    has_identity = bool(
        obj.get("observation_id")
        or obj.get("sha256")
        or obj.get("file_name")
        or (isinstance(obj.get("provenance"), dict) and obj["provenance"].get("sha256"))
    )
    return has_seismic and has_geo and has_identity


def is_processing_failure_record(obj: Any) -> bool:
    """Return True if ``obj`` represents a BatchRunner processing failure record."""
    if not isinstance(obj, dict):
        return False
    if obj.get("record_type") == "PROCESSING_FAILURE":
        return True
    return (
        "error" in obj
        and "seismic_intensity" not in obj
        and bool(obj.get("file_name") or obj.get("item_key") or obj.get("sha256"))
    )


def _extract_event_id(obs: Dict[str, Any]) -> str:
    prov = obs.get("provenance") if isinstance(obs.get("provenance"), dict) else {}
    return str(obs.get("event_id") or prov.get("event_id") or "unknown").strip() or "unknown"


def _extract_dedupe_id(obs: Dict[str, Any]) -> str:
    prov = obs.get("provenance") if isinstance(obs.get("provenance"), dict) else {}
    sha = obs.get("sha256") or prov.get("sha256")
    if sha:
        return f"sha256:{sha}"
    if obs.get("observation_id"):
        return f"obs:{obs['observation_id']}"
    return f"file:{obs.get('file_name', 'unknown')}"


def _observation_signature(obs: Dict[str, Any]) -> Tuple[Any, ...]:
    seis = obs.get("seismic_intensity") if isinstance(obs.get("seismic_intensity"), dict) else {}
    geo = obs.get("geographic_resolution") if isinstance(obs.get("geographic_resolution"), dict) else {}
    coords = geo.get("coordinates") if isinstance(geo.get("coordinates"), dict) else {}
    prov = obs.get("provenance") if isinstance(obs.get("provenance"), dict) else {}
    return (
        _extract_event_id(obs),
        obs.get("status"),
        seis.get("mmi_estimation"),
        seis.get("abstained"),
        coords.get("latitude"),
        coords.get("longitude"),
        obs.get("model_identifier") or prov.get("model_identifier"),
        prov.get("prompt_version"),
        prov.get("scale_id"),
    )


def _is_batch_metadata_filename(name: str) -> bool:
    lower = name.lower()
    if lower in EXCLUDED_BASENAMES:
        return True
    if lower.startswith("batch_checkpoint_") and lower.endswith(".json"):
        return True
    if lower == "batch_execution_inventory.json" or lower == "derived_batch_failures.json":
        return True
    if lower.endswith("_dat.json"):
        return True
    return False


@dataclass
class ObservationLoadResult:
    """Structured result of loading observations from one or more files/directories."""

    observations: List[Dict[str, Any]] = field(default_factory=list)
    failed_records: List[Dict[str, Any]] = field(default_factory=list)
    duplicates: List[Dict[str, Any]] = field(default_factory=list)
    conflicts: List[Dict[str, Any]] = field(default_factory=list)
    excluded_files: List[Dict[str, Any]] = field(default_factory=list)
    malformed_files: List[Dict[str, Any]] = field(default_factory=list)
    event_ids_found: List[str] = field(default_factory=list)
    source_files_scanned: int = 0

    def summary(self) -> Dict[str, Any]:
        return {
            "loaded_count": len(self.observations),
            "failed_record_count": len(self.failed_records),
            "duplicate_count": len(self.duplicates),
            "conflict_count": len(self.conflicts),
            "excluded_file_count": len(self.excluded_files),
            "malformed_file_count": len(self.malformed_files),
            "source_files_scanned": self.source_files_scanned,
            "event_ids_found": list(self.event_ids_found),
        }


def load_observations(
    inputs: Union[str, Path, Sequence[Union[str, Path]]],
    *,
    event_id: Optional[str] = None,
    allow_mixed_events: bool = False,
) -> ObservationLoadResult:
    """
    Load canonical ObservationRecord dicts from a single JSON file, a batch directory,
    multiple batch directories, or an aggregated JSON collection.
    """
    if isinstance(inputs, (str, Path)):
        raw_inputs: List[Path] = [Path(inputs)]
    else:
        raw_inputs = [Path(p) for p in inputs]

    if not raw_inputs:
        raise ValueError("At least one input file or directory must be provided.")

    result = ObservationLoadResult()
    seen_obs: Dict[str, Tuple[Dict[str, Any], str]] = {}  # dedupe_id -> (obs, source_path)
    raw_failures: Dict[str, Dict[str, Any]] = {}  # failure key -> failure dict
    non_unknown_events: set[str] = set()
    target_event = event_id.strip() if (event_id and event_id.strip() != "unknown") else None

    def _register_failure(fail_obj: Dict[str, Any], source_str: str) -> None:
        fkey = str(
            fail_obj.get("sha256")
            or fail_obj.get("item_key")
            or fail_obj.get("file_name")
            or f"unknown_failure_{len(raw_failures)}"
        )
        enriched = dict(fail_obj)
        enriched.setdefault("record_type", "PROCESSING_FAILURE")
        enriched.setdefault("source_file", source_str)
        raw_failures[fkey] = enriched

    def _register_observation(obs: Dict[str, Any], source_str: str) -> None:
        obs_event = _extract_event_id(obs)
        if obs_event != "unknown":
            non_unknown_events.add(obs_event)

        if target_event is not None and obs_event != "unknown" and obs_event != target_event:
            if not allow_mixed_events:
                raise ValueError(
                    f"Event ID mismatch in '{source_str}': observation belongs to event '{obs_event}', "
                    f"expected '{target_event}'. Pass allow_mixed_events=True only if intentionally combining events."
                )

        dedupe_id = _extract_dedupe_id(obs)
        if dedupe_id in seen_obs:
            existing, existing_src = seen_obs[dedupe_id]
            if _observation_signature(existing) == _observation_signature(obs):
                result.duplicates.append(
                    {
                        "dedupe_id": dedupe_id,
                        "file_name": obs.get("file_name"),
                        "kept_source": existing_src,
                        "duplicate_source": source_str,
                    }
                )
            else:
                result.conflicts.append(
                    {
                        "dedupe_id": dedupe_id,
                        "file_name": obs.get("file_name"),
                        "first_source": existing_src,
                        "conflicting_source": source_str,
                        "first_status": existing.get("status"),
                        "conflicting_status": obs.get("status"),
                        "first_mmi": (existing.get("seismic_intensity") or {}).get("mmi_estimation"),
                        "conflicting_mmi": (obs.get("seismic_intensity") or {}).get("mmi_estimation"),
                    }
                )
            return

        seen_obs[dedupe_id] = (obs, source_str)
        result.observations.append(obs)

    def _ingest_collection_payload(raw: Any, source_str: str) -> bool:
        """Ingest a list or container dict; return True if any observations or failures were found."""
        found_any = False
        if isinstance(raw, list):
            for entry in raw:
                if is_canonical_observation(entry):
                    _register_observation(entry, source_str)
                    found_any = True
                elif is_processing_failure_record(entry):
                    _register_failure(entry, source_str)
                    found_any = True
            return found_any

        if isinstance(raw, dict):
            if is_canonical_observation(raw):
                _register_observation(raw, source_str)
                return True
            if is_processing_failure_record(raw):
                _register_failure(raw, source_str)
                return True

            # Aggregated containers: observations (list/dict), documents (dict/list), completed_pages (dict)
            for key in ("observations", "documents", "completed_pages"):
                container = raw.get(key)
                if isinstance(container, dict):
                    for entry in container.values():
                        if is_canonical_observation(entry):
                            _register_observation(entry, source_str)
                            found_any = True
                        elif is_processing_failure_record(entry):
                            _register_failure(entry, source_str)
                            found_any = True
                elif isinstance(container, list):
                    for entry in container:
                        if is_canonical_observation(entry):
                            _register_observation(entry, source_str)
                            found_any = True
                        elif is_processing_failure_record(entry):
                            _register_failure(entry, source_str)
                            found_any = True

            failed_map = raw.get("failed_pages")
            if isinstance(failed_map, dict):
                for entry in failed_map.values():
                    if is_processing_failure_record(entry):
                        _register_failure(entry, source_str)
                        found_any = True
            elif isinstance(failed_map, list):
                for entry in failed_map:
                    if is_processing_failure_record(entry):
                        _register_failure(entry, source_str)
                        found_any = True
            return found_any
        return False

    for inp in raw_inputs:
        if not inp.exists():
            raise FileNotFoundError(f"Input path not found: {inp}")

        if inp.is_file():
            result.source_files_scanned += 1
            try:
                raw = json.loads(inp.read_text(encoding="utf-8"))
            except Exception as exc:
                result.malformed_files.append({"file": str(inp), "error": str(exc)})
                continue
            if not _ingest_collection_payload(raw, str(inp)):
                result.excluded_files.append(
                    {"file": str(inp), "reason": "No canonical ObservationRecord entries found."}
                )
            continue

        # Directory mode: prioritize per-page observation result JSONs; exclude queues/ledgers/exports/manifests;
        # still harvest failed_pages metadata from checkpoints/inventories without duplicating completed observations.
        json_files = sorted(inp.glob("*.json"))
        metadata_files_for_failures: List[Path] = []
        result_files: List[Path] = []

        for jf in json_files:
            if _is_batch_metadata_filename(jf.name):
                lower = jf.name.lower()
                if (
                    lower == "batch_execution_inventory.json"
                    or lower == "derived_batch_failures.json"
                    or lower.startswith("batch_checkpoint_")
                ):
                    metadata_files_for_failures.append(jf)
                result.excluded_files.append(
                    {"file": str(jf), "reason": "Batch/workflow metadata or non-observation JSON excluded."}
                )
            else:
                result_files.append(jf)

        for rf in result_files:
            result.source_files_scanned += 1
            try:
                raw = json.loads(rf.read_text(encoding="utf-8"))
            except Exception as exc:
                result.malformed_files.append({"file": str(rf), "error": str(exc)})
                continue
            if is_canonical_observation(raw):
                _register_observation(raw, str(rf))
            elif is_processing_failure_record(raw):
                _register_failure(raw, str(rf))
            else:
                result.excluded_files.append(
                    {"file": str(rf), "reason": "JSON file is not a canonical ObservationRecord."}
                )

        # Harvest failed_pages from checkpoint/inventory files (and fallback to completed_pages only if no per-page files existed)
        had_dir_results = len(result_files) > 0
        for mf in metadata_files_for_failures:
            try:
                raw_meta = json.loads(mf.read_text(encoding="utf-8"))
            except Exception as exc:
                result.malformed_files.append({"file": str(mf), "error": str(exc)})
                continue
            if not isinstance(raw_meta, dict):
                continue
            if not had_dir_results:
                _ingest_collection_payload(raw_meta, str(mf))
            else:
                # Harvest only processing failures (completed records came from *_result.json)
                failed_map = raw_meta.get("failed_pages")
                if isinstance(failed_map, dict):
                    for entry in failed_map.values():
                        if is_processing_failure_record(entry):
                            _register_failure(entry, str(mf))
                elif isinstance(failed_map, list):
                    for entry in failed_map:
                        if is_processing_failure_record(entry):
                            _register_failure(entry, str(mf))
                docs_map = raw_meta.get("documents")
                if isinstance(docs_map, dict):
                    for entry in docs_map.values():
                        if is_processing_failure_record(entry):
                            _register_failure(entry, str(mf))

    # Drop any failure record whose sha256 succeeded in another imported batch directory!
    completed_shas = {
        str(obs.get("sha256") or (obs.get("provenance") or {}).get("sha256"))
        for obs in result.observations
        if obs.get("sha256") or (obs.get("provenance") or {}).get("sha256")
    }
    for fail in raw_failures.values():
        f_sha = str(fail.get("sha256") or "")
        if f_sha and f_sha in completed_shas:
            continue
        f_event = str(fail.get("event_id") or "unknown")
        if target_event is not None and f_event != "unknown" and f_event != target_event and not allow_mixed_events:
            continue
        result.failed_records.append(fail)

    result.event_ids_found = sorted(non_unknown_events)
    if len(non_unknown_events) > 1 and not allow_mixed_events:
        raise ValueError(
            f"Refusing to mix observations from multiple unrelated earthquake events: {result.event_ids_found}. "
            "Specify --event-id or pass inputs belonging to a single earthquake."
        )

    return result
