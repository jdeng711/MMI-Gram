"""
Batch Runner for MMI-Gram Multimodal Inference.

Orchestrates multi-observation analysis and checkpointed persistence with strict
engineering, provenance, and cost safeguards:
  - Compatibility-keyed checkpoint identity covering:
    (sha256, event_id, provider, model_id, thinking_level, scale_id, prompt_version,
     execution_mode, supplied observation context).
  - Historical records generated under previous estimators or incompatible settings are
    never reused merely because source bytes match.
  - Sole owner of live API retry loops: enforces budget reservations before EVERY
    individual attempt and charges conservatively for every actual attempt (including failures).
  - Strict isolation between live and dry-run checkpoint records.
  - Protects immutable historical research archive directories against accidental overwrites.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

REPO_ROOT = Path(__file__).resolve().parents[3] if len(Path(__file__).resolve().parents) > 3 else Path.cwd()

# Immutable historical research artifact directories that BatchRunner refuses to overwrite
PROTECTED_ARCHIVE_DIRS: Tuple[Path, ...] = (
    (REPO_ROOT / "data" / "events" / "us7000pn9s" / "full_dataset_results").resolve(),
    (REPO_ROOT / "data" / "events" / "us7000pn9s" / "live_pilot_results").resolve(),
    (REPO_ROOT / "data" / "events" / "us7000pn9s" / "sensitivity_p02").resolve(),
    (REPO_ROOT / "data" / "events" / "us7000pn9s" / "baseline_recon").resolve(),
    (REPO_ROOT / "data" / "events" / "us7000pn9s" / "presentation_corrected").resolve(),
    (REPO_ROOT / "presentation_assets" / "social_demo_live").resolve(),
    (REPO_ROOT / "data" / "runs" / "canonical_smoke_2026_12_02").resolve(),
)

# Official versioned pricing for Gemini 3.8 Flash (USD per 1M tokens)
# Standard paid-tier pricing through December 31, 2026:
# https://ai.google.dev/gemini-api/docs/pricing
# Billable generated output = candidates_token_count + thoughts_token_count
GEMINI_38_FLASH_PRICING: Dict[str, Any] = {
    "model": "gemini-3.8-flash",
    "version": "2026-11-pricing-standard-paid",
    "prompt_per_million": 0.75,
    "cached_prompt_per_million": 0.075,
    "candidates_per_million": 3.75,
    "thoughts_per_million": 3.75,
}

PERMANENT_EXCEPTIONS = (
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
    FileNotFoundError,
    PermissionError,
    NotImplementedError,
)


def is_batch_abort_error(exc: BaseException) -> bool:
    """
    Identify fatal account/billing/credential errors that will fail every subsequent
    paid request in a batch (e.g., depleted prepaid balance or invalid API key) so
    BatchRunner halts immediately rather than issuing doomed requests on remaining pages.
    """
    msg = str(exc).lower()
    abort_markers = (
        "402 ",
        "prepayment credits are depleted",
        "insufficient balance",
        "credit balance",
        "billing",
        "401 ",
        "unauthenticated",
        "api_key_invalid",
        "api key not valid",
    )
    return any(m in msg for m in abort_markers)


def is_transient_error(exc: Exception) -> bool:
    """
    Return True for transient network/timeout/quota/5xx errors or explicitly recoverable
    model output formatting/truncation errors (``ModelOutputParseError.recoverable``).
    Genuine permanent client/provider/auth errors return False.
    """
    if isinstance(exc, PERMANENT_EXCEPTIONS):
        return False
    recoverable_attr = getattr(exc, "recoverable", None)
    if isinstance(recoverable_attr, bool):
        return recoverable_attr
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    msg = str(exc).lower()
    permanent_markers = (
        "400 ",
        "401 ",
        "402 ",
        "403 ",
        "404 ",
        "invalid_argument",
        "permission_denied",
        "unauthenticated",
        "api_key_invalid",
        "api key not valid",
        "billing",
        "prepayment credits are depleted",
        "insufficient balance",
        "credit balance",
    )
    if any(m in msg for m in permanent_markers):
        return False
    cls_name = type(exc).__name__.lower()
    if any(tok in cls_name for tok in ("resourceexhausted", "toomanyrequests", "serviceunavailable", "deadlineexceeded", "timeout")):
        return True
    transient_markers = (
        "429",
        "resource_exhausted",
        "resource exhausted",
        "rate limit",
        "quota",
        "timeout",
        "timed out",
        "500",
        "502",
        "503",
        "504",
        "temporarily unavailable",
        "service unavailable",
        "connection reset",
        "connection aborted",
    )
    return any(m in msg for m in transient_markers)


def calculate_cost_usd(
    prompt_tokens: int,
    candidates_tokens: int,
    thoughts_tokens: int = 0,
    cached_tokens: int = 0,
    pricing: Optional[Dict[str, Any]] = None,
) -> float:
    """Calculate estimated API cost in USD using the provided pricing table."""
    p_info = pricing or GEMINI_38_FLASH_PRICING
    prompt_rate = float(p_info["prompt_per_million"])
    cached_rate = float(p_info.get("cached_prompt_per_million", 0.075))
    cand_rate = float(p_info.get("candidates_per_million", 3.75))
    thought_rate = float(p_info.get("thoughts_per_million", cand_rate))

    unpromoted_prompt = max(0, int(prompt_tokens) - int(cached_tokens))
    p_cost = (unpromoted_prompt / 1_000_000.0) * prompt_rate
    cached_cost = (max(0, int(cached_tokens)) / 1_000_000.0) * cached_rate
    cand_cost = (max(0, int(candidates_tokens)) / 1_000_000.0) * cand_rate
    thought_cost = (max(0, int(thoughts_tokens)) / 1_000_000.0) * thought_rate
    return round(p_cost + cached_cost + cand_cost + thought_cost, 6)


def _assert_not_protected_archive(target: Path, label: str) -> None:
    resolved = target.resolve()
    for protected in PROTECTED_ARCHIVE_DIRS:
        if resolved == protected or protected in resolved.parents:
            raise PermissionError(
                f"Refusing to write {label} inside protected historical archive directory: {resolved}"
            )


def _context_fingerprint(context: Optional[Dict[str, Any]]) -> str:
    if not context:
        return "no_context"
    relevant = {
        k: context.get(k)
        for k in (
            "caption",
            "source_url",
            "source_attribution",
            "reported_timestamp",
            "published_timestamp",
            "source_platform",
            "source_record_id",
            "source_language",
            "location_text",
            "license_or_terms",
            "user_latitude",
            "user_longitude",
        )
        if context.get(k) is not None
    }
    if not relevant:
        return "no_context"
    canonical = json.dumps(relevant, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def build_item_key(
    sha256: str,
    model_id: str,
    dry_run: bool,
    *,
    event_id: str = "unknown",
    provider: str = "ai_studio",
    thinking_level: Optional[str] = "HIGH",
    scale_id: str = "usgs_10level_v1",
    prompt_version: str = "canonical_v1.1",
    context: Optional[Dict[str, Any]] = None,
) -> str:
    """
    Build a deterministic compatibility-scoped checkpoint key covering input bytes,
    event context, provider/model/thinking config, reference scale, prompt version,
    execution mode, and supplied observation context.
    """
    mode = "dryrun" if dry_run else "live"
    compat_payload = {
        "sha256": str(sha256),
        "event_id": str(event_id or "unknown"),
        "provider": str(provider or "ai_studio").lower(),
        "model_id": str(model_id),
        "thinking_level": str(thinking_level or "").upper(),
        "scale_id": str(scale_id),
        "prompt_version": str(prompt_version),
        "mode": mode,
        "context_fp": _context_fingerprint(context),
    }
    compat_hash = hashlib.sha256(
        json.dumps(compat_payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()[:16]
    return f"{sha256[:16]}:{compat_hash}:{mode}"


@dataclass
class TokenAccounting:
    api_calls: int = 0
    failed_calls: int = 0
    prompt_tokens: int = 0
    candidates_tokens: int = 0
    thoughts_tokens: int = 0
    cached_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    failed_request_cost_usd: float = 0.0

    def add(
        self,
        calls: int,
        prompt: int,
        candidates: int,
        thoughts: int = 0,
        cached: int = 0,
        pricing: Optional[Dict[str, Any]] = None,
    ) -> float:
        self.api_calls += int(calls)
        self.prompt_tokens += int(prompt)
        self.candidates_tokens += int(candidates)
        self.thoughts_tokens += int(thoughts)
        self.cached_tokens += int(cached)
        self.total_tokens += int(prompt) + int(candidates) + int(thoughts)
        delta_cost = calculate_cost_usd(
            prompt_tokens=prompt,
            candidates_tokens=candidates,
            thoughts_tokens=thoughts,
            cached_tokens=cached,
            pricing=pricing,
        )
        self.estimated_cost_usd = round(self.estimated_cost_usd + delta_cost, 6)
        return delta_cost

    def add_failed_attempt(
        self,
        estimated_cost_usd: float,
        prompt: int = 0,
        candidates: int = 0,
        thoughts: int = 0,
        cached: int = 0,
        pricing: Optional[Dict[str, Any]] = None,
    ) -> float:
        """Conservatively charge a failed live request against the run budget."""
        self.api_calls += 1
        self.failed_calls += 1
        token_charge = 0.0
        if prompt or candidates or thoughts:
            self.prompt_tokens += int(prompt)
            self.candidates_tokens += int(candidates)
            self.thoughts_tokens += int(thoughts)
            self.cached_tokens += int(cached)
            self.total_tokens += int(prompt) + int(candidates) + int(thoughts)
            token_charge = calculate_cost_usd(
                prompt_tokens=prompt,
                candidates_tokens=candidates,
                thoughts_tokens=thoughts,
                cached_tokens=cached,
                pricing=pricing,
            )
        charge = round(max(token_charge, max(0.0, float(estimated_cost_usd))), 6)
        self.failed_request_cost_usd = round(self.failed_request_cost_usd + charge, 6)
        self.estimated_cost_usd = round(self.estimated_cost_usd + charge, 6)
        return charge


@dataclass
class BatchRunnerConfig:
    run_mode: str = "pilot"
    event_id: str = "unknown"
    provider: str = "ai_studio"
    model_id: str = "gemini-3.8-flash"
    thinking_level: str = "HIGH"
    scale_id: str = "usgs_10level_v1"
    prompt_version: str = "canonical_v1.1"
    budget_limit_usd: float = 3.00
    budget_safety_buffer_usd: float = 0.50
    request_reservation_usd: float = 0.08
    failed_request_cost_usd: float = 0.01
    batch_pace_seconds: float = 2.0
    max_retries: int = 3
    backoff_factor: float = 2.0
    checkpoint_path: Optional[Path] = None
    output_dir: Path = Path("data/runs/default_batch")
    pricing: Dict[str, Any] = field(default_factory=lambda: dict(GEMINI_38_FLASH_PRICING))


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class BatchRunner:
    """
    Checkpointed batch inference coordinator with full compatibility identity,
    strict dry/live isolation, consolidated retry ownership, and immutable archive protection.
    """

    def __init__(
        self,
        config: Optional[BatchRunnerConfig] = None,
        dry_run: bool = False,
    ):
        self.config = config or BatchRunnerConfig()
        self.dry_run = bool(dry_run)
        self.mode_label = "dryrun" if self.dry_run else "live"
        self.accounting = TokenAccounting()
        self.completed_pages: Dict[str, Dict[str, Any]] = {}
        self.failed_pages: Dict[str, Dict[str, Any]] = {}
        self.skipped_pages: Dict[str, Dict[str, Any]] = {}

        self.config.output_dir = Path(self.config.output_dir)
        _assert_not_protected_archive(self.config.output_dir, "output_dir")

        if self.config.checkpoint_path is None:
            self.checkpoint_path = (
                self.config.output_dir / f"batch_checkpoint_{self.config.run_mode}_{self.mode_label}.json"
            )
        else:
            self.checkpoint_path = Path(self.config.checkpoint_path)
            _assert_not_protected_archive(self.checkpoint_path, "checkpoint_path")

        self.config.output_dir.mkdir(parents=True, exist_ok=True)
        self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        self._load_checkpoint()

    def _is_valid_cached_record(self, rec: Any) -> bool:
        """Ensure cached record matches active execution mode and compatibility config."""
        if not isinstance(rec, dict):
            return False
        rec_is_dry = bool(rec.get("dry_run", False)) or rec.get("status") == "SIMULATED_SUCCESS"
        if not self.dry_run and rec_is_dry:
            return False
        if self.dry_run and not rec_is_dry:
            return False

        compat = rec.get("cache_compatibility")
        if isinstance(compat, dict):
            if compat.get("event_id") != self.config.event_id:
                return False
            if compat.get("provider") != self.config.provider.lower():
                return False
            if compat.get("model_id") != self.config.model_id:
                return False
            if compat.get("thinking_level") != (self.config.thinking_level or "").upper():
                return False
            if compat.get("scale_id") != self.config.scale_id:
                return False
            if compat.get("prompt_version") != self.config.prompt_version:
                return False
        return True

    def _load_checkpoint(self) -> None:
        if not self.checkpoint_path.exists():
            return
        try:
            data = json.loads(self.checkpoint_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Corrupt batch checkpoint JSON at '{self.checkpoint_path}': {exc}") from exc

        if not isinstance(data, dict):
            raise ValueError(f"Invalid batch checkpoint format at '{self.checkpoint_path}'.")

        ckpt_dry = data.get("dry_run")
        if ckpt_dry is not None and bool(ckpt_dry) != self.dry_run:
            return

        raw_completed = data.get("completed_pages", {})
        self.completed_pages = {
            k: v for k, v in raw_completed.items() if self._is_valid_cached_record(v)
        }
        raw_failed = data.get("failed_pages", {})
        self.failed_pages = {
            k: v for k, v in raw_failed.items() if k not in self.completed_pages
        }
        self.skipped_pages = dict(data.get("skipped_pages", {}))

        acc_data = data.get("token_accounting", {})
        self.accounting.api_calls = int(acc_data.get("api_calls", 0))
        self.accounting.failed_calls = int(acc_data.get("failed_calls", 0))
        self.accounting.prompt_tokens = int(acc_data.get("prompt_tokens", 0))
        self.accounting.candidates_tokens = int(acc_data.get("candidates_tokens", 0))
        self.accounting.thoughts_tokens = int(acc_data.get("thoughts_tokens", 0))
        self.accounting.cached_tokens = int(acc_data.get("cached_tokens", 0))
        self.accounting.total_tokens = int(acc_data.get("total_tokens", 0))
        self.accounting.estimated_cost_usd = float(acc_data.get("estimated_cost_usd", 0.0))
        self.accounting.failed_request_cost_usd = float(acc_data.get("failed_request_cost_usd", 0.0))

    def _save_checkpoint(self) -> None:
        data = {
            "checkpoint_updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "dry_run": self.dry_run,
            "execution_mode": self.mode_label,
            "event_id": self.config.event_id,
            "provider": self.config.provider,
            "model_id": self.config.model_id,
            "thinking_level": self.config.thinking_level,
            "scale_id": self.config.scale_id,
            "prompt_version": self.config.prompt_version,
            "run_mode": self.config.run_mode,
            "budget_limit_usd": self.config.budget_limit_usd,
            "pricing": self.config.pricing,
            "token_accounting": asdict(self.accounting),
            "completed_count": len(self.completed_pages),
            "failed_count": len(self.failed_pages),
            "skipped_count": len(self.skipped_pages),
            "completed_pages": self.completed_pages,
            "failed_pages": self.failed_pages,
            "skipped_pages": self.skipped_pages,
        }
        fd, tmp_name = tempfile.mkstemp(
            dir=str(self.checkpoint_path.parent),
            prefix=f".{self.checkpoint_path.name}.",
            suffix=".tmp",
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.checkpoint_path)
        except Exception:
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass
            raise

    def item_key_for_path(
        self,
        path: Union[str, Path],
        context: Optional[Dict[str, Any]] = None,
    ) -> Tuple[str, str]:
        p = Path(path)
        sha256 = _file_sha256(p)
        key = build_item_key(
            sha256=sha256,
            model_id=self.config.model_id,
            dry_run=self.dry_run,
            event_id=self.config.event_id,
            provider=self.config.provider,
            thinking_level=self.config.thinking_level,
            scale_id=self.config.scale_id,
            prompt_version=self.config.prompt_version,
            context=context,
        )
        return key, sha256

    def is_page_completed(
        self,
        key_or_path: Union[str, Path],
        context: Optional[Dict[str, Any]] = None,
    ) -> bool:
        """Check whether an input completed under the active compatibility configuration."""
        if isinstance(key_or_path, Path) and key_or_path.exists():
            key, _ = self.item_key_for_path(key_or_path, context=context)
            return key in self.completed_pages and self._is_valid_cached_record(self.completed_pages[key])
        key_str = str(key_or_path)
        if key_str in self.completed_pages:
            return self._is_valid_cached_record(self.completed_pages[key_str])
        return False

    def seed_completed_records(
        self,
        records: List[Dict[str, Any]],
        context_by_sha256: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> int:
        """
        Validate and import prior live records into the checkpoint.
        Rejects historical/legacy outputs missing matching prompt_version, scale_id,
        event_id, provider, model_id, thinking_level, or live execution_mode.
        """
        seeded = 0
        for rec in records:
            if not isinstance(rec, dict):
                raise ValueError("Seeded record must be a dict.")
            if not self._is_valid_cached_record(rec):
                raise ValueError("Refusing to seed record with mismatched execution mode or compatibility.")

            prov = rec.get("provenance") if isinstance(rec.get("provenance"), dict) else {}
            sha256 = rec.get("sha256") or prov.get("sha256")
            if not sha256 or len(str(sha256)) < 16:
                raise ValueError(f"Seeded record missing valid sha256: {rec.get('file_name')}")

            rec_prompt_ver = prov.get("prompt_version") or rec.get("prompt_version")
            if rec_prompt_ver != self.config.prompt_version:
                raise ValueError(
                    f"Refusing to seed incompatible/historical record: prompt_version={rec_prompt_ver!r} "
                    f"!= {self.config.prompt_version!r}."
                )
            rec_event = rec.get("event_id") or prov.get("event_id")
            if rec_event != self.config.event_id:
                raise ValueError(
                    f"Refusing to seed record for different event_id: {rec_event!r} != {self.config.event_id!r}."
                )
            rec_provider = (prov.get("provider") or rec.get("provider") or "").lower()
            if rec_provider != self.config.provider.lower():
                raise ValueError(
                    f"Refusing to seed record for different provider: {rec_provider!r} != {self.config.provider!r}."
                )
            rec_model = rec.get("model_identifier") or prov.get("model_identifier")
            if rec_model != self.config.model_id:
                raise ValueError(
                    f"Refusing to seed record for different model: {rec_model!r} != {self.config.model_id!r}."
                )
            rec_thinking = (prov.get("thinking_level") or rec.get("thinking_level") or "").upper()
            if rec_thinking != (self.config.thinking_level or "").upper():
                raise ValueError(
                    f"Refusing to seed record for different thinking_level: {rec_thinking!r} != {self.config.thinking_level!r}."
                )
            rec_scale = prov.get("scale_id") or rec.get("scale_id")
            if rec_scale != self.config.scale_id:
                raise ValueError(
                    f"Refusing to seed record for different scale_id: {rec_scale!r} != {self.config.scale_id!r}."
                )

            ctx = (context_by_sha256 or {}).get(str(sha256))
            key = build_item_key(
                sha256=str(sha256),
                model_id=self.config.model_id,
                dry_run=self.dry_run,
                event_id=self.config.event_id,
                provider=self.config.provider,
                thinking_level=self.config.thinking_level,
                scale_id=self.config.scale_id,
                prompt_version=self.config.prompt_version,
                context=ctx,
            )
            self.completed_pages[key] = rec
            self.failed_pages.pop(key, None)
            seeded += 1
        if seeded:
            self._save_checkpoint()
        return seeded

    def check_budget_ok(self, estimated_next_call_usd: Optional[float] = None) -> bool:
        """Verify remaining budget is sufficient for the next individual request."""
        reservation = (
            float(estimated_next_call_usd)
            if estimated_next_call_usd is not None
            else self.config.request_reservation_usd
        )
        remaining = self.config.budget_limit_usd - self.accounting.estimated_cost_usd
        return remaining >= (self.config.budget_safety_buffer_usd + reservation)

    def _invoke_pipeline(self, pipeline: Any, path: Path, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        kwargs = {k: v for k, v in (context or {}).items() if v is not None}
        if hasattr(pipeline, "process"):
            res = pipeline.process(path, **kwargs) if kwargs else pipeline.process(path)
            return res.to_dict() if hasattr(res, "to_dict") else res
        if hasattr(pipeline, "process_pdf"):
            return pipeline.process_pdf(path)
        raise AttributeError("Pipeline must implement 'process(path)' or 'process_pdf(path)'.")

    def _compatibility_stamp(self, context: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return {
            "event_id": self.config.event_id,
            "provider": self.config.provider.lower(),
            "model_id": self.config.model_id,
            "thinking_level": (self.config.thinking_level or "").upper(),
            "scale_id": self.config.scale_id,
            "prompt_version": self.config.prompt_version,
            "context_fp": _context_fingerprint(context),
        }

    def process_batch(
        self,
        file_paths: List[Path],
        pipeline_factory: Any,
        context_by_path: Optional[Dict[Path, Dict[str, Any]]] = None,
        retry_failed_only: bool = False,
    ) -> Dict[str, Any]:
        """Execute checkpointed batch processing over the provided input paths."""
        results: Dict[str, Any] = {}
        if retry_failed_only:
            filtered_paths: List[Path] = []
            for raw_path in file_paths:
                p = Path(raw_path)
                ctx = (context_by_path or {}).get(p) or (context_by_path or {}).get(raw_path)
                k, _sha = self.item_key_for_path(p, context=ctx)
                if k in self.failed_pages and not self.is_page_completed(k):
                    filtered_paths.append(p)
                elif self.is_page_completed(k):
                    results[k] = self.completed_pages[k]
            file_paths = filtered_paths
        total_target = len(file_paths)

        print("\n" + "=" * 80)
        print(f"MMI-Gram Batch Runner: {'[DRY RUN SIMULATION]' if self.dry_run else '[LIVE INFERENCE EXECUTION]'}")
        print(f"Run Mode:          {self.config.run_mode.upper()}")
        print(f"Event / Provider:  {self.config.event_id} / {self.config.provider}")
        print(f"Model / Thinking:  {self.config.model_id} / {self.config.thinking_level}")
        print(f"Scale / Prompt:    {self.config.scale_id} / {self.config.prompt_version}")
        print(f"Total Inputs:      {total_target}")
        print(f"Budget Limit:      ${self.config.budget_limit_usd:.2f} USD")
        print(f"Spent So Far:      ${self.accounting.estimated_cost_usd:.4f} USD")
        print(f"Output Directory:  {self.config.output_dir}")
        print(f"Checkpoint File:   {self.checkpoint_path}")
        print("=" * 80 + "\n")

        pipeline = None
        if not self.dry_run:
            pipeline = pipeline_factory()
            if hasattr(pipeline, "duplicate_tracker") and hasattr(
                pipeline.duplicate_tracker, "calibrate_batch_templates"
            ):
                pipeline.duplicate_tracker.calibrate_batch_templates(file_paths)

        budget_exhausted = False
        batch_aborted_reason: Optional[str] = None

        for idx, raw_path in enumerate(file_paths, 1):
            path = Path(raw_path)
            file_name = path.name
            ctx = (context_by_path or {}).get(path) or (context_by_path or {}).get(raw_path)
            item_key, sha256 = self.item_key_for_path(path, context=ctx)
            out_page_path = self.config.output_dir / f"{path.stem}_{item_key.split(':')[1]}_result.json"

            print(f"[{idx}/{total_target}] Processing: {file_name} ({item_key[:24]}) ...", end=" ", flush=True)

            # 1. Compatibility-scoped Idempotency Check
            if self.is_page_completed(item_key):
                cached_res = self.completed_pages[item_key]
                if not out_page_path.exists():
                    out_page_path.write_text(json.dumps(cached_res, indent=2), encoding="utf-8")
                print("[CACHED / RESUMED]")
                results[item_key] = cached_res
                continue

            # 2. Dry-Run Simulation Mode (Zero API calls, Zero Network)
            if self.dry_run:
                size_bytes = path.stat().st_size
                sim_prompt_tokens = 2400
                sim_output_tokens = 450
                sim_thought_tokens = 250
                sim_cost = calculate_cost_usd(
                    prompt_tokens=sim_prompt_tokens,
                    candidates_tokens=sim_output_tokens,
                    thoughts_tokens=sim_thought_tokens,
                    cached_tokens=0,
                    pricing=self.config.pricing,
                )
                sim_result = {
                    "item_key": item_key,
                    "file_name": file_name,
                    "file_path": str(path),
                    "file_size_bytes": size_bytes,
                    "sha256": sha256,
                    "event_id": self.config.event_id,
                    "model_identifier": self.config.model_id,
                    "cache_compatibility": self._compatibility_stamp(ctx),
                    "status": "SIMULATED_SUCCESS",
                    "dry_run": True,
                    "simulated_token_usage": {
                        "prompt_tokens": sim_prompt_tokens,
                        "candidates_tokens": sim_output_tokens,
                        "thoughts_tokens": sim_thought_tokens,
                        "total_tokens": sim_prompt_tokens + sim_output_tokens + sim_thought_tokens,
                    },
                    "estimated_cost_usd": sim_cost,
                }
                self.accounting.add(
                    calls=1,
                    prompt=sim_prompt_tokens,
                    candidates=sim_output_tokens,
                    thoughts=sim_thought_tokens,
                    cached=0,
                    pricing=self.config.pricing,
                )
                self.completed_pages[item_key] = sim_result
                self.failed_pages.pop(item_key, None)
                results[item_key] = sim_result
                print(f"[DRY-RUN OK] Size: {size_bytes} B, Sim Cost: ${sim_cost:.5f}")
                self._save_checkpoint()
                continue

            # 3. Live Execution (sole retry owner; per-attempt budget check & accounting)
            attempt = 0
            page_success = False
            last_err = ""

            while attempt <= self.config.max_retries and not page_success:
                if not self.check_budget_ok():
                    print(
                        f"\n[BUDGET LIMIT REACHED] Stopping safely before attempt {attempt + 1}. "
                        f"Spent ${self.accounting.estimated_cost_usd:.4f} USD against limit "
                        f"${self.config.budget_limit_usd:.2f} USD."
                    )
                    budget_exhausted = True
                    break

                try:
                    try:
                        from ..inference.gemini_provider import reset_session_telemetry

                        reset_session_telemetry()
                    except ImportError:
                        pass

                    res = self._invoke_pipeline(pipeline, path, context=ctx)
                    if not isinstance(res, dict):
                        raise TypeError(f"Expected dict result from pipeline, got {type(res).__name__}")

                    prov = res.get("provenance", {}) if isinstance(res.get("provenance"), dict) else {}
                    tokens = prov.get("token_usage") or res.get("token_usage") or {}
                    calls = int(tokens.get("calls", 1))
                    p_tok = int(tokens.get("prompt_tokens", 0))
                    c_tok = int(tokens.get("candidates_tokens", 0))
                    t_tok = int(tokens.get("thoughts_tokens", 0))
                    cached_tok = int(tokens.get("cached_tokens", 0))

                    self.accounting.add(
                        calls=calls,
                        prompt=p_tok,
                        candidates=c_tok,
                        thoughts=t_tok,
                        cached=cached_tok,
                        pricing=self.config.pricing,
                    )

                    res["item_key"] = item_key
                    res["sha256"] = sha256
                    res["file_name"] = file_name
                    res["event_id"] = res.get("event_id") or self.config.event_id
                    res["dry_run"] = False
                    res.setdefault("model_identifier", self.config.model_id)
                    res["cache_compatibility"] = self._compatibility_stamp(ctx)
                    res["result_file"] = str(out_page_path)

                    out_page_path.write_text(json.dumps(res, indent=2), encoding="utf-8")

                    self.completed_pages[item_key] = res
                    self.failed_pages.pop(item_key, None)
                    results[item_key] = res
                    page_success = True

                    status = res.get("status") or res.get("pipeline_status", "COMPLETED")
                    print(f"[{status}] | Cost So Far: ${self.accounting.estimated_cost_usd:.4f}")
                    self._save_checkpoint()

                    if self.config.batch_pace_seconds > 0 and idx < total_target:
                        time.sleep(self.config.batch_pace_seconds)

                except Exception as exc:
                    last_err = str(exc)
                    attempt += 1

                    failed_tokens = {}
                    try:
                        from ..inference.gemini_provider import get_session_telemetry

                        failed_tokens = get_session_telemetry() or {}
                    except ImportError:
                        pass

                    self.accounting.add_failed_attempt(
                        estimated_cost_usd=self.config.failed_request_cost_usd,
                        prompt=int(failed_tokens.get("prompt_tokens", 0)),
                        candidates=int(failed_tokens.get("candidates_tokens", 0)),
                        thoughts=int(failed_tokens.get("thoughts_tokens", 0)),
                        cached=int(failed_tokens.get("cached_tokens", 0)),
                        pricing=self.config.pricing,
                    )

                    transient = is_transient_error(exc)
                    abort_batch = is_batch_abort_error(exc)
                    if transient and not abort_batch and attempt <= self.config.max_retries:
                        delay = self.config.backoff_factor ** attempt
                        print(f"[RETRY {attempt}/{self.config.max_retries} in {delay:.1f}s] Transient error: {exc}")
                        self._save_checkpoint()
                        if delay > 0:
                            time.sleep(delay)
                    else:
                        reason = (
                            "account/billing/auth abort (stopping batch)"
                            if abort_batch
                            else ("permanent error (not retried)" if not transient else f"exhausted {self.config.max_retries} retries")
                        )
                        print(f"[FAILED: {reason}] Error: {exc}")
                        fail_record = {
                            "record_type": "PROCESSING_FAILURE",
                            "item_key": item_key,
                            "sha256": sha256,
                            "file_name": file_name,
                            "file_path": str(path),
                            "event_id": self.config.event_id,
                            "error": last_err,
                            "error_type": type(exc).__name__,
                            "reason_code": "ACCOUNT_OR_BILLING_ABORT" if abort_batch else getattr(exc, "reason_code", None),
                            "finish_reason": getattr(exc, "finish_reason", None),
                            "block_reason": getattr(exc, "block_reason", None),
                            "raw_response_excerpt": getattr(exc, "raw_response_excerpt", None),
                            "token_usage": {
                                "prompt_tokens": int(failed_tokens.get("prompt_tokens", 0)),
                                "candidates_tokens": int(failed_tokens.get("candidates_tokens", 0)),
                                "thoughts_tokens": int(failed_tokens.get("thoughts_tokens", 0)),
                                "cached_tokens": int(failed_tokens.get("cached_tokens", 0)),
                                "total_tokens": int(failed_tokens.get("total_tokens", 0)),
                                "estimated_cost_usd": float(failed_tokens.get("estimated_cost_usd", 0.0)),
                            },
                            "transient": transient,
                            "attempts": attempt,
                            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        }
                        self.failed_pages[item_key] = fail_record
                        results[item_key] = fail_record
                        self._save_checkpoint()
                        if abort_batch:
                            batch_aborted_reason = last_err
                            print(
                                "\n[BATCH ABORTED] Halting remaining paid requests due to "
                                "account/billing/prepaid-credit or authentication error. "
                                "Unprocessed pages were left untouched so you can resume safely later."
                            )
                        break

            if budget_exhausted or batch_aborted_reason is not None:
                self._save_checkpoint()
                break

        return self._write_inventory(results)

    def _write_inventory(self, results: Dict[str, Any]) -> Dict[str, Any]:
        inventory_path = self.config.output_dir / "batch_execution_inventory.json"
        inventory = {
            "execution_metadata": {
                "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                "run_mode": self.config.run_mode,
                "execution_mode": self.mode_label,
                "event_id": self.config.event_id,
                "provider": self.config.provider,
                "model_id": self.config.model_id,
                "thinking_level": self.config.thinking_level,
                "scale_id": self.config.scale_id,
                "prompt_version": self.config.prompt_version,
                "dry_run": self.dry_run,
                "budget_limit_usd": self.config.budget_limit_usd,
                "total_documents_targeted": len(results),
                "total_completed": len(self.completed_pages),
                "total_failed": len(self.failed_pages),
                "token_accounting": asdict(self.accounting),
                "pricing": self.config.pricing,
            },
            "documents": results,
        }
        inventory_path.write_text(json.dumps(inventory, indent=2), encoding="utf-8")
        print(f"\n[Done] Saved final batch inventory to: {inventory_path}")
        return inventory
