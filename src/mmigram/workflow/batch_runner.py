"""
Batch Runner for MMI-Gram Multimodal Inference.

Orchestrates multi-observation ingestion, analysis, and checkpointed persistence with
strict engineering and cost safeguards:
  - Content-addressed checkpoint identity keyed by (sha256, model_id, execution_mode).
  - Strict isolation between live and dry-run checkpoint records (live runs never reuse
    SIMULATED_SUCCESS entries).
  - Custom pricing honored end-to-end across live, dry-run, and failed-request accounting.
  - Failed live attempts are charged conservatively and budget is checked before EVERY
    individual request attempt (not only once per document).
  - Only transient network/rate-limit/5xx errors are retried; permanent input/code errors
    fail immediately.
  - Stale failure entries are cleared automatically when an item subsequently succeeds.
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

# Exceptions that are strictly permanent and must never be retried
PERMANENT_EXCEPTIONS = (
    ValueError,
    TypeError,
    KeyError,
    AttributeError,
    FileNotFoundError,
    PermissionError,
    NotImplementedError,
)


def is_transient_error(exc: Exception) -> bool:
    """Return True only for transient network, timeout, quota/429, or 5xx errors."""
    if isinstance(exc, PERMANENT_EXCEPTIONS):
        return False
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    cls_name = type(exc).__name__.lower()
    if any(tok in cls_name for tok in ("resourceexhausted", "toomanyrequests", "serviceunavailable", "deadlineexceeded", "timeout")):
        return True
    msg = str(exc).lower()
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
    """
    Calculate estimated API cost in USD using the provided pricing table (or default
    Gemini 3.8 Flash paid-tier pricing).
    """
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
        if prompt or candidates or thoughts:
            self.prompt_tokens += int(prompt)
            self.candidates_tokens += int(candidates)
            self.thoughts_tokens += int(thoughts)
            self.cached_tokens += int(cached)
            self.total_tokens += int(prompt) + int(candidates) + int(thoughts)
            charge = calculate_cost_usd(
                prompt_tokens=prompt,
                candidates_tokens=candidates,
                thoughts_tokens=thoughts,
                cached_tokens=cached,
                pricing=pricing,
            )
        else:
            charge = round(max(0.0, float(estimated_cost_usd)), 6)
        self.failed_request_cost_usd = round(self.failed_request_cost_usd + charge, 6)
        self.estimated_cost_usd = round(self.estimated_cost_usd + charge, 6)
        return charge


@dataclass
class BatchRunnerConfig:
    run_mode: str = "pilot"
    model_id: str = "gemini-3.8-flash"
    budget_limit_usd: float = 3.00
    budget_safety_buffer_usd: float = 0.50
    request_reservation_usd: float = 0.08
    failed_request_cost_usd: float = 0.01  # Conservative charge when a failed live attempt lacks usage metadata
    batch_pace_seconds: float = 2.0
    max_retries: int = 3
    backoff_factor: float = 2.0
    checkpoint_path: Optional[Path] = None
    output_dir: Path = Path("data/events/us7000pn9s/live_pilot_results")
    pricing: Dict[str, Any] = field(default_factory=lambda: dict(GEMINI_38_FLASH_PRICING))


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_item_key(sha256: str, model_id: str, dry_run: bool) -> str:
    mode = "dryrun" if dry_run else "live"
    return f"{sha256}:{model_id}:{mode}"


class BatchRunner:
    """
    Checkpointed batch inference coordinator with content-based identity, strict dry/live
    mode isolation, custom pricing enforcement, and conservative per-request budget guards.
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
        self.config.output_dir.mkdir(parents=True, exist_ok=True)

        if self.config.checkpoint_path is None:
            self.checkpoint_path = (
                self.config.output_dir / f"batch_checkpoint_{self.config.run_mode}_{self.mode_label}.json"
            )
        else:
            self.checkpoint_path = Path(self.config.checkpoint_path)

        self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        self._load_checkpoint()

    def _is_valid_cached_record(self, rec: Any) -> bool:
        """Ensure dry-run/simulated records can never be loaded or reused in live mode."""
        if not isinstance(rec, dict):
            return False
        rec_is_dry = bool(rec.get("dry_run", False)) or rec.get("status") == "SIMULATED_SUCCESS"
        if not self.dry_run and rec_is_dry:
            return False
        if self.dry_run and not rec_is_dry:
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
        # Never inherit dry-run checkpoint state into a live run (or vice versa)
        if ckpt_dry is not None and bool(ckpt_dry) != self.dry_run:
            return

        raw_completed = data.get("completed_pages", {})
        self.completed_pages = {
            k: v for k, v in raw_completed.items() if self._is_valid_cached_record(v)
        }
        raw_failed = data.get("failed_pages", {})
        # Remove any stale failure whose key is already completed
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
            "model_id": self.config.model_id,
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

    def item_key_for_path(self, path: Union[str, Path]) -> Tuple[str, str]:
        p = Path(path)
        sha256 = _file_sha256(p)
        return build_item_key(sha256, self.config.model_id, self.dry_run), sha256

    def is_page_completed(self, key_or_path: Union[str, Path]) -> bool:
        """Check whether an input (by Path or explicit checkpoint key) completed in the active mode."""
        if isinstance(key_or_path, Path) and key_or_path.exists():
            key, _ = self.item_key_for_path(key_or_path)
            return key in self.completed_pages and self._is_valid_cached_record(self.completed_pages[key])
        key_str = str(key_or_path)
        if key_str in self.completed_pages:
            return self._is_valid_cached_record(self.completed_pages[key_str])
        return False

    def seed_completed_records(self, records: List[Dict[str, Any]]) -> int:
        """
        Validate and import prior live records (e.g., from a pilot run) into the checkpoint.
        Every record is individually checked for sha256, matching model_id, and live execution mode.
        """
        seeded = 0
        for rec in records:
            if not isinstance(rec, dict):
                raise ValueError("Seeded record must be a dict.")
            if not self._is_valid_cached_record(rec):
                raise ValueError("Refusing to seed record with mismatched dry_run/live execution mode.")
            sha256 = (
                rec.get("sha256")
                or (rec.get("provenance") or {}).get("sha256")
                or (rec.get("document_extraction") or {}).get("sha256_hash")
            )
            if not sha256 or len(str(sha256)) < 16:
                raise ValueError(f"Seeded record missing valid sha256: {rec.get('file_name')}")
            rec_model = rec.get("model_identifier") or (rec.get("provenance") or {}).get("model_identifier")
            if rec_model and rec_model != self.config.model_id:
                raise ValueError(
                    f"Seeded record model '{rec_model}' does not match configured model '{self.config.model_id}'."
                )
            key = build_item_key(str(sha256), self.config.model_id, self.dry_run)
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

    def _invoke_pipeline(self, pipeline: Any, path: Path) -> Dict[str, Any]:
        if hasattr(pipeline, "process"):
            res = pipeline.process(path)
            return res.to_dict() if hasattr(res, "to_dict") else res
        if hasattr(pipeline, "process_pdf"):
            return pipeline.process_pdf(path)
        raise AttributeError("Pipeline must implement 'process(path)' or 'process_pdf(path)'.")

    def process_batch(
        self,
        file_paths: List[Path],
        pipeline_factory: Any,
    ) -> Dict[str, Any]:
        """Execute checkpointed batch processing over the provided input paths."""
        results: Dict[str, Any] = {}
        total_target = len(file_paths)

        print("\n" + "=" * 80)
        print(f"MMI-Gram Batch Runner: {'[DRY RUN SIMULATION]' if self.dry_run else '[LIVE INFERENCE EXECUTION]'}")
        print(f"Run Mode:          {self.config.run_mode.upper()}")
        print(f"Model ID:          {self.config.model_id}")
        print(f"Total Inputs:      {total_target}")
        print(f"Budget Limit:      ${self.config.budget_limit_usd:.2f} USD")
        print(f"Spent So Far:      ${self.accounting.estimated_cost_usd:.4f} USD")
        print(f"Output Directory:  {self.config.output_dir}")
        print(f"Checkpoint File:   {self.checkpoint_path}")
        print("=" * 80 + "\n")

        pipeline = None
        if not self.dry_run:
            pipeline = pipeline_factory()

        budget_exhausted = False

        for idx, raw_path in enumerate(file_paths, 1):
            path = Path(raw_path)
            file_name = path.name
            item_key, sha256 = self.item_key_for_path(path)
            out_page_path = self.config.output_dir / f"{path.stem}_{sha256[:12]}_result.json"

            print(f"[{idx}/{total_target}] Processing: {file_name} ({sha256[:12]}) ...", end=" ", flush=True)

            # 1. Content-addressed Idempotency Check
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
                    "model_identifier": self.config.model_id,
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

            # 3. Live Execution with Per-Attempt Budget Check & Transient-Only Retries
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

                    res = self._invoke_pipeline(pipeline, path)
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
                    res["dry_run"] = False
                    res.setdefault("model_identifier", self.config.model_id)
                    res["result_file"] = str(out_page_path)

                    out_page_path.write_text(json.dumps(res, indent=2), encoding="utf-8")

                    self.completed_pages[item_key] = res
                    # Clear any stale prior failure record on success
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

                    # Account conservatively for the failed live request attempt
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
                    if transient and attempt <= self.config.max_retries:
                        delay = self.config.backoff_factor ** attempt
                        print(f"[RETRY {attempt}/{self.config.max_retries} in {delay:.1f}s] Transient error: {exc}")
                        self._save_checkpoint()
                        if delay > 0:
                            time.sleep(delay)
                    else:
                        reason = "permanent error (not retried)" if not transient else f"exhausted {self.config.max_retries} retries"
                        print(f"[FAILED: {reason}] Error: {exc}")
                        fail_record = {
                            "item_key": item_key,
                            "sha256": sha256,
                            "file_name": file_name,
                            "file_path": str(path),
                            "error": last_err,
                            "error_type": type(exc).__name__,
                            "transient": transient,
                            "attempts": attempt,
                            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                        }
                        self.failed_pages[item_key] = fail_record
                        results[item_key] = fail_record
                        self._save_checkpoint()
                        break

            if budget_exhausted:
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
                "model_id": self.config.model_id,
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
