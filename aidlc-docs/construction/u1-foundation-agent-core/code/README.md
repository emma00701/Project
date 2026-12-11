# U1 Foundation & Agent Core: Code Index

**Unit**: U1 Foundation & Agent Core
**Plan**: [`u1-foundation-agent-core-code-generation-plan.md`](../../plans/u1-foundation-agent-core-code-generation-plan.md)
**Created**: 2026-12-11

Application code is in `src/closetcast/` and tests are in `tests/` at the repository root. This folder holds Markdown summaries only.

## 1. Code Summaries

| Summary | Covers |
|---|---|
| [business-logic-summary.md](business-logic-summary.md) | `domain/`: models, error catalog, outfit validation, weather rules, typical weather, units, geocoding rules, job policy, privacy rules (Steps 2-4) |
| [repository-layer-summary.md](repository-layer-summary.md) | `config.py`, `logging_config.py`, `db/`: settings, logging, SQLite, the cache, job and profile repositories (Steps 6-8) |
| [api-layer-summary.md](api-layer-summary.md) | `tools/`, `agent/`, `jobs/`, `services/`, `security/`, `api/`, `container.py`, `main.py` (Steps 10-13) |
| [frontend-summary.md](frontend-summary.md) | `web/`: page routes, templates, static and vendored assets, frontend tests (Steps 15-17) |
| codespaces-verification.md | Step 22 (written when the step is done) |
| live-smoke-results.md | Step 23 (written when the step is done) |

**Deployment artifacts:**
- The `closetcast` console script (`[project.scripts]` in `pyproject.toml`, which runs `closetcast.main:run`) is the deployment artifact for this local app.
- Database migration scripts are N/A: tables are created at startup (technical environment).
- CI: `.github/workflows/ci.yml`.

## 2. Story-to-Code Map

| Story | Code | Tests |
|---|---|---|
| **US-9.1** Know what is sent to OpenAI | `domain/privacy.py` (notice, `safe_next`), `db/profile.py` (acknowledgement), `services/privacy.py` (gate), `api/errors.py` (409 `PRIVACY_NOTICE_REQUIRED`), `web/routes/pages.py` (`/privacy-notice`, `ensure_ai_allowed`), `templates/privacy_notice.html`, footer link in `base.html` | `unit/domain/test_privacy.py`, `unit/db/test_profile_repository.py`, `unit/services/test_privacy_service.py`, `property/test_privacy_props.py`, `test_acknowledgement_props.py`, `test_privacy_gate_props.py`, `integration/test_pages.py` (privacy flow) |
| **US-9.2** Only clothes I own are recommended | `domain/outfits.py` (`validate_outfit`), `domain/errors.py` (`UNKNOWN_CLOSET_ITEM`, `DUPLICATE_CLOSET_ITEM`, `LLM_OUTPUT_INVALID`), `agent/engine.py` (validation-retry turn, fail closed) | `unit/domain/test_outfits.py`, `property/test_validate_outfit_props.py`, `unit/agent/test_engine.py`, `property/test_engine_props.py` |
| **US-9.3** Keep using ClosetCast when the AI is unavailable | `domain/jobs.py` (error classes, backoff, `after_failure`), `db/jobs.py`, `jobs/runner.py` (pause, resume, retry), `agent/llm.py` (error translation, retries), `services/ai_status.py`, `services/deadline.py`, `main.py` (starts without a key), `api/routes/jobs.py`, banners and Resume AI in `base.html` and `pages.py` | `unit/domain/test_jobs_policy.py`, `property/test_jobs_policy_props.py`, `unit/db/test_job_repository.py`, `test_job_repository_stateful.py`, `test_runner_stateful.py`, `unit/jobs/*`, `unit/agent/test_llm_adapter.py`, `unit/services/test_ai_status.py`, `test_deadline.py`, `integration/test_jobs_api.py`, `test_app_startup.py`, `test_pages.py`, `test_middleware.py` (Codespaces cases); real Codespaces run in Step 22 |
| **US-9.4** Handle weather or place lookup failures | `domain/weather_rules.py`, `domain/typical_weather.py`, `domain/geocoding_rules.py`, `db/cache.py` (stale reads), `tools/weather.py`, `tools/geocoding.py`, `tools/http.py`, `services/context_builder.py` (labels), `api/errors.py` (`WEATHER_UNAVAILABLE`, `CITY_NOT_FOUND`) | `unit/domain/test_weather_rules.py`, `test_typical_weather.py`, `test_geocoding_rules.py`, `unit/tools/*`, `unit/db/test_cache_repository.py`, `property/test_cache_stateful.py`, `test_weather_rules_props.py`, `test_typical_weather_props.py`, `test_geocoding_props.py`, `unit/services/test_context_builder.py`. The place-lookup fallback is delivered by U3 |
| **US-9.5** Get a partial answer at the step limit | `domain/models.py` (`AgentResult.partial`, `note`, `FALLBACK_PARTIAL_NOTE`), `agent/engine.py` (8-call cap, partial turn), `agent/prompts` (`PARTIAL_INSTRUCTION`) | `unit/agent/test_engine.py`, `property/test_engine_props.py`. Showing the note on outfit pages is done by U3 and U4 |

## 3. Property-to-Test Map (PBT-01)

Property tests are in `tests/unit/property/`, except the error-body property, which needs the app (`tests/integration/test_error_body_props.py`).

| Property (business-logic-model 7; NFR Design) | Category | Test |
|---|---|---|
| `validate_outfit` accepts exactly unique, owned, non-deleted IDs | Invariant | `test_validate_outfit_props.py` |
| `validate_outfit` reports every bad ID (set difference) | Easy verification | `test_validate_outfit_props.py` |
| `validate_outfit` verdict independent of ID order | Commutativity | `test_validate_outfit_props.py` |
| `weather_needs` matches a reference reading of the threshold table | Oracle (PBT-05) | `test_weather_rules_props.py::test_needs_match_oracle` |
| `weather_needs` monotonic (colder never needs less) | Invariant | `test_weather_rules_props.py::test_colder_never_needs_less`, `test_runs_cold_needs_at_least_...` |
| Coat limit ≤ 27 °C for every sensitivity | Invariant | `test_weather_rules_props.py::test_coat_limit_never_above_27` |
| A coat on a day above the coat limit is a violation | Invariant | `test_weather_rules_props.py::test_coat_too_warm_iff_hot_and_coat_worn` |
| A required need is satisfied, a violation or an unmet need: exactly one | Invariant | `test_weather_rules_props.py::test_outerwear_need_has_exactly_one_outcome` |
| An unmet need only when no non-deleted item satisfies it | Easy verification | same test (`unmet only if the closet lacks one`) |
| Typical weather bounds; rain probability 0-100 | Invariant | `test_typical_weather_props.py::test_aggregate_bounds` |
| `source = forecast` only within today … today + 15; `typical_reason` set exactly for historical average | Invariant | `test_typical_weather_props.py::test_horizon_is_16_days`, `test_source_reason_invariant` |
| Unit conversion round trip | Round trip (PBT-02) | `test_units_props.py` |
| Display rounding within 0.5 | Invariant | `test_units_props.py` |
| Every shared model JSON round trip | Round trip (PBT-02) | `test_models_props.py` |
| `DailyWeather` rejects min > max and a missing or extra `typical_reason` | Invariant | `test_models_props.py` |
| Cache: fresh before expiry, stale only when allowed | Stateful (PBT-06) | `test_cache_stateful.py` |
| Cache put idempotent | Idempotence (PBT-04) | `test_cache_stateful.py` |
| Job lifecycle matches a model; final states never change; `plan_trip` ≤ 3 failures; blocked never claimed | Stateful (PBT-06) | `test_job_repository_stateful.py`, `test_runner_stateful.py` |
| Engine: ≤ 8 executed tool calls, ≤ 2 tools-disabled turns, always a result or `LLM_*` error | Invariant | `test_engine_props.py` |
| Engine fails closed when the validator always rejects | Invariant | `test_engine_props.py` |
| Acknowledging twice equals once | Idempotence (PBT-04) | `test_acknowledgement_props.py` |
| `safe_next` always a local path with a single leading "/" | Invariant | `test_privacy_props.py` |
| Geocoding qualifier invariant | Invariant | `test_geocoding_props.py` |
| Error bodies never contain the submitted value | Invariant | `integration/test_error_body_props.py` |
| Backoff delay: `tag_photo` within ±20% of min(15 s × 2^(n−1), 15 min); `plan_trip` 10 s then 20 s (NFR Design) | Invariant | `test_jobs_policy_props.py` |
| `TRUSTED_ORIGIN` parser accepts only exact HTTPS origins, no wildcard (NFR Design) | Invariant | `test_trusted_origin_props.py` |
| Privacy gate: allowed iff the current version is acknowledged (Step 12) | Invariant | `test_privacy_gate_props.py` |

Hypothesis profiles (`tests/conftest.py`): `dev` runs 100 examples; `ci` runs 200 examples, derandomized (`HYPOTHESIS_PROFILE=ci`). Shared generators are in `tests/strategies/` (PBT-07).

## 4. Quality Gate Sanity Run (Step 21)

Run on 2026-12-11T23:15:23Z in the codespace, using the same commands as CI. Tests use the fake LLM and fake HTTP, so they need no key and make no network calls. The formal results are produced in Build and Test.

| Check | Result |
|---|---|
| `ruff check src tests` | passed |
| `ruff format --check src tests` | passed (141 files) |
| `mypy --strict src tests` | passed (140 source files) |
| `pytest` (dev profile, 100 examples) | 447 passed, 5 live tests deselected |
| `pytest` (`HYPOTHESIS_PROFILE=ci`, 200 examples, derandomized) | 447 passed, 5 live tests deselected |
| Coverage overall (threshold 60%) | 96% |
| Coverage `domain/` (threshold 80%) | 99% |
| Coverage `tools/` (threshold 80%) | 94% |
| Coverage `agent/` (no threshold) | 97% |
| `pip-audit --strict` on the locked dependencies | no known vulnerabilities |

`ruff format --check` is scoped to `src` and `tests`: the installed ruff also formats Python code blocks inside Markdown, and the design documents are not reformatted.
