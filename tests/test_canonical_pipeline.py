"""
End-to-End Scientific Invariant Tests for the Canonical 3-Stage MMI-Gram Pipeline.

Demonstrates:
  1. PDFs, photographs, and videos all flow through ONE canonical MMIGramPipeline and
     ONE CanonicalMMIEstimator (shared reference scale, core instructions, schema,
     validation, provenance, and review/export policy).
  2. Visually rich documents with unrecognized terminology are NEVER blocked before
     reaching the multimodal estimator (no keyword-based relevance deferral).
  3. Offline mode without a matching SHA-256 replay record produces explicit ABSTAINED
     with mmi_estimation=None — NEVER fabricated fallback values (e.g., 5.0 / 0.0 / 0.8).
  4. Offline replay is strictly SHA-256 keyed (never filename keyed).
  5. Unified CLI commands execute cleanly offline.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from PIL import Image

from mmigram.cli import main as cli_main
from mmigram.core.models import EventConfig
from mmigram.review.queue import HumanReviewQueue
from mmigram.workflow.pipeline import MMIGramPipeline


def _make_sample_image(path: Path, color=(120, 40, 40)) -> Path:
    img = Image.new("RGB", (64, 64), color=color)
    img.save(path, format="JPEG")
    return path


def _make_sample_pdf(path: Path, text: str) -> Path:
    """Write a minimal valid PDF with Helvetica Type1 font so pypdf extracts text reliably."""
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 20 260 Td ({safe}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 300] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        f"5 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("latin-1") + stream + b"\nendstream\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n".encode("latin-1"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
    )
    path.write_bytes(bytes(out))
    return path


def test_pdf_and_photograph_use_one_canonical_estimator_and_shared_contract(tmp_path):
    """Prove PDF and photograph inputs traverse the identical estimator, reference scale, and schema."""
    photo_path = _make_sample_image(tmp_path / "field_photo.jpg")
    pdf_path = _make_sample_pdf(tmp_path / "recon_note.pdf", "Geolocation: 21.8804, 95.9849 unusual local term only")

    captured_prompts = []

    def mock_invoker(prompt: str, prepared):
        captured_prompts.append((prepared.evidence.media_type, prompt))
        payload = {
            "authenticity_assessment": "AUTHENTIC_CANDIDATE",
            "authenticity_reasoning": "Consistent photographic lighting and textures.",
            "authenticity_indicators": [],
            "relevance_decision": "ESTIMABLE",
            "relevance_reasoning": "Clear structural damage evidence.",
            "abstained": False,
            "abstention_reason": None,
            "damage_description": "Cracked unreinforced brick infill walls and fallen plaster debris.",
            "damage_mechanism": "shaking",
            "mmi_estimation": 7.2,
            "raw_uncalibrated_confidence": 0.84,
            "supporting_evidence": ["diagonal shear cracks", "fallen plaster"],
            "structural_vulnerabilities": ["unreinforced masonry"],
            "building_type": "residential",
            "building_materials": "brick masonry",
            "location_clue_text": None,
            "model_inferred_coordinates": None,
            "scientific_limitations": ["single angle"],
            "reasoning": "Matches MMI VII indicators for unreinforced masonry.",
        }
        return json.dumps(payload), {"calls": 1, "prompt_tokens": 2000, "candidates_tokens": 300, "thoughts_tokens": 400}

    pipeline = MMIGramPipeline(
        event=EventConfig.myanmar_2025(),
        allow_live_api=False,
        custom_invoker=mock_invoker,
    )

    rec_pdf = pipeline.process(pdf_path)
    rec_photo = pipeline.process(photo_path, user_latitude=21.8804, user_longitude=95.9849)

    # Both modalities hit the exact same estimator instance (including PDF with zero damage keywords!)
    assert len(captured_prompts) == 2
    assert captured_prompts[0][0] == "pdf"
    assert captured_prompts[1][0] == "image"

    # Both prompts embed the exact same versioned 10-level USGS MMI reference definitions
    for _mod, prompt in captured_prompts:
        assert "usgs_10level_v1" in prompt
        assert "MMI 1 (" in prompt
        assert "MMI 10 (" in prompt
        assert "authenticity_assessment" in prompt
        assert "damage_mechanism" in prompt

    # Both records share the exact same canonical output schema and validation semantics
    assert rec_pdf.status == "ESTIMATED"
    assert rec_photo.status == "ESTIMATED"
    assert rec_pdf.seismic_intensity["mmi_estimation"] == 7.2
    assert rec_photo.seismic_intensity["mmi_estimation"] == 7.2
    assert rec_pdf.seismic_intensity["is_calibrated"] is False
    assert rec_photo.seismic_intensity["is_calibrated"] is False
    assert rec_pdf.export_eligible is True
    assert rec_photo.export_eligible is True


def test_offline_mode_without_fixture_abstains_cleanly_without_fabricated_mmi(tmp_path):
    """Without live API or matching SHA-256 replay, pipeline MUST abstain (never fabricate 5.0 or 0.8)."""
    photo = _make_sample_image(tmp_path / "unknown.jpg")
    pipeline = MMIGramPipeline(allow_live_api=False)
    rec = pipeline.process(photo)

    assert rec.status == "ABSTAINED"
    assert rec.seismic_intensity["abstained"] is True
    assert rec.seismic_intensity["mmi_estimation"] is None
    assert rec.seismic_intensity["confidence"] is None
    assert rec.geographic_resolution["coordinates"] is None
    assert rec.export_eligible is False


def test_offline_replay_is_keyed_by_sha256_not_filename(tmp_path):
    """Two files with the same filename but different bytes must NOT share an offline replay entry."""
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()
    img_a = _make_sample_image(dir_a / "photo.jpg", color=(10, 20, 30))
    img_b = _make_sample_image(dir_b / "photo.jpg", color=(200, 210, 220))

    sha_a = hashlib.sha256(img_a.read_bytes()).hexdigest()
    replay_map = {
        sha_a: {
            "authenticity_assessment": "AUTHENTIC_CANDIDATE",
            "authenticity_reasoning": "Real photo",
            "authenticity_indicators": [],
            "relevance_decision": "ESTIMABLE",
            "relevance_reasoning": "Shaking contents",
            "abstained": False,
            "damage_description": "Bottles knocked off supermarket shelves across floor.",
            "damage_mechanism": "shaking",
            "mmi_estimation": 5.2,
            "raw_uncalibrated_confidence": 0.78,
            "supporting_evidence": ["fallen bottles"],
            "structural_vulnerabilities": ["unrestrained shelves"],
            "scientific_limitations": ["indoor only"],
            "reasoning": "Matches MMI V contents effects.",
        }
    }

    pipeline = MMIGramPipeline(allow_live_api=False, offline_replay=replay_map)
    rec_a = pipeline.process(img_a)
    rec_b = pipeline.process(img_b)

    assert rec_a.seismic_intensity["mmi_estimation"] == 5.2
    assert rec_b.status == "ABSTAINED"
    assert rec_b.seismic_intensity["mmi_estimation"] is None


def test_cli_offline_end_to_end_workflows(tmp_path):
    """Verify supported CLI subcommands (check-config, analyze, batch dry-run, review, export-shakemap)."""
    photo = _make_sample_image(tmp_path / "demo.jpg")
    out_obs = tmp_path / "obs.json"
    queue_path = tmp_path / "review_queue.json"

    assert cli_main(["check-config"]) == 0
    # Live without --confirm-live-api must be rejected with non-zero exit code
    assert cli_main(["analyze", str(photo), "--live"]) == 2
    # Offline analyze works cleanly with zero network calls
    assert cli_main(["analyze", str(photo), "--review-queue", str(queue_path), "--output", str(out_obs)]) == 0
    assert out_obs.exists()
    obs_data = json.loads(out_obs.read_text(encoding="utf-8"))
    assert obs_data["status"] == "ABSTAINED"
    assert obs_data["seismic_intensity"]["mmi_estimation"] is None

    # Batch dry-run
    batch_out = tmp_path / "batch_out"
    assert cli_main(["batch", str(photo), "--output-dir", str(batch_out)]) == 0
    assert (batch_out / "batch_execution_inventory.json").exists()

    # Review override + exploratory ShakeMap export via CLI (offline record blocked from scientific export,
    # allowed only when explicitly requesting exploratory non-live export!)
    q = HumanReviewQueue(queue_path)
    obs_id = obs_data["observation_id"]
    q.check_and_enqueue(obs_id, obs_data, force=True)
    assert cli_main(["review", "--queue-file", str(queue_path), "override-mmi", obs_id, "--reviewer", "alice", "--mmi", "6.5", "--notes", "field verified"]) == 0
    assert cli_main(["review", "--queue-file", str(queue_path), "override-coords", obs_id, "--reviewer", "alice", "--lat", "21.8804", "--lon", "95.9849", "--notes", "gps verified"]) == 0
    assert cli_main(["review", "--queue-file", str(queue_path), "list"]) == 0

    sci_export_dir = tmp_path / "shakemap_scientific"
    assert cli_main([
        "export-shakemap",
        "--input", str(out_obs),
        "--output-dir", str(sci_export_dir),
        "--review-queue", str(queue_path),
        "--require-expert-approval",
    ]) == 0
    sci_exported = json.loads((sci_export_dir / "agent_mmi_dat.json").read_text(encoding="utf-8"))
    # Offline non-live observation MUST be blocked from scientific expert-approved export!
    assert sci_exported["metadata"]["count"] == 0

    exp_export_dir = tmp_path / "shakemap_exploratory"
    assert cli_main([
        "export-shakemap",
        "--input", str(out_obs),
        "--output-dir", str(exp_export_dir),
        "--review-queue", str(queue_path),
        "--allow-non-live-exploratory",
    ]) == 0
    exported = json.loads((exp_export_dir / "agent_mmi_dat.json").read_text(encoding="utf-8"))
    assert exported["metadata"]["count"] == 1
    assert exported["metadata"]["dataset_type"] == "exploratory_non_live_artifact"
    assert exported["features"][0]["properties"]["intensity"] == 6.5
    assert exported["features"][0]["properties"]["scientific_use_allowed"] is False

    # Single-file CLI shared budget ledger blocks live request when ceiling is reached
    ledger_path = tmp_path / "budget_ledger.json"
    ledger_path.write_text(json.dumps({"cumulative_cost_usd": 0.48}), encoding="utf-8")
    rc_budget = cli_main([
        "analyze",
        str(photo),
        "--live",
        "--confirm-live-api",
        "--budget-limit", "0.50",
        "--request-reservation", "0.05",
        "--budget-ledger", str(ledger_path),
    ])
    assert rc_budget == 3
