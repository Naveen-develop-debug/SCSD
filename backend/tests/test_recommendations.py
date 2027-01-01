import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import ValidationError

from recommendations.ai_client import (
    gemini_response_json_schema,
    parse_gemini_recommendation,
    suggest_with_gemini,
)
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

    def test_more_than_five_symptoms_has_friendly_validation_message(self):
        with self.assertRaises(ValidationError) as error:
            request(symptoms=["one", "two", "three", "four", "five", "six"])
        self.assertIn("Please enter up to 5 symptoms", str(error.exception))


class RecommendationFallbackTests(unittest.TestCase):
    def test_gemini_schema_omits_unsupported_additional_properties(self):
        self.assertNotIn(
            "additionalProperties",
            gemini_response_json_schema(),
        )
        package_id_schema = gemini_response_json_schema()["properties"][
            "recommended_package_id"
        ]
        self.assertIn("maxLength", package_id_schema)
        self.assertNotIn("max_length", package_id_schema)

    def test_local_gemini_model_still_rejects_extra_fields(self):
        with self.assertRaises(ValidationError):
            GeminiRecommendation.model_validate(
                {
                    "recommended_package_id": "basic_inspection",
                    "alternative_package_id": None,
                    "urgency": "low",
                    "confidence_or_basis": "test",
                    "reason": "test",
                    "additional_property": "not allowed",
                },
                extra="forbid",
            )

    def test_gemini_parser_extracts_json_from_preamble_and_markdown(self):
        raw = (
            "Here is the JSON requested:\n```json\n"
            '{"recommended_package_id":"basic_inspection",'
            '"alternative_package_id":"standard_service",'
            '"urgency":"low","confidence_or_basis":"Low mileage delta",'
            '"reason":"A basic inspection is appropriate."}'
            "\n```"
        )

        result = parse_gemini_recommendation(raw)

        self.assertEqual(result.recommended_package_id, "basic_inspection")
        self.assertEqual(result.alternative_package_id, "standard_service")

    def test_gemini_parser_rejects_text_without_json(self):
        with self.assertRaisesRegex(
            ValueError,
            "did not contain a valid recommendation object",
        ):
            parse_gemini_recommendation("Here is the JSON requested")

    def test_non_json_response_error_includes_finish_reason_not_raw_text(self):
        baseline = score_request(request())
        response_text = "Here is the JSON requested"
        fake_client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_kwargs: SimpleNamespace(
                    parsed=None,
                    text=response_text,
                    candidates=[
                        SimpleNamespace(
                            finish_reason=SimpleNamespace(name="MAX_TOKENS")
                        )
                    ],
                    prompt_feedback=SimpleNamespace(block_reason=None),
                    usage_metadata=SimpleNamespace(total_token_count=42),
                )
            )
        )

        with patch.dict(
            os.environ,
            {"GEMINI_API_KEY": "test-key"},
        ):
            with patch("google.genai.Client", return_value=fake_client):
                with self.assertRaisesRegex(
                    ValueError,
                    "truncated at max_output_tokens",
                ) as error:
                    suggest_with_gemini(request(), baseline)

        self.assertIn("response_chars=26", str(error.exception))
        self.assertIn("finish_reasons=['MAX_TOKENS']", str(error.exception))
        self.assertNotIn(response_text, str(error.exception))

    def test_gemini_timeout_allows_generation_to_complete(self):
        baseline = score_request(request())
        parsed = GeminiRecommendation(
            recommended_package_id=baseline.recommended_package_id,
            alternative_package_id=baseline.alternative_package_id,
            urgency=baseline.urgency,
            confidence_or_basis="Test basis",
            reason="Test reason",
        )
        generation_call = {}

        def generate_content(**kwargs):
            generation_call.update(kwargs)
            return SimpleNamespace(parsed=parsed, text=None)

        fake_client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=generate_content,
            )
        )

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key"}, clear=True):
            with patch("google.genai.Client", return_value=fake_client) as client:
                suggest_with_gemini(request(), baseline)

        self.assertEqual(client.call_args.kwargs["http_options"].timeout, 30_000)
        self.assertEqual(
            client.call_args.kwargs["http_options"].retry_options.attempts, 1
        )
        self.assertEqual(generation_call["model"], "gemini-3.6-flash")
        self.assertEqual(generation_call["config"].max_output_tokens, 1_024)
        self.assertEqual(
            generation_call["config"].thinking_config.thinking_level.name,
            "LOW",
        )
        self.assertIn("recommended_package_id", generation_call["contents"])
        self.assertIn("Return only one valid JSON object", generation_call["contents"])
        self.assertIsNone(generation_call["config"].response_schema)
        self.assertEqual(
            generation_call["config"].response_json_schema,
            gemini_response_json_schema(),
        )

    def test_non_json_gemini_response_uses_rule_fallback(self):
        baseline = score_request(request())
        fake_client = SimpleNamespace(
            models=SimpleNamespace(
                generate_content=lambda **_kwargs: SimpleNamespace(
                    parsed=None,
                    text="Here the JSON requested",
                )
            )
        )

        with patch.dict(
            os.environ,
            {"AI_RECOMMENDATIONS_ENABLED": "true", "GEMINI_API_KEY": "test-key"},
        ):
            with patch("google.genai.Client", return_value=fake_client):
                result = RecommendationService(
                    lambda payload, _baseline: suggest_with_gemini(payload, baseline)
                ).recommend(request())

        self.assertEqual(result.source, "rule_fallback")

    def test_disabled_ai_uses_rule_fallback(self):
        with patch.dict(os.environ, {"AI_RECOMMENDATIONS_ENABLED": "false"}):
            result = RecommendationService().recommend(request())
        self.assertEqual(result.source, "rule_fallback")

    def test_disabled_ai_old_vehicle_returns_package_matching_high_urgency(self):
        with patch.dict(os.environ, {"AI_RECOMMENDATIONS_ENABLED": "false"}):
            result = RecommendationService().recommend(
                request(vehicle_age_years=15)
            )
        self.assertEqual(result.source, "rule_fallback")
        self.assertEqual(result.recommended_package_id, "comprehensive_service")
        self.assertEqual(result.urgency, "high")

    def test_gemini_failure_uses_rule_fallback(self):
        def unavailable(_request, _baseline):
            raise RuntimeError("simulated API failure")

        with patch.dict(os.environ, {"AI_RECOMMENDATIONS_ENABLED": "true"}):
            with self.assertLogs("recommendations.service", level="WARNING") as logs:
                result = RecommendationService(unavailable).recommend(request())
        self.assertEqual(result.source, "rule_fallback")
        self.assertEqual(result.recommended_package_id, "basic_inspection")
        self.assertIn("simulated API failure", logs.output[0])

    def test_gemini_error_log_redacts_api_key(self):
        api_key = "test-secret-api-key"

        def unavailable(_request, _baseline):
            raise RuntimeError(f"invalid key {api_key}")

        with patch.dict(
            os.environ,
            {
                "AI_RECOMMENDATIONS_ENABLED": "true",
                "GEMINI_API_KEY": api_key,
            },
        ):
            with self.assertLogs("recommendations.service", level="WARNING") as logs:
                RecommendationService(unavailable).recommend(request())

        self.assertNotIn(api_key, logs.output[0])
        self.assertIn("[redacted]", logs.output[0])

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
