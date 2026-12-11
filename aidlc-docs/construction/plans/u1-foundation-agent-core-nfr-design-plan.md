# NFR Design Plan: U1 Foundation & Agent Core

**Stage**: CONSTRUCTION - NFR Design (U1)
**Inputs**: approved U1 NFR requirements (`nfr-requirements.md`, `tech-stack-decisions.md`), approved U1 functional design, application design (C3, C8, C11, C12, C14)
**Extensions in force**: Security Baseline (enabled), Property-Based Testing (full)

NFR Requirements fixed the **numbers** (timeouts, retries, backoff, limits, concurrency). NFR Design decides **how** they are built: patterns, logical components and the order in which they run. The questions below cover only choices that are still open.

---

## Part A: NFR Design Checklist (after answers are approved)

- [x] A1. Analyze answers; create a clarification file if any answer is ambiguous or contradictory
- [x] A2. Check every decision against requirements, stories, application design, the U1 functional design and the U1 NFR requirements; list and apply needed updates (standing team instruction)
- [x] A3. `nfr-design-patterns.md`: resilience (timeouts, retries, deadline, fallbacks, AI status, job recovery), performance, scalability (N/A rationale), security (middleware chain, origin and host rules, headers, error mapping, logging and redaction), testability seams
- [x] A4. `logical-components.md`: each logical component (settings, logging, request context, middleware, error mapper, LLM adapter, HTTP client, cache, job runner, AI status, clock, startup and shutdown), its responsibilities, interfaces and the startup and shutdown order
- [x] A5. Validate diagrams (content-validation.md); Security Baseline and PBT compliance summary; present the completion message

---

## Part B: Questions

Write the letter after each `[Answer]:` tag. If no option fits, choose the last option (Other) and describe what you want. Recommended options come first.

### Security Patterns

## Question 1
In what order should the HTTP middleware run (outermost first)?

A) **(Recommended)** (1) Request ID and logging context → (2) error catcher (turns any exception into a safe response) → (3) security headers (added to **every** response, including errors) → (4) Host allowlist → (5) body size limit → (6) `Origin` check → routes. Rejections from (4)–(6) still get a request ID, security headers and a log line.

B) Same order, but security headers only on HTML responses (as SECURITY-04 strictly requires).

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
Where does the request ID come from?

A) **(Recommended)** The app always generates its own random ID per request and ignores any incoming `X-Request-ID` (so a client can't inject values into logs). The ID is returned in an `X-Request-ID` response header and shown on the 500 page.

B) Reuse an incoming `X-Request-ID` if it matches a strict format; otherwise generate one.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
Uvicorn's own access log records full URLs, including query strings, which may contain user text. How should request logging work?

A) **(Recommended)** Turn off Uvicorn's access log. The app writes one JSON line per request itself: request ID, method, path **without** the query string, status, latency, and the error code if any. All app logs are JSON on both the console and the file.

B) Keep Uvicorn's access log and add the app's own log lines.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
How should an error decide between a JSON response and an HTML response?

A) **(Recommended)** By route: `/api/...` and `/health` always get JSON (`{"detail": {...}}`). Other routes get HTML: an HTMX request (with the `HX-Request` header) gets the inline alert partial; a normal page request gets the full page with the alert, or the 404/500 page. One central error mapper uses the error catalog for all of them.

B) By the `Accept` header (content negotiation).

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
How should the integrity of vendored HTMX and Pico CSS files be protected (SECURITY-13)?

A) **(Recommended)** Record each file's source URL, version and SHA-256 checksum in `web/static/vendor/VENDORED.md`. A unit test recomputes the checksums and fails if a file changes without the record being updated.

B) Record versions only; no checksum test.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Resilience Patterns

## Question 6
Should there be a circuit breaker for OpenAI temporary outages (stop calling for a while after repeated failures)?

A) **(Recommended)** No circuit breaker. Per-call retries, the 60 s deadline and job backoff already limit wasted calls, and the AI status (`paused_auth`, `paused_quota`) already stops calls for errors that retries can't fix.

B) Add a simple breaker: after 5 consecutive temporary failures, fail fast with `LLM_UNAVAILABLE` for 60 s.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7
How should the 60 s deadline for synchronous AI requests (U1-P1) be enforced?

A) **(Recommended)** One wrapper in the service layer around the whole planning flow (context gathering, agent run, validation). When time runs out, all pending calls are cancelled, the request ends with `LLM_UNAVAILABLE`, nothing is saved, and the log line records "deadline exceeded".

B) Enforce it only around agent engine calls; context gathering is not counted.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 8
What happens to running background jobs when the app shuts down (Ctrl+C)?

A) **(Recommended)** The runner stops claiming new jobs, waits up to **5 s** for running jobs to finish, then cancels the rest. Cancelled jobs stay `running` in the database and go back to `queued` at the next startup (Q18). Handlers are idempotent, so running twice is safe.

B) Cancel running jobs at once and mark them `queued` before exiting.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Performance Patterns

## Question 9
How should database sessions be used with synchronous repositories called from async code (Q14)?

A) **(Recommended)** Each repository method opens a short session, does its work, commits or rolls back, and closes it, so a session is **never held across an `await`**. Multi-step writes that must be atomic happen inside one repository method. One engine is shared by the whole app.

B) One session per HTTP request, shared by all repository calls in that request.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
When two requests need the same uncached weather or city at the same moment, should the second wait for the first fetch?

A) **(Recommended)** No. Both fetch, and the later write replaces the earlier one (cache writes are idempotent, BR-C6). With one user this is rare and costs at most one extra free API call.

B) Yes: add a per-key in-flight lock so only one fetch happens.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Scalability Patterns

## Question 11
Are any scalability patterns needed beyond the limits already decided (bounded job concurrency, body limits, tool-call cap, 20-photo batches)?

A) **(Recommended)** No. ClosetCast is single-user and local; scalability is documented as N/A, with those limits as the only load controls.

B) Yes (please describe after [Answer]: tag below)

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Logical Components

## Question 12
Nominatim allows at most 1 request per second (NFR-P.2, technical environment). U3 owns the places tool, but U1 owns the shared HTTP client. Where should the rate limiter live?

A) **(Recommended)** U1 provides a small reusable async **minimum-interval limiter** (waits so that calls to one service are at least N seconds apart) in the shared HTTP layer. U3 uses it with 1 s for Nominatim. U1 tests it with a fake clock.

B) U3 builds its own limiter inside the places tool.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 13
How should the job runner notice new jobs (U1-R6 says it checks every 1 s)?

A) **(Recommended)** Both: `enqueue` wakes the runner at once through an in-process signal, and the runner also checks every 1 s for jobs whose retry time has come (and as a safety net).

B) Only the 1 s check.

C) Other (please describe after [Answer]: tag below)

[Answer]: A
