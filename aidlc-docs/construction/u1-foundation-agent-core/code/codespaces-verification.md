# U1 Codespaces Private Port Forwarding Verification (Step 22)

**Unit**: U1 Foundation & Agent Core
**Covers**: US-9.3; NFR-S.5, U1-S2 to U1-S6
**Run**: 2026-12-11, 23:20 to 23:22 UTC, in the team's GitHub codespace
**Status**: automated checks **passed**; team browser confirmation **passed** (section 5)
**Fresh-Codespace Repeat**: 2026-12-12, in `refactored-orbit-q7gg7w999q74c4vj9`

The codespace name is shown as `<codespace>`. The forwarded URL has the form `https://<codespace>-8000.app.github.dev`.

## 1. Setup

```bash
export TRUSTED_ORIGIN="https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}"
export DATA_DIR=<scratch folder>   # throwaway data, not the team's data/
export OPENAI_API_KEY=              # no OpenAI key
uv run closetcast
```

| Observation | Result |
|---|---|
| Startup log `allowed_origins` | `http://127.0.0.1:8000`, `http://localhost:8000`, `https://<codespace>-8000.app.github.dev` |
| Startup log `llm_configured` | `false` |
| Listening socket (`ss -ltnp`) | `127.0.0.1:8000` only, not `0.0.0.0` |
| `GET /health` | 200: `status ok`, `database ok`, `llm_configured false`, `job_runner running` |

## 2. Port Visibility

`gh codespace ports -c "$CODESPACE_NAME"` was run twice: after the first start and again after the restart for the browser check. The visibility was not changed at any point.

| Port | Visibility |
|---|---|
| 8000 | **private** |

## 3. Automated Checks Against `127.0.0.1:8000` (Inside the Codespace)

`curl` was run against `http://127.0.0.1:8000` with the `Host` and `Origin` headers set as listed. "Headers" counts the U1-S7 security headers plus `X-Request-ID` in the response. Error codes come from the app's request log (section 4); page routes return HTML error pages, so the code is not in a JSON body there.

| # | Request | Host | Origin | Status | Code | Headers |
|---|---|---|---|---|---|---|
| 1 | `GET /` | Codespaces host | — | 200 | — | 6/6 |
| 2 | `POST /privacy-notice` (version 1, next `/closet`) | Codespaces host | trusted | 303 → `/closet` | — | 6/6 |
| 3 | `POST /ai/resume` | Codespaces host | trusted | 303 → `/` | — | 6/6 |
| 4 | `POST /ai/resume` | Codespaces host | missing | 403 | `ORIGIN_NOT_ALLOWED` | 6/6 |
| 5 | `POST /ai/resume` | Codespaces host | `https://other-space-8000.app.github.dev` | 403 | `ORIGIN_NOT_ALLOWED` | 6/6 |
| 6 | `POST /ai/resume` | Codespaces host | same codespace, port 3000 | 403 | `ORIGIN_NOT_ALLOWED` | 6/6 |
| 7 | `POST /ai/resume` | Codespaces host | `null` | 403 | `ORIGIN_NOT_ALLOWED` | 6/6 |
| 8 | `GET /health` | `evil.example` | — | 400 | `HOST_NOT_ALLOWED` | 6/6 |
| 9 | `GET /health` | `other-space-8000.app.github.dev` | — | 400 | `HOST_NOT_ALLOWED` | 6/6 |
| 10 | `GET /health` with `X-Forwarded-Host: <Codespaces host>` | `evil.example` | — | 400 | `HOST_NOT_ALLOWED` | 6/6 |
| 11 | `POST /ai/resume` | `localhost:8000` | trusted | 303 → `/` | — | 6/6 |
| 12 | `GET /health` | Codespaces host | — | 200 | — | 6/6 |

All 12 results match the expected behaviour. `X-Forwarded-Host` never widens the allowlist (check 10).

## 4. Request Log Evidence

Request log lines from the run, with the codespace name replaced. Each line records method, path, status and error code, plus the received `Host` and `Origin`:

```text
GET  /                200  -                   host=<codespace>-8000.app.github.dev origin=
POST /privacy-notice  303  -                   host=<codespace>-8000.app.github.dev origin=https://<codespace>-8000.app.github.dev
POST /ai/resume       303  -                   host=<codespace>-8000.app.github.dev origin=https://<codespace>-8000.app.github.dev
POST /ai/resume       403  ORIGIN_NOT_ALLOWED  host=<codespace>-8000.app.github.dev origin=
POST /ai/resume       403  ORIGIN_NOT_ALLOWED  host=<codespace>-8000.app.github.dev origin=https://other-space-8000.app.github.dev
POST /ai/resume       403  ORIGIN_NOT_ALLOWED  host=<codespace>-8000.app.github.dev origin=https://<codespace>-3000.app.github.dev
POST /ai/resume       403  ORIGIN_NOT_ALLOWED  host=<codespace>-8000.app.github.dev origin=null
GET  /health          400  HOST_NOT_ALLOWED    host=evil.example origin=
GET  /health          400  HOST_NOT_ALLOWED    host=other-space-8000.app.github.dev origin=
GET  /health          400  HOST_NOT_ALLOWED    host=evil.example origin=
POST /ai/resume       303  -                   host=localhost:8000 origin=https://<codespace>-8000.app.github.dev
GET  /health          200  -                   host=<codespace>-8000.app.github.dev origin=
```

The `host` and `origin` fields were added to the request log line for this step (NFR Design 5 updated). The Host and Origin that the real Codespaces proxy delivers will be read from these fields during the browser check (section 5).

## 5. Through the Real Forwarded URL

### 5.1 Unauthenticated requests (automated, passed)

These requests were sent with `curl` to `https://<codespace>-8000.app.github.dev` without GitHub credentials:

| Request | Result |
|---|---|
| `GET /health` | 302 to `https://github.dev/pf-signin?...` |
| `GET /` | 302 to `https://github.dev/pf-signin?...` |
| `POST /privacy-notice` (trusted Origin) | 401 |

The app's request-log line count was 14 before and 14 after these requests. None of them reached the app: GitHub sign-in is required.

### 5.2 Team browser confirmation (pending)

The app was restarted with a fresh data folder, so the notice is not yet accepted, and is running for this check. A team member signed in to GitHub opens the forwarded URL from the Ports tab and confirms each item:

| Check | Expected | Result |
|---|---|---|
| Home page loads | 200, "AI features are not configured…" banner | passed; team member confirmed |
| Privacy notice: press "I understand" | Redirect back; the notice shows the acceptance date (accepted `Origin`) | passed; the page showed "You accepted this notice on 12 December 2026." |
| `/health` | `"status": "ok"` | passed; team member confirmed |
| Host and Origin received through the proxy | Read from the request log; both in the allowlist | passed; forwarded Host `refactored-orbit-q7gg7w999q74c4vj9-8000.app.github.dev`; forwarded Origin `https://refactored-orbit-q7gg7w999q74c4vj9-8000.app.github.dev`; an accepted privacy POST was also observed with `localhost:8000` / `http://localhost:8000` |
| Port visibility | 8000 remains Private | passed; `private` |

Step 22 is complete in this fresh Codespace.
