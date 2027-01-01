"""The single source of package IDs and display details for recommendations."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ServicePackage:
    id: str
    name: str
    price_lkr: int
    inclusions: tuple[str, ...]

    def as_payload(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "price": self.price_lkr,
            "currency": "LKR",
            "inclusions": list(self.inclusions),
        }


# The repository has no production catalog; these clearly disclosed values are
# illustrative only and must be replaced before real bookings are accepted.
SERVICE_PACKAGES = (
    ServicePackage(
        id="basic_inspection",
        name="Basic Inspection",
        price_lkr=5000,
        inclusions=("Multi-point safety inspection", "Fluid and tyre check"),
    ),
    ServicePackage(
        id="standard_service",
        name="Standard Service",
        price_lkr=18000,
        inclusions=("Engine oil and filter change", "Brake and fluid inspection"),
    ),
    ServicePackage(
        id="comprehensive_service",
        name="Comprehensive Service",
        price_lkr=32000,
        inclusions=(
            "Standard service inclusions",
            "Detailed engine and brake inspection",
            "Diagnostic scan",
        ),
    ),
)

CATALOG_BY_ID = {package.id: package for package in SERVICE_PACKAGES}
CATALOG_NOTICE = (
    "Demo catalog and illustrative LKR prices only; replace with approved "
    "business packages before production use."
)
