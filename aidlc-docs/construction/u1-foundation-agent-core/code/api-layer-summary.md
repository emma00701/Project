# U1 API Layer Summary

**Unit**: U1 Foundation & Agent Core
**Plan steps**: 10 to 13 (tools and agent, job runner, services, API layer and security)
**Stories**: US-9.1, US-9.2, US-9.3, US-9.4, US-9.5
**Created**: 2026-12-11

## 1. Routes

| Method and path | Module | Response | Errors |
|---|---|---|---|
| `GET /health` | `api/routes/health.py` | `HealthStatus` JSON; 200 when ok, 503 when degraded (BR-H) | — |
| `GET /api/jobs/{job_id}` | `api/routes/jobs.py` | `JobStatus` JSON (no payload) | `JOB_NOT_FOUND` 404; `VALIDATION_ERROR` 422 for ids that are not 1 to 2^62 |
| `GET /docs`, `GET /openapi.json` | FastAPI | only when `DEBUG=true` (U1-S13) | 404 otherwise |

The web routes (`/privacy-notice`, `POST /ai/resume`, the shell pages) are part of Step 15.

## 2. Middleware Order (`security/middleware.py`, installed in `main.create_app`)

Outermost first, per NFR Design 1.1:

| # | Layer | Behaviour |
|---|---|---|
| 1 | `RequestContextMiddleware` | New UUID4 hex request ID per request (incoming `X-Request-ID` ignored); returned in `X-Request-ID`; bound to logs; one log line per request: method, path without query, status, latency, error code, received `Host` and `Origin` (capped at 200 characters), LLM call count and token totals summed per request (`logging_config.track_tokens`, NFR Design 3.4) |
| 2 | `SecurityHeadersMiddleware` | CSP, HSTS, `nosniff`, `DENY`, referrer policy on every response; removes any `Access-Control-Allow-Origin` |
| 3 | `ErrorCatcherMiddleware` | Every exception from inner layers goes through `ErrorResponder`; the response it builds also gets `apply_security_headers` (team instruction, NFR Design Q1) |
| 4 | `HostAllowlistMiddleware` | `Host` must exactly equal `127.0.0.1:<port>`, `localhost:<port>` or the `TRUSTED_ORIGIN` host. Matching is case-insensitive. `X-Forwarded-Host` and `Forwarded` are ignored. Rejection: 400 `HOST_NOT_ALLOWED` |
| 5 | `BodySizeLimitMiddleware` | Per-route limits from `BodyLimits`. It rejects on `Content-Length` before reading, and also counts streamed bytes. Rejection: 413 `BODY_TOO_LARGE` |
| 6 | `OriginCheckMiddleware` | POST, PUT, PATCH and DELETE need an `Origin` in the allowed set. Missing, `null` or any other origin is rejected with 403 `ORIGIN_NOT_ALLOWED` |

**Body limits (U1-S8)**
- The default is 1 MB.
- U1 exports `PHOTO_BATCH_BODY_LIMIT` (210 MB) and `PDF_BODY_LIMIT` (6 MB).
- U2 and U4 register their upload routes with `container.body_limits.set(method, path, limit)` in their app extension. This avoids fixing their route paths in U1.

Uvicorn runs with `proxy_headers=False`, `access_log=False` and `server_header=False`, and binds only to `127.0.0.1` (`main.run`).

## 3. Error Mapping (`api/errors.py`)

`map_exception`:
- `ClosetCastError` → its catalog code, status and message.
- FastAPI `RequestValidationError` → 422 `VALIDATION_ERROR`, with field names and problems only.
  - Values are never echoed.
  - Unknown keys are reported as `unknown field`, so client-chosen key names are not reflected.
  - Field names are capped at 100 characters.
- An HTTP exception whose cause is a `ClosetCastError` is mapped from the cause. FastAPI wraps body-read failures such as `BODY_TOO_LARGE` this way.
- 404 and 405 → `NOT_FOUND`.
- Other 4xx → `VALIDATION_ERROR`.
- Anything else → 500 `INTERNAL_ERROR`, with the stack trace in the logs only.

`ErrorResponder` chooses the format by route:

| Request | Body |
|---|---|
| `/api/...`, `/health` | `{"detail": {"code", "message", "fields"?, "request_id"? (INTERNAL_ERROR only)}}` |
| `HX-Request: true` | Alert partial (`role="alert"`) with the real status, plus `HX-Retarget: #alerts` and `HX-Reswap: innerHTML`. Step 15 configures HTMX to swap error responses |
| Other pages | Full HTML error page; `INTERNAL_ERROR` shows the request ID |

The HTML renderer is pluggable (`ErrorResponder.html_renderer`). Step 15 replaces the plain default with the Jinja templates.

## 4. Container and Startup (`container.py`, `main.py`)

`build_container(settings, overrides)` runs startup steps 3 to 8 (logical-components 2):
- open the database (WAL) and create tables;
- purge old cache entries and finished jobs;
- re-queue `running` jobs;
- set the AI status;
- create the shared HTTP client and the LLM adapter (the AI status service is its listener);
- create the geocoder, the weather service and the `get_weather` tool;
- create the tool and use-case registries, the engine, the context builder, the privacy service, the deadline (from `AI_REQUEST_DEADLINE_S`), the job runner (concurrency from settings, wired as the AI status resume hook), the health service and the body-limit table.

`create_app(settings, overrides=None, configure_logs=False, extensions=None)` registers the routes and exception handlers, applies the unit extensions, and installs the middleware.

The lifespan:
- **At start:** resumes blocked jobs when AI is configured (restart trigger, BR-D4), then starts the runner.
- **At shutdown:** stops the runner (5 s grace), closes the LLM and HTTP clients, disposes of the database and flushes the logs.

`run()` (the `closetcast` command) loads the settings. On `SettingsError` it prints the problem, naming the setting but not its value, and exits with code 2.

`Overrides` (test seams): `clock`, `rng`, `llm`, `http_transport`, `sleep`.

## 5. Other Modules Created in Steps 10 to 13

| Module | Purpose |
|---|---|
| `tools/http.py`, `tools/geocoding.py`, `tools/weather.py` | Outbound HTTP policy and limiter; geocoding and weather with cache and fallbacks; the `get_weather` agent tool |
| `agent/llm.py` | Neutral message types, the `LLMClient` protocol, and `OpenAILLMClient` (Responses API, `store=False`) |
| `agent/tools_registry.py`, `agent/engine.py`, `agent/usecases.py`, `agent/prompts/` | Tool execution, the bounded agent loop (181 lines), use-case configs, shared prompt text and delimiters |
| `jobs/runner.py` | Background job runner |
| `services/ai_status.py`, `deadline.py`, `privacy.py`, `health.py`, `context_builder.py` | U1 services |
| `security/uploads.py` | Photo cleaning and storage, PDF text extraction for U2 and U4 |

## 6. Settings Used

All U1 settings come from `.env` (see `.env.example`):
- `OPENAI_API_KEY`, `OPENAI_MODEL_FAST`, `OPENAI_MODEL_AGENT`
- `OPENAI_TIMEOUT_FAST_S`, `OPENAI_TIMEOUT_AGENT_S`, `AI_REQUEST_DEADLINE_S`
- `PORT`, `TRUSTED_ORIGIN`, `NOMINATIM_CONTACT`
- `JOB_CONCURRENCY_TAG_PHOTO`, `JOB_CONCURRENCY_PLAN_TRIP`
- `DEBUG`, `DATA_DIR`

## 7. Tests

| File | Covers |
|---|---|
| `tests/integration/test_middleware.py` | Security headers on success, on 400/403/404 rejections and on catcher-built 500 responses (JSON and HTML); new request IDs; no CORS; allowed and rejected hosts; `X-Forwarded-Host`/`Forwarded` ignored; Host checked before Origin; declared and streamed body limits; route-specific limit; allowed and rejected origins for every state-changing method; **Codespaces**: forwarded hostname plus `TRUSTED_ORIGIN` accepted (and the local Host as well); other `*.app.github.dev` origins, the `:443` and `http://` variants, and another codespace host are rejected; everything rejected when `TRUSTED_ORIGIN` is unset |
| `tests/integration/test_errors.py` | `VALIDATION_ERROR` with field names only; malformed JSON; unknown keys; `INTERNAL_ERROR` JSON and page with request ID and no internals; HTMX partial vs. full page; unknown routes and methods |
| `tests/integration/test_health_api.py` | OK without key; 503 when the runner is stopped |
| `tests/integration/test_jobs_api.py` | Queued and waiting statuses; no payload in the response; unknown and invalid IDs |
| `tests/integration/test_app_startup.py` | Starts without key; docs only in debug; startup purge and re-queue on the app's own database; invalid `TRUSTED_ORIGIN` exits with code 2 without echoing the value |
| `tests/integration/test_error_body_props.py` | Property: no submitted value or client-chosen key name in any `VALIDATION_ERROR` body (PBT-03) |
| `tests/unit/security/test_uploads.py` | Reorientation and metadata stripping; PNG/WebP resize; invalid, too-large and decompression-bomb images; PDF text extraction; PDF without text, over 20 pages, garbage, over 5 MB |
| `tests/unit/agent/*`, `tests/unit/tools/*`, `tests/unit/jobs/*`, `tests/unit/services/*` | See the audit entries for Steps 10 to 12 |

### Results (2026-12-11)

- `uv run pytest`: 392 passed (dev profile); 392 passed with `HYPOTHESIS_PROFILE=ci`.
- `uv run ruff check`, `uv run ruff format --check` and `uv run mypy --strict src tests`: clean.
- No test used the network or an API key.
