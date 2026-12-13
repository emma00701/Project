# U3 API Layer Summary

**Unit**: U3 Daily, Occasion & Refine
**Plan steps**: 11 (wiring), 14 (JSON routes and tests)
**Stories**: US-3.1 to US-3.6, US-4.1, US-4.2, US-4.4, US-5.5, US-8.2
**Created**: 2026-12-13

## 1. JSON Routes (`api/routes/outfits.py`, `api/routes/occasions.py`)

`{day}` is `today`, `tomorrow`, or the ISO date of one of them (A2). Any other value is a `VALIDATION_ERROR` naming the field `day`, without repeating the value.

| Method and path | Purpose | Main errors |
|---|---|---|
| `GET /api/outfits/daily/{day}` | The saved plan, with no AI or weather request. An unreadable plan gives `unreadable: true` and no plan | `PLAN_NOT_FOUND` 404, `VALIDATION_ERROR` 422 |
| `POST /api/outfits/daily` | Get an outfit (`target`, optional `city` and `plans`) | `PRIVACY_NOTICE_REQUIRED` 409, `LLM_NOT_CONFIGURED` 502, `PROFILE_MISSING` 409, `CLOSET_EMPTY` 409, `CITY_NOT_FOUND` 422, `LLM_OUTPUT_INVALID` 502, U1's AI and weather errors |
| `POST /api/outfits/daily/{day}/regenerate` | A different outfit (optional `city` and `plans`) | As above, plus `PLAN_NOT_FOUND` |
| `POST /api/outfits/daily/{day}/refine` | Change the outfits (`feedback`, 1 to 2,000 characters) | As above |
| `POST /api/outfits/daily/{day}/worn` | "I wore this" (`role`); today only | `VALIDATION_ERROR` for tomorrow, `PLAN_NOT_FOUND` |
| `POST /api/occasions/parse` | Step 1: the fields to review, with highlights and the curated guidance. Saves nothing | `VALIDATION_ERROR` (before any AI request), AI gate errors, `LLM_OUTPUT_INVALID` |
| `GET /api/occasions` | The list: upcoming soonest first, then past | — |
| `POST /api/occasions` | Step 2: plan the confirmed event (201) | `EVENT_INCOMPLETE` 422, `VALIDATION_ERROR` (past date), the daily errors |
| `GET /api/occasions/{id}` | The saved plan, with no AI request | `PLAN_NOT_FOUND` 404 |
| `POST /api/occasions/{id}/refine` | Change the outfit (`feedback`) | `PLAN_NOT_FOUND`, AI errors |

Daily responses are a `DailyView` (`day`, `plan`, `unreadable`, `worn_today`). Occasion responses are an `OccasionView` (`id`, `plan`, `unreadable`). Request models forbid unknown fields.

## 2. Security

- U1's error format, security headers, and Host and Origin checks apply to every route. Every U3 POST route refuses a missing or foreign `Origin` (403).
- U3 routes keep U1's 1 MB body limit; none is raised.
- The services check the privacy notice, then the AI configuration, then the profile and closet, before any AI, weather or place request.
- Error details name fields and rules only. Tests check that plans text, descriptions, titles, feedback and unknown city names are never repeated in an error.

## 3. Wiring

`main.py` adds the extension `add_daily_occasions` after U2's. It mounts the two JSON routers and the two page routers. U1's placeholders for `/today` and `/occasions` disappear because `add_placeholders` runs last. Both `main.py` and `container.py` are listed for review by all three members in [shared-contract-review.md](shared-contract-review.md), Part B.

## 4. Tests

| File | Covers |
|---|---|
| `integration/test_u3_api.py` | Daily and occasion life cycles; every error code above; gates in order with no AI, weather or place request; unreadable plan; Origin on every POST route; the 1 MB limit; no user text in errors |
| `integration/test_u3_privacy_notice.py` | Notice version 2 must be accepted again; the OpenStreetMap line is shown |
