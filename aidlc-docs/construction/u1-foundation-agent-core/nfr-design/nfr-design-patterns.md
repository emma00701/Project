# NFR Design Patterns: U1 Foundation & Agent Core

**Stage**: CONSTRUCTION - NFR Design (U1)
**Decisions applied**: NFR Design plan Q1–Q13 (all A), with the team's Q1 instruction (security headers also on responses built by the error catcher)
**Implements**: U1 NFR requirements (U1-P, U1-R, U1-A, U1-S, U1-M, U1-U) and the U1 functional design

---

## 1. Security Patterns

### 1.1 Middleware chain (Q1 + team instruction)

Outermost first:

| # | Layer | Does | Rejection |
| --- | --- | --- | --- |
| 1 | Request context | Generates the request ID (1.3), binds it to the logging context, starts the timer, writes the request log line on the way out (2.4), adds `X-Request-ID` | — |
| 2 | Security headers | Adds the U1-S7 headers to **every** response, including every error response from inner layers | — |
| 3 | Error catcher | Catches **every** exception from inner layers and routes, maps it through the error mapper (1.4), and applies the same shared header function to the response it builds (defense in depth, team instruction). Nothing reaches the framework's default 500 handler | — |
| 4 | Host allowlist | `Host` must be `127.0.0.1`, `localhost` (with the configured port) or the host of `TRUSTED_ORIGIN` | 400 `HOST_NOT_ALLOWED` |
| 5 | Body size limit | Checks `Content-Length` and counts streamed bytes against the per-route limit (U1-S8); stops reading when the limit is passed | 413 `BODY_TOO_LARGE` |
| 6 | Origin check | POST, PUT, PATCH, DELETE: `Origin` must be in the allowed set (U1-S2); missing is rejected | 403 `ORIGIN_NOT_ALLOWED` |
| — | Routes | — | — |

Rejections from layers 4–6 are raised as `ClosetCastError`s, so they go through the error catcher and get the standard body, the request ID, the security headers and a log line.

```mermaid
flowchart LR
    REQ["Request"] --> L1["1 Request context"]
    L1 --> L2["2 Security headers"]
    L2 --> L3["3 Error catcher"]
    L3 --> L4["4 Host allowlist"]
    L4 --> L5["5 Body size limit"]
    L5 --> L6["6 Origin check"]
    L6 --> RT["Routes"]
```

Text alternative: a request passes through (1) request context, (2) security headers, (3) error catcher, (4) Host allowlist, (5) body size limit and (6) Origin check before reaching the routes. Responses pass back out in reverse order, so every response, including errors from layers 3–6, leaves through the security-headers layer and the request-context layer.

**Why headers sit outside the catcher**: if the headers were inside, responses built by the catcher (and the framework's default 500 handler) would not carry them. Placing them outside, and also having the catcher apply them, means neither layer depends on the other.

### 1.2 Allowed origins and hosts (U1-S2 to U1-S6)
- Computed **once at startup** from settings and kept immutable.
- `TRUSTED_ORIGIN` is parsed strictly: scheme must be `https`; only scheme, host and optional port; no path, query, fragment, user info, wildcard (`*`) or trailing slash. An invalid value raises a settings error and the app does not start.
- Origin comparison is exact string equality after lowercasing the scheme and host. No prefix or pattern matching.
- The startup log lists the allowed origins (no secrets).

### 1.3 Request ID (Q2)
- A new random ID (UUID4, hex) for every request; any incoming `X-Request-ID` is ignored.
- Returned in `X-Request-ID`; shown on the 500 page; included in every log line during the request and in job logs started by it.

### 1.4 Error mapping (Q4, BR-E)
- One **error mapper** turns any exception into (HTTP status, code, user message) using the error catalog. `ClosetCastError` subclasses carry their code; Pydantic validation errors become `VALIDATION_ERROR` with field names and problems only; everything else becomes `INTERNAL_ERROR` and is logged with its stack trace (logs only).
- **Response format by route**: `/api/...` and `/health` → JSON `{"detail": {...}}`. Other routes → HTML: requests with `HX-Request` get the inline alert partial; normal page requests get the page with the alert, or the 404/500 page.

### 1.5 Static asset integrity (Q5, SECURITY-13)
- `web/static/vendor/VENDORED.md` records source URL, version and SHA-256 for HTMX and Pico CSS.
- A unit test recomputes the checksums and fails on any mismatch.
- HTMX is configured through a `<meta name="htmx-config">` tag: `includeIndicatorStyles: false`, `allowEval: false`, `allowScriptTags: false` (keeps the CSP strict).

### 1.6 Prompt-injection defense (from the functional design)
Delimited user data, read-only tools, strict tool-argument models, fail-closed validation and the tool-call cap (business-logic-model.md §1–2). NFR Design adds: tool results and user text are never logged (U1-S9).

---

## 2. Resilience Patterns

### 2.1 Timeouts and retries
| Call | Timeout | Retry pattern |
| --- | --- | --- |
| OpenAI (`fast` / `agent`) | 30 s / 45 s per attempt | tenacity: 3 attempts in total; wait = max(`Retry-After` capped at 20 s, exponential 1 s, 2 s with random jitter); retried only on rate limit (not quota), 5xx, network, timeout (U1-R3) |
| Open-Meteo | 10 s | tenacity: 2 attempts, 1 s wait; 5xx, network, timeout only (U1-R4) |
| Nominatim (U3) | 10 s | passes through the minimum-interval limiter (3.2); retry policy set by U3 |

All retries log the request ID, attempt number and reason. The OpenAI SDK's own retries are off.

### 2.2 Error translation in the LLM adapter
| OpenAI outcome | Domain error | Effect on AI status |
| --- | --- | --- |
| No key configured | `LLM_NOT_CONFIGURED` | `not_configured` (set at startup) |
| 401 / 403 | `LLM_AUTH_FAILED` | `paused_auth` |
| 429 with quota-exhausted error type | `LLM_QUOTA_EXHAUSTED` | `paused_quota` |
| 429 rate limit, 5xx, network, timeout (after retries) | `LLM_UNAVAILABLE` | unchanged |
| Output that fails schema parsing | `LLM_OUTPUT_INVALID` (handled by the engine's retry turn) | unchanged |
| Success | — | set to `available` and resume blocked jobs, if it was paused (BR-D4) |

### 2.3 Deadline for synchronous AI requests (Q7)
- One **deadline wrapper** in the service layer runs the whole planning flow (context, agent, validation) under a 60 s limit.
- On timeout, all pending calls are cancelled, the request ends with `LLM_UNAVAILABLE`, nothing is saved, and the log line says "deadline exceeded".
- Background jobs don't use the wrapper; each call inside them is bounded by its own timeout.

### 2.4 Fallbacks
Weather and geocoding fallbacks follow BR-F and BR-C (typical weather, stale cache with labels). Places fallbacks are U3's.

### 2.5 No circuit breaker (Q6)
Per-call retries, the deadline, job backoff and the AI status already limit wasted calls. Documented as a deliberate choice.

### 2.6 Job recovery and shutdown (Q8, Q18)
- **Startup**: `running` jobs go back to `queued` before the runner starts.
- **Shutdown**: stop claiming, wait up to 5 s for running jobs, cancel the rest; they stay `running` and are re-queued at the next startup. Handlers are idempotent.
- **Backoff**: computed by a pure function (attempt number, job type, random source) → delay; the random source is injectable so tests are deterministic.

### 2.7 Resource cleanup (SECURITY-15)
Database sessions close in `finally` blocks (3.1); the shared HTTP client and the OpenAI client are closed at shutdown; uploaded temporary files are deleted on every path.

---

## 3. Performance Patterns

### 3.1 Short database sessions (Q9)
- One shared engine; SQLite in WAL mode, `busy_timeout` 5 s, foreign keys on.
- Each repository method opens a session, works, commits or rolls back, and closes it. **A session is never held across an `await`.** Atomic multi-step writes stay inside one repository method.

### 3.2 Caching (Q10, BR-C)
- Cache-aside through the CacheRepository. No in-flight de-duplication: two simultaneous misses both fetch, and the later write replaces the earlier one (idempotent).

### 3.3 Job runner wake-up (Q13)
- `enqueue` signals the runner at once (in-process event); the runner also checks every 1 s for due retries and as a safety net.
- Per-type semaphores enforce concurrency (3 `tag_photo`, 1 `plan_trip`).

### 3.4 Request logging cost
One JSON log line per request, and one per LLM call; token counts are summed per request in the request context.

---

## 4. Scalability Patterns (Q11)

**N/A by design**: single local user. The only load controls are bounded job concurrency, the 20-photo batch limit, body size limits, the 8-tool-call cap and the 60 s deadline. No horizontal scaling, queues, load balancing or external caches.

---

## 5. Logging Pattern (Q3, U1-S9, U1-S10)

- Uvicorn's access log is **off**. The app writes one JSON line per request: request ID, method, path **without** the query string, status, latency, error code, the received `Host` and `Origin` headers (as received, before the allowlist checks, capped at 200 characters; they identify the app's own URL, not user data), and the request's LLM call count and token totals (3.4). *(Host and Origin added 2026-12-11 during U1 Code Generation Step 22, which reads them from this log line as evidence of what the Codespaces proxy delivers.)*
- All logs are JSON on the console and in `data/logs/closetcast.log` (daily rotation, 90 files).
- A **redaction rule** at the formatter: known sensitive keys (`api_key`, `authorization`, `prompt`, `content`, `text`, `image`) are replaced with `[redacted]` or their length, as a safety net behind the rule "never log user text".
- The request ID and job ID come from context variables, so every line inside a request or job carries them.

---

## 6. Testability Patterns

| Seam | Used for |
| --- | --- |
| `LLMClient` Protocol + scripted `FakeLLMClient` | Agent engine tests and PBT (no key, no network) |
| Injectable `Clock` (date and time) | Forecast horizon, cache expiry, job backoff, worn log |
| Injectable random source | Backoff jitter |
| `AppContainer` overrides via FastAPI dependencies | Integration tests with fakes |
| respx | Open-Meteo and Nominatim mocks |
| Settings object passed in (not read globally) | Origin and host tests, limits |

---

## 7. Extension Compliance (NFR Design stage)

### Security Baseline
| Rule | Status | Notes |
| --- | --- | --- |
| SECURITY-01 | Compliant | HTTPS for outbound calls; data-at-rest control per U1-S17 |
| SECURITY-02 | N/A | No load balancer, gateway or CDN |
| SECURITY-03 | Compliant | §5; request ID on every line |
| SECURITY-04 | Compliant | §1.1 layer 2 on every response, plus the catcher's own responses (team instruction); strict CSP (§1.5) |
| SECURITY-05 | Compliant | Body limits (§1.1 layer 5); strict models; SQLModel only |
| SECURITY-06 | N/A | No cloud IAM |
| SECURITY-07 | N/A (equivalent) | 127.0.0.1 binding |
| SECURITY-08 | Compliant / partly N/A | Host allowlist, strict Origin check, no CORS (§1.1, §1.2); single user without authentication |
| SECURITY-09 | Compliant | Error mapper returns generic messages (§1.4); docs only in debug mode |
| SECURITY-10 | Compliant | Unchanged from NFR Requirements (lock file, pip-audit, SBOM, pinned CI) |
| SECURITY-11 | Compliant | Security logic isolated in the middleware module, upload helpers, tool registry and validation; misuse controls |
| SECURITY-12 | N/A (except credentials) | Key only from settings; redaction (§5) |
| SECURITY-13 | Compliant | Vendored assets with a checksum test (§1.5); strict parsing |
| SECURITY-14 | Partly N/A | 90-day retention; no alerting (local single user) |
| SECURITY-15 | Compliant | Catch-all error catcher (§1.1), resource cleanup (§2.7), deadline (§2.3), fail closed |

### Property-Based Testing
| Rule | Status | Notes |
| --- | --- | --- |
| PBT-01 to PBT-10 | N/A at this stage | Properties were identified in Functional Design and the framework in NFR Requirements. NFR Design adds two pure functions that are PBT candidates for Code Generation: the backoff delay function (invariant: for `tag_photo` attempt n, the delay is within ±20% of min(15 s × 2^(n−1), 15 min); for `plan_trip` it is exactly 10 s then 20 s) and the `TRUSTED_ORIGIN` parser (invariant: accepted values are always exact HTTPS origins with no wildcard) |
