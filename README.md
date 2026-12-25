# Smart Car Service Booking System

## Service package recommendations (US-03)

The recommendation API is `POST /api/recommend`; the plain-JavaScript booking
demo is served at `/booking`. The deterministic rule engine always computes
first. Gemini is optional and can only choose between the two rule-ranked
catalog IDs; package names, prices, and inclusions are resolved on the server.
Failures, timeouts, disabled AI, or invalid model output use the rule result.

The repository did not include a package catalog. The included catalog and LKR
prices are **illustrative demo data**, not approved business pricing. Replace
`backend/recommendations/catalog.py` with the authoritative packages before
using this flow for real bookings.

### Configure and run

From the repository root, copy `.env.example` to `.env`. Set `GEMINI_API_KEY`
only in that local, ignored file or in the deployment environment. Set
`AI_RECOMMENDATIONS_ENABLED=true` to enable Gemini; otherwise the endpoint uses
rules only. `GEMINI_MODEL` defaults to `gemini-3.6-flash`, a stable Flash model
that supports structured output.

If the response still shows `Rule-Based Fallback`, check that the running
server loaded the repository-root `.env`, that the AI flag is `true`, and that
the key is configured (do not print or share it). Restart Uvicorn after changing
environment settings. When Gemini fails, the server log now includes a
redacted, shortened provider error with candidate count, finish reason, block
reason, and response length (not raw response text). Gemini requests have a
30-second deadline, a 1,024-token output cap, and low thinking level to reduce
truncation on this short recommendation task; an API deadline or outage still
uses rules.

Install `backend/requirements.txt`, then run from the `backend` directory:

```powershell
uvicorn main:app --reload
```

Open `http://127.0.0.1:8000/booking`. To run deterministic unit tests from
`backend`, use:

```powershell
python -m unittest discover -s tests -v
```

For repeatable manual/Postman checks, import the requests in
`backend/recommendations/manual_fixtures.json` and send them to
`http://127.0.0.1:8000/api/recommend`. With the API running, the same fixtures
can be submitted using `python -m recommendations.manual_test` from `backend`.

Requests require non-negative `current_mileage` and `last_service_mileage`
(last service cannot exceed current), `driving_pattern` of `city_stop_go`,
`highway`, or `mixed`, and `vehicle_age_years` from 0 to 80. Up to five
optional symptom strings are accepted.
