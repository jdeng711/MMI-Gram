"""
Regression Test Suite for Geographic Coordinate Comparison & Discrepancy Detection.

Verifies:
1. COORDINATES_AGREE (both valid and within distance threshold)
2. COORDINATES_DISAGREE (both valid but exceeding distance threshold)
3. MODEL_LOCATION_UNAVAILABLE (doc valid, model coords null or unknown; never treated as agreement)
4. COORDINATES_DISAGREE via corrupted/invalid model coords (e.g. Null Island)
5. DOCUMENT_LOCATION_UNAVAILABLE (model valid, doc coords unavailable)
6. BOTH_LOCATIONS_UNAVAILABLE (neither source established coordinates)
7. Integration with evaluate_quality and QualityControlRecord
"""

import unittest
from mmigram.core.models import EventConfig, EvidenceBundle, ModelAssessment, PreparedObservation
from mmigram.core.state import Coordinates, LocationContext
from mmigram.geolocation.validator import compare_coordinates, validate_coordinates
from mmigram.validation.validator import finalize_observation


class TestLocationComparison(unittest.TestCase):
    """Test suite for coordinate discrepancy and comparison status."""

    def test_coordinates_agree(self):
        """Doc and model coords close together (< 10km) should yield COORDINATES_AGREE."""
        doc = Coordinates(latitude=21.8803, longitude=95.9848, is_valid=True)
        # 1 km away
        model = Coordinates(latitude=21.8850, longitude=95.9870, is_valid=True)

        status, disagree, dist, details = compare_coordinates(doc, model, threshold_km=10.0)

        self.assertEqual(status, "COORDINATES_AGREE")
        self.assertFalse(disagree)
        self.assertIsNotNone(dist)
        self.assertLess(dist, 10.0)
        self.assertIn("agree within", details)

    def test_coordinates_disagree(self):
        """Doc and model coords far apart (> 10km) should yield COORDINATES_DISAGREE."""
        doc = Coordinates(latitude=21.8803, longitude=95.9848, is_valid=True)  # Sagaing
        model = Coordinates(latitude=21.9750, longitude=96.0830, is_valid=True)  # Mandalay (~15km away)

        status, disagree, dist, details = compare_coordinates(doc, model, threshold_km=10.0)

        self.assertEqual(status, "COORDINATES_DISAGREE")
        self.assertTrue(disagree)
        self.assertIsNotNone(dist)
        self.assertGreater(dist, 10.0)
        self.assertIn("disagree by", details)

    def test_model_location_unavailable_is_not_agreement(self):
        """
        CRITICAL INVARIANT: Missing/null model coordinates must NEVER be interpreted as agreement.
        Status must be MODEL_LOCATION_UNAVAILABLE and disagree must be False.
        """
        doc = Coordinates(latitude=21.8803, longitude=95.9848, is_valid=True)
        model = None

        status, disagree, dist, details = compare_coordinates(doc, model)

        self.assertEqual(status, "MODEL_LOCATION_UNAVAILABLE")
        self.assertFalse(disagree)
        self.assertIsNone(dist)
        self.assertIn("model location was unavailable", details)

    def test_model_location_invalid_coords_treated_as_disagree(self):
        """If model returns an invalid coordinate (e.g. Null Island), it should be flagged as disagreement."""
        doc = Coordinates(latitude=21.8803, longitude=95.9848, is_valid=True)
        model = validate_coordinates(Coordinates(latitude=0.0, longitude=0.0))  # Null Island

        self.assertFalse(model.is_valid)
        self.assertIsNotNone(model.validation_error)

        status, disagree, dist, details = compare_coordinates(doc, model)

        self.assertEqual(status, "COORDINATES_DISAGREE")
        self.assertTrue(disagree)
        self.assertIn("Null Island", details)

    def test_document_location_unavailable(self):
        """Model provides coordinates but document text had none."""
        doc = None
        model = Coordinates(latitude=21.8803, longitude=95.9848, is_valid=True)

        status, disagree, dist, details = compare_coordinates(doc, model)

        self.assertEqual(status, "DOCUMENT_LOCATION_UNAVAILABLE")
        self.assertFalse(disagree)
        self.assertIsNone(dist)
        self.assertIn("no coordinates were detected in document text", details)

    def test_both_locations_unavailable(self):
        """Neither document text nor model establishes coordinates."""
        status, disagree, dist, details = compare_coordinates(None, None)

        self.assertEqual(status, "BOTH_LOCATIONS_UNAVAILABLE")
        self.assertFalse(disagree)
        self.assertIsNone(dist)
        self.assertIn("Neither document text nor multimodal model", details)

    def test_validation_flags_integration_with_location_discrepancy(self):
        """Verify that canonical finalize_observation flags coordinate discrepancies for review."""
        ev = EvidenceBundle(
            file_path="/tmp/test.pdf",
            file_name="test.pdf",
            media_type="pdf",
            mime_type="application/pdf",
            sha256="a" * 64,
            file_size_bytes=123,
        )
        prepared = PreparedObservation(
            evidence=ev,
            coordinates={
                "latitude": 21.8803,
                "longitude": 95.9848,
                "is_valid": True,
                "precision_level": "site_decimal",
                "confidence": 0.9,
            },
            coordinate_provenance="DOCUMENT_PARSED",
        )
        assessment = ModelAssessment(
            authenticity_assessment="AUTHENTIC_CANDIDATE",
            relevance_decision="ESTIMABLE",
            abstained=False,
            damage_description="Extensive masonry cracking and fallen plaster walls.",
            damage_mechanism="shaking",
            mmi_estimation=7.0,
            raw_uncalibrated_confidence=0.85,
            model_inferred_coordinates=[21.9750, 96.0830],
        )
        rec = finalize_observation(prepared, assessment, event=EventConfig.myanmar_2025())
        self.assertIn("COORDINATE_DISCREPANCY", rec.flags)
        self.assertEqual(rec.status, "REVIEW_REQUIRED")

    def test_original_legacy_null_island_rejection(self):
        """
        Verify the original recorded Gemini baseline output:
        Document text parsed Sagaing (21.8804, 95.9849), while original legacy model
        output returned invalid coordinates (0.0, 0.0).
        This must be flagged as COORDINATES_DISAGREE and Null Island must be detected.
        """
        doc = Coordinates(latitude=21.880353, longitude=95.984881, source="dms_parsed", is_valid=True)
        raw_model = Coordinates(latitude=0.0, longitude=0.0, source="model_predicted")
        model = validate_coordinates(raw_model)

        self.assertFalse(model.is_valid)
        self.assertIn("Null Island", model.validation_error)

        status, disagree, dist, details = compare_coordinates(doc, model)
        self.assertEqual(status, "COORDINATES_DISAGREE")
        self.assertTrue(disagree)
        self.assertIn("Null Island", details)

    def test_live_gemini_unknown_location(self):
        """
        Verify the newer live Gemini 2.5 Flash output:
        Document text parsed Sagaing (21.8804, 95.9849), while model returned 'Unknown' / None.
        This must be classified as MODEL_LOCATION_UNAVAILABLE, NOT agreement.
        """
        doc = Coordinates(latitude=21.880353, longitude=95.984881, source="dms_parsed", is_valid=True)
        model = None  # Model returned "Unknown"

        status, disagree, dist, details = compare_coordinates(doc, model)
        self.assertEqual(status, "MODEL_LOCATION_UNAVAILABLE")
        self.assertFalse(disagree)
        self.assertIsNone(dist)
        self.assertIn("model location was unavailable", details)

    def test_model_coordinates_never_populated_from_document_coordinates(self):
        """
        Scientific Integrity Invariant: Model coordinates must NEVER be backfilled
        or copied from document coordinates. If the model produces (0,0) or None,
        model_coordinates must strictly retain that original unverified state.
        """
        doc = Coordinates(latitude=21.880353, longitude=95.984881, source="dms_parsed", is_valid=True)
        raw_model_null = Coordinates(latitude=0.0, longitude=0.0, source="model_predicted", is_valid=False)

        loc = LocationContext(
            address="Sagaing city",
            coordinates=doc,  # Primary candidate coordinates
            document_coordinates=doc,
            model_coordinates=raw_model_null,
            comparison_status="COORDINATES_DISAGREE",
            coordinates_disagree=True,
        )

        # Confirm model_coordinates is NOT equal to document_coordinates
        self.assertNotEqual(loc.model_coordinates.latitude, loc.document_coordinates.latitude)
        self.assertEqual(loc.model_coordinates.latitude, 0.0)
        self.assertFalse(loc.model_coordinates.is_valid)
        self.assertTrue(loc.document_coordinates.is_valid)


if __name__ == "__main__":
    unittest.main()
