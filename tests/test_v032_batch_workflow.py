"""
Offline regression tests for MMI-Gram v0.3.2 batch workflow corrections.

Covers Clara's three independent testing issues:
  - Issue A: Batch human review queue generation, offline multi-batch import,
    decision preservation, and non-approvable processing failures.
  - Issue B: Shared canonical observation loader, multi-batch aggregation,
    deduplication, conflict/event-mismatch detection, batch ShakeMap export,
    and batch MMI vs. Rrup plotting.
  - Issue C: Structured JSON schema enforcement, 16384 output token ceiling,
    non-thought text extraction, recoverable ModelOutputParseError retries with
    strict budget accounting, machine-readable failure diagnostics, and
    --retry-failed selective reprocessing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest

from mmigram.cli import main as cli_main
from mmigram.inference.estimator import (
    CANONICAL_ASSESSMENT_SCHEMA,
    CanonicalMMIEstimator,
    ModelOutputParseError,
    parse_json_payload,
)
from mmigram.inference.gemini_provider import (
    DEFAULT_MAX_OUTPUT_TOKENS,
    _extract_response_text_and_diagnostics,
    build_generation_config,
)
from mmigram.review.queue import HumanReviewQueue
from mmigram.workflow.batch_runner import BatchRunner, BatchRunnerConfig, is_transient_error
from mmigram.workflow.observation_loader import load_observations


def _make_obs(
    *,
    obs_id: str,
    file_name: str,
    sha256: str,
    event_id: str = "us6000t7zp",
    status: str = "ESTIMATED",
    mmi: Any = 7.5,
    abstained: bool = False,
    lat: Any = 10.65,
    lon: Any = -62.55,
    rrup_km: Any = 12.4,
    mode: str = "live",
    export_eligible: bool = True,
) -> Dict[str, Any]:
    return {
        "schema_version": "canonical_observation_v1",
        "observation_id": obs_id,
        "event_id": event_id,
        "file_name": file_name,
        "file_path": f"/tmp/{file_name}",
        "media_type": "pdf",
        "sha256": sha256,
        "status": status,
        "export_eligible": export_eligible,
        "technical_export_candidate": export_eligible,
        "review_required": status == "REVIEW_REQUIRED",
        "flags": [],
        "seismic_intensity": {
            "relevance_classification": "ESTIMABLE" if not abstained else "NOT_ESTIMABLE",
            "mmi_estimation": mmi,
            "abstained": abstained,
            "abstention_reason": "Ambiguous damage" if abstained else None,
            "confidence": 0.8 if not abstained else 0.0,
            "is_calibrated": False,
            "damage_mechanism": "INERTIAL_SHAKING" if not abstained else "INDETERMINATE",
            "structural_vulnerability": "STANDARD",
            "reasoning": "Synthetic test fixture observation.",
        },
        "geographic_resolution": {
            "coordinates": {"latitude": lat, "longitude": lon} if lat is not None else None,
            "precision_level": "exact_site" if lat is not None else "unknown",
            "location_precision": "EXACT_SITE" if lat is not None else "UNKNOWN",
            "source_type": "EXPLICIT_DOCUMENT_COORDINATES" if lat is not None else "NONE",
            "has_exportable_site_coordinates": lat is not None,
        },
        "distances": {
            "rrup_km": rrup_km,
            "repi_km": rrup_km,
            "distance_type": "finite_fault_mesh" if rrup_km is not None else "none",
        },
        "validation": {
            "status": status,
            "flags": [],
            "review_required": status == "REVIEW_REQUIRED",
            "export_eligible": export_eligible,
            "technical_export_candidate": export_eligible,
        },
        "provenance": {
            "event_id": event_id,
            "sha256": sha256,
            "execution_mode": mode,
            "provider": "ai_studio",
            "model_identifier": "gemini-3.8-flash",
            "thinking_level": "HIGH",
            "prompt_version": "canonical_v1",
            "scale_id": "usgs_10level_v1",
            "api_calls": 1,
            "estimated_cost_usd": 0.012,
        },
        "model_identifier": "gemini-3.8-flash",
    }


def _make_failure(
    *,
    file_name: str,
    sha256: str,
    item_key: str,
    error: str = "Model response did not contain valid JSON: truncated",
    reason_code: str = "MAX_TOKENS_TRUNCATED",
    finish_reason: str = "MAX_TOKENS",
) -> Dict[str, Any]:
    return {
        "record_type": "PROCESSING_FAILURE",
        "file_name": file_name,
        "file_path": f"/tmp/{file_name}",
        "sha256": sha256,
        "item_key": item_key,
        "error": error,
        "error_type": "ModelOutputParseError",
        "reason_code": reason_code,
        "finish_reason": finish_reason,
        "block_reason": None,
        "raw_response_excerpt": '{"relevance_classification": "NOT_ESTIM',
        "token_usage": {"prompt_tokens": 900, "candidates_tokens": 120, "thoughts_tokens": 8072},
        "attempts": 3,
        "timestamp": "2026-12-28T00:00:00+00:00",
    }


def _write_minimal_pdf(path: Path, text: str) -> None:
    """Write a minimal valid 1-page PDF readable by pypdf."""
    from pypdf import PdfWriter

    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.add_metadata({"/Subject": text})
    with open(path, "wb") as f:
        writer.write(f)


# ---------------------------------------------------------------------------
# Issue B: Shared Canonical Observation Loader, Multi-Batch Export & Plotting
# ---------------------------------------------------------------------------


def test_loader_combines_multiple_batches_excludes_metadata_and_clears_resolved_failures(tmp_path: Path):
    batch1 = tmp_path / "batch_1"
    batch2 = tmp_path / "batch_2"
    batch1.mkdir()
    batch2.mkdir()

    obs1 = _make_obs(obs_id="obs_1", file_name="page-001.pdf", sha256="a" * 64, mmi=7.5)
    obs2 = _make_obs(obs_id="obs_2", file_name="page-002.pdf", sha256="b" * 64, mmi=8.0)
    obs3 = _make_obs(obs_id="obs_3", file_name="page-003.pdf", sha256="c" * 64, mmi=None, status="ABSTAINED", abstained=True, export_eligible=False)

    # Batch 1 has page-001 succeeded, page-002 failed, plus metadata files that MUST be ignored
    (batch1 / "page-001_aaaaaaaa_result.json").write_text(json.dumps(obs1), encoding="utf-8")
    (batch1 / "batch_checkpoint_pilot_live.json").write_text(
        json.dumps(
            {
                "mode": "live",
                "completed_pages": {"k1": obs1},
                "failed_pages": {
                    "k2": _make_failure(file_name="page-002.pdf", sha256="b" * 64, item_key="k2"),
                    "k4": _make_failure(file_name="page-004.pdf", sha256="d" * 64, item_key="k4"),
                },
            }
        ),
        encoding="utf-8",
    )
    (batch1 / "batch_execution_inventory.json").write_text(
        json.dumps({"completed_pages": 1, "failed_pages": 2}), encoding="utf-8"
    )
    (batch1 / "review_queue.json").write_text("[]", encoding="utf-8")
    (batch1 / "budget_ledger.json").write_text(json.dumps({"cumulative_cost_usd": 1.2}), encoding="utf-8")
    (batch1 / "unrelated_notes.json").write_text(json.dumps({"hello": "world"}), encoding="utf-8")
    (batch1 / "broken_file.json").write_text("{not valid json", encoding="utf-8")

    # Batch 2 has duplicate of page-001, resolved page-002, and new page-003
    (batch2 / "page-001_aaaaaaaa_result.json").write_text(json.dumps(obs1), encoding="utf-8")
    (batch2 / "page-002_bbbbbbbb_result.json").write_text(json.dumps(obs2), encoding="utf-8")
    (batch2 / "page-003_cccccccc_result.json").write_text(json.dumps(obs3), encoding="utf-8")

    loaded = load_observations([batch1, batch2], event_id="us6000t7zp")

    assert len(loaded.observations) == 3
    assert {o["observation_id"] for o in loaded.observations} == {"obs_1", "obs_2", "obs_3"}
    assert len(loaded.duplicates) == 1
    assert len(loaded.conflicts) == 0
    # page-002 failure was superseded by Batch 2 success; page-004 remains unresolved!
    assert len(loaded.failed_records) == 1
    assert loaded.failed_records[0]["file_name"] == "page-004.pdf"
    assert len(loaded.malformed_files) == 1
    assert "broken_file.json" in loaded.malformed_files[0]["file"]
    assert any("unrelated_notes.json" in e["file"] for e in loaded.excluded_files)


def test_loader_detects_version_conflicts_and_blocks_mixed_events(tmp_path: Path):
    f1 = tmp_path / "obs_v1.json"
    f2 = tmp_path / "obs_v2.json"
    f3 = tmp_path / "other_event.json"

    f1.write_text(json.dumps(_make_obs(obs_id="obs_1", file_name="page-001.pdf", sha256="a" * 64, mmi=7.5)), encoding="utf-8")
    f2.write_text(json.dumps(_make_obs(obs_id="obs_1", file_name="page-001.pdf", sha256="a" * 64, mmi=8.5)), encoding="utf-8")
    f3.write_text(
        json.dumps(_make_obs(obs_id="obs_9", file_name="page-009.pdf", sha256="e" * 64, event_id="us7000pn9s", mmi=8.0)),
        encoding="utf-8",
    )

    conflict_res = load_observations([f1, f2])
    assert len(conflict_res.observations) == 1
    assert len(conflict_res.conflicts) == 1
    assert conflict_res.conflicts[0]["first_mmi"] == 7.5
    assert conflict_res.conflicts[0]["conflicting_mmi"] == 8.5

    # Mixing us6000t7zp and us7000pn9s MUST fail unless allow_mixed_events=True
    with pytest.raises(ValueError, match="multiple unrelated earthquake events"):
        load_observations([f1, f3])

    mixed = load_observations([f1, f3], allow_mixed_events=True)
    assert len(mixed.observations) == 2


def test_loader_supports_aggregated_collection_formats(tmp_path: Path):
    obs1 = _make_obs(obs_id="obs_1", file_name="p1.pdf", sha256="1" * 64)
    obs2 = _make_obs(obs_id="obs_2", file_name="p2.pdf", sha256="2" * 64)

    list_file = tmp_path / "agg_list.json"
    list_file.write_text(json.dumps([obs1, obs2]), encoding="utf-8")
    res_list = load_observations(list_file)
    assert len(res_list.observations) == 2

    dict_file = tmp_path / "agg_dict.json"
    dict_file.write_text(json.dumps({"observations": [obs1, obs2]}), encoding="utf-8")
    res_dict = load_observations(dict_file)
    assert len(res_dict.observations) == 2


# ---------------------------------------------------------------------------
# Issue A: Offline Multi-Batch Review Queue Import & Decision Preservation
# ---------------------------------------------------------------------------


def test_review_queue_offline_import_preserves_decisions_and_blocks_failed_approval(tmp_path: Path):
    batch1 = tmp_path / "myanmar_part1"
    batch2 = tmp_path / "myanmar_part2"
    batch1.mkdir()
    batch2.mkdir()

    obs1 = _make_obs(obs_id="obs_1", file_name="page-001.pdf", sha256="1" * 64, event_id="us7000pn9s", mmi=8.0, lat=21.95, lon=96.08)
    obs2 = _make_obs(obs_id="obs_2", file_name="page-002.pdf", sha256="2" * 64, event_id="us7000pn9s", mmi=7.5, lat=21.88, lon=95.98)
    obs3 = _make_obs(
        obs_id="obs_3",
        file_name="page-003.pdf",
        sha256="3" * 64,
        event_id="us7000pn9s",
        status="ABSTAINED",
        mmi=None,
        abstained=True,
        lat=None,
        lon=None,
        rrup_km=None,
        export_eligible=False,
    )

    (batch1 / "page-001_result.json").write_text(json.dumps(obs1), encoding="utf-8")
    (batch1 / "batch_checkpoint_pilot_live.json").write_text(
        json.dumps(
            {
                "mode": "live",
                "completed_pages": {"k1": obs1},
                "failed_pages": {
                    "k22": _make_failure(file_name="page-022.pdf", sha256="f" * 64, item_key="k22"),
                },
            }
        ),
        encoding="utf-8",
    )
    (batch2 / "page-002_result.json").write_text(json.dumps(obs2), encoding="utf-8")
    (batch2 / "page-003_result.json").write_text(json.dumps(obs3), encoding="utf-8")

    queue_file = tmp_path / "review_queue.json"

    # First import via CLI (offline, zero Gemini calls)
    rc = cli_main(
        [
            "review",
            "--queue-file",
            str(queue_file),
            "import-batch",
            str(batch1),
            str(batch2),
            "--event-id",
            "us7000pn9s",
        ]
    )
    assert rc == 0
    assert queue_file.exists()

    q = HumanReviewQueue(queue_file)
    # obs1 + obs2 enqueued as UNREVIEWED, page-022 recorded as PROCESSING_FAILED, obs3 ABSTAINED skipped by default
    assert len(q.get_pending()) == 2
    failures = q.get_processing_failures()
    assert len(failures) == 1
    assert failures[0].data["file_name"] == "page-022.pdf"
    assert failures[0].status == "PROCESSING_FAILED"

    # Attempting to approve or override a PROCESSING_FAILED item MUST raise ValueError
    with pytest.raises(ValueError, match="PROCESSING_FAILED"):
        q.approve(failures[0].item_id, reviewer_id="clara", notes="cannot approve failure")
    with pytest.raises(ValueError, match="PROCESSING_FAILED"):
        q.override_mmi(failures[0].item_id, new_mmi=7.0, reviewer_id="clara", notes="cannot fabricate")
    with pytest.raises(ValueError, match="PROCESSING_FAILED"):
        q.override_coordinates(failures[0].item_id, latitude=21.9, longitude=96.0, reviewer_id="clara", notes="no")

    # Approve obs_1 via CLI
    assert (
        cli_main(
            [
                "review",
                "--queue-file",
                str(queue_file),
                "approve",
                "obs_1",
                "--reviewer",
                "clara",
                "--notes",
                "verified building damage",
            ]
        )
        == 0
    )

    # Re-importing the exact same batches MUST preserve Clara's APPROVED decision on obs_1!
    assert (
        cli_main(
            [
                "review",
                "--queue-file",
                str(queue_file),
                "import-batch",
                str(batch1),
                str(batch2),
                "--event-id",
                "us7000pn9s",
            ]
        )
        == 0
    )
    q_reloaded = HumanReviewQueue(queue_file)
    assert q_reloaded.get_item("obs_1").status == "APPROVED"
    assert q_reloaded.get_item("obs_1").reviewer_id == "clara"

    # Materially changing MMI on obs_1 MUST invalidate active APPROVED status in apply_to_observation()
    mutated_obs1 = json.loads(json.dumps(obs1))
    mutated_obs1["seismic_intensity"]["mmi_estimation"] = 6.0
    applied_mutated = q_reloaded.apply_to_observation(mutated_obs1)
    assert applied_mutated["human_in_the_loop"]["review_status"] == "INVALIDATED_PROVENANCE_MISMATCH"

    # End-to-end batch ShakeMap export across BOTH batch directories:
    # Only obs_1 (APPROVED) should export; obs_2 (PENDING), obs_3 (ABSTAINED), and page-022 (FAILED) excluded!
    export_dir = tmp_path / "shakemap_out"
    rc_exp = cli_main(
        [
            "export-shakemap",
            "--input",
            str(batch1),
            str(batch2),
            "--output-dir",
            str(export_dir),
            "--event-id",
            "us7000pn9s",
            "--review-queue",
            str(queue_file),
            "--require-expert-approval",
        ]
    )
    assert rc_exp == 0
    dat_payload = json.loads((export_dir / "agent_mmi_dat.json").read_text(encoding="utf-8"))
    assert len(dat_payload["features"]) == 1
    assert dat_payload["features"][0]["properties"]["intensity"] == 8.0

    # End-to-end batch MMI vs. Rrup plot across BOTH batch directories
    plot_dir = tmp_path / "plots_out"
    rc_plot = cli_main(
        [
            "plot-mmi-rrup",
            "--input",
            str(batch1),
            str(batch2),
            "--output-dir",
            str(plot_dir),
            "--event-id",
            "us7000pn9s",
        ]
    )
    assert rc_plot == 0
    assert (plot_dir / "mmi_vs_rrup.pdf").exists()
    assert (plot_dir / "mmi_vs_rrup.png").exists()


# ---------------------------------------------------------------------------
# Issue C: Structured JSON Schema, Non-Thought Parsing, Retries & --retry-failed
# ---------------------------------------------------------------------------


def test_gemini_config_includes_schema_and_expanded_output_budget():
    pytest.importorskip("google.genai")
    cfg = build_generation_config(
        thinking_level="HIGH",
        response_json_schema=CANONICAL_ASSESSMENT_SCHEMA,
    )
    assert DEFAULT_MAX_OUTPUT_TOKENS >= 16384
    assert cfg.max_output_tokens == DEFAULT_MAX_OUTPUT_TOKENS
    assert cfg.response_mime_type == "application/json"
    assert cfg.response_json_schema == CANONICAL_ASSESSMENT_SCHEMA


def test_extract_response_strips_thought_parts_and_records_finish_reason():
    part_thought = SimpleNamespace(thought=True, text="Let me analyze whether this is MMI VII or abstain...")
    part_answer = SimpleNamespace(thought=False, text='{"relevance_classification":"NOT_ESTIMABLE","mmi_estimation":null,"abstained":true}')
    cand = SimpleNamespace(
        finish_reason="STOP",
        content=SimpleNamespace(parts=[part_thought, part_answer]),
    )
    resp = SimpleNamespace(
        candidates=[cand],
        prompt_feedback=SimpleNamespace(block_reason=None),
        text="should not be preferred when parts exist",
    )
    text, finish_reason, block_reason = _extract_response_text_and_diagnostics(resp)
    assert text.startswith('{"relevance_classification"')
    assert "Let me analyze" not in text
    assert finish_reason == "STOP"
    assert block_reason is None


def test_parse_json_payload_handles_fences_and_classifies_parse_failures_without_fabrication():
    # Valid Markdown fenced JSON parses cleanly
    fenced = '```json\n{"relevance_classification": "NOT_ESTIMABLE", "mmi_estimation": null, "abstained": true}\n```'
    parsed = parse_json_payload(fenced)
    assert parsed["abstained"] is True
    assert parsed["mmi_estimation"] is None

    # Truncated MAX_TOKENS JSON raises recoverable ModelOutputParseError (NOT ValueError!)
    with pytest.raises(ModelOutputParseError) as exc_trunc:
        parse_json_payload(
            '{"relevance_classification": "NOT_ESTIM',
            finish_reason="MAX_TOKENS",
        )
    assert exc_trunc.value.recoverable is True
    assert exc_trunc.value.reason_code == "MAX_TOKENS_TRUNCATED"
    assert is_transient_error(exc_trunc.value) is True

    # Empty response with MAX_TOKENS is recoverable
    with pytest.raises(ModelOutputParseError) as exc_empty:
        parse_json_payload("", finish_reason="MAX_TOKENS")
    assert exc_empty.value.recoverable is True
    assert exc_empty.value.reason_code == "MAX_TOKENS_TRUNCATED"

    # Empty response with STOP is also recoverable as EMPTY_RESPONSE
    with pytest.raises(ModelOutputParseError) as exc_stop_empty:
        parse_json_payload("", finish_reason="STOP")
    assert exc_stop_empty.value.recoverable is True
    assert exc_stop_empty.value.reason_code == "EMPTY_RESPONSE"

    # Policy/safety block is NON-recoverable (must not waste budget retrying)
    with pytest.raises(ModelOutputParseError) as exc_block:
        parse_json_payload("", finish_reason="PROHIBITED_CONTENT", block_reason="PROHIBITED_CONTENT")
    assert exc_block.value.recoverable is False
    assert exc_block.value.reason_code == "SAFETY_OR_BLOCKED"
    assert is_transient_error(exc_block.value) is False


def test_batch_runner_retries_recoverable_json_error_accounts_every_attempt_and_supports_retry_failed(tmp_path: Path):
    p1 = tmp_path / "page-001.pdf"
    p2 = tmp_path / "page-022.pdf"
    p3 = tmp_path / "page-033.pdf"
    p1.write_bytes(b"%PDF-1.4 page 1 unique bytes")
    p2.write_bytes(b"%PDF-1.4 page 22 unique bytes")
    p3.write_bytes(b"%PDF-1.4 page 33 unique bytes")

    out_dir = tmp_path / "batch_out"
    cfg = BatchRunnerConfig(
        event_id="us7000pn9s",
        prompt_version="canonical_v1",
        output_dir=out_dir,
        checkpoint_path=out_dir / "batch_checkpoint_pilot_live.json",
        budget_limit_usd=2.00,
        batch_pace_seconds=0.0,
        max_retries=2,
        backoff_factor=0.0,
    )
    runner = BatchRunner(config=cfg, dry_run=False)

    attempt_counts: Dict[str, int] = {"page-001.pdf": 0, "page-022.pdf": 0, "page-033.pdf": 0}

    def processor_run1(path: Path) -> Dict[str, Any]:
        name = path.name
        attempt_counts[name] += 1
        if name == "page-001.pdf":
            return _make_obs(obs_id="obs_001", file_name=name, sha256="1" * 64, event_id="us7000pn9s", mmi=8.0)
        if name == "page-022.pdf":
            # Fails attempt 1 with truncated JSON, succeeds on attempt 2 with structured abstention!
            if attempt_counts[name] == 1:
                raise ModelOutputParseError(
                    "Model response did not contain valid JSON: truncated",
                    reason_code="MAX_TOKENS_TRUNCATED",
                    finish_reason="MAX_TOKENS",
                    raw_response_excerpt='{"relevance_classification": "NOT_',
                    token_usage={"prompt_tokens": 1000, "candidates_tokens": 50, "thoughts_tokens": 8142},
                    recoverable=True,
                )
            return _make_obs(
                obs_id="obs_022",
                file_name=name,
                sha256="2" * 64,
                event_id="us7000pn9s",
                status="ABSTAINED",
                mmi=None,
                abstained=True,
                export_eligible=False,
            )
        # page-033.pdf exhausts retries on run 1
        raise ModelOutputParseError(
            "Model response did not contain valid JSON: empty",
            reason_code="EMPTY_RESPONSE",
            finish_reason="STOP",
            token_usage={"prompt_tokens": 800, "candidates_tokens": 0, "thoughts_tokens": 1200},
            recoverable=True,
        )

    class _FakePipelineRun1:
        def process(self, path: Path, **_kwargs: Any) -> Dict[str, Any]:
            return processor_run1(Path(path))

    runner.process_batch([p1, p2, p3], _FakePipelineRun1)
    assert len(runner.completed_pages) == 2
    assert len(runner.failed_pages) == 1
    assert attempt_counts["page-001.pdf"] == 1
    assert attempt_counts["page-022.pdf"] == 2  # Retried once and succeeded with clean abstention
    assert attempt_counts["page-033.pdf"] == 3  # 1 initial + 2 bounded retries
    # Budget ledger charged EVERY failed attempt (1 failed on page-022 + 3 failed on page-033 = 4 failed calls)
    assert runner.accounting.failed_calls == 4
    assert runner.accounting.estimated_cost_usd > 0.0

    # Failure record is machine-readable and separate from scientific abstention
    ckpt = json.loads((out_dir / "batch_checkpoint_pilot_live.json").read_text(encoding="utf-8"))
    failed_entries = list(ckpt["failed_pages"].values())
    assert len(failed_entries) == 1
    assert failed_entries[0]["record_type"] == "PROCESSING_FAILURE"
    assert failed_entries[0]["reason_code"] == "EMPTY_RESPONSE"
    assert failed_entries[0]["finish_reason"] == "STOP"
    assert "mmi_estimation" not in failed_entries[0]

    # Run 2 with retry_failed_only=True MUST ONLY reprocess page-033.pdf, NOT page-001 or page-022!
    run2_calls: List[str] = []

    class _FakePipelineRun2:
        def process(self, path: Path, **_kwargs: Any) -> Dict[str, Any]:
            p = Path(path)
            run2_calls.append(p.name)
            return _make_obs(
                obs_id="obs_033",
                file_name=p.name,
                sha256="3" * 64,
                event_id="us7000pn9s",
                status="ABSTAINED",
                mmi=None,
                abstained=True,
                export_eligible=False,
            )

    runner2 = BatchRunner(config=cfg, dry_run=False)
    runner2.process_batch([p1, p2, p3], _FakePipelineRun2, retry_failed_only=True)
    assert run2_calls == ["page-033.pdf"]
    assert len(runner2.completed_pages) == 3
    assert len(runner2.failed_pages) == 0


def test_batch_cli_auto_generates_review_queue_and_prints_next_steps(tmp_path: Path, monkeypatch, capsys):
    """End-to-end mocked live `mmigram batch` generates review_queue.json and records failures."""
    in_dir = tmp_path / "pdfs"
    out_dir = tmp_path / "batch_live"
    in_dir.mkdir()
    _write_minimal_pdf(in_dir / "page-001.pdf", "Location: 21.9500, 96.0800")
    _write_minimal_pdf(in_dir / "page-022.pdf", "Ambiguous slide")

    call_idx = {"n": 0}

    def fake_generate_content_with_telemetry(prompt, contents=None, model_name=None, thinking_level=None, **kwargs):
        call_idx["n"] += 1
        # Verify schema & expanded output tokens are passed through canonical estimator
        assert kwargs.get("response_json_schema") == CANONICAL_ASSESSMENT_SCHEMA
        if call_idx["n"] == 1:
            return (
                json.dumps(
                    {
                        "relevance_classification": "ESTIMABLE",
                        "mmi_estimation": 8.0,
                        "abstained": False,
                        "abstention_reason": None,
                        "confidence": 0.85,
                        "damage_mechanism": "INERTIAL_SHAKING",
                        "structural_vulnerability": "STANDARD",
                        "evidence_authenticity": "CONSISTENT_WITH_REAL_PHOTOGRAPH",
                        "reasoning": "Severe masonry wall cracking and partial collapse.",
                        "evidence_highlights": ["Partial wall collapse"],
                    }
                ),
                {
                    "prompt_tokens": 1200,
                    "candidates_tokens": 200,
                    "thoughts_tokens": 600,
                    "cached_tokens": 0,
                    "total_tokens": 2000,
                    "estimated_cost_usd": 0.004,
                    "finish_reason": "STOP",
                    "block_reason": None,
                },
            )
        # Second PDF persistently returns empty truncated response
        return (
            "",
            {
                "prompt_tokens": 1200,
                "candidates_tokens": 0,
                "thoughts_tokens": 16384,
                "cached_tokens": 0,
                "total_tokens": 17584,
                "estimated_cost_usd": 0.062,
                "finish_reason": "MAX_TOKENS",
                "block_reason": None,
            },
        )

    monkeypatch.setattr(
        "mmigram.inference.estimator.generate_content_with_telemetry",
        fake_generate_content_with_telemetry,
    )
    monkeypatch.setattr("mmigram.workflow.batch_runner.time.sleep", lambda *_a, **_kw: None)

    rc = cli_main(
        [
            "batch",
            str(in_dir),
            "--myanmar-event",
            "--live",
            "--confirm-live-api",
            "--budget-limit",
            "1.00",
            "--output-dir",
            str(out_dir),
        ]
    )
    assert rc == 0
    captured = capsys.readouterr().out
    assert "review_queue.json" in captured
    assert "mmigram review --queue-file" in captured
    assert "--retry-failed" in captured

    q_path = out_dir / "review_queue.json"
    assert q_path.exists()
    q = HumanReviewQueue(q_path)
    # page-001 is UNREVIEWED; page-022 is PROCESSING_FAILED
    assert len(q.get_pending()) == 1
    assert len(q.get_processing_failures()) == 1
    assert q.get_processing_failures()[0].data["file_name"] == "page-022.pdf"


# ---------------------------------------------------------------------------
# v0.3.2 Final Offline Corrections: Template-Aware Dedup, 402 Batch Abort,
# and Explicit Offline Event Association
# ---------------------------------------------------------------------------


def _make_synthetic_photo(seed: int, size: tuple[int, int] = (320, 240)) -> bytes:
    """Generate a deterministic opaque high-contrast JPEG image with distinct dHash per seed."""
    import io
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(seed)
    # Build distinct low-frequency block pattern so dHash differs strongly across seeds
    blocks = rng.integers(0, 255, size=(8, 8, 3), dtype=np.uint8)
    arr = np.repeat(np.repeat(blocks, size[1] // 8, axis=0), size[0] // 8, axis=1)
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="JPEG", quality=92)
    return buf.getvalue()


def _make_pdf_with_images(path: Path, image_blobs: List[tuple[bytes, int, int, str]]) -> None:
    """Write a minimal single-page PDF embedding one or more raw image XObjects."""
    from pypdf import PdfWriter
    from pypdf.generic import (
        ArrayObject,
        DecodedStreamObject,
        DictionaryObject,
        NameObject,
        NumberObject,
    )

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    xobjs = DictionaryObject()

    for idx, (blob, w, h, mode) in enumerate(image_blobs):
        stream = DecodedStreamObject()
        if mode == "JPEG":
            stream._data = blob
            stream[NameObject("/Filter")] = NameObject("/DCTDecode")
            stream[NameObject("/ColorSpace")] = NameObject("/DeviceRGB")
            stream[NameObject("/BitsPerComponent")] = NumberObject(8)
        else:
            # Raw uncompressed RGB + soft mask (RGBA transparent overlay)
            import io
            from PIL import Image

            im = Image.open(io.BytesIO(blob)).convert("RGBA")
            rgb_bytes = im.convert("RGB").tobytes()
            alpha_bytes = im.getchannel("A").tobytes()
            smask = DecodedStreamObject()
            smask.set_data(alpha_bytes)
            smask[NameObject("/Type")] = NameObject("/XObject")
            smask[NameObject("/Subtype")] = NameObject("/Image")
            smask[NameObject("/Width")] = NumberObject(im.size[0])
            smask[NameObject("/Height")] = NumberObject(im.size[1])
            smask[NameObject("/ColorSpace")] = NameObject("/DeviceGray")
            smask[NameObject("/BitsPerComponent")] = NumberObject(8)
            smask_ref = writer._add_object(smask)

            stream.set_data(rgb_bytes)
            stream[NameObject("/ColorSpace")] = NameObject("/DeviceRGB")
            stream[NameObject("/BitsPerComponent")] = NumberObject(8)
            stream[NameObject("/SMask")] = smask_ref
            w, h = im.size

        stream[NameObject("/Type")] = NameObject("/XObject")
        stream[NameObject("/Subtype")] = NameObject("/Image")
        stream[NameObject("/Width")] = NumberObject(w)
        stream[NameObject("/Height")] = NumberObject(h)
        ref = writer._add_object(stream)
        xobjs[NameObject(f"/Im{idx}")] = ref

    page[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): xobjs})
    writer.add_metadata({"/Subject": f"Distinct PDF metadata for {path.name}"})
    with open(path, "wb") as fh:
        writer.write(fh)


def test_dedup_excludes_shared_pdf_templates_but_catches_real_duplicate_photos(tmp_path: Path):
    """Shared RGBA transparent watermark + opaque template background must NOT trigger false duplicates,
    while a genuinely repeated field photograph across two slides MUST still be detected."""
    import io
    from PIL import Image
    from mmigram.preprocess.hashing import DuplicateTracker

    # Shared RGBA transparent watermark/logo (60% transparent alpha -> template!)
    wm = Image.new("RGBA", (300, 300), (20, 60, 120, 0))
    for y in range(100, 200):
        for x in range(100, 200):
            wm.putpixel((x, y), (20, 60, 120, 255))
    wm_buf = io.BytesIO()
    wm.save(wm_buf, format="PNG")
    wm_bytes = wm_buf.getvalue()

    # Shared opaque report background banner repeated across all 6 slides
    opaque_tpl = _make_synthetic_photo(seed=999, size=(640, 480))

    # 5 distinct reconnaissance photographs; slide 6 reuses slide 2's photograph!
    photos = [_make_synthetic_photo(seed=s) for s in (11, 22, 33, 44, 55)]
    slide_photos = [photos[0], photos[1], photos[2], photos[3], photos[4], photos[1]]

    pdfs: List[Path] = []
    for i, ph in enumerate(slide_photos, 1):
        p = tmp_path / f"slide-{i:03d}.pdf"
        _make_pdf_with_images(
            p,
            [
                (wm_bytes, 300, 300, "RGBA"),
                (opaque_tpl, 640, 480, "JPEG"),
                (ph, 320, 240, "JPEG"),
            ],
        )
        pdfs.append(p)

    tracker = DuplicateTracker()
    discovered = tracker.calibrate_batch_templates(pdfs)
    assert len(discovered) >= 1  # Shared opaque background & watermark calibrated

    results = [tracker.check(p) for p in pdfs]
    # Slides 1..5 have distinct field photographs -> ALL MUST BE UNIQUE!
    for idx in range(5):
        assert results[idx].is_unique is True, f"slide-{idx + 1:03d} falsely flagged: {results[idx]}"
    # Slide 6 reuses slide 2's reconnaissance photo -> MUST BE FLAGGED NEAR_DUPLICATE of slide-002.pdf!
    assert results[5].is_unique is False
    assert results[5].status == "NEAR_DUPLICATE"
    assert results[5].duplicate_of == "slide-002.pdf"


def test_batch_runner_aborts_entire_batch_on_prepaid_credit_depletion(tmp_path: Path):
    """402 prepaid credit depletion must halt remaining batch pages immediately instead of
    issuing doomed requests on pages 3 and 4."""
    pdfs = []
    for i in range(1, 5):
        p = tmp_path / f"page-{i:03d}.pdf"
        p.write_bytes(f"%PDF-1.4 page {i} content".encode("utf-8"))
        pdfs.append(p)

    out_dir = tmp_path / "batch_402"
    cfg = BatchRunnerConfig(
        event_id="us7000pn9s",
        output_dir=out_dir,
        checkpoint_path=out_dir / "batch_checkpoint_pilot_live.json",
        budget_limit_usd=2.00,
        batch_pace_seconds=0.0,
        max_retries=3,
        backoff_factor=0.0,
    )
    runner = BatchRunner(config=cfg, dry_run=False)
    invoked: List[str] = []

    class _DepletedPipeline:
        def process(self, path: Path, **_kwargs: Any) -> Dict[str, Any]:
            name = Path(path).name
            invoked.append(name)
            if name == "page-001.pdf":
                return _make_obs(obs_id="obs_1", file_name=name, sha256="1" * 64, event_id="us7000pn9s", mmi=8.0)
            raise RuntimeError(
                "402 RESOURCE_EXHAUSTED. {'error': {'code': 402, 'message': 'Your prepayment credits are depleted.'}}"
            )

    runner.process_batch(pdfs, _DepletedPipeline)
    # Page 1 succeeded, page 2 attempted ONCE (no retries), pages 3 and 4 NEVER called!
    assert invoked == ["page-001.pdf", "page-002.pdf"]
    assert len(runner.completed_pages) == 1
    assert len(runner.failed_pages) == 1
    fail_rec = next(iter(runner.failed_pages.values()))
    assert fail_rec["file_name"] == "page-002.pdf"
    assert fail_rec["reason_code"] == "ACCOUNT_OR_BILLING_ABORT"
    assert fail_rec["attempts"] == 1


def test_associate_event_recovers_unknown_batch_preserves_provenance_and_blocks_conflicts(tmp_path: Path):
    """Explicit offline event association preserves originals untouched, flags missing inference
    event context, recomputes finite-fault Rrup from cached USGS products, invalidates affected
    review approvals, and rejects conflicting concrete event IDs."""
    from mmigram.workflow.event_recovery import MISSING_EVENT_CONTEXT_FLAG, associate_batch_event

    # Stage minimal cached USGS event products for synthetic event us9999test
    usgs_cache = tmp_path / "usgs_events"
    ev_dir = usgs_cache / "us9999test" / "usgs"
    ev_dir.mkdir(parents=True)
    (ev_dir / "manifest.json").write_text(
        json.dumps(
            {
                "event_id": "us9999test",
                "metadata": {
                    "event_id": "us9999test",
                    "title": "M 7.5 - Test Earthquake",
                    "magnitude": 7.5,
                    "latitude": 10.60,
                    "longitude": -67.22,
                    "depth_km": 10.0,
                    "origin_time_utc": "2026-06-24T22:05:04+00:00",
                },
            }
        ),
        encoding="utf-8",
    )
    (ev_dir / "rupture.json").write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "properties": {"rupture type": "rupture extent"},
                        "geometry": {
                            "type": "MultiPolygon",
                            "coordinates": [
                                [
                                    [
                                        [-67.40, 10.55, 2.0],
                                        [-66.80, 10.55, 2.0],
                                        [-66.80, 10.65, 15.0],
                                        [-67.40, 10.65, 15.0],
                                        [-67.40, 10.55, 2.0],
                                    ]
                                ]
                            ],
                        },
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    orig_dir = tmp_path / "orig_unknown_batch"
    orig_dir.mkdir()
    obs_unknown = _make_obs(
        obs_id="obs_vz1",
        file_name="page-017.pdf",
        sha256="a" * 64,
        event_id="unknown",
        status="ESTIMATED",
        mmi=8.0,
        lat=10.50,
        lon=-67.00,
        rrup_km=None,
        export_eligible=True,
    )
    orig_file = orig_dir / "page-017_result.json"
    orig_bytes = json.dumps(obs_unknown, indent=2)
    orig_file.write_text(orig_bytes, encoding="utf-8")

    # Pre-existing review queue where obs_vz1 was previously approved under event_id='unknown'
    rq_path = tmp_path / "review_queue.json"
    rq = HumanReviewQueue(rq_path)
    rq.check_and_enqueue("obs_vz1", obs_unknown, force=True)
    rq.approve("obs_vz1", reviewer_id="prior_reviewer", notes="old approval")
    assert rq.get_item("obs_vz1").status == "APPROVED"

    # Refuses overwriting input directory
    with pytest.raises(ValueError, match="Refusing to overwrite"):
        associate_batch_event(
            orig_dir,
            event_id="us9999test",
            output_dir=orig_dir,
            assigned_by="clara",
            usgs_cache_dir=usgs_cache,
        )

    # Run explicit offline recovery into separate derived directory via CLI
    derived_dir = tmp_path / "recovered_us9999test"
    rc = cli_main(
        [
            "associate-event",
            str(orig_dir),
            "--event-id",
            "us9999test",
            "--output-dir",
            str(derived_dir),
            "--assigned-by",
            "clara",
            "--notes",
            "Verified StEER Venezuela report",
            "--usgs-cache-dir",
            str(usgs_cache),
            "--review-queue",
            str(rq_path),
        ]
    )
    assert rc == 0

    # Original file MUST remain byte-for-byte unchanged
    assert orig_file.read_text(encoding="utf-8") == orig_bytes

    # Derived observation carries explicit provenance, recomputed Rrup, and requires review!
    derived_files = sorted(derived_dir.glob("*_result.json"))
    assert len(derived_files) == 1
    rec = json.loads(derived_files[0].read_text(encoding="utf-8"))
    assert rec["event_id"] == "us9999test"
    assert rec["provenance"]["original_event_id"] == "unknown"
    assert rec["provenance"]["inference_had_event_context"] is False
    assert rec["provenance"]["event_association"]["assigned_by"] == "clara"
    assert MISSING_EVENT_CONTEXT_FLAG in rec["flags"]
    assert rec["status"] == "REVIEW_REQUIRED"
    assert rec["export_eligible"] is False
    assert rec["distances"]["rrup_km"] is not None
    assert rec["distances"]["rrup_km"] > 0.0

    # Prior APPROVED decision MUST be invalidated by event_id change!
    rq_after = HumanReviewQueue(rq_path)
    item_after = rq_after.get_item("obs_vz1")
    assert item_after.status == "UNREVIEWED"
    assert len(item_after.decision_history) >= 1

    # Conflicting concrete event_id MUST be rejected!
    conflict_dir = tmp_path / "myanmar_batch"
    conflict_dir.mkdir()
    (conflict_dir / "p1_result.json").write_text(
        json.dumps(_make_obs(obs_id="obs_my1", file_name="p1.pdf", sha256="b" * 64, event_id="us7000pn9s")),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Conflicting event_id"):
        associate_batch_event(
            conflict_dir,
            event_id="us9999test",
            output_dir=tmp_path / "conflict_out",
            assigned_by="clara",
            usgs_cache_dir=usgs_cache,
        )
