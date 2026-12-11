# Functional Design Plan: U1 Foundation & Agent Core

**Stage**: CONSTRUCTION - Functional Design (U1)
**Unit**: U1 Foundation & Agent Core (owner: whole team)
**Stories**: US-9.1, US-9.2, US-9.3, US-9.4, US-9.5
**Inputs**: `unit-of-work.md` (U1), `unit-of-work-story-map.md`, `unit-of-work-dependency.md`, `requirements.md`, `stories.md`, `components.md`, `component-methods.md`, `services.md`, `component-dependency.md`, `docs/technical-environment.md`
**Extensions in force**: Security Baseline (enabled), Property-Based Testing (enabled, full). PBT-01 applies at this stage.

Functional Design is **technology-agnostic business logic**: entities, rules, state machines and algorithms. Timeouts, retry counts, middleware order and logging format belong to NFR Requirements and NFR Design, so they are not asked here.

---

## Part A: Unit Context (Step 1)

U1 provides everything the other units build on. Its functional (business-logic) scope is:

| Area | U1 delivers | Consumed by |
| --- | --- | --- |
| Shared domain models | Core Pydantic models (`ClosetItem` core fields, `Outfit`, `DailyWeather`, `GeoLocation`, `PlanningContext`, `AgentResult`, `JobStatus`, `HealthStatus`) | U2, U3, U4 |
| Error catalog | `ClosetCastError` and stable codes, with the user-facing message and HTTP status for each | All units |
| Outfit guardrail | `validate_outfit` (owned IDs only, no duplicates) (US-9.2) | U3, U4 |
| Weather rules | `check_weather_fit` (NFR-Q.2), forecast-or-typical selection (D5), fallback (US-9.4) | U3, U4 |
| Units | °C/°F conversion and display (NFR-U.4) | U2, U3, U4 |
| Geocoding | City → location, with match selection | U2 (home city), U3, U4 |
| Cache | Time-to-live rules for weather, geocoding and places (NFR-P.2) | U3 (places), U4 |
| Agent engine | Tool-calling loop, 8-call cap, partial results (US-9.5), validation retry (US-9.2) | U2 (`GAP_DETAILS`), U3, U4 |
| Tool registry | Allowed-tool check, argument validation, tool errors as results | U3, U4 |
| Job lifecycle | Job states, transitions, retry and resume rules (AD-4, US-9.3) | U2 (`tag_photo`), U4 (`plan_trip`) |
| Degradation | Behavior with no key, outage, invalid output (US-9.3) | All units |
| Privacy notice | When it is shown, what it covers, how it is acknowledged (US-9.1) | U2, U4 (upload pages) |
| Health | What `/health` reports (NFR-R.5) | — |
| Frontend base | Base layout, navigation, error display, privacy notice UI | All units |

---

## Part B: Functional Design Execution Checklist (Steps 6–7, after answers are approved)

- [x] B1. Analyze answers; create a clarification file if any answer is ambiguous or contradictory (done 2026-12-11: 2 conflicts + 9 ambiguities found in Q10, Q15, Q17; see `u1-foundation-agent-core-functional-design-clarification-questions.md`)
- [x] B2. Check every decision against `requirements.md`, `stories.md` and the application design documents; list the documents that need updates and apply them (standing team instruction)
- [x] B3. `domain-entities.md`: shared domain models with fields, types, constraints and relationships; the error catalog (code → meaning → HTTP status → user message)
- [x] B4. `business-rules.md`: outfit ID validation; weather rules and thresholds; forecast or typical selection; weather fallbacks; unit conversion and rounding; geocoding match rules; cache time-to-live and key rules; privacy notice rules; degradation rules; input limits shared by all units
- [x] B5. `business-logic-model.md`: agent engine loop (cap, partial result, validation retry); tool registry flow; job state machine (states, transitions, retry, resume); standard planning pattern as used by later units; health check logic
- [x] B6. `frontend-components.md`: base layout, navigation, error display, privacy notice flow, job-progress polling component (shared by U2 and U4)
- [x] B7. Misuse cases (SECURITY-11): prompt injection, runaway agent loop, tool-argument abuse, job floods, cache poisoning by malformed upstream data
- [x] B8. "Testable Properties" section (PBT-01) for every U1 component, with the property category for each, and "No PBT properties identified" plus a reason where none apply
- [x] B9. Validate Mermaid and ASCII content (content-validation.md); include text alternatives
- [x] B10. Security Baseline and PBT compliance summary; present the completion message

---

## Part C: Questions (Step 3)

Please answer each question by writing the letter after the `[Answer]:` tag. If no option fits, choose the last option (Other) and describe what you want. Where a recommended default exists, it is listed first and marked **(Recommended)**.

### Domain Model

## Question 1
`validate_outfit` and the weather rules need some clothing fields now, but U2 owns the full tagging schema. How much of the `ClosetItem` model should U1 fix as a shared contract?

A) **(Recommended)** U1 fixes the fields that cross-unit rules need: `id`, `category` (fixed list: `top`, `bottom`, `dress`, `outerwear`, `shoes`, `accessory`), `warmth` (1–5), `rain_suitable` (bool), `formality` (1–5), `deleted` flag. U2 adds the rest (subcategory, colors, pattern, seasons, photo) in its own Functional Design using the additive-only rule.

B) U1 fixes the complete tag schema from FR-1.4 now (all fields, including subcategory values and the color list), so U2 only implements it.

C) U1 fixes only `id` and `category`; every other field is decided by U2.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
Should a "one-piece" category exist besides `dress` (for example jumpsuits and overalls), so that D8's "top and bottom, or a dress" rule covers them?

A) **(Recommended)** No separate category. Jumpsuits and overalls are tagged `dress` (described in U2 as "one-piece"); D8 wording stays as is.

B) Add a `one_piece` category; D8 becomes "top and bottom, or a dress or one-piece".

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Outfit Guardrail (US-9.2)

## Question 3
What should `validate_outfit` (U1, security-critical) check? Composition (D8) is owned by U3's `check_composition`.

A) **(Recommended)** Ownership only: every ID exists in the closet, is not deleted, and appears once. Composition and weather are separate checks that services run after it.

B) Ownership plus a basic shape check (at least one item; at most one pair of shoes); full composition stays in U3.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
US-9.2 says that when validation fails "the AI is asked to retry once". What does one retry mean?

A) **(Recommended)** One extra LLM turn in the same conversation: the engine sends back the validation errors (for example "item 42 is not in the closet") and asks for a corrected final answer with tools disabled. If that also fails, the request fails with `LLM_OUTPUT_INVALID` and nothing is saved.

B) A full second agent run (a new conversation with a new 8-call budget) that includes the error reasons.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Agent Engine (US-9.5, FR-9.2)

## Question 5
How should the 8-tool-call cap be counted when the model asks for several tools in one turn (parallel tool calls)?

A) **(Recommended)** Each tool call counts as one. If a turn asks for more calls than remain, the engine runs only the calls that fit (in the order given), returns "cap reached" results for the rest, and moves to the partial-answer step. The 9th call is never executed.

B) Each turn counts as one, no matter how many tools it calls (up to 8 turns).

C) Parallel tool calls are disabled; the model may call one tool per turn.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
When the cap is reached, how does the engine produce "the best partial plan with a note" (US-9.5)?

A) **(Recommended)** It makes one final LLM turn with tools disabled, asking for the structured output from what it has so far. The result is marked `partial = true`, and a note says what is incomplete (written by the model, with a fixed fallback text). The partial output still goes through validation (fail closed).

B) No extra turn: the engine returns a fixed message "Request needed too many steps" and no plan.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7
What happens when a tool fails during the agent loop (for example `get_weather` raises `WEATHER_UNAVAILABLE`, or the model sends invalid arguments)?

A) **(Recommended)** The registry returns a structured error result to the model (code and short message, no internals). It counts toward the cap, and the model decides what to do next. Only LLM failures (`LLM_UNAVAILABLE`, `LLM_NOT_CONFIGURED`) end the request.

B) Any tool failure ends the request with that tool's error code.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Weather Rules (NFR-Q.2, D5, D8, US-9.4)

## Question 8
NFR-Q.2 says "no coat when the high is > 27 °C (80 °F)". Which items count as a "coat" for this rule?

A) **(Recommended)** Any `outerwear` with `warmth ≥ 3`. Light outerwear (warmth 1–2, for example a light rain shell or a thin cardigan) is still allowed in hot weather.

B) Any `outerwear` item at all.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 9
NFR-Q.2 says "a rain layer when rain probability ≥ 60%". What satisfies this rule?

A) **(Recommended)** At least one `outerwear` item with `rain_suitable = true`. If the closet has none, the rule is reported as a gap ("to buy", D13) instead of failing the outfit.

B) Any item with `rain_suitable = true` (for example rain boots alone count).

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
D8 says outerwear is included "only when weather or dress code needs it". When does the weather require outerwear?

A) **(Recommended)** When the day's **low** is below 12 °C (54 °F), or the rain rule applies. The threshold is adjusted by the profile's temperature sensitivity: "runs cold" +3 °C, "runs warm" −3 °C. The coat rule (Q8) is also adjusted the same way.

B) Same as A but without the temperature-sensitivity adjustment (one fixed threshold for everyone).

C) When the day's **high** is below 15 °C (59 °F), with no adjustment.

D) Other (please describe after [Answer]: tag below)

[Answer]: D — Follow A, but when the daily high exceeds the adjusted coat threshold and the daily low requires outerwear, recommend lightweight removable layers rather than heavy coats. If suitable layers are unavailable, report the limitation.

## Question 11
How is "typical weather" (D5: average of the same calendar dates over the past 5 years) computed? The archive API has temperatures and precipitation amounts, but no precipitation **probability**.

A) **(Recommended)** Use a ±3-day window around the same date in each of the past 5 years (35 days of data). High and low are the means of the daily max and min. Rain probability is the percentage of those days with ≥ 1 mm of precipitation.

B) Use exactly the same date in each of the past 5 years (5 data points), with rain probability = share of those 5 days with ≥ 1 mm.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 12
Which date counts as "today" for the 16-day forecast horizon, the daily outfit ("today or tomorrow") and the worn log, especially when the user overrides the city (US-3.5)?

A) **(Recommended)** The local date of the computer running ClosetCast, from an injectable clock. A city override changes the place, not the date. The forecast horizon is today through today + 15 days.

B) The local date in the target city's time zone.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Units and Geocoding

## Question 13
How are temperatures shown in the user's unit (NFR-U.4)?

A) **(Recommended)** Stored as °C with one decimal place. Shown as whole degrees in the preferred unit (rounded half up), with the unit symbol. Thresholds in the rules always use the stored °C value, never the rounded display value.

B) Shown with one decimal place in the preferred unit.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 14
When a city name matches several places (for example "Portland" or "Paris"), what does geocoding do?

A) **(Recommended)** Pick the top result from Open-Meteo (it ranks by population), and always show the resolved name and country (for example "Portland, Oregon, United States") so the user can correct it by typing "Portland, Maine".

B) Show the top 5 matches and ask the user to choose before continuing.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Cache (NFR-P.2)

## Question 15
When the upstream service fails and only an **expired** cache entry exists, what should happen?

A) **(Recommended)** Expired entries are never used for forecasts (the normal fallback to typical weather applies). For geocoding, historical weather and places, an expired entry may be used when the service fails, because these change slowly; the result is used as-is without a label.

B) Never use expired entries for anything; follow the normal failure rules.

C) Other (please describe after [Answer]: tag below)

[Answer]: C, Follow A, but label results that rely on expired cache entries as cached or potentially outdated. Never use expired forecasts as current weather information. Clearly label historical weather when used as a fallback.

### Job Lifecycle (AD-4, US-9.3)

## Question 16
Which job states should exist? (Used by `tag_photo` in U2 and `plan_trip` in U4; shown to the user through polling.)

A) **(Recommended)** `queued` → `running` → `succeeded` or `failed`, plus `waiting_retry` (with a "next attempt at" time) for temporary failures. No cancel action in the MVP.

B) Same as A, plus a `cancelled` state and a cancel button.

C) Only `pending`, `done` and `failed`.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 17
US-9.3 says tagging "resumes when the AI is available again". How long does a job keep retrying when OpenAI is down?

A) **(Recommended)** Temporary failures (`LLM_UNAVAILABLE`, network errors) move the job to `waiting_retry` with growing delays, with no attempt limit for `tag_photo`; the UI shows "waiting for AI". `plan_trip` fails after a few attempts because the user is waiting for it. `LLM_NOT_CONFIGURED` jobs stay waiting until the app restarts with a key. Permanent errors (for example `not_clothing`, invalid image) fail at once.

B) Every job type gets the same fixed attempt limit; after that it is `failed`, and the user presses "Retry".

C) Other (please describe after [Answer]: tag below)

[Answer]: C, Follow A, but use capped exponential backoff for temporary photo-tagging failures. Suspend retries when credentials are invalid or credits are exhausted until the configuration is corrected. Trip planning should stop after three attempts and allow the user to retry manually. Permanent input errors should fail immediately.

## Question 18
What happens to jobs that were `running` when the app stopped (crash or Ctrl+C)?

A) **(Recommended)** At startup they go back to `queued` and run again. This does not count as a failed attempt. Handlers must be safe to run twice (for example, tagging overwrites the same item's tags; trip planning replaces the same draft plan).

B) At startup they are marked `failed` with code `JOB_INTERRUPTED`, and the user retries by hand.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Privacy Notice (US-9.1)

## Question 19
Besides photos and itineraries, event descriptions, daily plans text and refinement feedback are also sent to OpenAI. What should the privacy notice cover, and when is it shown?

A) **(Recommended)** One notice that lists everything sent to OpenAI (photos, itinerary text and PDFs, event descriptions, plans text, feedback, and the closet item tags used for recommendations). It is shown before the **first AI action of any kind**; it must be acknowledged once; the acknowledgement is stored in the database. The notice has a version number; if the text changes, it is shown again.

B) As the story says: shown only before the first photo or itinerary upload, covering photos and itineraries only.

C) Same as A, but without a version number (acknowledged once, forever).

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 20
How should the privacy notice look in the UI (no inline scripts are allowed, NFR-S.3)?

A) **(Recommended)** A full page (`/privacy-notice`) that the user is redirected to, with an "I understand" button (form POST) that returns them to where they were. A "Privacy" link in the footer shows it again at any time.

B) A native `<dialog>` modal on the current page, opened by the vendored app JavaScript.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Errors and Degradation (US-9.3, US-9.4)

## Question 21
How should errors look to the user in the HTML pages?

A) **(Recommended)** An inline alert at the top of the affected area (an HTMX partial with `role="alert"`) showing the plain message and the stable code in small text (for example "AI features are not configured (LLM_NOT_CONFIGURED)"), plus a "Try again" button when a retry makes sense. Full error pages are only for 404 and 500.

B) A full error page for every error.

C) Message only; codes appear only in the JSON API and in logs.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 22
FastAPI's default response for invalid input is a 422 with its own format. Should invalid input use the project error format too?

A) **(Recommended)** Yes. Invalid input returns 422 with `{"detail": {"code": "VALIDATION_ERROR", "message": ..., "fields": [{"field", "problem"}]}}`, without echoing the submitted values back.

B) Keep FastAPI's default 422 format for invalid input; use the project format for everything else.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 23
When the AI is not configured or unavailable, should AI buttons be disabled ahead of time, or only fail when pressed?

A) **(Recommended)** When no key is configured, pages show a banner "AI features are not configured" and AI buttons are disabled with an explanation. For outages (which can't be known in advance), buttons stay enabled and show the `LLM_UNAVAILABLE` alert when they fail.

B) Buttons are never disabled; every case shows the error alert when pressed.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Health (NFR-R.5)

## Question 24
What should `GET /health` report?

A) **(Recommended)** `status` (`ok` or `degraded`), `database` (ok or error), `llm_configured` (true or false), and `job_runner` (running or stopped, with the number of queued jobs). No external calls (it never contacts OpenAI or Open-Meteo), no secrets, no version numbers (SECURITY-09).

B) Only `status`, `database` and `llm_configured`, as in NFR-R.5.

C) Same as A, plus a live check that calls OpenAI to test the key.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

### Frontend Base (C1)

## Question 25
What should the shared navigation in the base layout contain? (Feature pages are filled in by U2–U4; U1 only builds the layout and placeholder pages.)

A) **(Recommended)** Home (`/`), Today, Closet, Occasions, Trips, Gaps, Profile, plus a footer with Privacy and the health status. Links to pages that aren't built yet show a "Coming soon" placeholder until their unit is done.

B) Only Home and Profile in U1; each unit adds its own nav links when it delivers its pages.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Testable Properties (PBT-01)

## Question 26
The unit-of-work plan lists U1's PBT targets: `validate_outfit` invariants, weather rule checks, °C/°F round trip, Pydantic serialization round trips, cache time-to-live logic, and job state transitions (stateful PBT, PBT-06). Should the agent engine's cap be added as a property (random fake-LLM scripts: the engine never executes more than 8 tool calls, and always ends with a full, partial or error result)?

A) **(Recommended)** Yes, add it as an invariant property using a scripted `FakeLLMClient`.

B) No; cover the cap with example-based tests only.

C) Other (please describe after [Answer]: tag below)

[Answer]: A 
