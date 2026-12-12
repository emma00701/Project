# Code Generation Plan: U1 Foundation & Agent Core

**Stage**: CONSTRUCTION - Code Generation (U1), Part 1 Planning
**This plan is the single source of truth for U1 Code Generation.** Part 2 executes these steps in order, checking each box as soon as the step is done. Nothing outside this plan is generated.

---

## 1. Unit Context

| Item | Value |
| --- | --- |
| Workspace root | `/workspaces/INFO5940-Project` (greenfield; `aidlc-state.md`) |
| Code location | Layered modular monolith: `src/closetcast/` and `tests/` at the workspace root (approved code organization in `unit-of-work.md`; units own files across layers, not folders). **Never** inside `aidlc-docs/` |
| Documentation | Markdown summaries only, in `aidlc-docs/construction/u1-foundation-agent-core/code/` |
| Design inputs | `construction/u1-foundation-agent-core/functional-design/` (domain-entities, business-rules, business-logic-model, frontend-components), `nfr-requirements/` (nfr-requirements, tech-stack-decisions), `nfr-design/` (nfr-design-patterns, logical-components) |
| Dependencies on other units | None (U1 is first). U2–U4 depend on U1's contracts |
| Contracts provided | `domain/models.py`, `domain/errors.py`, `LLMClient` Protocol, `UseCaseConfig`, repository interfaces, `AppContainer`, job payload base, middleware order, web shell macros, test support |
| Database entities owned | `job`, `cache_entry`, `notice_acknowledgement` (in a `ProfileRepository` that U2 extends) |
| Out of scope for U1 | Closet, profile fields, tagging, daily/occasion/trip logic, places, dress codes, packing, gaps (U2–U4) |

### Stories implemented (traceability)
Corrected 2026-12-11 after team review: re-derived from each step's content; the per-step story tags below match this list (summary-only Steps 5, 9, 14, 18 implement no story).

- [x] **US-9.1** Know what is sent to OpenAI: Steps 2 (`PRIVACY_NOTICE_REQUIRED`, `PrivacyNotice`), 3 (`domain/privacy.py`), 4 (tests), 7 (acknowledgement in `ProfileRepository`), 8 (tests), 12 (privacy gate service), 13 (409 mapping), 15 (privacy page, footer link), 17 (redirect-flow tests)
- [x] **US-9.2** Only clothes I own are recommended: Steps 2 (`Outfit`, `UNKNOWN_CLOSET_ITEM`, `DUPLICATE_CLOSET_ITEM`, `LLM_OUTPUT_INVALID`), 3 (`validate_outfit`), 4 (tests and PBT), 10 (engine validation-retry turn, fail closed)
- [x] **US-9.3** Keep using ClosetCast when the AI is unavailable: Steps 2 (LLM error codes, `AIStatus`), 3 (job error classes and policy), 4 (tests), 7 (job repository), 8 (tests and stateful PBT), 10 (LLM adapter error translation), 11 (job runner pause, resume, retry), 12 (AI status service), 13 (app starts without a key, error mapping), 15 (banners, disabled AI button, Resume AI), 17 (page tests), 22 (verified in a real Codespaces run)
- [x] **US-9.4** Handle weather or place lookup failures: Steps 2 (`DailyWeather` reason and freshness, `WEATHER_UNAVAILABLE`), 3 (forecast-or-typical rules), 4 (tests), 7 (stale cache reads), 8 (tests), 10 (weather and geocoding tools with fallbacks), 12 (ContextBuilder labels), 13 (error mapping). The place-lookup fallback in this story is delivered by U3 (places tool)
- [x] **US-9.5** Get a partial answer when the AI hits its step limit: Steps 2 (`AgentResult.partial` and `note`), 10 (engine cap, partial turn, fallback note, tests and PBT). Showing the note on outfit pages is done by U3 and U4

### Testable properties carried forward (PBT-01)
Every property in `business-logic-model.md` §7, plus the two from NFR Design (backoff delay, `TRUSTED_ORIGIN` parser), has a PBT step below (Steps 4, 6, 8, 10, 11, 12, 13). Example-based tests are written alongside in every step (PBT-10). Property tests live in `tests/unit/property/`, separate from example tests (PBT-10 labeling).

### Environment notes for Part 2
- `uv` is **not installed**; Step 1 installs it (`pip install --user uv`, pinned version) and uses the system Python 3.12.
- These steps need **network access**: installing dependencies and creating `uv.lock` (Step 1), downloading HTMX and Pico CSS (Step 16), and looking up the commit SHAs of the GitHub Actions to pin them (Step 19).
- This workspace is a GitHub Codespace (`CODESPACES=true`, forwarding domain `app.github.dev`), so Step 22 is a real run here.
- Step 23 needs an OpenAI API key in the gitignored `.env`, supplied by a team member. The key is never printed, logged or committed. Live runs cost a few cents.
- Tests are formally executed in Build and Test. Step 21 runs the quality gate once as a sanity check, and anything that fails is fixed before the completion message.

---

## 2. Steps

### Project Structure Setup

- [x] **Step 1: Project configuration and tooling**
  - Install `uv` (pinned) with `pip install --user`; create `.python-version` (`3.12`).
  - `pyproject.toml`: project metadata; `requires-python = ">=3.12"`; runtime dependencies (fastapi, uvicorn, pydantic, pydantic-settings, sqlmodel, httpx, tenacity, openai, jinja2, pillow, pypdf, python-multipart for form and upload parsing); dev dependencies (pytest, pytest-asyncio, pytest-cov, respx, hypothesis, ruff, mypy, pip-audit, cyclonedx-bom); `[project.scripts] closetcast = "closetcast.main:run"`; ruff (line length 100; `E, F, I, B, UP, ASYNC`); mypy strict; pytest (`asyncio_mode = "auto"`, markers `live`, test paths); coverage settings (fail under 60 overall; per-package 80% check for `domain/` and `tools/` in Step 21 and CI).
  - `uv lock` → committed `uv.lock`; `uv sync`.
  - Update `.env.example` with every U1 setting (tech-stack-decisions.md §3), keeping the existing key and model lines.
  - Update `.gitignore` if needed (keep `data/` ignored).
  - Package skeleton with `__init__.py`: `src/closetcast/{api,api/routes,web,web/routes,services,agent,agent/prompts,tools,domain,db,jobs,security}`; `tests/{unit,unit/property,integration,live,fakes,strategies,support}`.

### Business Logic (domain, pure)

- [x] **Step 2: Error catalog and shared models** (US-9.1, US-9.2, US-9.3, US-9.4, US-9.5)
  - `src/closetcast/domain/errors.py`: `ClosetCastError` (code, message, status, optional fields) and subclasses; `CATALOG` with every code in domain-entities.md §9 (HTTP status, user message).
  - `src/closetcast/domain/models.py`: every enumeration and entity in domain-entities.md §1–8 (`ClosetItem` core, `Outfit`, `Freshness`, `GeoLocation`, `DailyWeather` with its cross-field rules, `WeatherNeeds`, `WeatherFitResult`, `PlanningContext`, `ToolCall`, `ToolResult`, `AgentResult[T]`, `Job`/`JobStatus` with `display_status`, `CacheHit`, `PrivacyNotice`, `HealthStatus`). Strict models (unknown fields rejected where input is untrusted).
  - `src/closetcast/domain/clock.py`: `Clock` Protocol, `SystemClock`; injectable random source Protocol.

- [x] **Step 3: Pure business rules** (US-9.1, US-9.2, US-9.3, US-9.4)
  - `domain/outfits.py`: `validate_outfit` (BR-V1–V6), reporting all problems.
  - `domain/weather_rules.py`: threshold table; `weather_needs` (BR-W2–W6); `check_weather_fit` (BR-W7–W13, precedence BR-W11); user notes (BR-W12).
  - `domain/typical_weather.py`: window dates (BR-F5, including 29 February); aggregation (BR-F6); horizon and source choice (BR-F2–F4); label text (BR-F8).
  - `domain/units.py`: `c_to_f`, `f_to_c`, display rounding half away from zero (BR-U).
  - `domain/geocoding_rules.py`: input validation, query and qualifier split, result selection (BR-G1–G3), display name.
  - `domain/jobs.py`: error classification table; per-type policy; pure backoff function (NFR Design §2.6); transition function returning the next state (business-logic-model §3).
  - `domain/privacy.py`: notice content and version 1 (BR-N1); `safe_next` (BR-N5).

- [x] **Step 4: Business logic tests** (US-9.1, US-9.2, US-9.3, US-9.4)
  - Example tests: `tests/unit/domain/test_outfits.py`, `test_weather_rules.py` (threshold boundaries 12.0/27.0, hot rainy day precedence, each sensitivity), `test_typical_weather.py`, `test_units.py`, `test_geocoding_rules.py`, `test_jobs_policy.py`, `test_privacy.py`, `test_models.py`, `test_errors.py`.
  - Shared Hypothesis strategies (PBT-07): `tests/strategies/domain.py` (closet items, closets, outfits drawn from closets, daily weather with min ≤ max and −30…45 °C, sensitivities, dates around the horizon, error codes).
  - Hypothesis profiles in `tests/conftest.py`: `dev` and `ci` (PBT-08, U1-M3).
  - Property tests (`tests/unit/property/`): `test_validate_outfit_props.py` (invariant, easy verification, commutativity); `test_weather_rules_props.py` (oracle, monotonicity, coat limit ≤ 27, coat-on-hot-day, exactly-one outcome, unmet need only when closet lacks it); `test_typical_weather_props.py` (bounds, source/reason invariant); `test_units_props.py` (round trip, rounding bound); `test_models_props.py` (JSON round trip for every shared model; `DailyWeather` rejects invalid combinations); `test_jobs_policy_props.py` (backoff bounds); `test_privacy_props.py` (`safe_next` always local; acknowledgement idempotence tested in Step 6); `test_geocoding_props.py` (qualifier invariant).

- [x] **Step 5: Business logic summary**: `aidlc-docs/construction/u1-foundation-agent-core/code/business-logic-summary.md` (modules, rule-to-function map, test list).

### Platform and Repository Layer

- [x] **Step 6: Settings, logging and database**
  - `src/closetcast/config.py`: `Settings` (pydantic-settings, `.env`); strict `TRUSTED_ORIGIN` parser; computed `allowed_origins` and `allowed_hosts`.
  - `src/closetcast/logging_config.py`: JSON formatter with redaction, context variables (request ID, job ID), console and daily rotating file (90 files), Uvicorn access log off.
  - `src/closetcast/db/session.py`: engine (WAL, `busy_timeout` 5 s, foreign keys), `create_tables`, `session_scope()` (short sessions).
  - `src/closetcast/db/tables.py`: `JobRow`, `CacheEntryRow`, `NoticeAcknowledgementRow`.
  - Tests: `tests/unit/test_config.py` (origin parsing, allowed sets, invalid values stop startup), `tests/unit/property/test_trusted_origin_props.py` (accepted values are exact HTTPS origins with no wildcard), `tests/unit/test_logging_config.py` (JSON fields, redaction, no user text).

- [x] **Step 7: Repositories** (US-9.1, US-9.3, US-9.4)
  - `src/closetcast/db/cache.py`: `CacheRepository.get/put/purge_expired` (BR-C1–C7).
  - `src/closetcast/db/jobs.py`: `JobRepository` (`create`, `claim_next`, `update_progress`, `complete`, `fail`, `schedule_retry`, `resume_blocked`, `requeue_running`, `counts`, `purge_finished`).
  - `src/closetcast/db/profile.py`: `ProfileRepository` with `notice_acknowledged(version)` and `acknowledge_notice(version)` only (U2 adds profile methods later).

- [x] **Step 8: Repository tests** (US-9.1, US-9.3, US-9.4)
  - Example tests: `tests/unit/db/test_cache_repository.py`, `test_job_repository.py`, `test_profile_repository.py` (temporary SQLite file per test).
  - Stateful PBT (PBT-06): `tests/unit/property/test_cache_stateful.py` (put/get/advance clock/service-failed reads vs. a dictionary model; idempotent put); `test_job_repository_stateful.py` (enqueue, claim, succeed, fail by class, advance clock, resume, restart vs. a model; final states never change; `plan_trip` ≤ 3 failed attempts; blocked jobs never claimed). Acknowledgement idempotence property.

- [x] **Step 9: Repository layer summary**: `aidlc-docs/construction/u1-foundation-agent-core/code/repository-layer-summary.md` (tables, columns, repository methods, rules enforced).

### Tools, LLM Adapter and Agent

- [x] **Step 10: HTTP tools, LLM adapter, agent engine and tool registry** (US-9.2, US-9.3, US-9.4, US-9.5)
  - `tools/http.py`: shared client factory (`User-Agent`, 10 s timeout), Open-Meteo retry policy (tenacity, 2 attempts), `MinIntervalLimiter`.
  - `tools/geocoding.py`: `geocode` with cache and stale fallback (BR-G, BR-C).
  - `tools/weather.py`: `get_forecast`, `get_typical_weather`, `get_weather` (business-logic-model §4); tool argument model for the agent.
  - `agent/llm.py`: message and part types, `LLMClient` Protocol, `OpenAILLMClient` (Responses API; per-role timeouts; tenacity 3 attempts honoring `Retry-After` ≤ 20 s; SDK retries off; error translation table (NFR Design §2.2); token and latency logging; AI status updates).
  - `agent/tools_registry.py`: `register`, `declarations`, `execute` (business-logic-model §2).
  - `agent/engine.py`: `AgentEngine.run` (business-logic-model §1: delimited user data, 8-call cap with partial calls, partial turn, validation retry turn, fail closed); ≤ 200 lines.
  - `agent/usecases.py`: `UseCaseConfig` and a registry where units add configs; `agent/prompts/` with shared delimiter text.
  - Test fakes: `tests/fakes/llm.py` (`FakeLLMClient` with scripts), `tests/strategies/agent.py` (random tool-call scripts).
  - Tests: `tests/unit/tools/test_http.py` (limiter with a fake clock, retry policy), `test_geocoding.py`, `test_weather.py` (respx: forecast, fallback to typical with each reason, stale cache, `WEATHER_UNAVAILABLE`), `tests/unit/agent/test_llm_adapter.py` (error translation, retries, no content logged; mocked transport), `test_tools_registry.py`, `test_engine.py` (cap with parallel calls, partial note fallback, validation retry, `LLM_OUTPUT_INVALID`, user data never in the system message).
  - Property tests: `test_engine_props.py` (≤ 8 executed calls, ≤ 2 tools-disabled turns, always result or `LLM_*` error; always-rejecting validator → `LLM_OUTPUT_INVALID`).

### Jobs and Services

- [x] **Step 11: Job runner** (US-9.3)
  - `jobs/runner.py`: handler registry, wake-up event plus 1 s check, per-type semaphores (3 / 1), classification and transitions through `domain/jobs.py`, backoff, graceful shutdown (5 s), `resume_blocked`.
  - Tests: `tests/unit/jobs/test_runner.py` (success, temporary retry, blocked pause and resume, `plan_trip` 3-attempt limit and immediate fail on blocked errors, restart re-queue, shutdown, concurrency limits); property test `test_runner_stateful.py` (runner + repository vs. model with a fake clock).

- [x] **Step 12: Services** (US-9.1, US-9.3, US-9.4)
  - `services/ai_status.py` (BR-D1–D5), `services/deadline.py` (60 s wrapper), `services/privacy.py` (gate, acknowledge, `safe_next`), `services/health.py` (BR-H), `services/context_builder.py` (U1 part: geocode + weather + `WeatherNeeds` per day + labels).
  - Tests: `tests/unit/services/test_ai_status.py`, `test_deadline.py`, `test_privacy_service.py`, `test_health.py`, `test_context_builder.py`; property test for the privacy gate (acknowledged current version ⇔ allowed).

### API Layer and Security

- [x] **Step 13: Security middleware, upload helpers, error mapping, container, app and API routes** (US-9.1, US-9.3, US-9.4)
  - `security/middleware.py`: request context, security headers (shared `apply_security_headers`), error catcher, Host allowlist, body size limit (per-route table), Origin check, in the NFR Design order.
  - `security/uploads.py`: `validate_and_store_image` (Pillow check, size, EXIF strip, re-orient, ≤ 1024 px, re-encode JPEG, UUID name) and `extract_pdf_text` (size, pages, pypdf) for U2 and U4.
  - `api/errors.py`: error mapper (JSON / HTMX partial / page by route).
  - `api/routes/health.py` (`GET /health`), `api/routes/jobs.py` (`GET /api/jobs/{id}`).
  - `container.py`: `AppContainer` with all U1 components and override hooks.
  - `main.py`: `create_app(settings, overrides)`, lifespan with the startup and shutdown order (logical-components §2), `/docs` only in debug, `run()` CLI binding to `127.0.0.1`.
  - Tests (integration, `tests/integration/`): `test_middleware.py` (headers on success, on 4xx rejections and on catcher-built 500 responses; Host; body limits per route; Origin strict incl. missing and trusted Codespaces origin; no CORS headers; **Codespaces-style requests**: `Host` of the forwarded hostname (e.g. `name-8000.app.github.dev`) and `Origin` equal to `TRUSTED_ORIGIN` are accepted; the same with `TRUSTED_ORIGIN` unset, or with a different `*.app.github.dev` origin, are rejected; `X-Forwarded-Host` never widens the allowlist), `test_errors.py` (JSON vs. HTMX vs. page; `VALIDATION_ERROR` never echoes values; `INTERNAL_ERROR` with request ID), `test_health_api.py`, `test_jobs_api.py`, `test_app_startup.py` (starts without a key; requeue and purge at startup; invalid `TRUSTED_ORIGIN` stops startup); `tests/unit/security/test_uploads.py`.
  - Property test: `test_error_body_props.py` (no submitted value in any `VALIDATION_ERROR` body).

- [x] **Step 14: API layer summary**: `aidlc-docs/construction/u1-foundation-agent-core/code/api-layer-summary.md` (routes, middleware order, error mapping, settings).

### Frontend

- [x] **Step 15: Web shell** (US-9.1, US-9.3)
  - `web/templates/base.html` (skip link, header, navigation with `aria-current`, banner area, alert area, footer with Privacy link and health text, `htmx-config` meta), `web/templates/macros.html` (AI button, inline alert, temperature, job progress), pages `home.html`, `privacy_notice.html`, `placeholder.html`, `errors/404.html`, `errors/500.html`, partials `partials/alert.html`, `partials/job_status.html`.
  - `web/routes/pages.py`: `/`, `GET/POST /privacy-notice`, `POST /ai/resume`, placeholder routes (`/today`, `/closet`, `/occasions`, `/trips`, `/gaps`, `/profile`), `GET /jobs/{id}/status` partial.
  - `web/static/app.js` (no inline scripts), `web/static/app.css` (small additions only).
  - Every interactive element has a stable `data-testid` (`{component}-{element-role}`).

- [x] **Step 16: Vendored assets**: download pinned HTMX and Pico CSS into `web/static/vendor/`; write `web/static/vendor/VENDORED.md` (source URL, version, SHA-256).

- [x] **Step 17: Frontend tests** (US-9.1, US-9.3)
  - `tests/support/a11y.py` (reusable HTML checks: `img` alt, input labels, `lang`, one `h1`), `tests/support/timing.py` (response-time helper for U1-P3).
  - `tests/integration/test_pages.py`: every U1 page passes the a11y helper; banners for `not_configured`, `paused_auth`, `paused_quota`; AI button disabled when not configured; privacy redirect flow and `next` handling; Resume AI; job status partial polls until final then stops; 404 and 500 pages; non-AI U1 pages respond in ≤ 1 s.
  - `tests/unit/test_vendored_assets.py` (checksums match `VENDORED.md`).
  - Note on U1-P3: the closet table belongs to U2, so U1 provides the timing helper and a 500-item `ClosetItem` generator in `tests/strategies/`; seeding them into the database and timing the closet page is done in U2.

- [x] **Step 18: Frontend summary**: `aidlc-docs/construction/u1-foundation-agent-core/code/frontend-summary.md`.

### Live Tests, CI, Documentation and Deployment

- [x] **Step 19: Live smoke tests and CI**
  - `tests/live/test_smoke.py` (`@pytest.mark.live`, skipped unless `RUN_LIVE_TESTS=1`): the five checks in U1-M4, recording latency.
  - `.github/workflows/ci.yml`: on pull requests and pushes to `main`; actions pinned by commit SHA; pinned uv; `uv sync --locked`; ruff check and format check, `mypy --strict src`, `pytest` with `HYPOTHESIS_PROFILE=ci` and coverage thresholds, `pip-audit`; live tests excluded.

- [x] **Step 20: Documentation and deployment artifacts**
  - `README.md`: setup with uv, `.env` settings, full-disk-encryption check, **Codespaces** section (Private port, `TRUSTED_ORIGIN`, data-at-rest note), running (`uv run closetcast`), quality gate, live tests, backup and restore of `data/`, SBOM command, `pip-audit`.
  - Deployment artifacts: the `closetcast` CLI entry point (Step 1) is the deployment artifact for a local app; **database migration scripts: N/A** (tables created at startup, technical environment).
  - `aidlc-docs/construction/u1-foundation-agent-core/code/README.md`: index of the code summaries, story-to-code map, PBT property-to-test map.

- [x] **Step 21: Sanity run of the quality gate**: `ruff check`, `ruff format --check`, `mypy --strict src`, `pytest` (fake LLM, no network), coverage check for `domain/` and `tools/` ≥ 80%; fix failures; record results in `code/README.md`. Formal results are produced in Build and Test.

### Hand-off Verification (Checkpoint 1; must pass before U1 is handed off to U2)

- [x] **Step 22: Codespaces private port forwarding verification** (US-9.3; NFR-S.5, U1-S2 to U1-S6)
  - Build `TRUSTED_ORIGIN` from the codespace's own variables: `https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}`; start `uv run closetcast` (bound to `127.0.0.1:8000`) with no OpenAI key.
  - Confirm port 8000 visibility is **Private** (`gh codespace ports`); if it isn't, stop and report (never make it public).
  - Automated checks from inside the codespace against `127.0.0.1:8000`: Codespaces-style `Host` + trusted `Origin` POST accepted; missing `Origin`, an untrusted `Origin`, and an unknown `Host` rejected with the right codes; security headers present on all of them.
  - Through the real forwarded URL: confirm that an unauthenticated request does **not** reach the app (GitHub sign-in is required). A team member then opens the forwarded URL in their browser and confirms: the home page loads with the "AI not configured" banner; the privacy notice "I understand" POST succeeds (accepted `Origin`); `/health` reports `ok`. The Host and Origin values the app actually received are read from its request log.
  - Record the results (commands, observed Host and Origin, status codes, port visibility, browser confirmation) in `aidlc-docs/construction/u1-foundation-agent-core/code/codespaces-verification.md`. Any failure is fixed and re-verified before completion.

- [x] **Step 23: Live smoke test execution** (Checkpoint 1; U1-M4, NFR-M.6)
  - Precondition: a team member has put their `OPENAI_API_KEY` in `.env`. If no key is available, the step stays unchecked, the completion message says Checkpoint 1 is **not** met, and U1 is not handed off to U2.
  - Run `RUN_LIVE_TESTS=1 uv run pytest -m live` (the five checks: structured text with the `fast` model, structured output from an image with the `fast` model, a tool-calling round trip with the `agent` model, Open-Meteo forecast and archive, Open-Meteo geocoding).
  - Record the real results in `aidlc-docs/construction/u1-foundation-agent-core/code/live-smoke-results.md`: date, models used, pass/fail per check, latency, approximate token usage, and any adapter changes needed to match the real API shapes (fixed in code and covered by unit tests before re-running). No key, prompt or response content is recorded.

---

## 3. Extension Compliance Planned in This Plan

| Rule | Where |
| --- | --- |
| PBT-01 | Properties from Functional Design and NFR Design mapped to Steps 4, 6, 8, 10, 11, 12, 13 |
| PBT-02 | Round trips: models (Step 4), units (Step 4) |
| PBT-03 | Invariants: Steps 4, 6, 10, 12, 13 |
| PBT-04 | Idempotence: cache put, acknowledgement (Step 8) |
| PBT-05 | Oracle: `weather_needs` vs. reference table (Step 4) |
| PBT-06 | Stateful: cache, job repository, runner (Steps 8, 11) |
| PBT-07 | Shared domain strategies in `tests/strategies/` (Steps 4, 10, 17) |
| PBT-08 | Hypothesis `dev`/`ci` profiles; shrinking on; seeds printed; PBT in CI (Steps 4, 19) |
| PBT-09 | Hypothesis in dev dependencies (Step 1) |
| PBT-10 | Example tests alongside every property file; property tests in `tests/unit/property/` |
| SECURITY-03/04/05/08/09/11/13/15 | Steps 6, 10, 13, 15, 16 |
| SECURITY-10 | `uv.lock`, pip-audit, SBOM, SHA-pinned CI (Steps 1, 19, 20) |
| SECURITY-12 | Key only from `.env`; `.env.example` with empty key (Step 1); key never printed or recorded during Step 23 |
| SECURITY-08 / NFR-S.5 | Codespaces trusted origin and Host allowlist tested (Step 13) and verified in a real codespace with a Private port (Step 22) |
