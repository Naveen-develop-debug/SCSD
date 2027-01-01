"""Postman-like smoke test against a running local API."""

import json
import os
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


def main() -> None:
    fixture_path = Path(__file__).with_name("manual_fixtures.json")
    fixtures = json.loads(fixture_path.read_text(encoding="utf-8"))
    url = os.getenv("RECOMMEND_API_URL", "http://127.0.0.1:8000/api/recommend")

    for fixture in fixtures:
        request = Request(
            url,
            data=json.dumps(fixture["request"]).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=8) as response:
                result = json.loads(response.read().decode("utf-8"))
        except (URLError, TimeoutError) as error:
            raise SystemExit(f"{fixture['name']}: API request failed: {error}") from error

        if result["recommended_package"]["id"] != result["recommended_package_id"]:
            raise SystemExit(f"{fixture['name']}: package details do not match ID")
        if result["source"] not in {"gemini", "rule_fallback"}:
            raise SystemExit(f"{fixture['name']}: invalid recommendation source")
        print(
            f"{fixture['name']}: {result['recommended_package']['name']} "
            f"({result['recommended_package']['price']} "
            f"{result['recommended_package']['currency']}), {result['source']}"
        )


if __name__ == "__main__":
    main()
