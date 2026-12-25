"""Validated API and structured model-output contracts."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


DrivingPattern = Literal["city_stop_go", "highway", "mixed"]
Urgency = Literal["low", "medium", "high"]
RecommendationSource = Literal["gemini", "rule_fallback"]


class RecommendationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_mileage: int = Field(ge=0, le=1_000_000)
    last_service_mileage: int = Field(ge=0, le=1_000_000)
    driving_pattern: DrivingPattern
    vehicle_age_years: int = Field(ge=0, le=80)
    symptoms: list[str] = Field(default_factory=list)

    @field_validator("symptoms", mode="before")
    @classmethod
    def clean_symptoms(cls, symptoms: Any) -> Any:
        if not isinstance(symptoms, list):
            return symptoms
        if len(symptoms) > 5:
            raise ValueError("Please enter up to 5 symptoms")
        cleaned = [
            symptom.strip() if isinstance(symptom, str) else symptom
            for symptom in symptoms
        ]
        if any(not symptom or len(symptom) > 100 for symptom in cleaned):
            raise ValueError("each symptom must contain 1 to 100 characters")
        return cleaned

    @model_validator(mode="after")
    def validate_mileage_order(self):
        if self.last_service_mileage > self.current_mileage:
            raise ValueError("last_service_mileage cannot exceed current_mileage")
        return self


class GeminiRecommendation(BaseModel):
    """Strict structured output contract; package details are excluded."""

    model_config = ConfigDict(extra="forbid")

    recommended_package_id: str = Field(min_length=1, max_length=80)
    alternative_package_id: str | None = Field(default=None, max_length=80)
    urgency: Urgency
    confidence_or_basis: str = Field(min_length=1, max_length=240)
    reason: str = Field(min_length=1, max_length=500)


class PackageDetails(BaseModel):
    id: str
    name: str
    price: int
    currency: str
    inclusions: list[str]


class RecommendationResponse(BaseModel):
    recommended_package_id: str
    alternative_package_id: str | None
    urgency: Urgency
    confidence_or_basis: str
    reason: str
    source: RecommendationSource
    recommended_package: PackageDetails
    alternative_package: PackageDetails | None
    current_mileage: int
    last_service_mileage: int
    mileage_delta: int
    driving_pattern: DrivingPattern
    catalog_notice: str
