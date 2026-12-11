# NFR Requirements Plan: U1 Foundation & Agent Core

**Stage**: CONSTRUCTION - NFR Requirements (U1)
**Inputs**: approved U1 functional design (`aidlc-docs/construction/u1-foundation-agent-core/functional-design/`), `requirements.md` §5–6 (NFR-P, NFR-Q, NFR-S, NFR-R, NFR-U, NFR-M), `docs/technical-environment.md`
**Extensions in force**: Security Baseline (enabled), Property-Based Testing (full). **PBT-09** (framework selection) applies at this stage.

Most of the stack is already fixed by the technical environment and requirements (Python, FastAPI, Pydantic, SQLModel/SQLite, httpx, tenacity, openai SDK, Jinja2/HTMX/Pico, pytest, ruff, mypy, pip-audit). These questions cover only what is **still open** for U1: concrete numbers (timeouts, retries, backoff, concurrency, size limits), a few technology choices inside the fixed stack, and how quality and security checks run.

---

## Part A: NFR Assessment Checklist (after answers are approved)

- [x] A1. Analyze answers; create a clarification file if any answer is ambiguous or contradictory (done 2026-12-11: Q9 = C without a description; see `u1-foundation-agent-core-nfr-requirements-clarification-questions.md`)
- [x] A2. Check every decision against `requirements.md`, `stories.md`, the application design and the U1 functional design; list and apply needed updates (standing team instruction)
- [x] A3. `nfr-requirements.md`: performance, reliability (timeouts, retries, backoff, job concurrency), availability and data retention, security controls per Security Baseline rule, logging, maintainability and testing, usability, with a measurable target and verification method for each
- [x] A4. `tech-stack-decisions.md`: confirmed stack with rationale, OpenAI API style and models, database access style, PBT framework and configuration (PBT-09), CI, prohibited items
- [x] A5. Security Baseline and PBT compliance summary; present the completion message

---

## Part B: Questions

Write the letter after each `[Answer]:` tag. If no option fits, choose the last option (Other) and describe what you want. Recommended options come first.

### Performance

## Question 1
NFR-P.1 sets a ≤ 15 s target for a daily outfit. How should a single synchronous AI request (daily, occasion, refinement) be bounded so the page never hangs?

A) **(Recommended)** Per-call LLM timeouts (Q2) plus an overall **60 s** hard deadline per synchronous AI request; past it, the request ends with `LLM_UNAVAILABLE` and nothing is saved. The 15 s target is measured (Q3), not enforced.

B) A hard deadline equal to the target (15 s), even if that cuts off requests that would have succeeded.

C) No overall deadline; only the per-call timeouts.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
What timeouts should LLM calls use (NFR-R.1 asks for "a configurable timeout suited to the model")?

A) **(Recommended)** `fast` model (tagging, parsing): 30 s per call. `agent` model: 45 s per call. Both are settings in `.env` with these defaults.

B) One timeout for both: 60 s.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
How should the performance targets (daily ≤ 15 s, 7-day trip ≤ 90 s) and non-AI page speed be verified?

A) **(Recommended)** AI targets: measured in the live smoke tests (median of 5 runs, recorded in the build-and-test docs). Non-AI pages: an automated test with a seeded closet of 500 items checks that closet, profile and saved-plan pages respond in ≤ 1 s with the fake LLM. Latency is logged per request.

B) Measure AI targets manually only; no automated page-speed test.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Reliability

## Question 4
How should retries **inside one LLM call** work (NFR-R.2)? The OpenAI SDK has its own built-in retries.

A) **(Recommended)** Turn off the SDK's retries and use **tenacity** in the adapter, so all retries are in one place and logged: up to 3 attempts in total, exponential backoff starting at 1 s with random jitter, respecting a `Retry-After` header up to 20 s. Retry only rate limits (429 that is not "quota exhausted"), 5xx and network or timeout errors. Never retry 401/403 (`LLM_AUTH_FAILED`), quota exhausted (`LLM_QUOTA_EXHAUSTED`) or 400.

B) Use the SDK's built-in retries (2 retries) and no tenacity for OpenAI.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
How should retries work for Open-Meteo (forecast, archive, geocoding)? The timeout is fixed at 10 s (NFR-R.1).

A) **(Recommended)** Up to 2 attempts in total (one retry after 1 s) on 5xx and network or timeout errors; no retry on 4xx. Then the functional fallbacks apply (BR-F, BR-C).

B) Up to 3 attempts with exponential backoff.

C) No retries; go straight to the fallbacks.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
How many background jobs may run at the same time (NFR-P.3: "configurable, with a conservative default")?

A) **(Recommended)** `tag_photo`: 3 at a time; `plan_trip`: 1 at a time. Both are settings. The runner checks for due jobs every 1 s.

B) One job at a time of any type.

C) `tag_photo`: 5 at a time; `plan_trip`: 2 at a time.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7
What backoff values should the job runner use (CQ7: "capped exponential backoff")?

A) **(Recommended)** `tag_photo`: first retry after 15 s, doubling each time, capped at **15 minutes**, with ±20% random jitter. `plan_trip`: 10 s, then 20 s (its 3-attempt limit, CQ11).

B) `tag_photo`: 30 s doubling, capped at 1 hour; `plan_trip`: 30 s, then 60 s.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Availability and Data Retention

## Question 8
Old cache entries and finished jobs pile up in SQLite. Should they be cleaned up?

A) **(Recommended)** At startup, delete cache entries that expired 1 year ago or more (they can't be used anymore, CQ5) and finished jobs (`succeeded` or `failed`) older than 30 days. No other automatic deletion of user data.

B) Never delete anything automatically.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Security

## Question 9
NFR-S.5 allows either an `Origin` check or a CSRF token for state-changing requests. Which one?

A) **(Recommended)** `Origin` check only: every POST, PUT, PATCH and DELETE must have an `Origin` of `http://127.0.0.1:8000` or `http://localhost:8000` (port from settings), otherwise 403 `ORIGIN_NOT_ALLOWED`. A missing `Origin` is also rejected (fail closed). Modern browsers always send it on these requests; tests and `curl` users must set it.

B) A CSRF token (a cookie plus a hidden form field or HTMX header) in addition to the `Origin` check.

C) Other (please describe after [Answer]: tag below)

[Answer]: C

## Question 10
What request body size limits should apply (NFR-S.4: "sized for 20 × 10 MB uploads")?

A) **(Recommended)** Per route: photo batch upload 210 MB; itinerary PDF upload 6 MB; every other request 1 MB. Requests over the limit get 413 `BODY_TOO_LARGE` before the body is read.

B) One global limit of 210 MB for all requests.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 11
What may logs contain about LLM calls (NFR-S.2, NFR-R.7)?

A) **(Recommended)** Per call: request ID, use case, model, token counts (input, output), latency, number of attempts and the result code. **Never** prompt or response content, not even in debug mode. User text is logged only as its length.

B) Same as A, but debug mode may log prompts and responses with user text cut to 200 characters.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 12
Nominatim requires an identifying `User-Agent`, and its policy recommends contact details. U1 sets up the shared HTTP client. What should it send?

A) **(Recommended)** `ClosetCast/0.1 (student project; local use)`, plus a contact string only if the user sets an optional `NOMINATIM_CONTACT` value in `.env`. No personal data by default.

B) Require each team member to put their email address in `.env`; the app won't call Nominatim without it.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Tech Stack Selection

## Question 13
Which OpenAI API style should the adapter use? Both support image input, function calling and JSON-schema structured output. Whichever is chosen is hidden behind the `LLMClient` Protocol and confirmed by the live smoke test (Checkpoint 1).

A) **(Recommended)** The **Responses API** (`client.responses`), OpenAI's recommended API for new projects.

B) The **Chat Completions API** (`client.chat.completions`).

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 14
How should code reach SQLite? FastAPI routes and the job runner are async; SQLModel sessions are synchronous by default.

A) **(Recommended)** Synchronous SQLModel repositories, called directly from async code. Local SQLite queries take milliseconds and there is only one user. SQLite runs in WAL mode with a busy timeout of 5 s and foreign keys on. No extra dependency.

B) Synchronous repositories, but every call runs in a worker thread so the event loop is never blocked.

C) Async SQLAlchemy with the `aiosqlite` driver (one new dependency).

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 15
Which Python version should the project target?

A) **(Recommended)** Python **3.12** minimum (`requires-python = ">=3.12"`); development and CI use 3.12. Library versions: the latest stable releases at Code Generation time, pinned in `uv.lock`.

B) Python 3.13 minimum.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Maintainability and Testing

## Question 16
PBT-09 requires choosing and configuring a property-based testing framework (NFR-M.5 names Hypothesis). How should Hypothesis be configured?

A) **(Recommended)** Hypothesis with two settings profiles: `dev` (100 examples per property, random seed, the seed and the shrunk example printed on failure) and `ci` (200 examples, `derandomize=True`, so every CI run is reproducible). Shrinking is never turned off. The `ci` profile is selected by an environment variable. Shared generators live in `tests/strategies/`.

B) Hypothesis defaults only (100 examples, random seed).

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 17
Should the quality gate run in CI? PBT-08 asks for property tests in CI, and SECURITY-10 asks for scanning in the build pipeline.

A) **(Recommended)** Add a GitHub Actions workflow on every pull request and push to `main`: `ruff check`, `ruff format --check`, `mypy --strict src`, `pytest` (with the `ci` Hypothesis profile and coverage thresholds), and `pip-audit`. Action versions are pinned by commit SHA. Live tests never run in CI.

B) No CI. Each member runs the quality gate locally before merging, as the technical environment says.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 18
What should the live smoke test at Checkpoint 1 cover? It costs a few cents per run and is never run automatically.

A) **(Recommended)** Five checks: (1) structured text output with the `fast` model; (2) structured output from an image with the `fast` model; (3) one tool-calling round trip with the `agent` model; (4) Open-Meteo forecast and archive for one city; (5) Open-Meteo geocoding. Each records latency.

B) Only (1) and (3).

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Usability

## Question 19
The approved Functional Design already fixes U1's usability rules (WCAG 2.1 AA shell, banners, inline alerts, polling every 2 s). Should U1 also include automated HTML accessibility checks (NFR-U.2) for its own pages now?

A) **(Recommended)** Yes. U1 provides a reusable pytest helper (every `<img>` has `alt`, every input has a label, `lang` is set, exactly one `<h1>`) and runs it on every U1 page (home, privacy notice, placeholders, 404, 500). Later units call it on their pages.

B) No; run the checks once in Build and Test for all pages.

C) Other (please describe after [Answer]: tag below)

[Answer]: A
