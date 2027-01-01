# QA: bugs, solutions and attachments

Tester: Himayanga Dissanayake (QA)
Last update: 1 January 2027
Branches tested: main, US-01, US-02, US-03 and US-04 (commit `ac45b06`)

15 bugs found: 8 fixed, 7 open.

## Summary

| ID | Bug | Jira | Branch | Status |
|---|---|---|---|---|
| B1 | Register API accepts weak passwords | SCSBS-40 | main | Fixed |
| B2 | Vehicles are shared between all users | SCSBS-41 | US-02 | Fixed |
| B3 | Vehicle can be added without Driving Area | | US-02 | Open |
| B4 | Steering and oil leak symptoms recommend Basic Inspection | | US-03 | Open (fixed on US-02 only) |
| B5 | "No brake problems" is treated as a critical symptom | | US-03 | Open (correct with AI on) |
| B6 | 15-year-old vehicle shows high urgency with Basic Inspection | SCSBS-44 | US-03 | Fixed |
| B7 | Gemini AI never works (400 error) | SCSBS-46 | US-03 | Fixed |
| B8 | Default Gemini model has been shut down | SCSBS-45 | US-03 | Fixed |
| B9 | All vehicles can be read without login | SCSBS-47 | US-02 | Open |
| B10 | New user sees the previous user's vehicles | SCSBS-48 | US-02 | Open |
| B11 | Mileage uses km in My Garage but miles on the AI page | SCSBS-49 | US-02, US-03 | Open |
| B12 | Confirm booking always fails | SCSBS-50 | US-04 | Fixed |
| B13 | Leftover code text on the My Bookings page | | US-04 | Fixed |
| B14 | Admin dashboard can be opened without login | | US-04 | Fixed |
| B15 | "Failed to fetch" when confirming a cancelled booking whose slot is taken | SCSBS-53 | US-04 | Open |

## Fixed bugs

### B1 – Register API accepts weak passwords (SCSBS-40)
- **Problem:** `POST /register` created an account with the password "3".
- **Solution applied:** The API now requires at least 8 characters.
- **Re-test:** Pass. A short password returns 422.

![B1](attachments/B01_weak_password_accepted.png)

### B2 – Vehicles are shared between all users (SCSBS-41)
- **Problem:** After logging in as another user, My Garage showed the first user's vehicles.
- **Solution applied:** My Garage now loads the vehicles from the database for the logged-in user.
- **Re-test:** Pass. The screenshots are in Jira.

### B6 – 15-year-old vehicle shows high urgency with Basic Inspection (SCSBS-44)
- **Problem:** The package and the urgency did not match.
- **Solution applied:** In `rules.py`, vehicles of 15 years or older get a higher score for Comprehensive Service.
- **Re-test:** Pass. The result is Comprehensive Service, urgency high.

![B6 re-test](attachments/B06_retest_age_15.png)

### B7 – Gemini AI never works (SCSBS-46)
- **Problem:** Gemini rejected every request with `400 INVALID_ARGUMENT: Unknown name "additional_properties"`, so the app always used the rule-based fallback.
- **Solution applied:** `additional_properties` is no longer sent in the response schema.
- **Re-test:** Pass. The "AI Recommended" badge is shown.

![B7 fallback](attachments/B07_fallback_badge.png)
![B7 error](attachments/B07_error_400.png)
![B7 re-test](attachments/B07_retest_ai_works.png)

### B8 – Default Gemini model has been shut down (SCSBS-45)
- **Problem:** `.env.example` used `gemini-2.0-flash`, which Google has shut down.
- **Solution applied:** The default model is now `gemini-3.6-flash`.
- **Re-test:** Pass. AI works with this model.

### B12 – Confirm booking always fails (SCSBS-50)
- **Problem:** Confirm booking returned a 422 error. `bookings.py` and `booking_flow.py` both defined `POST /bookings`, and the request went to the wrong one.
- **Solution applied:** `bookings.py` is no longer connected in `main.py`.
- **Re-test:** Pass. The booking is confirmed and saved.

![B12](attachments/B12_confirm_booking_error.png)
![B12 terminal](attachments/B12_terminal_422.png)
![B12 re-test](attachments/B12_retest_booking_confirmed.png)

### B13 – Leftover code text on the My Bookings page
- **Problem:** A line of Python code was shown below the footer.
- **Solution applied:** The extra lines at the end of `dashboard.html` were removed.
- **Re-test:** Pass.

![B13](attachments/B13_code_text_on_page.png)

### B14 – Admin dashboard can be opened without login
- **Problem:** Anyone could open the admin page and see all bookings and customer emails.
- **Solution applied:** The `/admin` routes now check for an admin login, and the page sends other users to the login page.
- **Re-test:** Pass. A user without login and a customer are both blocked.

![B14](attachments/B14_admin_without_login.png)
![B14 re-test](attachments/B14_retest_customer_blocked.png)

## Open bugs

### B3 – Vehicle can be added without Driving Area
- **Problem:** The field was not required. In the latest US-02 code the field has been removed.
- **Suggested solution:** Add the Driving Area field back and make it required, or update the US-02 acceptance criteria.

![B3](attachments/B03_no_driving_area.png)

### B4 – Steering and oil leak symptoms recommend Basic Inspection
- **Problem:** Dangerous symptoms get the cheapest package on US-03.
- **Suggested solution:** Copy the US-02 fix to US-03: add "steering" and "oil leak" to `CRITICAL_SYMPTOM_TERMS` in `rules.py`. With AI on, also check that the AI cannot choose Basic Inspection for these symptoms.

![B4](attachments/B04_steering_basic_inspection.png)

### B5 – "No brake problems" is treated as a critical symptom
- **Problem:** With AI off, the rule finds the word "brake" and recommends Comprehensive Service. With AI on, the result is correct (see the screenshot).
- **Suggested solution:** Ignore a critical word when it follows "no" or "not".

![B5 with AI on](attachments/B05_no_brake_problems_ai_on.png)

### B9 – All vehicles can be read without login (SCSBS-47)
- **Problem:** Opening `/vehicles` without login returns the vehicles of all users.
- **Suggested solution:** Require a login token on the `/vehicles` routes and return only the logged-in user's vehicles. US-04 already does this for bookings with `require_customer`.

![B9](attachments/B09_vehicles_without_login.png)

### B10 – New user sees the previous user's vehicles (SCSBS-48)
- **Problem:** When a new user registers while another user is still logged in, My Garage shows the previous user's vehicles.
- **Suggested solution:** Clear `access_token` and `user` from the browser after registration, then open the login page.

![B10 and B11](attachments/B10_B11_previous_user_vehicles_km.png)

### B11 – Mileage uses km in My Garage but miles on the AI page (SCSBS-49)
- **Problem:** A user who enters km can get the wrong package if the limits were chosen in miles.
- **Suggested solution:** Use km on both pages and check that the limits in `rules.py` are in km.

### B15 – "Failed to fetch" when confirming a cancelled booking (SCSBS-53)
- **Problem:** If the slot of a cancelled booking has been taken, confirming the old booking shows only "Failed to fetch".
- **Suggested solution:** In `backend/admin.py`, handle the duplicate slot error and return 409 with "This time slot is already booked". Set the dropdown back to the real status.

![B15](attachments/B15_failed_to_fetch.png)

## Passed feature tests

| Jira | Test | Result | Attachment |
|---|---|---|---|
| SCSBS-29 | Two users book the same slot | Pass: the second user is blocked | [Screenshot](attachments/TEST_SCSBS-29_double_booking_blocked.png) |
| SCSBS-35 | Admin changes a status and the customer sees it without a refresh | Pass. Reminders were not found in the code, so they are not tested | [Screenshot](attachments/TEST_SCSBS-35_live_update.png) |
| SCSBS-38 | Admin changes a booking to Pending, Confirmed and Cancelled | Pass | [Screenshot](attachments/TEST_SCSBS-38_status_changes.png) |
