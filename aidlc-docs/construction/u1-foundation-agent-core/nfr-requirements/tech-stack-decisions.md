# Tech Stack Decisions: U1 Foundation & Agent Core

**Stage**: CONSTRUCTION - NFR Requirements (U1)
**Sources**: `docs/technical-environment.md` (T), `requirements.md` §6, NFR plan Q1–Q19
U1 fixes the stack for the whole application; later units add no new runtime dependencies without a shared-contract PR (unit-of-work.md).

---

## 1. Runtime Stack

| Area | Decision | Source and rationale |
| --- | --- | --- |
| Language | **Python 3.12** minimum (`requires-python = ">=3.12"`); development and CI on 3.12 | Q15; matches T; widely supported by all libraries below |
| Package manager | uv; `pyproject.toml` + committed `uv.lock`; latest stable versions at Code Generation time | T, NFR-S.7 |
| Web framework | FastAPI + Uvicorn | T |
| Validation and settings | Pydantic v2 + pydantic-settings (`.env`) | T |
| Templates and UI | Jinja2 (autoescape on); **HTMX** and **Pico CSS vendored** in `web/static/`; all JavaScript in static files; HTMX configured with `includeIndicatorStyles: false` and no `hx-on`/`js:` evaluation, so the CSP needs no `unsafe-inline` or `unsafe-eval` | NFR-S.3; U1-S7 |
| Database | SQLite through **SQLModel**; **synchronous repositories called directly from async code**; WAL mode, `busy_timeout` 5 s, foreign keys on; tables created at startup | Q14; single user, millisecond local queries; no extra dependency |
| Outbound HTTP | One shared `httpx.AsyncClient` (timeouts per U1-R2, `User-Agent` per U1-S11) | T |
| Retries | **tenacity** for OpenAI and Open-Meteo | NFR-R.2; Q4, Q5 |
| LLM SDK | **openai** (`AsyncOpenAI`) using the **Responses API**; SDK retries off (`max_retries=0`); per-role timeouts | Q13, Q4; hidden behind the `LLMClient` Protocol so the call style can change without touching services |
| Models | `OPENAI_MODEL_FAST = gpt-6-luna`, `OPENAI_MODEL_AGENT = gpt-6.2-sol` (defaults in `.env.example`; configurable) | D20, team decision 2026-11-23 |
| Images and PDFs | Pillow, pypdf (used by U1's upload helpers) | T |
| Logging | Python standard `logging` with a JSON formatter and a daily rotating file handler (90 files) | NFR-S.2; no extra dependency |
| Background jobs | In-process asyncio job runner on the SQLite `job` table | AD-4; no extra dependency |

## 2. Development and Test Stack

| Area | Decision | Source |
| --- | --- | --- |
| Test runner | pytest, pytest-asyncio (`asyncio_mode = "auto"`), pytest-cov | T |
| HTTP mocking | respx | T |
| **PBT framework** | **Hypothesis**: profiles `dev` (100 examples, random seed, seed printed on failure) and `ci` (200 examples, `derandomize=True`), selected by an environment variable; shared strategies in `tests/strategies/`; supports custom strategies, shrinking, seed reproduction and stateful testing (`RuleBasedStateMachine`, for PBT-06) | Q16, NFR-M.5, **PBT-09** |
| Static checks | ruff (lint and format, line length 100, rules `E, F, I, B, UP, ASYNC`), mypy `--strict` on `src/` | T |
| Security tooling | pip-audit; CycloneDX SBOM generator (dev dependency) | NFR-S.7 |
| CI | **GitHub Actions**: one workflow on pull requests and pushes to `main`; quality gate + `pip-audit` + `ci` Hypothesis profile; actions pinned by commit SHA; uv version pinned; no secrets needed (live tests excluded) | Q17 |
| Live smoke tests | `@pytest.mark.live`, run only with `RUN_LIVE_TESTS=1`; five checks (U1-M4) | Q18, NFR-M.6 |
| Accessibility helper | Small pytest helper parsing HTML with the standard library `html.parser` (no new dependency) | Q19 |

## 3. Settings Introduced by U1 (all in `.env.example`)

| Setting | Default | Notes |
| --- | --- | --- |
| `OPENAI_API_KEY` | (empty) | Required for AI features only |
| `OPENAI_MODEL_FAST` / `OPENAI_MODEL_AGENT` | `gpt-6-luna` / `gpt-6.2-sol` | D20 |
| `OPENAI_TIMEOUT_FAST_S` / `OPENAI_TIMEOUT_AGENT_S` | 30 / 45 | U1-R1 |
| `AI_REQUEST_DEADLINE_S` | 60 | U1-P1 |
| `PORT` | 8000 | Host is fixed to `127.0.0.1` |
| `TRUSTED_ORIGIN` | (empty) | One exact HTTPS origin for Codespaces (U1-S2, U1-S6) |
| `NOMINATIM_CONTACT` | (empty) | Optional (U1-S11) |
| `JOB_CONCURRENCY_TAG_PHOTO` / `JOB_CONCURRENCY_PLAN_TRIP` | 3 / 1 | U1-R6 |
| `DEBUG` | false | U1-S13 |
| `DATA_DIR` | `data` | Database, images, logs |
| `HYPOTHESIS_PROFILE` | `dev` | Test-only; CI sets `ci` |

Backoff values (U1-R3, U1-R4, U1-R7) and body limits (U1-S8) are constants in code, not settings, to keep configuration small.

## 4. New Dependencies Compared with the Technical Environment

| Dependency | Type | Why |
| --- | --- | --- |
| CycloneDX SBOM generator (`cyclonedx-bom`) | dev | NFR-S.7 already requires an SBOM; T did not name a tool |

No other additions. HTMX and Pico CSS are vendored files with recorded versions and SHA-256 checksums (SECURITY-13).

## 5. Rejected Alternatives

| Alternative | Reason |
| --- | --- |
| OpenAI SDK built-in retries | Retries would be split between the SDK and tenacity and harder to log (Q4) |
| Chat Completions API | The Responses API is OpenAI's recommended API for new projects (Q13); the Protocol keeps this reversible |
| `aiosqlite` / async SQLAlchemy | Extra dependency with no benefit for one user (Q14) |
| CSRF tokens | The strict `Origin` check with no exceptions is sufficient for localhost and a Private Codespaces port (Q9) |
| Python 3.13 minimum | No needed feature; 3.12 is the documented baseline (Q15) |

## 6. Prohibited (unchanged from T, as updated)

`google-genai` and other LLM providers, LangChain-style frameworks, `requests`, JS build tools and npm, CDN-loaded scripts, vector databases, scraping libraries, inline scripts and inline styles.
