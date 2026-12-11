# U1 Foundation & Agent Core: Handoff

**Paused**: 2026-12-11, during U1 Code Generation Part 2 (AI-DLC v1.0.1)
**State**: Steps 1-21 of 23 done. **Step 22** (Codespaces browser check) and **Step 23** (live smoke test) are **not done**.
**Gate**: Checkpoint 1 is **not met**. U1 is **not approved**. **Do not start U2.**

> **Read first: nothing is committed yet.** All U1 code and documents are uncommitted changes in the original codespace (see `git status`). To continue from another computer or another person's codespace, the team must first commit and push them (on a feature branch, per the collaboration plan). Each GitHub Codespace belongs to one user, so a teammate cannot open the original codespace.

---

## 1. Where We Are

| Stage | Status |
|---|---|
| Inception (all stages) | Approved (Nov 19-23) |
| U1 Functional Design | Approved 2026-12-11T21:30:06Z |
| U1 NFR Requirements | Approved 2026-12-11T22:11:23Z |
| U1 NFR Design | Approved 2026-12-11T22:17:58Z |
| U1 Infrastructure Design | Skipped (local app, no cloud; approved execution plan) |
| U1 Code Generation Part 1 (plan) | Approved 2026-12-11T22:23:58Z |
| U1 Code Generation Part 2 (generation) | **In progress**: Steps 1-21 done; Steps 22-23 open |
| U2, U3, U4, Build and Test | Not started |

### Plan steps completed (1-21)

See [`u1-foundation-agent-core-code-generation-plan.md`](../aidlc-docs/construction/plans/u1-foundation-agent-core-code-generation-plan.md) for the full text of each step.

| Steps | Content |
|---|---|
| 1 | Project configuration: `pyproject.toml`, `uv.lock`, `.python-version`, package skeleton |
| 2-5 | Domain: models, error catalog, pure business rules, example and property tests, business logic summary |
| 6-9 | Settings, JSON logging, SQLite, cache, job and profile repositories, their tests, repository summary |
| 10 | HTTP client, Open-Meteo geocoding and weather tools, OpenAI adapter (Responses API), agent engine, tool registry, use cases, prompts |
| 11-12 | Background job runner; services for AI status, deadline, privacy, health and context builder |
| 13-14 | Security middleware (six layers), upload helpers, error mapping, container, app, API summary |
| 15-18 | Web shell (pages, banners, privacy notice, Resume AI, job status partial), vendored HTMX and Pico CSS, frontend tests, frontend summary |
| 19 | Live smoke test file (`tests/live/`) and CI workflow (`.github/workflows/ci.yml`) |
| 20 | README sections for setup, Codespaces, backup, quality gate, live test and SBOM; code index |
| 21 | Quality-gate sanity run |

### Decisions made during generation

These are all recorded in `aidlc-docs/audit.md`.

- **HTMX errors.** Error partials keep the real HTTP status, and HTMX is configured to swap 4xx/5xx responses into `#alerts`.
- **Unknown JSON keys** are reported as "unknown field", so key names chosen by the client are never echoed back.
- **Generic error page.** Added `errors/error.html` for errors other than 404/500. Banner texts now match frontend-components 2.3 word for word.
- **pip-audit** runs with `--disable-pip` on a hash-pinned `uv export`.
- **The format check covers only `src` and `tests`.** This ruff version also reformats code blocks in Markdown.
- **Request log line, two additions:**
  - per-request LLM call count and token totals (NFR Design 3.4, which had been missed);
  - the received `Host` and `Origin`, capped at 200 characters, which Step 22 needs.

  NFR Design §5 and `api-layer-summary.md` were updated. No requirement or story changes were needed.

---

## 2. Test and Coverage Results (2026-12-11, final run)

| Check | Result |
|---|---|
| `uv run ruff check src tests` | passed |
| `uv run ruff format --check src tests` | passed (141 files) |
| `uv run mypy --strict src tests` | passed (140 files) |
| `HYPOTHESIS_PROFILE=ci uv run pytest --cov` | **450 passed**, 5 live tests deselected (the dev profile also gives 450 passed) |
| Coverage overall (threshold 60%) | **96%** |
| `domain/` (threshold 80%) | **99%** |
| `tools/` (threshold 80%) | **94%** |
| Other packages (no threshold) | agent 97%, jobs 98%, services 97%, db 96%, security 96%, web 92%, api 89% |
| `pip-audit --strict` | no known vulnerabilities |

These tests use a fake LLM and fake HTTP: no key and no network.

**Secrets check (at pause):**
- 236 repository files and the full git history were scanned for API keys, tokens and private keys. **None were found.**
- `.env.example` has an empty `OPENAI_API_KEY`, and there is no `.env` file.
- The only key-like strings are obvious fakes in tests, such as `sk-test-not-a-real-key`.

---

## 3. Remaining Work

### Step 22: Codespaces private port forwarding (partly done)

**Already done in the original codespace** (details in [`codespaces-verification.md`](../aidlc-docs/construction/u1-foundation-agent-core/code/codespaces-verification.md)):
- port 8000 was confirmed **Private**;
- the app listens on `127.0.0.1:8000` only;
- all 12 automated Host/Origin checks passed, with every security header present;
- unauthenticated requests to the forwarded URL were sent to GitHub sign-in and never reached the app.

**Still needed:** the browser confirmation in section 5.2 of that file, plus the Host and Origin values the real proxy delivers.

If you use a **different codespace** from the original, its URL is different. In that case, repeat the automated checks (step 22.4 below) too, and note in the file that the run was repeated in a new codespace.

### Step 23: Live smoke test (not started)

This needs a team member's own OpenAI key in `.env`. Until Step 23 passes, Checkpoint 1 is not met.

### After both steps pass

1. Check off Step 22, Step 23 and US-9.1 to US-9.5 in the plan.
2. Update `audit.md` and `aidlc-state.md`.
3. Present the standard two-option "Code Generation Complete" message (Request Changes / Continue to Next Stage).
4. Wait for the team's review and approval. **Only then** can U2 start.

---

## 4. Instructions

### 4.0 One-time setup in a codespace

```bash
git fetch && git switch <branch with the U1 work>   # after the work has been pushed
curl -LsSf https://astral.sh/uv/install.sh | sh      # installs uv to ~/.local/bin
export PATH="$HOME/.local/bin:$PATH"
uv sync --locked
HYPOTHESIS_PROFILE=ci uv run pytest -q               # expect 450 passed, 5 deselected
```

### 4.1 Step 22: browser verification

Do Step 22 **before** adding your key, or keep `OPENAI_API_KEY=` empty as shown. The check needs the "AI not configured" banner. An empty environment variable takes priority over `.env`.

**22.1 Start the app** with a throwaway data folder (terminal 1, leave it running):

```bash
export PATH="$HOME/.local/bin:$PATH"
export TRUSTED_ORIGIN="https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}"
export DATA_DIR=/tmp/closetcast-step22
export OPENAI_API_KEY=
rm -rf "$DATA_DIR"            # fresh data: the privacy notice is not yet accepted
uv run closetcast
```

The first log line (`"message": "starting"`) must show `allowed_origins` including your forwarded URL and `"llm_configured": false`.

**22.2 Check the port is Private** (terminal 2):

```bash
gh codespace ports -c "$CODESPACE_NAME"
```

Port 8000 must say `private`. **Never set it to Public or Org.** If it is not private, stop and tell the team. You can set it back to Private in the Ports tab (right-click the port, then Port Visibility, then Private). Record what happened.

**22.3 Browser check.** In the **Ports** tab, open the forwarded address for port 8000. GitHub sign-in is required. Then confirm:

1. The home page loads and shows "AI features are not configured. Add your OpenAI API key to .env and restart ClosetCast."
2. Footer: open **Privacy** and press **I understand**. You are redirected, and the notice page then shows "You accepted this notice on …".
3. Open `/health` on the forwarded URL. It shows `"status":"ok"`.

**22.4 Read the Host and Origin the app received** (terminal 2):

```bash
python3 - <<'EOF'
import json, os
for line in open(os.environ.get("DATA_DIR", "/tmp/closetcast-step22") + "/logs/closetcast.log"):
    r = json.loads(line)
    if r.get("message") == "request":
        print(r["method"], r["path"], r["status"], r["error_code"], "host=" + r["host"], "origin=" + r["origin"])
EOF
```

(If `DATA_DIR` is not set in terminal 2, run `export DATA_DIR=/tmp/closetcast-step22` first.) Expected:
- the `POST /privacy-notice` line shows status 303, `host=<codespace>-8000.app.github.dev` (or `localhost:8000`, which is also allowed) and `origin=https://<codespace>-8000.app.github.dev`;
- no line has `HOST_NOT_ALLOWED` or `ORIGIN_NOT_ALLOWED` from your own browser.

**Only if you are in a different codespace from the original:** repeat the automated checks and the unauthenticated check against your app (terminal 2):

```bash
TO="https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}"; CH="${TO#https://}"; U=http://127.0.0.1:8000
c() { echo "$1 -> $(curl -s -o /dev/null -w '%{http_code}' "${@:2}")"; }
c "GET / Codespaces Host (200)"                 -H "Host: $CH" $U/
c "POST resume, trusted Origin (303)"           -X POST -H "Host: $CH" -H "Origin: $TO" -d next=/ $U/ai/resume
c "POST resume, no Origin (403)"                -X POST -H "Host: $CH" -d next=/ $U/ai/resume
c "POST resume, other codespace Origin (403)"   -X POST -H "Host: $CH" -H "Origin: https://other-space-8000.app.github.dev" -d next=/ $U/ai/resume
c "POST resume, Origin null (403)"              -X POST -H "Host: $CH" -H "Origin: null" -d next=/ $U/ai/resume
c "GET unknown Host (400)"                      -H "Host: evil.example" $U/health
c "GET unknown Host + X-Forwarded-Host (400)"   -H "Host: evil.example" -H "X-Forwarded-Host: $CH" $U/health
curl -sI "$U/health" -H "Host: $CH" | grep -iE "content-security-policy|strict-transport|nosniff|x-frame|referrer-policy|x-request-id"
c "Unauthenticated forwarded URL (302 to GitHub sign-in)" "$TO/health"
```

These checks do not touch the privacy notice, so they can run before or after the browser check.

**22.5 Stop and record.**
1. Stop the app with Ctrl+C in terminal 1.
2. Fill in the section 5.2 table in `aidlc-docs/construction/u1-foundation-agent-core/code/codespaces-verification.md`:
   - each check's result and who confirmed it;
   - the observed Host and Origin, with the codespace name written as `<codespace>`;
   - the port visibility.
3. Check off Step 22.

### 4.2 Step 23: live smoke test

1. Create `.env` and add **your own** key in the editor. Don't paste it into chat, a terminal command, an issue or a commit.
   ```bash
   cp .env.example .env        # .env is gitignored
   code .env                   # set OPENAI_API_KEY=... and save
   git check-ignore .env       # must print ".env"
   ```
   The models are `OPENAI_MODEL_FAST=gpt-6-luna` and `OPENAI_MODEL_AGENT=gpt-6.2-sol`. Your key must have access to both.
2. Run the five checks. They cost a few cents and are never run in CI.
   ```bash
   RUN_LIVE_TESTS=1 uv run pytest -m live tests/live -v
   ```
   The checks:
   1. structured text output with the fast model;
   2. structured output from an image with the fast model;
   3. a `get_weather` tool round trip through the agent engine with the agent model;
   4. Open-Meteo forecast and archive;
   5. Open-Meteo geocoding.
3. The terminal summary section "live smoke latency (U1-M4)" lists, per check:
   - the outcome and latency;
   - the LLM call count and token counts.

   The same data is written to `data/live-smoke-results.json` (gitignored). It contains no key, prompt or response.
4. Create `aidlc-docs/construction/u1-foundation-agent-core/code/live-smoke-results.md` with:
   - the date and the models used;
   - pass/fail and latency for each check;
   - approximate token usage;
   - any adapter changes needed.

   **Never** record the key, prompts or responses.
5. If a check fails because the real API returns a different shape, follow this order:
   1. fix `src/closetcast/agent/llm.py`;
   2. add a unit test for it in `tests/unit/agent/test_llm_adapter.py`;
   3. rerun the quality gate in section 2;
   4. rerun the live test;
   5. record the change.

   A failing Step 23 means Checkpoint 1 is not met.
6. Check off Step 23.

---

## 5. Resuming AI-DLC in a Fresh Claude Code Session

1. Open the repository root in VS Code or a terminal, on the branch with the U1 work, and start Claude Code. `CLAUDE.md` (the AI-DLC workflow) loads automatically, and the rule details are in `.aidlc-rule-details/`.
2. Paste this prompt:

   > We are resuming the AI-DLC v1.0.1 workflow for ClosetCast. Read `aidlc-docs/aidlc-state.md`, the end of `aidlc-docs/audit.md`, `reports/u1-handoff.md` and `aidlc-docs/construction/plans/u1-foundation-agent-core-code-generation-plan.md`. We are in U1 Code Generation Part 2: Steps 1-21 are done; Step 22 (Codespaces browser verification) and Step 23 (live smoke test) are open. [Say what you have done: e.g. "I completed the browser check: …" / "My key is in .env"]. Continue from Step 22 following the plan exactly. Log my input verbatim in audit.md (append only), keep aidlc-state.md current, check off steps only when done, never print or log the API key, never make port 8000 public, and do not start U2 until the team approves the completed U1 Code Generation.

3. Claude should then:
   - show the AI-DLC session-resumption summary;
   - verify or finish Steps 22 and 23 (it can run the commands in section 4 itself, except the browser check and entering the key);
   - mark US-9.1 to US-9.5;
   - present the two-option completion message, then stop.

---

## 6. Relevant Files

| Purpose | Path |
|---|---|
| Workflow state | `aidlc-docs/aidlc-state.md` |
| Full log of questions, answers, approvals and decisions | `aidlc-docs/audit.md` |
| U1 code generation plan (checkboxes) | `aidlc-docs/construction/plans/u1-foundation-agent-core-code-generation-plan.md` |
| U1 designs | `aidlc-docs/construction/u1-foundation-agent-core/{functional-design,nfr-requirements,nfr-design}/` |
| Code index, story and property maps, quality-gate results | `aidlc-docs/construction/u1-foundation-agent-core/code/README.md` |
| Code summaries | `.../code/{business-logic,repository-layer,api-layer,frontend}-summary.md` |
| Step 22 record | `.../code/codespaces-verification.md` |
| Step 23 record (to create) | `.../code/live-smoke-results.md` |
| Application code | `src/closetcast/` |
| Tests | `tests/` (`unit/`, `unit/property/`, `integration/`, `live/`, `fakes/`, `strategies/`, `support/`) |
| Live smoke test | `tests/live/test_smoke.py`, `tests/live/conftest.py` |
| CI | `.github/workflows/ci.yml` |
| Setup, Codespaces, backup, SBOM | `README.md` ("Running ClosetCast") |
| Settings template | `.env.example` (copy it to `.env`, which is gitignored) |
| Vendored front-end assets | `src/closetcast/web/static/vendor/VENDORED.md` |
