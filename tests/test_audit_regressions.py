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
        "file_name": "site_a.pdf",
        "status": "REVIEW_REQUIRED",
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
    """probe #23: 2-vertex LineString computes Rrup (not Repi fallback); 3-vertex LineString uses 2 segments, not a filled triangle."""
    ls_two = {
        "features": [{"geometry": {"type": "LineString", "coordinates": [[95.0, 21.0, 0.0], [95.0, 22.0, 0.0]]}}]
    }
    tris_2, segs_2, _, _ = extract_rupture_geometry(ls_two)
    assert len(tris_2) == 0
    assert len(segs_2) == 1
    calc_2 = RrupCalculator(rupture_geojson=ls_two)
    assert calc_2.has_rupture is True
    # Point right on midpoint of fault trace -> Rrup == 0.0 km
    assert calc_2.calculate_rrup(21.5, 95.0) == pytest.approx(0.0, abs=0.05)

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
    rrup_interior = calc_3.calculate_rrup(21.5, 95.5)
    assert rrup_interior is not None
    assert rrup_interior > 45.0
