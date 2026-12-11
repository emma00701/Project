# Logical Components: U1 Foundation & Agent Core

**Stage**: CONSTRUCTION - NFR Design (U1)
**Decisions applied**: NFR Design plan Q1–Q13; U1 NFR requirements; U1 functional design
Each component maps to the package layout in `unit-of-work.md`. "Owner" is U1 unless noted. Interfaces are indicative; exact signatures are fixed in Code Generation.

---

## 1. Component Catalog

| # | Component | Location | Responsibilities | Main interface |
| --- | --- | --- | --- | --- |
| LC1 | **Settings** | `config.py` | Load and validate `.env` (U1 settings table); parse `TRUSTED_ORIGIN` strictly; compute allowed origins and hosts once | `Settings` object; `allowed_origins`, `allowed_hosts` |
| LC2 | **Logging** | `logging_config.py` | JSON formatter with redaction; console and daily rotating file (90 files); context variables for request ID and job ID; Uvicorn access log off | `configure_logging(settings)` |
| LC3 | **Request context** | `security/middleware.py` | Request ID, timer, request log line, token-usage total per request | middleware layer 1 |
| LC4 | **Security middleware** | `security/middleware.py` | Layers 2 and 4–6: security headers (shared header function), Host allowlist, body size limit (per-route limits table), Origin check | ASGI middleware classes; `apply_security_headers(response)` |
| LC5 | **Error catcher and error mapper** | `security/middleware.py` (catcher), `api/errors.py` (mapper) | Catch every exception; map to the catalog; choose JSON, HTMX partial or full page; apply security headers to its own responses | middleware layer 3; `map_error(exc, request) → Response` |
| LC6 | **Error catalog** | `domain/errors.py` | `ClosetCastError` hierarchy; code → HTTP status and user message | `ClosetCastError(code, message)`; `CATALOG` |
| LC7 | **Clock and random** | `domain/clock.py` | Injectable today/now and random source | `Clock` Protocol; `SystemClock` |
| LC8 | **HTTP client** | `tools/http.py` | One shared `httpx.AsyncClient`; `User-Agent`; 10 s timeout; Open-Meteo retry policy; closed at shutdown | `get_json(url, params, policy)` |
| LC9 | **Minimum-interval limiter** | `tools/http.py` | Ensures calls to one service are at least N seconds apart (async lock + clock); used by U3 for Nominatim (1 s) (Q12) | `MinIntervalLimiter(interval_s, clock)`; `async with limiter:` |
| LC10 | **LLM adapter** | `agent/llm.py` | `LLMClient` Protocol; `OpenAILLMClient` (Responses API, per-role timeouts, tenacity retries, SDK retries off, error translation, token logging); updates AI status | `structured(...)`, `tool_turn(...)` |
| LC11 | **Fake LLM client** | `tests/fakes/llm.py` | Scripted tool-call and output sequences for tests and PBT | `FakeLLMClient(script)` |
| LC12 | **AI status** | `services/ai_status.py` | In-memory `AIStatus`; set by the adapter and settings; "Resume AI" action; on resume or success, triggers `JobRunner.resume_blocked()` | `status()`, `mark_paused(reason)`, `mark_available()` |
| LC13 | **Agent engine and tool registry** | `agent/engine.py`, `agent/tools_registry.py`, `agent/usecases.py` | Functional design §1–2 | `AgentEngine.run(...)`, `ToolRegistry.execute(...)` |
| LC14 | **Deadline wrapper** | `services/deadline.py` | Runs a synchronous AI flow under the 60 s limit; cancels and maps to `LLM_UNAVAILABLE` | `async with ai_deadline(settings):` |
| LC15 | **Database** | `db/session.py` | Engine with WAL, busy timeout, foreign keys; table creation; short-session helper | `session_scope()` |
| LC16 | **Cache repository** | `db/cache.py` | BR-C read and write rules; freshness metadata; startup purge | `get(kind, key, now)`, `put(...)`, `purge_expired(now)` |
| LC17 | **Job repository** | `db/jobs.py` | Job table; claim; transitions; requeue at startup; resume blocked; purge finished jobs older than 30 days | functional design §3 methods |
| LC18 | **Job runner** | `jobs/runner.py` | Worker loop with wake-up event and 1 s check; per-type semaphores (3 / 1); handler registry; error classification; pure backoff function; graceful shutdown (5 s) | `register(type, handler)`, `enqueue(...)`, `get(...)`, `start()`, `stop()` |
| LC19 | **Weather and geocoding tools** | `tools/weather.py`, `tools/geocoding.py` | BR-F, BR-G with cache and fallbacks | `get_weather(...)`, `geocode(...)` |
| LC20 | **Privacy notice gate** | `services/privacy.py` | Current notice version; acknowledgement check before AI actions; safe return-path check | `require_acknowledged()`, `acknowledge(version)`, `safe_next(path)` |
| LC21 | **Health service** | `services/health.py` | BR-H | `check() → HealthStatus` |
| LC22 | **App container and lifespan** | `container.py`, `main.py` | Build components in order; FastAPI dependencies; startup and shutdown sequence (section 2); `closetcast` CLI binding to `127.0.0.1` | `create_app(settings, overrides)` |
| LC23 | **Web shell** | `web/` | Base layout, banners, alerts, privacy page, placeholders, error pages, job progress partial, vendored assets with `VENDORED.md` | Jinja2 templates and routes |
| LC24 | **Test support** | `tests/` | Hypothesis profiles, `tests/strategies/`, seeded-closet fixture and timing helper, HTML accessibility helper, live-test marker | pytest fixtures |

---

## 2. Startup and Shutdown Order

### Startup
1. Load and validate settings (LC1). Invalid `TRUSTED_ORIGIN` or other invalid values → stop with a clear message.
2. Configure logging (LC2); log the allowed origins and whether a key is configured (never the key).
3. Open the database (LC15): WAL, busy timeout, foreign keys; create tables.
4. Purge cache entries ≥ 1 year past expiry and finished jobs > 30 days old (LC16, LC17).
5. Re-queue `running` jobs (LC17).
6. Set the AI status: `not_configured` if no key, otherwise `available` (LC12).
7. Create the shared HTTP client and the LLM adapter (LC8, LC10).
8. Build the container: repositories, tools, registry, engine, services (LC22).
9. Start the job runner (LC18).
10. Start serving on `127.0.0.1:<port>` with the middleware chain.

### Shutdown
1. Stop accepting requests (server).
2. Stop the job runner: stop claiming, wait up to 5 s, cancel the rest (LC18).
3. Close the LLM adapter and the HTTP client (LC10, LC8).
4. Dispose of the database engine (LC15).
5. Flush logs.

```mermaid
flowchart TD
    S1["Settings"] --> S2["Logging"]
    S2 --> S3["Database and tables"]
    S3 --> S4["Purge old cache and jobs"]
    S4 --> S5["Requeue running jobs"]
    S5 --> S6["AI status"]
    S6 --> S7["HTTP client and LLM adapter"]
    S7 --> S8["Container"]
    S8 --> S9["Job runner start"]
    S9 --> S10["Serve on 127.0.0.1"]
```

Text alternative: startup runs settings, logging, database and tables, purge of old cache entries and jobs, re-queue of running jobs, AI status, HTTP client and LLM adapter, container, job runner, then serving. Shutdown reverses the important parts: stop serving, stop the job runner (5 s grace), close the clients, dispose of the database, flush logs.

---

## 3. Component Interactions (key paths)

| Path | Flow |
| --- | --- |
| Any request | LC3 → LC4 (headers) → LC5 → LC4 (host, body, origin) → route → service; errors → LC5 → LC6 |
| Synchronous AI request | route → LC20 (privacy gate) → LC12 (status check) → LC14 (deadline) → service → LC19 tools → LC13 engine → LC10 adapter |
| LLM failure | LC10 translates the error → LC12 updates the status → LC5 maps to the response → banner on later pages |
| Background job | service → LC18 `enqueue` (wake-up) → worker claims (LC17) → handler → success / classified failure → LC17 transition with backoff |
| Resume AI | `POST /ai/resume` → LC4 Origin check → LC12 `mark_available` → LC18 `resume_blocked` |
| Weather lookup | LC19 → LC16 (fresh?) → LC8 (Open-Meteo with retries) → LC16 put → or fallback (typical, stale) |

---

## 4. Ownership for Later Units

| Component | Later units use it by |
| --- | --- |
| LC6 Error catalog | Adding codes (additive PR) |
| LC9 Limiter | U3 wraps Nominatim calls in it |
| LC13 Engine and registry | Registering tools and adding `UseCaseConfig`s |
| LC14 Deadline wrapper | Wrapping each synchronous AI service method |
| LC18 Job runner | U2 registers `tag_photo`; U4 registers `plan_trip` |
| LC20 Privacy gate | Calling `require_acknowledged()` before every AI action |
| LC23 Web shell | Extending the base layout; using the AI button macro, alert and job progress partials |
| LC24 Test support | Using shared strategies, fixtures and the accessibility helper |
