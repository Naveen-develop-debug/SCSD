"""HTTP controller for service-package recommendations."""

from fastapi import APIRouter

from recommendations.models import RecommendationRequest, RecommendationResponse
from recommendations.service import RecommendationService

router = APIRouter(tags=["recommendations"])
recommendation_service = RecommendationService()


@router.post("/recommend", response_model=RecommendationResponse)
def recommend(payload: RecommendationRequest) -> RecommendationResponse:
    """Compute rules first; Gemini failures are handled by the service fallback."""
    return recommendation_service.recommend(payload)
