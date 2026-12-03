"""
Offline regression tests for Phase II minimal EvidenceBundle provenance contract
and publication-time vs. observation/capture-time temporal semantics.

Zero live API calls, zero scraping, zero network requests.
"""

from __future__ import annotations

import json
from pathlib import Path

from PIL import Image

from mmigram.core.models import EventConfig
from mmigram.inference.estimator import PROMPT_VERSION
from mmigram.ingestion.normalizer import normalize_input
from mmigram.preprocess.temporal import (
    EXIF_SUB_IFD_TAG,
    EXIF_TAG_DATETIME_ORIGINAL,
    EXIF_TAG_OFFSET_ORIGINAL,
    extract_timestamp,
)
from mmigram.workflow.batch_runner import build_item_key
from mmigram.workflow.pipeline import MMIGramPipeline


def _make_jpeg(path: Path, exif_datetime_original: str | None = None, offset: str | None = None) -> Path:
    img = Image.new("RGB", (64, 64), color=(140, 120, 100))
    if exif_datetime_original is not None:
        exif = img.getexif()
        sub = exif.get_ifd(EXIF_SUB_IFD_TAG)
        sub[EXIF_TAG_DATETIME_ORIGINAL] = exif_datetime_original
        if offset is not None:
            sub[EXIF_TAG_OFFSET_ORIGINAL] = offset
        img.save(path, format="JPEG", exif=exif)
    else:
        img.save(path, format="JPEG")
    return path


def _mock_invoker_capture(captured_prompts: list[str]):
    def _invoke(prompt: str, prepared):
        captured_prompts.append(prompt)
        payload = {
            "authenticity_assessment": "AUTHENTIC_CANDIDATE",
            "authenticity_reasoning": "Natural lighting and consistent geometry.",
            "authenticity_indicators": [],
            "relevance_decision": "ESTIMABLE",
            "relevance_reasoning": "Visible masonry cracking consistent with shaking.",
            "abstained": False,
            "abstention_reason": None,
            "damage_description": "Diagonal shear cracks in unreinforced masonry exterior wall.",
            "damage_mechanism": "shaking",
            "mmi_estimation": 6.8,
            "raw_uncalibrated_confidence": 0.80,
            "supporting_evidence": ["diagonal masonry cracks"],
            "structural_vulnerabilities": ["unreinforced masonry"],
            "building_type": "residential",
            "building_materials": "brick",
            "location_clue_text": "Mandalay",
            "model_inferred_coordinates": None,
            "scientific_limitations": ["no EXIF timestamp"],
            "reasoning": "Consistent with MMI VI-VII.",
        }
        return json.dumps(payload), {
            "calls": 1,
            "prompt_tokens": 1600,
            "candidates_tokens": 220,
            "thoughts_tokens": 300,
        }

    return _invoke


def test_post_event_publication_does_not_establish_post_event_capture(tmp_path):
    """A recycled photo published after T0 without EXIF/reported capture time must remain UNKNOWN."""
    photo = _make_jpeg(tmp_path / "social_post.jpg")
    ts = extract_timestamp(
        file_path=photo,
        reported_timestamp=None,
        published_timestamp="2025-03-28T07:15:00Z",  # 54 minutes after Myanmar T0
        origin_time_utc="2025-03-28T06:20:52Z",
    )
    assert ts["status"] == "UNKNOWN"
    assert ts["is_capture_time"] is False
    assert ts["observed_timestamp_utc"] is None
    assert ts["exif_capture_timestamp_utc"] is None
    assert ts["reported_capture_timestamp_utc"] is None
    assert ts["published_timestamp_utc"] == "2025-03-28T07:15:00+00:00"
    assert ts["timestamp_source"] == "published_timestamp_only"
    assert "does not establish post-event capture" in ts["reason"]


def test_pre_event_publication_contradicts_event_time_and_flags_stage3(tmp_path):
    """Evidence reliably published before T0 contradicts attribution to that earthquake."""
    photo = _make_jpeg(tmp_path / "old_post.jpg")
    ts = extract_timestamp(
        file_path=photo,
        reported_timestamp=None,
        published_timestamp="2025-03-27T12:00:00Z",  # 18 hours before T0
        origin_time_utc="2025-03-28T06:20:52Z",
    )
    assert ts["status"] == "CONTRADICTS_EVENT_TIME"
    assert ts["is_capture_time"] is False
    assert ts["observed_timestamp_utc"] is None
    assert ts["published_timestamp_utc"] == "2025-03-27T12:00:00+00:00"
    assert "uncertainty" in ts["reason"].lower()

    captured: list[str] = []
    pipeline = MMIGramPipeline(
        event=EventConfig.myanmar_2025(),
        allow_live_api=False,
        custom_invoker=_mock_invoker_capture(captured),
    )
    rec = pipeline.process(
        photo,
        published_timestamp="2025-03-27T12:00:00Z",
        source_platform="x",
        source_record_id="19051234567890",
        user_latitude=21.9750,
        user_longitude=96.0833,
    )
    assert "TEMPORAL_CONTRADICTION" in rec.flags
    assert rec.status == "REVIEW_REQUIRED"
    assert rec.export_eligible is False


def test_exif_reported_and_published_timestamps_preserved_separately(tmp_path):
    """EXIF capture time, explicitly reported capture time, and publication time remain distinct."""
    photo = _make_jpeg(
        tmp_path / "exif_photo.jpg",
        exif_datetime_original="2025:03:28 13:30:00",
        offset="+06:30",  # 2025-03-28T07:00:00Z (post-event)
    )
    ts = extract_timestamp(
        file_path=photo,
        reported_timestamp="2025-03-28T07:05:00Z",
        published_timestamp="2025-03-28T08:00:00Z",
        origin_time_utc="2025-03-28T06:20:52Z",
    )
    assert ts["status"] == "POST_EVENT"
    assert ts["is_capture_time"] is True
    assert ts["timestamp_source"] == "exif_datetime_original"
    assert ts["exif_capture_timestamp_utc"] == "2025-03-28T07:00:00+00:00"
    assert ts["reported_capture_timestamp_utc"] == "2025-03-28T07:05:00+00:00"
    assert ts["published_timestamp_utc"] == "2025-03-28T08:00:00+00:00"
    assert ts["observed_timestamp_utc"] == "2025-03-28T07:00:00+00:00"


def test_evidence_bundle_provenance_location_text_separation_and_prompt_version(tmp_path):
    """All 7 optional provenance fields are preserved, location_text is never promoted to numeric coords."""
    photo = _make_jpeg(tmp_path / "fb_damage.jpg")
    captured: list[str] = []

    pipeline = MMIGramPipeline(
        event=EventConfig.myanmar_2025(),
        allow_live_api=False,
        custom_invoker=_mock_invoker_capture(captured),
    )
    rec = pipeline.process(
        photo,
        caption="Cracked wall reported after shaking",
        source_url="https://example.org/post/123",
        source_attribution="Public regional news page",
        published_timestamp="2025-03-28T09:10:00Z",
        collected_timestamp="2026-12-03T06:00:00Z",
        source_platform="facebook",
        source_record_id="fb_post_98765",
        source_language="my",
        location_text="Mandalay, Myanmar",
        license_or_terms="meta_content_library_restricted_research_only",
    )

    # Location text preserved separately; numeric coordinates remain strictly None
    assert rec.geographic_resolution["location_text"] == "Mandalay, Myanmar"
    assert rec.geographic_resolution["coordinates"] is None
    assert "COORDINATES_UNKNOWN" in rec.flags
    assert rec.export_eligible is False

    # All 7 provenance fields preserved in ObservationRecord.provenance & EvidenceBundle
    ev_dict = rec.prepared["evidence"]
    for field_name, expected in (
        ("published_timestamp", "2025-03-28T09:10:00Z"),
        ("collected_timestamp", "2026-12-03T06:00:00Z"),
        ("source_platform", "facebook"),
        ("source_record_id", "fb_post_98765"),
        ("source_language", "my"),
        ("location_text", "Mandalay, Myanmar"),
        ("license_or_terms", "meta_content_library_restricted_research_only"),
    ):
        assert ev_dict[field_name] == expected
        assert rec.provenance[field_name] == expected

    # Prompt version bumped and supplied context distinguishes publication time & unverified location text
    assert PROMPT_VERSION == "canonical_v1.1"
    assert rec.provenance["prompt_version"] == "canonical_v1.1"
    assert len(captured) == 1
    assert "NOT verified capture time" in captured[0]
    assert "NOT verified numeric coordinates" in captured[0]
    assert "Mandalay, Myanmar" in captured[0]


def test_backward_compatibility_and_checkpoint_context_sensitivity(tmp_path):
    """Omitting new optional fields stays backward compatible; supplying them changes checkpoint identity."""
    photo = _make_jpeg(tmp_path / "plain.jpg")
    ev_default = normalize_input(photo)
    assert ev_default.published_timestamp is None
    assert ev_default.collected_timestamp is None
    assert ev_default.source_platform is None
    assert ev_default.source_record_id is None
    assert ev_default.source_language is None
    assert ev_default.location_text is None
    assert ev_default.license_or_terms is None

    sha = ev_default.sha256
    key_base = build_item_key(sha, "gemini-3.8-flash", dry_run=False, event_id="us7000pn9s", context=None)
    key_none_fields = build_item_key(
        sha,
        "gemini-3.8-flash",
        dry_run=False,
        event_id="us7000pn9s",
        context={"published_timestamp": None, "source_platform": None, "location_text": None},
    )
    assert key_base == key_none_fields

    key_with_pub = build_item_key(
        sha,
        "gemini-3.8-flash",
        dry_run=False,
        event_id="us7000pn9s",
        context={"published_timestamp": "2025-03-28T07:00:00Z", "source_platform": "x"},
    )
    key_with_loc = build_item_key(
        sha,
        "gemini-3.8-flash",
        dry_run=False,
        event_id="us7000pn9s",
        context={"published_timestamp": "2025-03-28T07:00:00Z", "source_platform": "x", "location_text": "Sagaing"},
    )
    key_old_prompt = build_item_key(
        sha,
        "gemini-3.8-flash",
        dry_run=False,
        event_id="us7000pn9s",
        prompt_version="canonical_v1",
        context=None,
    )
    assert key_with_pub != key_base
    assert key_with_loc != key_with_pub
    assert key_old_prompt != key_base
