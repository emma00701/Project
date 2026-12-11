# NFR Requirements: U1 Foundation & Agent Core

**Stage**: CONSTRUCTION - NFR Requirements (U1)
**Decisions applied**: NFR plan Q1–Q19; Q9 as clarified (trusted Codespaces origin)
**Builds on**: `requirements.md` §5 (NFR-P, NFR-Q, NFR-S, NFR-R, NFR-U, NFR-M) and the approved U1 functional design. IDs below (U1-xx) refine those requirements for U1; all values are settings with these defaults unless marked fixed.

---

## 1. Scale Assumptions

| Item | Assumption |
| --- | --- |
| Users | 1 local user per installation (no accounts) |
| Closet size | Up to 500 items (technical environment) |
| Concurrent requests | A few at a time from one browser |
| Background jobs | Up to 20 photos per batch (D2); a handful of trips |
| Scaling | Not a goal; no horizontal scaling or load balancing |

---

## 2. Performance

| ID | Requirement | Verification |
| --- | --- | --- |
| U1-P1 | Synchronous AI requests (daily, occasion, refinement) have a **60 s** overall deadline. Past it, the request ends with `LLM_UNAVAILABLE` and nothing is saved (Q1). Background jobs have no overall deadline; each call inside them is bounded by U1-R1 | Integration test with a slow fake LLM |
| U1-P2 | The NFR-P.1 targets (daily ≤ 15 s, 7-day trip ≤ 90 s) are **measured, not enforced**: median of 5 live runs, recorded in the build-and-test docs (Q3) | Live smoke tests (Build and Test) |
| U1-P3 | Non-AI pages respond in ≤ 1 s with a seeded closet of 500 items and the fake LLM (Q3). U1 provides the seeded-closet fixture and timing helper and tests its own pages; U2–U4 add tests for their pages (closet, profile, saved plans) | Automated pytest timing test |
| U1-P4 | Every request logs its latency; every LLM call logs its latency and token counts (U1-S9) | Log inspection |
| U1-P5 | Cache-aside for weather and geocoding (NFR-P.2, BR-C) | Unit tests |

---

## 3. Reliability

### Timeouts and retries
| ID | Requirement |
| --- | --- |
| U1-R1 | LLM call timeouts: **30 s** for the `fast` model, **45 s** for the `agent` model (Q2) |
| U1-R2 | Open-Meteo (forecast, archive, geocoding) timeout: **10 s** (NFR-R.1, fixed) |
| U1-R3 | OpenAI retries (Q4): the SDK's own retries are **off**; tenacity in the adapter makes **3 attempts in total**, with exponential backoff starting at 1 s plus random jitter, and honors `Retry-After` up to 20 s. Retried: 429 rate limits (not quota exhausted), 5xx, network and timeout errors. Not retried: 400, 401/403 (`LLM_AUTH_FAILED`), quota exhausted (`LLM_QUOTA_EXHAUSTED`) |
| U1-R4 | Open-Meteo retries (Q5): **2 attempts in total**, the second after 1 s, on 5xx, network and timeout errors; no retry on 4xx. Then the functional fallbacks apply (BR-F, BR-C) |
| U1-R5 | Every retry is logged (request ID, attempt number, reason code) |

### Background jobs
| ID | Requirement |
| --- | --- |
| U1-R6 | Concurrency (Q6): `tag_photo` up to **3** at a time; `plan_trip` **1** at a time. The runner checks for due jobs every **1 s** |
| U1-R7 | Backoff (Q7): `tag_photo` waits 15 s, then doubles each time up to **15 minutes**, with ±20% random jitter, and no attempt limit (CQ7). `plan_trip` waits 10 s, then 20 s; 3 attempts in total (CQ11) |
| U1-R8 | Retries inside one LLM call (U1-R3) count as part of a single job attempt (CQ11) |
| U1-R9 | At startup, `running` jobs return to `queued` (Q18), then the runner starts |

### Degradation (from the functional design)
U1-R10: the app starts and non-AI features work without a key or network (NFR-R.3, BR-D). Verified by integration tests with the LLM client and HTTP mocked to fail.

---

## 4. Availability and Data Retention

| ID | Requirement |
| --- | --- |
| U1-A1 | Availability target: none beyond "runs while the laptop or codespace runs". No uptime SLA, failover or disaster recovery |
| U1-A2 | Startup cleanup (Q8): delete cache entries that expired **1 year** ago or more, and finished jobs (`succeeded`, `failed`) older than **30 days**. No other automatic deletion |
| U1-A3 | Because job rows are deleted after 30 days, job rows are **not** the source of truth for domain state. U2 must store each closet item's tagging status on the item |
| U1-A4 | Backup and restore of `data/` are documented (NFR-R.6) |
| U1-A5 | Log files rotate daily and are kept for **90 days** (NFR-S.2) |

---

## 5. Security (Security Baseline)

| ID | Requirement | Rule |
| --- | --- | --- |
| U1-S1 | The server binds to `127.0.0.1` only (fixed). The port is a setting (default 8000) | SECURITY-07 (equivalent) |
| U1-S2 | **Allowed origins** = `http://127.0.0.1:<port>` and `http://localhost:<port>`, plus at most **one** optional `TRUSTED_ORIGIN` (Q9). `TRUSTED_ORIGIN` must be an exact `https://` origin (scheme and host, optional port; no path, query, wildcard or trailing slash). An invalid value stops the app at startup with a clear message | SECURITY-08, -11 |
| U1-S3 | **Origin check**: every POST, PUT, PATCH and DELETE must carry an `Origin` in the allowed set; a missing or other `Origin` gets 403 `ORIGIN_NOT_ALLOWED`. There is no exception for non-browser clients; tests and command-line users send the header. No CSRF token | SECURITY-08 |
| U1-S4 | **Host allowlist**: `127.0.0.1`, `localhost` and the host of `TRUSTED_ORIGIN` (if set); anything else gets 400 `HOST_NOT_ALLOWED` | SECURITY-08, -11 |
| U1-S5 | **No CORS**: no `Access-Control-Allow-Origin` header is ever sent | SECURITY-08 |
| U1-S6 | **Codespaces condition**: `TRUSTED_ORIGIN` is only for a Codespaces forwarded port with visibility **Private**, so GitHub sign-in protects the app. The setup docs say this; the app logs the trusted origin at startup | SECURITY-08 (no-authentication exception) |
| U1-S7 | Security headers on HTML responses (NFR-S.3): `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'`, HSTS `max-age=31536000; includeSubDomains`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`. HTMX's injected indicator styles are turned off so the CSP needs no `unsafe-inline` | SECURITY-04 |
| U1-S8 | Body size limits (Q10): photo batch upload **210 MB**; itinerary PDF **6 MB**; all other requests **1 MB**. Over the limit: 413 `BODY_TOO_LARGE`, before the body is read | SECURITY-05 |
| U1-S9 | LLM logging (Q11): per call, the request ID, use case, model, input and output tokens, latency, attempts and result code. **Never** prompt or response content, not even in debug mode; user text only as its length | SECURITY-03, NFR-R.7 |
| U1-S10 | Logs (NFR-S.2): JSON lines with timestamp, level, request ID, logger and message, to the console and `data/logs/` (U1-A5). No keys, photo bytes, user text or upstream bodies | SECURITY-03, -14 |
| U1-S11 | Outbound `User-Agent` (Q12): `ClosetCast/0.1 (student project; local use)`, plus the optional `NOMINATIM_CONTACT` setting if set. No personal data by default | — (Nominatim policy) |
| U1-S12 | Secrets: `OPENAI_API_KEY` only from `.env` through settings; never logged or returned; `.env` gitignored; `.env.example` lists every setting with empty or default values | SECURITY-12 (credentials), NFR-S.9 |
| U1-S13 | Debug mode off by default; `/docs` and `/openapi.json` only in debug mode. Errors follow the catalog (generic messages, no stack traces) | SECURITY-09 |
| U1-S14 | Global exception handler returns `INTERNAL_ERROR` with the request ID; every external call has explicit error handling; HTTP and OpenAI clients are closed at shutdown | SECURITY-15 |
| U1-S15 | No `eval`, `exec` or `pickle`; all LLM output, tool arguments and cache values are parsed through strict models | SECURITY-13 |
| U1-S16 | Supply chain: `uv.lock` committed; `pip-audit` in CI and before each milestone; CycloneDX SBOM at each milestone; CI actions pinned by commit SHA | SECURITY-10 |
| U1-S17 | Data at rest: full-disk encryption on laptops (NFR-S.1). In Codespaces, data is stored in GitHub's environment; the setup docs say so, and members use only data they are comfortable storing there | SECURITY-01 |

---

## 6. Maintainability and Testing

| ID | Requirement |
| --- | --- |
| U1-M1 | Quality gate (NFR-M.3): `ruff check`, `ruff format --check`, `mypy --strict src`, `pytest` with coverage thresholds (≥ 80% `domain/` and `tools/`, ≥ 60% overall) |
| U1-M2 | **CI** (Q17): GitHub Actions on every pull request and push to `main` runs the quality gate, `pip-audit`, and the `ci` Hypothesis profile. Actions are pinned by commit SHA. Live tests never run in CI. Changes to the workflow file are reviewed in a PR like any code (SECURITY-13) |
| U1-M3 | **PBT** (Q16, PBT-08/09): Hypothesis. Profile `dev`: 100 examples, random seed; on failure the seed and shrunk example are printed. Profile `ci`: 200 examples, `derandomize=True`. Selected by an environment variable. Shrinking never turned off. Shared strategies in `tests/strategies/`. Failing cases found by PBT are added as example-based regression tests (PBT-10) |
| U1-M4 | **Live smoke test** (Q18; `@pytest.mark.live`, `RUN_LIVE_TESTS=1`): (1) structured text output with the `fast` model; (2) structured output from an image with the `fast` model; (3) one tool-calling round trip with the `agent` model; (4) Open-Meteo forecast and archive for one city; (5) Open-Meteo geocoding. Latency recorded. Passing is Checkpoint 1 |
| U1-M5 | All tests other than live tests run with no network and no key (`FakeLLMClient`, mocked HTTP) (NFR-M.2) |

---

## 7. Usability and Accessibility

| ID | Requirement |
| --- | --- |
| U1-U1 | WCAG 2.1 AA for the shell (NFR-U.1; functional design frontend-components.md) |
| U1-U2 | Automated HTML checks (Q19): a reusable pytest helper (every `<img>` has `alt`, every input has a label, `lang` set, exactly one `<h1>`), run on every U1 page (home, privacy notice, placeholders, 404, 500). Later units call it on their pages |
| U1-U3 | Manual axe DevTools run before each milestone (NFR-U.2), recorded in Build and Test |

---

## 8. Extension Compliance (NFR Requirements stage)

### Security Baseline
| Rule | Status | Notes |
| --- | --- | --- |
| SECURITY-01 | Compliant | U1-S17; HTTPS for all outbound calls |
| SECURITY-02 | N/A | No load balancer, gateway or CDN |
| SECURITY-03 | Compliant | U1-S9, U1-S10 |
| SECURITY-04 | Compliant | U1-S7; no `unsafe-inline`/`unsafe-eval` |
| SECURITY-05 | Compliant | U1-S8; strict models; SQLModel only |
| SECURITY-06 | N/A | No cloud IAM |
| SECURITY-07 | N/A (equivalent) | U1-S1 |
| SECURITY-08 | Compliant / partly N/A | U1-S2 to U1-S6; single user without authentication, protected by localhost binding or a Private Codespaces port |
| SECURITY-09 | Compliant | U1-S13 |
| SECURITY-10 | Compliant | U1-S16, U1-M2 |
| SECURITY-11 | Compliant | Dedicated security modules; misuse cases in the functional design; abuse limits (tool-call cap, job concurrency, body limits) |
| SECURITY-12 | N/A (except credentials) | U1-S12 |
| SECURITY-13 | Compliant | U1-S15; vendored assets; workflow changes reviewed |
| SECURITY-14 | Partly N/A | 90-day retention (U1-A5); no alerting for a local single-user app |
| SECURITY-15 | Compliant | U1-S14, U1-P1 |

### Property-Based Testing
| Rule | Status | Notes |
| --- | --- | --- |
| PBT-09 | Compliant | Hypothesis selected and configured (U1-M3; tech-stack-decisions.md) |
| PBT-08 | Compliant (planned) | Seeds printed on failure; derandomized CI profile; PBT runs in CI |
| PBT-01 to PBT-07, PBT-10 | N/A at this stage | Properties identified in Functional Design; tests are written in Code Generation |
