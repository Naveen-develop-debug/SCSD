import os
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from recommendations.models import GeminiRecommendation, RecommendationRequest
from recommendations.rules import score_request
from recommendations.service import RecommendationService


def request(
    current_mileage=30_000,
    last_service_mileage=29_000,
    driving_pattern="mixed",
    vehicle_age_years=4,
    symptoms=None,
):
    return RecommendationRequest(
        current_mileage=current_mileage,
        last_service_mileage=last_service_mileage,
        driving_pattern=driving_pattern,
        vehicle_age_years=vehicle_age_years,
        symptoms=symptoms or [],
    )


class RecommendationRulesTests(unittest.TestCase):
    def test_low_delta_recommends_basic_inspection(self):
        result = score_request(request())
        self.assertEqual(result.recommended_package_id, "basic_inspection")
        self.assertEqual(result.urgency, "low")

    def test_city_stop_go_boosts_standard_service(self):
        result = score_request(
            request(
                current_mileage=34_500,
                last_service_mileage=30_000,
                driving_pattern="city_stop_go",
            )
        )
        self.assertEqual(result.recommended_package_id, "standard_service")

    def test_highway_driving_is_included_in_explanation(self):
        result = score_request(
            request(
                current_mileage=39_000,
                last_service_mileage=30_000,
                driving_pattern="highway",
            )
        )
        self.assertIn("highway", result.confidence_or_basis)

    def test_overdue_critical_symptom_is_high_urgency(self):
        result = score_request(
            request(
                current_mileage=50_000,
                last_service_mileage=30_000,
                symptoms=["brake warning light"],
            )
        )
        self.assertEqual(result.recommended_package_id, "comprehensive_service")
        self.assertEqual(result.urgency, "high")

    def test_rejects_last_service_mileage_above_current(self):
        with self.assertRaises(ValidationError):
            request(current_mileage=20_000, last_service_mileage=21_000)


class RecommendationFallbackTests(unittest.TestCase):
    def test_disabled_ai_uses_rule_fallback(self):
        with patch.dict(os.environ, {"AI_RECOMMENDATIONS_ENABLED": "false"}):
            result = RecommendationService().recommend(request())
        self.assertEqual(result.source, "rule_fallback")

    def test_disabled_ai_treats_steering_and_oil_leak_as_critical(self):
        with patch.dict(os.environ, {"AI_RECOMMENDATIONS_ENABLED": "false"}):
            for symptom in ("steering not working", "oil leak"):
                with self.subTest(symptom=symptom):
                    result = RecommendationService().recommend(
                        request(symptoms=[symptom])
                    )
                    self.assertEqual(
                        result.recommended_package_id, "comprehensive_service"
                    )
                    self.assertEqual(result.urgency, "high")

    def test_gemini_failure_uses_rule_fallback(self):
        def unavailable(_request, _baseline):
            raise RuntimeError("simulated API failure")

        with patch.dict(os.environ, {"AI_RECOMMENDATIONS_ENABLED": "true"}):
            result = RecommendationService(unavailable).recommend(request())
        self.assertEqual(result.source, "rule_fallback")
        self.assertEqual(result.recommended_package_id, "basic_inspection")

    def test_gemini_timeout_uses_rule_fallback(self):
        def timed_out(_request, _baseline):
            raise TimeoutError("simulated request timeout")

        with patch.dict(os.environ, {"AI_RECOMMENDATIONS_ENABLED": "true"}):
            result = RecommendationService(timed_out).recommend(request())
        self.assertEqual(result.source, "rule_fallback")

    def test_unknown_gemini_package_is_rejected(self):
        def hallucinated(_request, _baseline):
            return GeminiRecommendation(
                recommended_package_id="invented_package",
                alternative_package_id=None,
                urgency="low",
                confidence_or_basis="test",
                reason="test",
            )

        with patch.dict(os.environ, {"AI_RECOMMENDATIONS_ENABLED": "true"}):
            result = RecommendationService(hallucinated).recommend(request())
        self.assertEqual(result.source, "rule_fallback")
        self.assertNotEqual(result.recommended_package_id, "invented_package")

    def test_valid_gemini_result_uses_server_catalog_details(self):
        def valid(_request, baseline):
            return GeminiRecommendation(
                recommended_package_id=baseline.recommended_package_id,
                alternative_package_id=baseline.alternative_package_id,
                urgency="low",
                confidence_or_basis="Within candidate set",
                reason="The package matches the reported usage.",
            )

        with patch.dict(os.environ, {"AI_RECOMMENDATIONS_ENABLED": "true"}):
            result = RecommendationService(valid).recommend(request())
        self.assertEqual(result.source, "gemini")
        self.assertEqual(result.recommended_package.price, 5000)
        self.assertEqual(
            result.recommended_package.id, result.recommended_package_id
        )


if __name__ == "__main__":
    unittest.main()
