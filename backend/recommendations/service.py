"""Recommendation orchestration with deterministic graceful degradation."""

import logging
import os
from collections.abc import Callable

from recommendations.ai_client import suggest_with_gemini
from recommendations.catalog import CATALOG_BY_ID, CATALOG_NOTICE
from recommendations.models import (
    GeminiRecommendation,
    RecommendationRequest,
    RecommendationResponse,
)
from recommendations.rules import RuleRecommendation, score_request

logger = logging.getLogger(__name__)
AiSuggester = Callable[
    [RecommendationRequest, RuleRecommendation], GeminiRecommendation
]


def _ai_enabled() -> bool:
    return os.getenv("AI_RECOMMENDATIONS_ENABLED", "false").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


class RecommendationService:
    def __init__(self, ai_suggester: AiSuggester = suggest_with_gemini):
        self.ai_suggester = ai_suggester

    def recommend(self, request: RecommendationRequest) -> RecommendationResponse:
        baseline = score_request(request)
        recommendation = None
        source = "rule_fallback"

        if _ai_enabled():
            try:
                candidate = self.ai_suggester(request, baseline)
                self._validate_candidate(candidate, baseline)
                recommendation = candidate
                source = "gemini"
            except Exception as error:
                # Keep the booking flow available, while making outages diagnosable.
                error_detail = " ".join(str(error).split())
                api_key = os.getenv("GEMINI_API_KEY", "").strip()
                if api_key:
                    error_detail = error_detail.replace(api_key, "[redacted]")
                logger.warning(
                    "Gemini recommendation unavailable (%s): %s; "
                    "using rule fallback",
                    type(error).__name__,
                    error_detail[:500] or "no error details provided",
                )
        else:
            logger.info(
                "AI recommendations are disabled; using deterministic rule fallback"
            )

        if recommendation is None:
            recommended_id = baseline.recommended_package_id
            alternative_id = baseline.alternative_package_id
            urgency = baseline.urgency
            basis = baseline.confidence_or_basis
            reason = baseline.reason
        else:
            recommended_id = recommendation.recommended_package_id
            alternative_id = recommendation.alternative_package_id
            urgency = recommendation.urgency
            basis = recommendation.confidence_or_basis
            reason = recommendation.reason

        # Prices and names are always resolved server-side from the trusted catalog.
        return RecommendationResponse(
            recommended_package_id=recommended_id,
            alternative_package_id=alternative_id,
            urgency=urgency,
            confidence_or_basis=basis,
            reason=reason,
            source=source,
            recommended_package=CATALOG_BY_ID[recommended_id].as_payload(),
            alternative_package=(
                CATALOG_BY_ID[alternative_id].as_payload()
                if alternative_id is not None
                else None
            ),
            current_mileage=request.current_mileage,
            last_service_mileage=request.last_service_mileage,
            mileage_delta=request.current_mileage - request.last_service_mileage,
            driving_pattern=request.driving_pattern,
            catalog_notice=CATALOG_NOTICE,
        )

    @staticmethod
    def _validate_candidate(
        candidate: GeminiRecommendation, baseline: RuleRecommendation
    ) -> None:
        allowed_ids = set(baseline.candidate_package_ids)
        if candidate.recommended_package_id not in allowed_ids:
            raise ValueError("Gemini selected a package outside the allowed candidates")
        if (
            candidate.alternative_package_id is not None
            and candidate.alternative_package_id not in allowed_ids
        ):
            raise ValueError("Gemini selected an unknown alternative package")
        if candidate.alternative_package_id == candidate.recommended_package_id:
            raise ValueError("Gemini returned the same primary and alternative package")
