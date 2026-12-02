"""
Offline Unit Tests for Manual Social Media Demonstration CLI Workflow.
"""

from __future__ import annotations
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image

from mmigram.workflow.social_demo import ManualSocialMediaWorkflow, ManualSocialPhotoInput
from mmigram.cli import build_parser


class TestManualSocialMediaWorkflow(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmpdir.name)
        self.img_path = self.tmp_path / "sample_damage.jpg"
        Image.new("RGB", (200, 150), color=(200, 200, 200)).save(self.img_path)

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_live_requires_explicit_confirm(self):
        with self.assertRaises(PermissionError):
            ManualSocialMediaWorkflow(dry_run=False, allow_live_api=False)

    def test_dry_run_preserves_missing_metadata_without_invention(self):
        wf = ManualSocialMediaWorkflow(dry_run=True)
        item = ManualSocialPhotoInput(
            image_path=str(self.img_path),
            case_id="TEST-MISSING",
            category="missing_geolocation",
            caption="Wall cracks observed; unknown village.",
            reported_timestamp=None,
            latitude=None,
            longitude=None,
            source_attribution="Test Source",
        )
        res = wf.analyze_photo(item)
        self.assertEqual(res["execution_mode"], "dry_run")
        self.assertEqual(res["mmi_result"]["status"], "ABSTAINED")
        self.assertIsNone(res["mmi_result"]["mmi_estimation"])
        self.assertFalse(res["mmi_result"]["is_calibrated"])
        self.assertIsNone(res["location_provenance"]["active_coordinates"])
        self.assertIn("UNKNOWN", res["location_provenance"]["provenance_status"])
        self.assertIn("UNREPORTED", res["supplied_metadata"]["reported_timestamp"])
        self.assertEqual(res["token_usage"]["calls"], 0)
        self.assertEqual(res["token_usage"]["estimated_cost_usd"], 0.0)

    def test_caption_coordinates_parsed_separately_when_user_coords_omitted(self):
        wf = ManualSocialMediaWorkflow(dry_run=True)
        item = ManualSocialPhotoInput(
            image_path=str(self.img_path),
            case_id="TEST-CAPTION-COORDS",
            caption="Collapsed wall near 21.8805, 95.9810 in Sagaing",
            event_id="us7000pn9s",
        )
        res = wf.analyze_photo(item)
        loc = res["location_provenance"]
        self.assertIsNone(loc["user_provided_coordinates"])
        self.assertIsNotNone(loc["caption_parsed_coordinates"])
        self.assertAlmostEqual(loc["active_coordinates"]["latitude"], 21.8805, places=3)
        self.assertAlmostEqual(loc["active_coordinates"]["longitude"], 95.9810, places=3)
        self.assertIsNotNone(loc["rrup_km"])

    def test_live_mode_mocked_abstention_on_negative_control(self):
        wf = ManualSocialMediaWorkflow(dry_run=False, allow_live_api=True)
        mock_payload = {
            "is_earthquake_relevant": False,
            "abstained": True,
            "abstention_reason": "Image shows normal sunset traffic with no earthquake damage.",
            "damage_description": "No structural damage or ground failure visible.",
            "mmi_estimation": None,
            "raw_uncalibrated_confidence": 0.92,
            "supporting_evidence": ["No cracks, rubble, or displaced objects present."],
            "structural_vulnerabilities": ["None applicable (no damaged structure)."],
            "fault_displacement_or_ground_failure": False,
            "location_clue_text": None,
            "model_inferred_coordinates": None,
            "scientific_limitations": ["Unrelated negative control photograph."],
            "reasoning": "Abstaining because no macroseismic indicators exist.",
        }
        mock_tel = {"calls": 1, "prompt_tokens": 500, "candidates_tokens": 120, "thoughts_tokens": 200, "total_tokens": 820, "estimated_cost_usd": 0.001575}

        with patch.object(wf, "_invoke_gemini_live", return_value=(mock_payload, mock_tel)):
            item = ManualSocialPhotoInput(
                image_path=str(self.img_path),
                case_id="TEST-NEG",
                category="irrelevant_negative_control",
            )
            res = wf.analyze_photo(item)

        self.assertEqual(res["execution_mode"], "live")
        self.assertEqual(res["mmi_result"]["status"], "ABSTAINED")
        self.assertIsNone(res["mmi_result"]["mmi_estimation"])
        self.assertEqual(res["mmi_result"]["raw_uncalibrated_confidence"], 0.92)
        self.assertFalse(res["mmi_result"]["is_calibrated"])

    def test_cli_blocks_live_without_confirm(self):
        parser = build_parser()
        args = parser.parse_args([
            "analyze-photo",
            "--image", str(self.img_path),
            "--live",
        ])
        rc = args.func(args)
        self.assertEqual(rc, 1)

    def test_synthetic_authenticity_flag_forces_abstention(self):
        wf = ManualSocialMediaWorkflow(dry_run=False, allow_live_api=True)
        # Even if model mistakenly included an mmi_estimation number, SUSPICIOUS_SYNTHETIC must abstain
        mock_payload = {
            "authenticity_assessment": "SUSPICIOUS_SYNTHETIC",
            "authenticity_reasoning": "AI artifacts visible.",
            "authenticity_indicators": ["Garbled text", "Implausible fissure"],
            "relevance_decision": "NOT_ESTIMABLE",
            "relevance_reasoning": "Synthetic scene.",
            "is_earthquake_relevant": False,
            "abstained": False,
            "damage_description": "Synthetic damage.",
            "mmi_estimation": 8.0,
            "raw_uncalibrated_confidence": 0.6,
            "supporting_evidence": [],
            "structural_vulnerabilities": [],
            "fault_displacement_or_ground_failure": False,
            "scientific_limitations": ["Synthetic"],
            "reasoning": "Test enforcement",
        }
        mock_tel = {"calls": 1, "prompt_tokens": 100, "candidates_tokens": 50, "thoughts_tokens": 50, "total_tokens": 200, "estimated_cost_usd": 0.00045}
        with patch.object(wf, "_invoke_gemini_live", return_value=(mock_payload, mock_tel)):
            item = ManualSocialPhotoInput(image_path=str(self.img_path), case_id="TEST-SYNTH")
            res = wf.analyze_photo(item)

        self.assertEqual(res["mmi_result"]["status"], "ABSTAINED")
        self.assertIsNone(res["mmi_result"]["mmi_estimation"])
        self.assertEqual(res["authenticity_assessment"]["gemini_visual_status"], "SUSPICIOUS_SYNTHETIC")
        self.assertEqual(res["screening_provenance"]["deterministic_rules"]["temporal_gate"]["status"], "EVENT_AND_TIME_UNREPORTED")


if __name__ == "__main__":
    unittest.main()
