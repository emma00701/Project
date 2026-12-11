# U1 Business Logic Summary

**Unit**: U1 Foundation & Agent Core
**Plan steps**: 2 (business logic), 3 (rules), 4 (tests)
**Stories**: US-9.1, US-9.2, US-9.3, US-9.4
**Created**: 2026-12-11

The domain layer is pure Python. It does no I/O, and time and randomness come in through the `Clock` and `RandomSource` protocols. Every other layer builds on it. Rule IDs refer to `functional-design/business-rules.md`.

## 1. Modules

| Module | Purpose |
|---|---|
| `src/closetcast/domain/errors.py` | Error catalog (`CATALOG`: code → HTTP status and user message), `FieldProblem`, `ClosetCastError` and its subclasses |
| `src/closetcast/domain/clock.py` | `Clock` and `RandomSource` protocols; `SystemClock`, `SystemRandom` |
| `src/closetcast/domain/models.py` | Enums and shared Pydantic models (frozen; extra fields forbidden) |
| `src/closetcast/domain/outfits.py` | Outfit ownership guardrail |
| `src/closetcast/domain/units.py` | Celsius/Fahrenheit conversion and display rounding |
| `src/closetcast/domain/weather_rules.py` | Weather needs and outfit weather check |
| `src/closetcast/domain/typical_weather.py` | Forecast horizon, typical-weather window and averages, source labels |
| `src/closetcast/domain/geocoding_rules.py` | City input validation, cache key, qualifier-based result selection |
| `src/closetcast/domain/jobs.py` | Error classes, per-type retry policy, backoff, state after a failure |
| `src/closetcast/domain/privacy.py` | Privacy notice (version 1) and `safe_next` return-path guard |

## 2. Rule-to-Function Map

| Rules | Function or type | Notes |
|---|---|---|
| BR-V1 to BR-V6 | `owned_ids`, `outfit_problems`, `validate_outfit` | Fails closed. Every problem is reported together. IDs appear only in `internal`, never in the user message |
| BR-W2 to BR-W5 | `weather_needs`, `THRESHOLDS_C`, `MAX_COAT_LIMIT_C`, `RAIN_PROBABILITY_THRESHOLD` | runs_cold 15/27, normal 12/27, runs_warm 9/24 °C. Rain layer needed from 60% |
| BR-W6 to BR-W13 | `check_weather_fit` | COAT_TOO_WARM; MISSING_OUTERWEAR / MISSING_RAIN_LAYER when the closet has a suitable item; otherwise one unmet need plus a note written by code |
| BR-F1 to BR-F4 | `check_target_day`, `in_forecast_horizon`, `FORECAST_HORIZON_DAYS` | Past dates rejected. Forecast covers today through today + 15 |
| BR-F5 to BR-F7 | `typical_window_dates`, `aggregate_typical`, `ArchiveDay`, `TypicalValues` | ±3 days over the 5 previous years. 29 February maps to 28 February. Rain probability is the share of days with ≥ 1 mm |
| BR-F8, CQ4 | `weather_label` | Forecast / typical labels with a stale-data suffix |
| BR-U1 to BR-U4 | `c_to_f`, `f_to_c`, `round_half_away_from_zero`, `display_value`, `format_temperature` | Rules always compare stored Celsius values |
| BR-G1 to BR-G3 | `normalize_city_input`, `cache_key`, `split_query`, `select_result` | Letters plus ` ,.'’-` only, 1 to 100 characters |
| BR-N1, BR-N5 | `NOTICE`, `safe_next` | Return path must be local: one leading "/", no backslash or control characters, ≤ 500 characters |
| BR-D, CQ7 to CQ12 | `classify`, `MAX_ATTEMPTS`, `backoff_delay`, `after_failure` | `tag_photo`: no attempt limit, 15 s doubling to 15 min, ±20% jitter; blocked errors pause it with no next-attempt time. `plan_trip`: 3 attempts (waits of 10 s and 20 s); blocked errors fail it at once |
| BR-E1 to BR-E3 | `CATALOG`, `ClosetCastError`, `FieldProblem` | Unknown codes are refused. Codes used only internally map to HTTP 500 |
| Job display (US-9.3) | `display_status`, `JobStatus.from_job`, `Job.blocked` | "waiting for AI" when a retry is scheduled; "AI paused" when blocked |

Repositories, services and the job runner apply these results in Steps 6 to 12. The domain functions themselves never change state.

## 3. Tests

Run with `uv run pytest tests/unit`. Set `HYPOTHESIS_PROFILE=ci` for the derandomized 200-example profile.

### Example tests (`tests/unit/domain/`)

| File | Covers |
|---|---|
| `test_outfits.py` | Owned, unknown, deleted, duplicate and empty-closet cases; every problem reported; no IDs in the user message |
| `test_weather_rules.py` | Threshold boundaries for each sensitivity (strict "below"); coat limits 27/27/24; rain at 59/60/unknown; hot rainy day (coat rule wins, light rain layer); cool morning and hot afternoon; unmet-need notes in °C and °F; deleted items ignored |
| `test_typical_weather.py` | Past dates; horizon at offsets 0, 15 and 16; 35-day window; 29 February; averages with missing data; labels with stale suffix |
| `test_units.py` | Known conversions, half-away-from-zero rounding, formatting |
| `test_geocoding_rules.py` | Normalization, rejected inputs (rejected value not echoed), cache key, query split, qualifier selection |
| `test_jobs_policy.py` | Error classes, backoff sequence and jitter bounds, every transition in the policy table |
| `test_privacy.py` | Notice version and items; `safe_next` accepts local paths and rejects absolute, protocol-relative, backslash, CR/LF, DEL and over-long paths |
| `test_models.py` | Frozen and extra-forbidden models, item kinds, outfit limits, weather validators, tool and agent result validators, job display statuses |
| `test_errors.py` | Every error class's default code is in the catalog; messages are short; unknown codes are refused; internal-only codes map to 500 |

### Property tests (`tests/unit/property/`)

All of these use the shared strategies in `tests/strategies/domain.py` (PBT-07).

| File | Properties (PBT category) |
|---|---|
| `test_validate_outfit_props.py` | Owned and unique outfits always pass (easy verification); pass iff all IDs are owned and unique (invariant); deleted items are never owned; ID order never changes the result (commutativity) |
| `test_weather_rules_props.py` | Needs match an independent oracle (oracle); colder never needs less, and sensitivities are ordered (monotonicity); coat limit ≤ 27; COAT_TOO_WARM iff hot and a coat is worn; for outerwear needs, exactly one outcome applies, and an unmet need appears only when the closet lacks a suitable item (invariant); `ok` iff no violations |
| `test_typical_weather_props.py` | 35 window dates, all before the target; 16-day horizon; average bounds and rain probability between 0 and 100; source/reason invariant |
| `test_units_props.py` | °C → °F → °C round trip; rounding within 0.5 and symmetric; display is close to the value and monotonic |
| `test_models_props.py` | JSON round trip for every shared model, including the generic `AgentResult[Outfit]` (round trip) |
| `test_jobs_policy_props.py` | Backoff bounds (12 s to 18 min); backoff never shrinks; `after_failure` invariants (attempt counting, final states have no next-attempt time, `plan_trip` limit, `tag_photo` never fails on a temporary error) |
| `test_privacy_props.py` | `safe_next` returns either the input or "/"; its result is always a local path; it is idempotent |
| `test_geocoding_props.py` | Normalization is idempotent or rejects; over-long input is rejected; query split round trip; the selected candidate matches the qualifier and is the first match; with no qualifier the top result is chosen |

Shared test support: `tests/conftest.py` (Hypothesis `dev`/`ci` profiles, PBT-08), `tests/support/fixed.py` (`FixedClock`, `FixedRandom`), `tests/unit/domain/helpers.py`.

### Results (2026-12-11)

- `uv run pytest tests/unit`: 142 passed (dev profile); 142 passed with `HYPOTHESIS_PROFILE=ci`.
- Coverage of `closetcast.domain`: 99% (only `SystemClock` and `SystemRandom` lines are uncovered).
- `uv run ruff check`, `uv run ruff format --check` and `uv run mypy --strict src tests`: clean.
