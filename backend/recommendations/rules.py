"""Deterministic, explainable package scoring performed before any AI call."""

from dataclasses import dataclass

from recommendations.catalog import SERVICE_PACKAGES
from recommendations.models import RecommendationRequest, Urgency


@dataclass(frozen=True)
class RuleRecommendation:
    recommended_package_id: str
    alternative_package_id: str
    candidate_package_ids: tuple[str, ...]
    urgency: Urgency
    confidence_or_basis: str
    reason: str


CRITICAL_SYMPTOM_TERMS = (
    "brake",
    "overheat",
    "overheating",
    "warning light",
    "engine",
    "fluid leak",
)


def score_request(request: RecommendationRequest) -> RuleRecommendation:
    """Rank the known catalog using mileage, age, usage pattern, and symptoms."""
    mileage_delta = request.current_mileage - request.last_service_mileage
    scores = {package.id: 0 for package in SERVICE_PACKAGES}

    if mileage_delta <= 2_500:
        scores["basic_inspection"] += 80
        scores["standard_service"] += 5
    elif mileage_delta <= 5_000:
        scores["basic_inspection"] += 25
        scores["standard_service"] += 60
    elif mileage_delta <= 10_000:
        scores["standard_service"] += 70
        scores["comprehensive_service"] += 35
    else:
        scores["comprehensive_service"] += 90
        scores["standard_service"] += 35

    if request.driving_pattern == "city_stop_go":
        scores["standard_service"] += 20
    elif request.driving_pattern == "highway":
        scores["basic_inspection"] += 5
        if mileage_delta > 8_000:
            scores["comprehensive_service"] += 10
    else:
        scores["standard_service"] += 8

    if request.vehicle_age_years >= 8:
        scores["standard_service"] += 15
    if request.vehicle_age_years >= 12:
        scores["comprehensive_service"] += 35
    if request.vehicle_age_years >= 15:
        scores["comprehensive_service"] += 60

    symptoms = [symptom.casefold() for symptom in request.symptoms]
    critical_symptoms = any(
        term in symptom for symptom in symptoms for term in CRITICAL_SYMPTOM_TERMS
    )
    if symptoms:
        scores["standard_service"] += 40
    if critical_symptoms:
        scores["comprehensive_service"] += 100

    catalog_order = {package.id: index for index, package in enumerate(SERVICE_PACKAGES)}
    ranked_ids = sorted(
        scores,
        key=lambda package_id: (-scores[package_id], catalog_order[package_id]),
    )
    recommended_id, alternative_id = ranked_ids[:2]

    if critical_symptoms or mileage_delta >= 15_000 or request.vehicle_age_years >= 15:
        urgency: Urgency = "high"
    elif mileage_delta >= 5_000 or request.vehicle_age_years >= 8 or symptoms:
        urgency = "medium"
    else:
        urgency = "low"

    basis = (
        f"{mileage_delta:,} miles since last service; "
        f"{request.driving_pattern.replace('_', ' ')} use; "
        f"vehicle age {request.vehicle_age_years} years"
    )
    if symptoms:
        basis += f"; {len(symptoms)} reported symptom(s)"

    reason = (
        f"Based on {mileage_delta:,} miles since the last service, "
        f"{request.driving_pattern.replace('_', ' ')} driving, and a "
        f"{request.vehicle_age_years}-year-old vehicle."
    )
    if critical_symptoms:
        reason += " Reported symptoms warrant prompt professional inspection."
    elif symptoms:
        reason += " Reported symptoms were included in the rule-based assessment."

    return RuleRecommendation(
        recommended_package_id=recommended_id,
        alternative_package_id=alternative_id,
        candidate_package_ids=(recommended_id, alternative_id),
        urgency=urgency,
        confidence_or_basis=basis,
        reason=reason,
    )
