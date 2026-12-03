"""
Positive Regression Suite for All Independent Audit Findings (Claude, ChatGPT, and probe.py).

Every test corresponds directly to a reproduced failure scenario in the historical audit
handoff package (MMI-Gram_Audit_Package/probe.py + 01_Claude_Audit.md + 02_ChatGPT_Audit.md),
asserting the corrected, scientifically valid behavior on the canonical architecture.
Runs 100% offline with zero paid API calls.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from unittest.mock import patch

import pytest
from PIL import Image

from mmigram.core.models import EventConfig, EvidenceBundle, ModelAssessment, PreparedObservation
from mmigram.core.state import Coordinates
from mmigram.geolocation.validator import MYANMAR_BOUNDS, validate_coordinates
from mmigram.preprocess.coordinates import (
    parse_coordinates_from_text,
    parse_directional_decimal,
    parse_dms,
    parse_labeled_coordinate_pairs,
)
from mmigram.preprocess.temporal import extract_timestamp
from mmigram.review.queue import HumanReviewQueue, ReviewQueueCorruptionError
from mmigram.seismology.rrup_calculator import (
    RrupCalculator,
    extract_rupture_geometry,
    extract_rupture_mesh_triangles,
    point_triangle_distance_3d,
)
from mmigram.seismology.shakemap_exporter import ShakeMapExporter, UncertaintyStrategy
from mmigram.validation.validator import finalize_observation
from mmigram.workflow.batch_runner import BatchRunner, BatchRunnerConfig


# ─────────────────────────────────────────────────────────────────────────────
# 1. Batch Runner Regressions (probe.py #1-#5)
# ─────────────────────────────────────────────────────────────────────────────

def test_batch_dry_run_cannot_contaminate_live_run(tmp_path):
    """probe #1: A live run sharing a checkpoint with a dry run MUST NOT serve SIMULATED_SUCCESS."""
    a = tmp_path / "a.pdf"
    a.write_text("evidence A", encoding="utf-8")
    cfg = BatchRunnerConfig(
        output_dir=tmp_path / "out",
        checkpoint_path=tmp_path / "checkpoint.json",
        batch_pace_seconds=0,
    )

    BatchRunner(cfg, dry_run=True).process_batch([a], pipeline_factory=None)

    class LivePipeline:
        calls = 0

        def process(self, path):
            self.calls += 1
            return {
                "status": "ESTIMATED",
                "file_name": path.name,
                "provenance": {"token_usage": {"calls": 1, "prompt_tokens": 1000, "candidates_tokens": 200}},
            }

    pl = LivePipeline()
    live_runner = BatchRunner(cfg, dry_run=False)
    live_runner.process_batch([a], pipeline_factory=lambda: pl)

    assert pl.calls == 1
    key, _ = live_runner.item_key_for_path(a)
    assert live_runner.completed_pages[key]["dry_run"] is False
    assert live_runner.completed_pages[key]["status"] == "ESTIMATED"


def test_batch_distinct_files_with_same_basename_do_not_collide(tmp_path):
    """probe #2: Two distinct files named page.pdf in different folders must BOTH be processed."""
    (tmp_path / "dir_a").mkdir()
    (tmp_path / "dir_b").mkdir()
    a = tmp_path / "dir_a" / "page.pdf"
    b = tmp_path / "dir_b" / "page.pdf"
    a.write_text("barely felt shaking", encoding="utf-8")
    b.write_text("severe masonry collapse", encoding="utf-8")

    cfg = BatchRunnerConfig(
        output_dir=tmp_path / "out",
        checkpoint_path=tmp_path / "checkpoint.json",
        batch_pace_seconds=0,
    )

    class Pipeline:
        calls = 0

        def process(self, path):
            self.calls += 1
            return {
                "marker": path.read_text(encoding="utf-8"),
                "status": "ESTIMATED",
                "provenance": {"token_usage": {"calls": 1, "prompt_tokens": 500}},
            }

    pl = Pipeline()
    runner = BatchRunner(cfg, dry_run=False)
    runner.process_batch([a, b], pipeline_factory=lambda: pl)

    assert pl.calls == 2
    assert len(runner.completed_pages) == 2
    markers = {rec["marker"] for rec in runner.completed_pages.values()}
    assert markers == {"barely felt shaking", "severe masonry collapse"}


def test_batch_failed_request_charged_and_permanent_error_not_retried(tmp_path):
    """probe #3: Permanent ValueError is NOT retried, and failed live attempts ARE charged."""
    a = tmp_path / "a.pdf"
    a.write_text("bad input", encoding="utf-8")
    cfg = BatchRunnerConfig(
        output_dir=tmp_path / "out",
        checkpoint_path=tmp_path / "checkpoint.json",
        batch_pace_seconds=0,
        max_retries=3,
        backoff_factor=0,
        failed_request_cost_usd=0.02,
        budget_limit_usd=5.0,
    )

    class FailingPipeline:
        calls = 0

        def process(self, path):
            self.calls += 1
            raise ValueError("permanent invalid input")

    pl = FailingPipeline()
    runner = BatchRunner(cfg, dry_run=False)
    runner.process_batch([a], pipeline_factory=lambda: pl)

    assert pl.calls == 1  # Permanent ValueError must NOT be retried 4 times
    assert runner.accounting.failed_calls == 1
    assert runner.accounting.estimated_cost_usd == pytest.approx(0.02, abs=1e-6)


def test_batch_per_attempt_budget_stops_transient_retry_loop(tmp_path):
    """Budget guard must check remaining budget before EVERY individual retry attempt."""
    a = tmp_path / "a.pdf"
    a.write_text("transient test", encoding="utf-8")
    cfg = BatchRunnerConfig(
        output_dir=tmp_path / "out",
        checkpoint_path=tmp_path / "checkpoint.json",
        batch_pace_seconds=0,
        max_retries=5,
        backoff_factor=0,
        budget_limit_usd=0.05,
        budget_safety_buffer_usd=0.01,
        request_reservation_usd=0.01,
        failed_request_cost_usd=0.02,
    )

    class TransientFailPipeline:
        calls = 0

        def process(self, path):
            self.calls += 1
            raise ConnectionError("503 service unavailable")

    pl = TransientFailPipeline()
    runner = BatchRunner(cfg, dry_run=False)
    with patch("time.sleep", return_value=None):
        runner.process_batch([a], pipeline_factory=lambda: pl)

    # Attempt 1 spends $0.02 (rem $0.03 >= 0.02) -> Attempt 2 spends $0.02 (total $0.04, rem $0.01 < 0.02) -> STOPS!
    assert pl.calls == 2
    assert runner.accounting.estimated_cost_usd == pytest.approx(0.04, abs=1e-6)
    assert runner.accounting.estimated_cost_usd <= cfg.budget_limit_usd


def test_batch_clears_stale_failure_after_recovery(tmp_path):
    """probe #4: Once a previously failed page succeeds on resume, it must be removed from failed_pages."""
    a = tmp_path / "recover.pdf"
    a.write_text("content", encoding="utf-8")
    cfg = BatchRunnerConfig(
        output_dir=tmp_path / "out",
        checkpoint_path=tmp_path / "checkpoint.json",
        batch_pace_seconds=0,
        max_retries=0,
    )

    class FlakyPipeline:
        fail = True

        def process(self, path):
            if self.fail:
                raise ConnectionError("temporary outage")
            return {"status": "ESTIMATED", "provenance": {"token_usage": {"calls": 1, "prompt_tokens": 100}}}

    pl = FlakyPipeline()
    r1 = BatchRunner(cfg, dry_run=False)
    r1.process_batch([a], pipeline_factory=lambda: pl)
    assert len(r1.failed_pages) == 1
    assert len(r1.completed_pages) == 0

    pl.fail = False
    r2 = BatchRunner(cfg, dry_run=False)
    r2.process_batch([a], pipeline_factory=lambda: pl)
    assert len(r2.completed_pages) == 1
    assert len(r2.failed_pages) == 0


def test_batch_honors_custom_config_pricing(tmp_path):
    """probe #5: Custom config.pricing must control actual ledger dollar accounting."""
    a = tmp_path / "price.pdf"
    a.write_text("content", encoding="utf-8")
    custom_pricing = {
        "prompt_per_million": 100.0,
        "cached_prompt_per_million": 100.0,
        "candidates_per_million": 100.0,
        "thoughts_per_million": 100.0,
    }
    cfg = BatchRunnerConfig(
        output_dir=tmp_path / "out",
        checkpoint_path=tmp_path / "checkpoint.json",
        batch_pace_seconds=0,
        budget_limit_usd=25.0,
        pricing=custom_pricing,
    )

    class SimplePipeline:
        def process(self, path):
            return {"status": "ESTIMATED", "provenance": {"token_usage": {"calls": 1, "prompt_tokens": 1000}}}

    runner = BatchRunner(cfg, dry_run=False)
    runner.process_batch([a], pipeline_factory=lambda: SimplePipeline())
    # 1,000 prompt tokens @ $100 / 1M = $0.10
    assert runner.accounting.estimated_cost_usd == pytest.approx(0.10, abs=1e-6)


# ─────────────────────────────────────────────────────────────────────────────
# 2. Human Review Queue & Downstream Export Regressions (probe.py #6-#10)
# ─────────────────────────────────────────────────────────────────────────────

def test_review_queue_preserves_existing_approval_on_reenqueue(tmp_path):
    """probe #6: Re-enqueuing an APPROVED item must never reset reviewer decision or metadata."""
    q_path = tmp_path / "queue.json"
    q = HumanReviewQueue(q_path)
    q.check_and_enqueue("obs_1", {"file_name": "a.pdf"}, force=True)
    q.approve("obs_1", "dr-seismo", "Verified against field photo")

    q.check_and_enqueue("obs_1", {"file_name": "a.pdf", "rerun": True}, force=True)
    item = q.get_item("obs_1")
    assert item is not None
    assert item.status == "APPROVED"
    assert item.reviewer_id == "dr-seismo"
    assert item.reviewer_notes == "Verified against field photo"


def test_review_queue_fails_loudly_on_corrupt_json_without_overwriting(tmp_path):
    """probe #7: Corrupt JSON file must raise ReviewQueueCorruptionError and preserve file bytes."""
    q_path = tmp_path / "queue.json"
    q_path.write_text("{broken json", encoding="utf-8")

    with pytest.raises(ReviewQueueCorruptionError):
        HumanReviewQueue(q_path)

    assert q_path.read_text(encoding="utf-8") == "{broken json"


def test_review_queue_propagates_save_errors_loudly(tmp_path):
    """probe #8: Unwriteable persistence path (e.g. directory) must raise OSError, never silently succeed."""
    dir_path = tmp_path / "not_a_file"
    dir_path.mkdir()

    with pytest.raises(IsADirectoryError):
        HumanReviewQueue(dir_path)


def test_review_queue_rejects_invalid_mmi_and_null_island_overrides(tmp_path):
    """probe #9 & #10: Reject MMI=99 and Null Island (0, 0) coordinate overrides."""
    q = HumanReviewQueue(tmp_path / "queue.json")
    q.check_and_enqueue("obs_1", {}, force=True)

    with pytest.raises(ValueError):
        q.override_mmi("obs_1", "expert", 99.0, "out of scale")
    with pytest.raises(ValueError):
        q.override_mmi("obs_1", "expert", float("nan"), "nan")
    with pytest.raises(ValueError):
        q.override_coordinates("obs_1", "expert", 0.0, 0.0, "null island")
    with pytest.raises(ValueError):
        q.override_coordinates("obs_1", "expert", 95.0, 10.0, "bad latitude")


def test_review_queue_overrides_apply_downstream_in_shakemap_exporter(tmp_path):
    """Expert MMI and coordinate overrides must directly flow into exported agent_mmi_dat.json."""
    q = HumanReviewQueue(tmp_path / "queue.json")
    obs = {
        "observation_id": "abc1234567890def",
        "event_id": "us7000pn9s",
        "file_name": "site_a.pdf",
        "status": "REVIEW_REQUIRED",
        "provenance": {"execution_mode": "live", "prompt_version": "canonical_v1"},
        "seismic_intensity": {"mmi_estimation": 9.2, "confidence": 0.65},
        "geographic_resolution": {
            "coordinates": None,
            "precision_level": "unknown",
            "has_exportable_site_coordinates": False,
        },
        "human_in_the_loop": {"review_required": True, "review_status": "UNREVIEWED"},
    }
    q.check_and_enqueue("abc1234567890def", obs, force=True)
    q.override_mmi("abc1234567890def", "expert_seismologist", 7.8, "Adjusted for poor masonry")
    q.override_coordinates("abc1234567890def", "expert_seismologist", 21.8804, 95.9849, "Verified GPS pin")

    exporter = ShakeMapExporter(
        event_id="us7000pn9s",
        uncertainty_strategy=UncertaintyStrategy.EXPERT_SPECIFIED,
        default_stddev=0.5,
        output_dir=tmp_path,
    )
    obs["custom_stddev"] = 0.42
    stats = exporter.export_observations(
        [obs],
        output_dir=tmp_path,
        require_expert_approval=True,
        review_queue=q,
    )
    assert stats["exported_count"] == 1

    geojson = json.loads((tmp_path / "agent_mmi_dat.json").read_text(encoding="utf-8"))
    feat = geojson["features"][0]
    assert feat["properties"]["intensity"] == 7.8
    assert feat["properties"]["intensity_stddev"] == 0.42
    assert feat["properties"]["expert_approved"] is True
    assert feat["properties"]["expert_overridden"] is True
    assert len(feat["properties"]["code"]) == 16  # 64-bit observation ID
    assert feat["geometry"]["coordinates"] == [95.9849, 21.8804]


# ─────────────────────────────────────────────────────────────────────────────
# 3. Coordinate Parsing & Bounds Validation Regressions (probe.py #11-#14, #18)
# ─────────────────────────────────────────────────────────────────────────────

def test_coordinate_parsing_rejects_audit_false_positives():
    """probe #11-#14: Reject adjacent numbers, invalid DMS, leading-digit truncation, and bare table pairs."""
    assert parse_coordinates_from_text("Unit 21 95 had cracks") is None
    assert parse_dms("21°75'10\"N, 95°59'5\"E") is None
    assert parse_directional_decimal("121.88035° N, 95.98488° E") is None
    assert parse_labeled_coordinate_pairs("Table values 21.12345, 95.54321") is None
    assert parse_coordinates_from_text("Table values 21.12345, 95.54321") is None

    # Valid coordinates still parse accurately
    valid_dms = parse_dms("21°52'49\"N, 95°59'5\"E")
    assert valid_dms is not None
    assert abs(valid_dms[0] - 21.880278) < 1e-4

    valid_dir = parse_directional_decimal("21.88035° N, 95.98488° E")
    assert valid_dir is not None
    assert valid_dir[0] == pytest.approx(21.88035, abs=1e-5)

    valid_labeled = parse_labeled_coordinate_pairs("Geolocation: 21.88035, 95.98488")
    assert valid_labeled is not None
    assert valid_labeled[0] == pytest.approx(21.88035, abs=1e-5)


def test_validate_coordinates_sets_is_within_regional_bounds_false():
    """probe #18: Out-of-region coordinates must explicitly set is_within_regional_bounds = False."""
    c = validate_coordinates(Coordinates(latitude=40.0, longitude=95.0), region_bounds=MYANMAR_BOUNDS)
    assert c.is_valid is False
    assert c.is_within_regional_bounds is False


# ─────────────────────────────────────────────────────────────────────────────
# 4. Temporal Extraction Regressions (probe.py #15-#17)
# ─────────────────────────────────────────────────────────────────────────────

def test_temporal_distinguishes_exif_modify_date_from_datetime_original(tmp_path):
    """probe #15: Photo captured in 2019 (DateTimeOriginal) and re-saved in 2025 (IFD0 DateTime) must fail T0 check."""
    p = tmp_path / "recycled.jpg"
    img = Image.new("RGB", (16, 16))
    exif = img.getexif()
    exif[306] = "2025:04:01 00:00:00"  # IFD0 ModifyDate
    exif[34665] = {36867: "2019:01:01 00:00:00"}  # Exif sub-IFD DateTimeOriginal
    img.save(p, exif=exif)

    res = extract_timestamp(file_path=p, origin_time_utc="2025-03-28T06:20:52Z")
    assert res["status"] == "CONTRADICTS_EVENT_TIME"
    assert res["timestamp_source"] == "exif_datetime_original"
    assert res["observed_timestamp_utc"].startswith("2019-01-01")

    # If ONLY IFD0 ModifyDate exists (no DateTimeOriginal), capture time must remain UNKNOWN
    p_edit = tmp_path / "edit_only.jpg"
    img2 = Image.new("RGB", (16, 16))
    exif2 = img2.getexif()
    exif2[306] = "2025:04:01 00:00:00"
    img2.save(p_edit, exif=exif2)
    res_edit = extract_timestamp(file_path=p_edit, origin_time_utc="2025-03-28T06:20:52Z")
    assert res_edit["status"] == "UNKNOWN"
    assert res_edit["is_capture_time"] is False


def test_temporal_timezone_offset_and_historical_text_handling():
    """probe #16 & #17: Timezone offsets convert accurately to UTC; historical text dates do not auto-reject."""
    # 2025-03-28T12:00:00+08:00 == 04:00:00Z, which is BEFORE 06:20:52Z!
    tz_res = extract_timestamp(
        reported_timestamp="2025-03-28T12:00:00+08:00",
        origin_time_utc="2025-03-28T06:20:52Z",
    )
    assert tz_res["observed_timestamp_utc"] == "2025-03-28T04:00:00+00:00"
    assert tz_res["status"] == "CONTRADICTS_EVENT_TIME"

    # Without an explicit reported_timestamp, no narrative date scraping falsely rejects the doc
    no_ts = extract_timestamp(origin_time_utc="2025-03-28T06:20:52Z")
    assert no_ts["status"] == "UNKNOWN"


# ─────────────────────────────────────────────────────────────────────────────
# 5. Validation & Physics Regressions (probe.py #18-#21)
# ─────────────────────────────────────────────────────────────────────────────

def _dummy_prepared(lat=21.88, lon=95.98) -> PreparedObservation:
    ev = EvidenceBundle(
        file_path="/tmp/sample.jpg",
        file_name="sample.jpg",
        media_type="image",
        mime_type="image/jpeg",
        sha256="b" * 64,
        file_size_bytes=512,
    )
    coords = (
        {"latitude": lat, "longitude": lon, "precision_level": "user_supplied_point", "confidence": 1.0}
        if lat is not None and lon is not None
        else None
    )
    return PreparedObservation(evidence=ev, coordinates=coords, coordinate_provenance="USER_PROVIDED" if coords else "UNKNOWN")


def test_validation_never_passes_out_of_region_or_sparse_evidence():
    """probe #18 & #19: Out-of-region coords and sparse damage descriptions must require review, never ESTIMATED."""
    ev_cfg = EventConfig.myanmar_2025()

    rec_oor = finalize_observation(
        _dummy_prepared(lat=40.0, lon=95.0),
        ModelAssessment(
            authenticity_assessment="AUTHENTIC_CANDIDATE",
            relevance_decision="ESTIMABLE",
            abstained=False,
            damage_description="Substantial unreinforced masonry wall collapse observed.",
            damage_mechanism="shaking",
            mmi_estimation=7.5,
            raw_uncalibrated_confidence=0.9,
        ),
        event=ev_cfg,
    )
    assert rec_oor.status == "REVIEW_REQUIRED"
    assert "COORDINATES_OUT_OF_REGION" in rec_oor.flags
    assert rec_oor.export_eligible is False

    rec_sparse = finalize_observation(
        _dummy_prepared(lat=21.88, lon=95.98),
        ModelAssessment(
            authenticity_assessment="AUTHENTIC_CANDIDATE",
            relevance_decision="ESTIMABLE",
            abstained=False,
            damage_description="",
            damage_mechanism="shaking",
            mmi_estimation=7.0,
            raw_uncalibrated_confidence=0.9,
        ),
        event=ev_cfg,
    )
    assert rec_sparse.status == "REVIEW_REQUIRED"
    assert "SPARSE_DAMAGE_EVIDENCE" in rec_sparse.flags
    assert rec_sparse.export_eligible is False


def test_physics_warning_never_applies_rrup_thresholds_to_repi():
    """probe #20 & #21: Without a finite-fault mesh, Repi=390 km MUST NOT emit PHYSICS_RRUP_ANOMALY; negation is not faulting."""
    ev_cfg = EventConfig(
        event_id="us7000pn9s",
        region_bounds=MYANMAR_BOUNDS,
        epicenter=(22.011, 95.9363, 10.0),  # Epicenter only, NO finite-fault mesh
    )
    rec = finalize_observation(
        _dummy_prepared(lat=18.5, lon=95.9363),
        ModelAssessment(
            authenticity_assessment="AUTHENTIC_CANDIDATE",
            relevance_decision="ESTIMABLE",
            abstained=False,
            damage_description="Total structural collapse; no surface rupture was observed.",
            damage_mechanism="shaking",
            mmi_estimation=9.0,
            raw_uncalibrated_confidence=0.88,
        ),
        event=ev_cfg,
    )
    assert rec.distances["rrup_km"] is None
    assert rec.distances["repi_km"] == pytest.approx(390.4, abs=1.0)
    assert "PHYSICS_RRUP_ANOMALY" not in rec.flags
    assert "NON_SHAKING_MECHANISM" not in rec.flags


# ─────────────────────────────────────────────────────────────────────────────
# 6. Finite-Fault Geometry Regressions (probe.py #22-#23)
# ─────────────────────────────────────────────────────────────────────────────

def test_degenerate_rupture_triangle_does_not_raise_zero_division():
    """probe #22: Repeated/collinear vertices must compute exact finite distance without ZeroDivisionError."""
    d = point_triangle_distance_3d((0.5, 1.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1.0, 0.0, 0.0))
    assert math.isfinite(d)
    assert d == pytest.approx(1.0, abs=1e-6)


def test_linestring_rupture_uses_exact_segments_not_filled_triangles():
    """probe #23 + Finding #6: LineString computes exact 3D trace distance (rtrace_km), NOT finite-surface Rrup or filled triangles."""
    ls_two = {
        "features": [{"geometry": {"type": "LineString", "coordinates": [[95.0, 21.0, 0.0], [95.0, 22.0, 0.0]]}}]
    }
    tris_2, segs_2, _, _ = extract_rupture_geometry(ls_two)
    assert len(tris_2) == 0
    assert len(segs_2) == 1
    calc_2 = RrupCalculator(rupture_geojson=ls_two)
    assert calc_2.has_rupture is False
    assert calc_2.has_fault_trace is True
    assert calc_2.calculate_rrup(21.5, 95.0) is None
    assert calc_2.calculate_trace_distance(21.5, 95.0) == pytest.approx(0.0, abs=0.05)

    ls_three = {
        "features": [
            {"geometry": {"type": "LineString", "coordinates": [[95.0, 21.0, 0.0], [95.0, 22.0, 0.0], [96.0, 22.0, 0.0]]}}
        ]
    }
    tris_3, segs_3, _, _ = extract_rupture_geometry(ls_three)
    assert len(tris_3) == 0  # Must NOT fill an L-shaped trace into a solid triangle!
    assert len(segs_3) == 2
    assert len(extract_rupture_mesh_triangles(ls_three)[0]) == 0
    calc_3 = RrupCalculator(rupture_geojson=ls_three)
    # Interior of the L-bend (21.5, 95.5) is ~52 km from both legs, NOT 0 km as a filled triangle would claim!
    rtrace_interior = calc_3.calculate_trace_distance(21.5, 95.5)
    assert calc_3.calculate_rrup(21.5, 95.5) is None
    assert rtrace_interior is not None
    assert rtrace_interior > 45.0


# ─────────────────────────────────────────────────────────────────────────────
# 7. Independent Review Findings on 3b51b42 (Items #1-#7)
# ─────────────────────────────────────────────────────────────────────────────

def test_finding_1_single_attempt_provider_and_batch_retry_telemetry(tmp_path):
    """Finding #1: Provider executes a single bounded attempt (no hidden retries) and logs every failed/succeeded attempt."""
    from types import SimpleNamespace
    from mmigram.inference import gemini_provider as gp

    attempts = 0

    class MockModels:
        def generate_content(self, model, contents, config):
            nonlocal attempts
            attempts += 1
            if attempts < 4:
                raise RuntimeError("429 RESOURCE_EXHAUSTED: rate limit")
            return SimpleNamespace(
                text='{"ok": true}',
                usage_metadata=SimpleNamespace(
                    prompt_token_count=1000,
                    candidates_token_count=200,
                    thoughts_token_count=300,
                    cached_content_token_count=0,
                    total_token_count=1500,
                ),
            )

    mock_client = SimpleNamespace(models=MockModels())
    gp.set_genai_client(mock_client)
    gp.reset_session_telemetry()

    try:
        # Provider itself MUST fail immediately on attempt 1 (no hidden 4-attempt inner loop!)
        with patch.object(gp, "build_generation_config", return_value={"max_output_tokens": 2048}):
            with pytest.raises(RuntimeError, match="429"):
                gp.generate_content_with_telemetry(["prompt"], max_output_tokens=2048)

        assert attempts == 1
        sess = gp.get_session_telemetry()
        assert sess["calls"] == 1
        assert sess["failed_calls"] == 1
        assert len(sess["invocations"]) == 1
        assert sess["invocations"][0]["status"] == "failed"

        # Now let BatchRunner own retries (remaining 2 failures + 1 success = 3 attempts in this batch)
        sample = tmp_path / "item.pdf"
        sample.write_text("evidence", encoding="utf-8")
        cfg = BatchRunnerConfig(
            output_dir=tmp_path / "out",
            checkpoint_path=tmp_path / "ckpt.json",
            max_retries=3,
            backoff_factor=0.0,
            batch_pace_seconds=0.0,
            failed_request_cost_usd=0.01,
            budget_limit_usd=5.0,
        )

        class ProviderBackedPipeline:
            def process(self, path):
                with patch.object(gp, "build_generation_config", return_value={"max_output_tokens": 2048}):
                    _text, tel = gp.generate_content_with_telemetry(["prompt"], max_output_tokens=2048)
                return {"status": "ESTIMATED", "provenance": {"token_usage": tel}}

        runner = BatchRunner(cfg, dry_run=False)
        runner.process_batch([sample], pipeline_factory=lambda: ProviderBackedPipeline())

        assert attempts == 4
        assert runner.accounting.api_calls == 3  # 2 failed + 1 succeeded inside batch
        assert runner.accounting.failed_calls == 2
        assert runner.accounting.failed_request_cost_usd == pytest.approx(0.02, abs=1e-6)
        assert runner.accounting.estimated_cost_usd > 0.02
    finally:
        gp.set_genai_client(None)


def test_finding_2_checkpoint_compatibility_key_and_legacy_seed_rejection(tmp_path):
    """Finding #2: Changing event, provider, model, thinking, scale, prompt version, or context invalidates cache reuse."""
    sample = tmp_path / "same_bytes.jpg"
    sample.write_bytes(b"\xff\xd8\xff\xe0same-photo-bytes")

    base_cfg = BatchRunnerConfig(
        output_dir=tmp_path / "out",
        checkpoint_path=tmp_path / "ckpt.json",
        event_id="us7000pn9s",
        provider="ai_studio",
        model_id="gemini-3.8-flash",
        thinking_level="HIGH",
        scale_id="usgs_10level_v1",
        prompt_version="canonical_v1",
        batch_pace_seconds=0.0,
    )
    r_base = BatchRunner(base_cfg, dry_run=True)
    k_base, sha = r_base.item_key_for_path(sample)

    # Different event, thinking, prompt version, or context -> distinct keys
    variants = [
        BatchRunnerConfig(**{**base_cfg.__dict__, "event_id": "us_other"}),
        BatchRunnerConfig(**{**base_cfg.__dict__, "provider": "vertex_ai"}),
        BatchRunnerConfig(**{**base_cfg.__dict__, "thinking_level": "LOW"}),
        BatchRunnerConfig(**{**base_cfg.__dict__, "scale_id": "full_12level_v1"}),
        BatchRunnerConfig(**{**base_cfg.__dict__, "prompt_version": "canonical_v2"}),
    ]
    for vcfg in variants:
        kv, _ = BatchRunner(vcfg, dry_run=True).item_key_for_path(sample)
        assert kv != k_base

    k_ctx, _ = r_base.item_key_for_path(sample, context={"caption": "Different caption"})
    assert k_ctx != k_base

    # Legacy pre-canonical record (missing prompt_version) MUST be rejected by seed_completed_records
    live_runner = BatchRunner(base_cfg, dry_run=False)
    legacy_record = {
        "file_name": "same_bytes.jpg",
        "sha256": sha,
        "event_id": "us7000pn9s",
        "model_identifier": "gemini-3.8-flash",
        "dry_run": False,
        "provenance": {"provider": "ai_studio", "thinking_level": "HIGH", "scale_id": "usgs_10level_v1"},
    }
    with pytest.raises(ValueError, match="prompt_version"):
        live_runner.seed_completed_records([legacy_record])


def test_finding_3_review_invalidation_on_event_change_and_distance_updates(tmp_path):
    """Finding #3: Event/provenance change invalidates active approval (keeping history); coord override updates/invalidates distances."""
    q = HumanReviewQueue(tmp_path / "queue.json")
    obs_e1 = {
        "observation_id": "obs_rev_1",
        "event_id": "us7000pn9s",
        "sha256": "c" * 64,
        "model_identifier": "gemini-3.8-flash",
        "provenance": {"prompt_version": "canonical_v1"},
        "seismic_intensity": {"mmi_estimation": 8.0, "confidence": 0.85},
        "geographic_resolution": {
            "coordinates": {"latitude": 21.88, "longitude": 95.98},
            "rrup_km": 12.3,
            "repi_km": 15.0,
        },
        "distances": {"rrup_km": 12.3, "repi_km": 15.0},
    }
    q.check_and_enqueue("obs_rev_1", obs_e1, force=True)
    q.approve("obs_rev_1", "dr-seismo", "Approved for Myanmar event")
    assert q.get_item("obs_rev_1").status == "APPROVED"

    # Re-enqueue with DIFFERENT event_id -> active approval invalidated, prior decision preserved in history!
    obs_e2 = dict(obs_e1, event_id="us_different_event")
    item_after = q.check_and_enqueue("obs_rev_1", obs_e2, force=True)
    assert item_after.status == "UNREVIEWED"
    assert item_after.reviewer_id is None
    assert len(item_after.decision_history) == 1
    assert item_after.decision_history[0]["status"] == "APPROVED"
    assert item_after.decision_history[0]["reviewer_id"] == "dr-seismo"

    # Coordinate override WITHOUT RrupCalculator -> stale distances explicitly invalidated to None
    q.override_coordinates("obs_rev_1", "dr-seismo", 21.50, 96.10, "Corrected GPS")
    applied_no_calc = q.apply_to_observation(obs_e2, item_id="obs_rev_1", rrup_calculator=None)
    assert applied_no_calc["geographic_resolution"]["rrup_km"] is None
    assert applied_no_calc["geographic_resolution"]["repi_km"] is None
    assert applied_no_calc["distances"]["distance_source"] == "invalidated_after_coordinate_override"

    # Coordinate override WITH RrupCalculator -> distances recomputed accurately for new coordinates
    calc = RrupCalculator(epicenter=(22.011, 95.9363, 10.0))
    applied_with_calc = q.apply_to_observation(obs_e2, item_id="obs_rev_1", rrup_calculator=calc)
    assert applied_with_calc["geographic_resolution"]["distances_recomputed_after_override"] is True
    assert applied_with_calc["geographic_resolution"]["repi_km"] == pytest.approx(59.3, abs=1.0)


def test_finding_4_output_consistency_rejects_not_estimable_with_mmi_and_bad_confidence():
    """Finding #4: NOT_ESTIMABLE + MMI 6.0 + confidence 1.5 MUST be REJECTED and never export_eligible."""
    contradictory = ModelAssessment(
        authenticity_assessment="AUTHENTIC_CANDIDATE",
        relevance_decision="NOT_ESTIMABLE",
        abstained=False,
        damage_description="Regional PGA contour map showing synthetic contours.",
        damage_mechanism="none",
        mmi_estimation=6.0,
        raw_uncalibrated_confidence=1.5,
    )
    rec = finalize_observation(_dummy_prepared(), contradictory, event=EventConfig.myanmar_2025())
    assert rec.status == "REJECTED"
    assert rec.export_eligible is False
    assert "INCONSISTENT_NOT_ESTIMABLE_WITH_MMI" in rec.flags
    assert "INVALID_CONFIDENCE_RANGE" in rec.flags

    # Also verify abstained=True paired with numeric MMI is REJECTED
    bad_abstain = ModelAssessment(
        authenticity_assessment="AUTHENTIC_CANDIDATE",
        relevance_decision="ESTIMABLE",
        abstained=True,
        damage_description="Substantial masonry damage described in report.",
        damage_mechanism="shaking",
        mmi_estimation=5.5,
        raw_uncalibrated_confidence=0.8,
    )
    rec2 = finalize_observation(_dummy_prepared(), bad_abstain, event=EventConfig.myanmar_2025())
    assert rec2.status == "REJECTED"
    assert "INCONSISTENT_ABSTAINED_WITH_MMI" in rec2.flags


def test_finding_5_shakemap_exporter_enforces_event_id_and_blocks_offline_replay(tmp_path):
    """Finding #5: Exporter rejects mismatched event_id and blocks offline_replay from scientific exports."""
    replay_obs = {
        "observation_id": "replay_01",
        "event_id": "us_wrong_event",
        "file_name": "replay.pdf",
        "status": "ESTIMATED",
        "model_identifier": "gemini-3.8-flash:offline_replay",
        "provenance": {"execution_mode": "offline_replay"},
        "seismic_intensity": {"mmi_estimation": 7.0, "confidence": 0.9},
        "geographic_resolution": {
            "coordinates": {"latitude": 21.88, "longitude": 95.98},
            "precision_level": "site_decimal",
            "has_exportable_site_coordinates": True,
            "coordinates_disagree": False,
        },
        "human_in_the_loop": {"review_required": False, "review_status": "APPROVED"},
    }

    exporter = ShakeMapExporter(event_id="us7000pn9s", output_dir=tmp_path)
    stats = exporter.export_observations([replay_obs], output_dir=tmp_path, require_expert_approval=True)
    assert stats["exported_count"] == 0
    assert stats["excluded_count"] == 1
    audit = json.loads((tmp_path / "excluded_observations.json").read_text(encoding="utf-8"))
    reasons = audit["excluded_observations"][0]["reason"]
    assert "EVENT_ID_MISMATCH" in reasons
    assert "NON_LIVE_OBSERVATION" in reasons

    # Even with matching event_id, offline_replay is still blocked in scientific mode
    matching_replay = dict(replay_obs, event_id="us7000pn9s")
    stats_sci = exporter.export_observations([matching_replay], output_dir=tmp_path / "sci", require_expert_approval=True)
    assert stats_sci["exported_count"] == 0

    # Explicitly opting into exploratory non-live export succeeds with clear non-scientific labeling
    stats_exp = exporter.export_observations(
        [matching_replay],
        output_dir=tmp_path / "exp",
        require_expert_approval=False,
        allow_non_live_exploratory=True,
    )
    assert stats_exp["exported_count"] == 1
    exp_geo = json.loads((tmp_path / "exp" / "agent_mmi_dat.json").read_text(encoding="utf-8"))
    assert exp_geo["metadata"]["dataset_type"] == "exploratory_non_live_artifact"
    assert exp_geo["metadata"]["contains_non_live_records"] is True
    assert exp_geo["features"][0]["properties"]["scientific_use_allowed"] is False


def test_finding_6_trace_only_geometry_does_not_trigger_finite_surface_rrup_threshold():
    """Finding #6: Finite-surface Rrup anomaly threshold must NOT trigger when only LineString trace geometry exists."""
    ls_rupture = {
        "features": [{"geometry": {"type": "LineString", "coordinates": [[95.0, 21.0, 0.0], [95.0, 22.0, 0.0]]}}]
    }
    ev_cfg = EventConfig(event_id="us7000pn9s", region_bounds=MYANMAR_BOUNDS, rupture_geojson=ls_rupture)
    # Site at (21.5, 97.5) is ~260 km east of the 1D trace -> rtrace_km > 150, but rrup_km is None!
    rec = finalize_observation(
        _dummy_prepared(lat=21.5, lon=97.5),
        ModelAssessment(
            authenticity_assessment="AUTHENTIC_CANDIDATE",
            relevance_decision="ESTIMABLE",
            abstained=False,
            damage_description="Heavy unreinforced brick collapse across residential block.",
            damage_mechanism="shaking",
            mmi_estimation=9.0,
            raw_uncalibrated_confidence=0.85,
        ),
        event=ev_cfg,
    )
    assert rec.distances["rrup_km"] is None
    assert rec.distances["rtrace_km"] is not None and rec.distances["rtrace_km"] > 200.0
    assert rec.distances["distance_source"] == "fault_trace_linestring"
    assert "PHYSICS_RRUP_ANOMALY" not in rec.flags


def test_finding_7_archive_protection_and_retired_redundant_scripts():
    """Finding #7: BatchRunner refuses to write into protected historical archive dirs, and redundant scripts are retired."""
    repo_root = Path(__file__).resolve().parent.parent
    assert not (repo_root / "scripts" / "run_gemini_pilot.py").exists()
    assert not (repo_root / "scripts" / "analyze_social_photos.py").exists()

    for protected in (
        repo_root / "data" / "events" / "us7000pn9s" / "full_dataset_results",
        repo_root / "data" / "events" / "us7000pn9s" / "live_pilot_results",
        repo_root / "presentation_assets" / "social_demo_live",
    ):
        with pytest.raises(PermissionError, match="protected historical archive"):
            BatchRunner(BatchRunnerConfig(output_dir=protected), dry_run=True)

