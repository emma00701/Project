# U1 Frontend Summary

**Unit**: U1 Foundation & Agent Core
**Plan steps**: 15 to 17 (web shell, vendored assets, frontend tests)
**Stories**: US-9.1, US-9.3, US-9.4, US-9.5
**Created**: 2026-12-11

U1 provides the shared page shell that every later unit extends. The pages are rendered on the server with Jinja2, and HTMX handles partial updates. The app uses no inline scripts and no inline styles, so the CSP stays `script-src 'self'` and `style-src 'self'`.

## 1. Pages and Routes (`web/routes/pages.py`)

| Method and path | Template | Behaviour |
|---|---|---|
| `GET /` | `home.html` | Short introduction, with links to Closet, Today, Occasions and Trips |
| `GET /privacy-notice?next=` | `privacy_notice.html` | Lists what is sent to OpenAI. Before acceptance it shows an "I understand" form; afterwards it shows the date the notice was accepted. `next` passes through `safe_next`. |
| `POST /privacy-notice` | — | 303 redirect to `safe_next(next)`. If the form's `version` is not the current notice version, it redirects back to the notice and does not record acceptance. |
| `POST /ai/resume` | — | `ai_status.resume()` (which also resumes blocked jobs), then 303 redirect to `safe_next(next)` |
| `GET /jobs/{id}/status` | `partials/job_status.html` | Status partial. While the job is not final it carries `hx-get` with `hx-trigger="every 2s"`; once final the poll attributes are dropped, so polling stops. |
| `GET /today`, `/closet`, `/occasions`, `/trips`, `/gaps`, `/profile` | `placeholder.html` | Placeholders, added last by `add_placeholders`. A unit that registers its own GET route for the same path replaces the placeholder automatically. |

`ensure_ai_allowed(container, request)` is the helper later units call before an AI action. If the notice has not been accepted, it returns a redirect to the privacy notice whose `next` is the page the user came from. If AI is not configured, it raises `LLM_NOT_CONFIGURED`.

## 2. Shell (`templates/base.html`)

- **Head:**
  - vendored Pico CSS, then `app.css`;
  - vendored HTMX and `app.js`, both loaded with `defer`;
  - the `htmx-config` meta sets `allowEval: false`, `allowScriptTags: false` and `selfRequestsOnly: true`;
  - its `responseHandling` swaps 4xx/5xx responses so that error alert partials appear.
- **Body:**
  - a skip link to `#main`;
  - `<header>` with the main `<nav>`; the current page has `aria-current="page"`;
  - the AI status banner (`role="status"`);
  - `<main>` with the `#alerts` region;
  - `<footer>` with the Privacy link and the health text.
- **AI banner** (frontend-components 2.3, texts in `services/ai_status.BANNERS`):

  | Status | Banner | Resume AI button |
  |---|---|---|
  | `available` | none | — |
  | `not_configured` | "AI features are not configured…" | no (restart needed) |
  | `paused_auth` | "OpenAI rejected the API key (LLM_AUTH_FAILED)…" | yes |
  | `paused_quota` | "OpenAI credits or the spending limit are used up (LLM_QUOTA_EXHAUSTED)…" | yes |

- **AI buttons** (`macros.ai_button`): disabled, with `aria-describedby="ai-banner-text"`, only when AI is `not_configured`. While AI is paused the buttons stay enabled (CQ10); pressing one returns the blocking error as an alert.
- **Other macros:** `inline_alert`, `temperature` (Celsius/Fahrenheit filter plus label) and `job_progress`.

## 3. Errors in the Browser

`TemplateErrorRenderer` is the HTML renderer used by `ErrorResponder`:

| Request | Result |
|---|---|
| HTMX request (`HX-Request`) | `partials/alert.html` with the real HTTP status and `HX-Retarget: #alerts`; `app.js` moves focus to the new alert |
| Page, `NOT_FOUND` / `PLAN_NOT_FOUND` | `errors/404.html` |
| Page, `INTERNAL_ERROR` | `errors/500.html` with the request ID as the reference, without internal details |
| Page, any other code | `errors/error.html` (added beyond the plan, so every mapped error has a full page) |

## 4. Vendored Assets (`static/vendor/`)

| File | Version | License | SHA-256 |
|---|---|---|---|
| `htmx.min.js` | htmx.org 2.0.11 | 0BSD | `d6fdc75f204e6bdefa99b69bf1e6d4ac69b8a364f77929f45c13476b4000f717` |
| `pico.min.css` | @picocss/pico 2.1.1 | MIT | `fbc9a63fc9fc9f72d12fd7fc9806e11fa9f77ae4f9cad146b27003a1119ba3db` |

Both files come from the npm registry tarballs. The tarballs' sha512 integrity was checked, and the CDN copies were confirmed to be byte-identical. `VENDORED.md` records the sources and the update procedure. `tests/unit/test_vendored_assets.py` fails if a file changes without its checksum being updated, or if the base template loads anything other than the four local assets.

## 5. Accessibility (NFR-U.1, WCAG 2.1 AA basics)

- `lang="en"`, exactly one `h1` per page, and the header/nav/main/footer landmarks.
- A skip link; visible focus from Pico; focus moves to the alert after an HTMX error swap.
- The banner uses `role="status"`, alerts use `role="alert"`, and the job status uses `aria-live="polite"`. The trip progress bar has an `aria-label`.
- Every interactive element has a `data-testid` (`{area}-{name}-{kind}`) for tests.

## 6. Tests (Step 17)

| File | Covers |
|---|---|
| `tests/support/a11y.py` | `check_page(html, full_page=True)`. Checks: `lang`, one `h1`, landmarks, `img` alt, labelled inputs, named buttons and links, unique ids, no inline script or style, `data-testid` on interactive elements |
| `tests/support/timing.py` | `median_response_seconds(client, path)` for U1-P3 |
| `tests/integration/test_pages.py` | Pages and flows:<br>- a11y on every U1 page, the accepted notice and the error pages<br>- the three banners; AI buttons disabled only when not configured<br>- the privacy redirect, unsafe `next` values and the out-of-date notice version<br>- a cross-site POST is refused<br>- Resume AI<br>- the job partial polls until final; a failed job shows its code<br>- the HTMX 404 alert; the 404 and 500 pages<br>- every non-AI page responds in under 1 s |
| `tests/unit/test_vendored_assets.py` | Checksums match `VENDORED.md`; the base template loads only local assets |
| `tests/unit/test_test_support.py` | The a11y checker reports each problem it claims to catch; `closet_of_size(500)` is valid |

U1-P3 for the 500-item closet page is completed in U2: U1 provides the timing helper and `tests/strategies/domain.closet_of_size`, and U2 seeds the items and times its closet page.
