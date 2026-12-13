# ClosetCast

**An AI stylist that plans daily outfits, event outfits and trip packing lists from the clothes you already own.**

## Team

| Full name | NetID |
| --- | --- |
| May Wu | zw757 |
| Katherine Yang | ky453 |
| Emma Dai | cd663 |

## Tools

- **AI coding agent:** Claude Code
- **Methodology:** **AI-DLC v1.0.1** ([release](https://github.com/awslabs/aidlc-workflows/releases/tag/v1.0.1)), installed at `CLAUDE.md` and `.aidlc-rule-details/`
- **LLM in the product:** OpenAI API with two models: **`gpt-6-luna`** (`OPENAI_MODEL_FAST`) for photo tagging and itinerary/event parsing, and **`gpt-6.2-sol`** (`OPENAI_MODEL_AGENT`) for the agent's tool calling and reasoning. Both support image input, function calling and structured output; model names are config settings, so they can change without code changes. Changed from Google Gemini on 2026-11-19 during AI-DLC Requirements Analysis.
- **Other services:** Open-Meteo (weather, geocoding), OpenStreetMap Nominatim (places)

## Problem and why an LLM fits

Getting dressed means weighing several things at once: the weather, the day's activities, the dress expectations of each place, personal style and, when traveling, luggage space. People handle this badly. Day to day, they rotate the same few outfits while most of their closet goes unworn. For trips and events, they overpack, forget the one item they needed, or misread dress codes like "cocktail attire." ClosetCast is for college students and young professionals who want quick, reliable answers to three questions: *What should I wear today? What should I wear to this event? What should I pack for this trip?* It answers using only clothes the user owns and says clearly what is missing.

An LLM fits because almost every input is unstructured and needs judgment. Clothing arrives as photos, which a vision model turns into structured attributes far faster than typing. Itineraries arrive as free text or PDFs ("Day 2: Sagrada Família, tapas, then a rooftop bar") that must be split into days, places and activities. Dress codes and cultural norms ("covered shoulders at churches") need interpretation, not lookup. Picking an outfit trades off weather, activity, formality and taste at once, and the user needs an explanation they can trust. Existing closet apps match outfits to temperature with fixed rules; they can't read an itinerary, interpret a dress code or explain a choice.

## Planned LLM integration

ClosetCast is an **LLM agent with tools**, built as a small custom function-calling loop on the **OpenAI API** (`gpt-6-luna` for tagging and parsing, `gpt-6.2-sol` for the agent) via the official `openai` Python SDK. LLM capabilities appear in four places: **vision tagging** turns each closet photo into an editable item record; **parsing** turns itineraries and event descriptions into structured days and occasions; the **agent loop** chooses which tools to call (`get_weather`, `geocode`, `lookup_place`, `get_dress_code_guidance`, `search_closet`, `get_style_profile`, `optimize_packing`) and combines the results into outfits with explanations; and **refinement** revises a plan from plain-language feedback ("no skirts this trip"). Features that depend on the LLM: closet tagging, daily outfits, the occasion planner, the trip planner and refinement.

We deliberately keep some work out of the LLM. The packing optimizer is deterministic Python, because LLMs are unreliable at counting. The gap finder is also plain code: it compares saved plans with the closet, so its suggestions are predictable and work without a key. Every proposed outfit is checked in code against the closet database, so the app never recommends clothes the user doesn't own, and all LLM output is parsed into validated Pydantic schemas. We chose a hosted model over a local Ollama model because we need reliable image understanding and tool calling together, which small local models handle inconsistently on student laptops.

## Scope and feasibility

By December 16, ClosetCast will be a locally running web app (FastAPI with server-rendered pages) with eight MVP features: (1) a digital closet with AI photo tagging, (2) a style profile with outfit ratings, (3) daily outfits from live weather, (4) an occasion planner that interprets dress codes, (5) a trip planner that reads an itinerary and plans each day, (6) a packing optimizer that fits the plan into the chosen luggage, (7) a gap finder that explains what to buy with search links, and (8) plain-language refinement. This combines vision, document parsing, multi-step tool use and optimization, well beyond a single feature.

It stays achievable because it runs locally for one user and uses free data sources (only OpenAI needs a key; each team member uses their own key with a monthly budget). The riskiest ideas are out of scope: price comparison and scraping, checkout, virtual try-on, a mobile app, email or calendar import, and accounts. The critical path is features 1 → 3 → 5 → 6; features 7 and 8 can be simplified if time runs short. Details: [`docs/vision.md`](docs/vision.md) and [`docs/technical-environment.md`](docs/technical-environment.md).

AI-DLC Inception split the work into four units of work, built in order during Construction ([`unit-of-work.md`](aidlc-docs/inception/application-design/unit-of-work.md)):

| Dates | Work |
| --- | --- |
| Nov 17 – Nov 24 | AI-DLC Inception as a team (this milestone) |
| Nov 25 – Nov 30 | **U1 Foundation & Agent Core**: app skeleton, database, LLM client, agent loop, weather/geocoding tools |
| Dec 1 – Dec 5 | **U2 Closet, Profile & Gaps** and **U3 Daily, Occasion & Refine** |
| Dec 6 – Dec 11 | **U4 Trip, Packing & Trip Refinement** |
| Dec 12 – Dec 16 | Build and test, evaluation against our success metrics, demo video and presentation |

## Collaboration plan

- **Meetings:** twice a week, ~90 minutes, on Tuesdays and Thursdays during and after class, with Zoom as backup. The first meeting is dedicated to the problem, users and why an LLM fits.
- **AI-DLC sessions:** run together. One member drives Claude Code with screen shared; the team agrees on every answer and approval, which AI-DLC records in `aidlc-docs/audit.md`.
- **Between meetings:** an iMessage group chat for quick questions; GitHub Issues for tasks. Everyone reads newly generated AI-DLC documents before the next session.
- **Construction:** each member owns AI-DLC units of work: **U1** Foundation & Agent Core (whole team), **U2** Closet, Profile & Gaps (May Wu), **U3** Daily, Occasion & Refine (Katherine Yang), and **U4** Trip, Packing & Trip Refinement (Emma Dai). The unit owner drives that unit's AI-DLC session, works on a feature branch, and gets PRs reviewed by a teammate before merging to `main`. Everyone shares testing, the demo video and the presentation.

## Running ClosetCast

ClosetCast is a local web app for one user. The server always binds to `127.0.0.1`; it is never exposed on your network.

### Setup

1. Install [uv](https://docs.astral.sh/uv/) (Python 3.12 is installed by uv from `.python-version`).
2. Install the locked dependencies: `uv sync --locked`
3. Copy the settings file: `cp .env.example .env`. `.env` is gitignored; never commit it or paste its contents anywhere.
4. Optional: put **your own** OpenAI API key in `OPENAI_API_KEY` (set a monthly budget in the OpenAI dashboard). Without a key the app still runs, and AI features show "AI features are not configured".
   - Optional, for development without a key: `OPENAI_BASE_URL` can point to an AI server on this computer, for example [Ollama](https://ollama.com) at `http://127.0.0.1:11434/v1`, with `OPENAI_MODEL_FAST` set to a local vision model. Only OpenAI and this computer are accepted, and your OpenAI key is never sent to a local address.
5. **Laptops:** check that full-disk encryption is on (FileVault on macOS, BitLocker or Device Encryption on Windows, LUKS on Linux). `data/` holds your closet photos and plans.

### Run

```bash
uv run closetcast
```

Open <http://127.0.0.1:8000> (or the port set in `PORT`). Invalid settings stop the app with a message that names the setting, never its value. `/health` reports `ok` or `degraded`.

### What works today

| Page | What you can do | Needs AI |
| --- | --- | --- |
| **Closet** (`/closet`) | Upload up to 20 photos at once and have them tagged; review and edit tags; add items by hand; filter; delete | Only for tagging photos |
| **Profile** (`/profile`) | Home city, temperature sensitivity, units, styles, colors, colors to avoid, comfort rules | No |
| **Gaps** (`/gaps`) | What to buy for upcoming plans, most useful first, with web search links | No |
| **Today** (`/today`) | An outfit for today or tomorrow from your closet and the forecast, with an alternative; optional plans text and another city (this time only); Regenerate; "Change this outfit"; rate; "I wore this" (today only) | Yes, to plan; saved outfits open without AI |
| **Occasions** (`/occasions`) | Describe an event, check the details the AI read, then get one outfit with dress-code guidance (18 curated guides, or labeled low-confidence guidance), recommendations for the venue, and to-buy cards; refine it later | Yes, to read and plan; saved plans open without AI |

Trips are still being built (U4). The gaps page uses the to-buy needs of your saved daily and occasion plans.

Before the first AI request, the app shows what is sent to OpenAI and other services and asks you to accept it. The notice changed (version 2) when venue lookups were added, so it is shown again once.

### External services

| Service | Used for | What is sent |
| --- | --- | --- |
| OpenAI | Photo tagging, outfits, reading event descriptions | See the privacy notice: tags, closet descriptions, profile, plans text, event details. No photos are sent for outfits |
| [Open-Meteo](https://open-meteo.com) | City lookup, forecasts, typical weather | City names and coordinates |
| [OpenStreetMap Nominatim](https://nominatim.openstreetmap.org) | Identifying an event's venue (for example a place of worship) | The venue name and city you enter. At most 1 request a second, results cached |

If Nominatim is unavailable, the plan still goes ahead with general guidance labeled "General guidance (place not identified)".

### Dates and timezone (interim)

"Today" is the date on the computer running ClosetCast. GitHub Codespaces runs in UTC, so in a codespace start the app with your timezone until the reviewed timezone setting is merged:

```bash
TZ=America/New_York uv run closetcast
```

### Develop without an OpenAI key (Ollama)

1. Install [Ollama](https://ollama.com), start it, and download a vision model that fits your computer.
2. Change these lines in `.env`, then restart ClosetCast:
   ```bash
   OPENAI_BASE_URL=http://127.0.0.1:11434/v1
   OPENAI_MODEL_FAST=<name of your local vision model>
   OPENAI_MODEL_AGENT=<name of your local model>
   OPENAI_TIMEOUT_FAST_S=120
   ```
3. To go back to OpenAI, remove or comment out the same four lines.

Local models are slower and tag less accurately. The accuracy target is judged on the OpenAI model.

### GitHub Codespaces

1. In the codespace terminal, set the trusted origin from the codespace's own variables:
   ```bash
   echo "TRUSTED_ORIGIN=https://${CODESPACE_NAME}-8000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}" >> .env
   ```
   It must be the exact HTTPS URL of the forwarded port: no path, no trailing slash, no wildcard. Requests with any other `Host` or `Origin` are rejected.
2. Run `uv run closetcast` and open the forwarded port from the **Ports** tab.
3. **Keep port 8000's visibility Private** (the default). Never set it to Public or to your organization: Private means only you, signed in to GitHub, can reach it. Check with `gh codespace ports`.
4. Data at rest: in a codespace, `data/` (photos, plans, logs) is stored in GitHub's environment, not on your laptop. Use only photos and plans you are comfortable storing there, and delete the codespace when you no longer need it.

### Backup and restore of `data/`

Everything ClosetCast stores is in `DATA_DIR` (default `data/`): the SQLite database `closetcast.db`, uploaded images and `logs/`.

- **Back up:** stop the app (Ctrl+C), then copy the whole folder, e.g. `cp -a data "closetcast-backup-$(date +%Y%m%d)"`. Stopping first makes sure the database and its WAL file are consistent.
- **Restore:** stop the app, replace `data/` with the backup copy, start the app again.
- Keep backups somewhere encrypted; they contain your photos.

### Quality gate (also run by CI on every pull request and push to `main`)

```bash
uv run ruff check src tests
uv run ruff format --check src tests
uv run mypy --strict src tests
HYPOTHESIS_PROFILE=ci uv run pytest --cov            # fails under 60% overall
uv run coverage report --include="src/closetcast/domain/*" --fail-under=80
uv run coverage report --include="src/closetcast/tools/*" --fail-under=80
```

Tests use a fake LLM and fake HTTP: they need no key and make no network calls.

### Live smoke test (Checkpoint 1)

Makes a few small real calls to OpenAI and Open-Meteo with the key in your `.env` (cost: a few cents). Never run in CI.

```bash
RUN_LIVE_TESTS=1 uv run pytest -m live tests/live/test_smoke.py
```

It prints the latency of each check and writes `data/live-smoke-results.json` (check names, outcomes, latency and model names only; no key, prompt or response content).

Run each live module on purpose, by name: `pytest -m live tests/live` runs all of them, including the U3 modules below, which make many more AI calls.

### U3 live checks (Checkpoint 3)

Real OpenAI calls with the key in your `.env`; weather and Nominatim are faked, and the closet and profile are synthetic. Never run in CI. Add `-s` to see the printed results.

| Command | What it runs | OpenAI calls |
| --- | --- | --- |
| `RUN_LIVE_TESTS=1 uv run pytest -m live tests/live/test_u3_timing.py -s` | 5 runs each of daily outfit, refinement, event parsing and occasion plan; medians and token counts | About 20 to 35 |
| `RUN_LIVE_TESTS=1 uv run pytest -m live tests/live/test_u3_scenarios.py -s` | The 20 weather situations (0 saved outfits may break a weather rule) and 8 scenarios for a teammate to judge | About 30 to 60 |
| `RUN_LIVE_TESTS=1 uv run pytest -m live tests/live/test_u3_places_live.py` | One real Nominatim lookup of the Sagrada Família | None |

They print item IDs, codes, timings and token counts only, never prompts or response text.

### Tagging accuracy check

Measures how often the AI gets both the category and the main color right. The target is 85%, which is 51 of 60 photos. Run it by hand; it calls the configured AI once or twice per photo and never runs in CI.

1. Put the photos in `test-photos/` at the repository root. The folder is gitignored because this repository is public: **share the photos privately and never commit them.** Use photos without people in them.
2. Add one line per photo to [`scripts/tagging_labels.csv`](scripts/tagging_labels.csv), for example `jacket-01.jpg,outerwear,navy`. This file is committed, so don't put names or other personal details in file names.
   - Category: `top`, `bottom`, `dress`, `outerwear`, `shoes`, `accessory`
   - Primary color: `black`, `white`, `grey`, `navy`, `blue`, `light_blue`, `green`, `olive`, `red`, `burgundy`, `pink`, `purple`, `yellow`, `orange`, `brown`, `beige`
3. Run:
   ```bash
   uv run python scripts/evaluate_tagging.py
   ```

It prints the score, every mistake and the model name, and writes the totals to `data/tagging-accuracy.json`. If the AI is unavailable or rejects the key, it stops without a score.

### Supply chain

- Dependency audit (before each milestone, and in CI):
  ```bash
  uv export --locked --no-emit-project --format requirements-txt > /tmp/requirements.txt
  uv run pip-audit --strict --disable-pip --requirement /tmp/requirements.txt
  ```
- CycloneDX SBOM (at each milestone):
  ```bash
  uv export --locked --no-emit-project --format requirements-txt > /tmp/requirements.txt
  uv run cyclonedx-py requirements /tmp/requirements.txt --of JSON -o closetcast-sbom.cdx.json
  ```
- Front-end libraries (HTMX, Pico CSS) are vendored with recorded checksums: [`src/closetcast/web/static/vendor/VENDORED.md`](src/closetcast/web/static/vendor/VENDORED.md).

## Repository structure

```text
README.md                  # This file
CLAUDE.md                  # AI-DLC v1.0.1 core workflow (copy of core-workflow.md)
.aidlc-rule-details/       # AI-DLC v1.0.1 stage rules (unmodified release files)
.env.example               # Placeholder settings; real keys go in a gitignored .env
pyproject.toml, uv.lock    # Project metadata and locked dependencies
.github/workflows/ci.yml   # Quality gate and dependency audit
src/closetcast/            # Application code
  domain/                  # Pure models and rules (no I/O)
  knowledge/               # Curated dress-code guide and place recommendations (JSON, checked at startup)
  db/                      # SQLite tables and repositories
  tools/                   # Geocoding, weather, photo tagging, closet search, style profile, search links,
                           # dress-code guidance, venue lookup, event parsing
  agent/                   # LLM client, agent engine, tool registry, use cases, prompts
  jobs/                    # Background job runner
  services/                # Closet, tagging, profile, gaps, AI status, privacy notice, health, context builder,
                           # daily outfits, occasions, refinement
  security/                # Middleware and upload handling
  api/                     # JSON routes and error responses
  web/                     # Page routes, templates, static files
tests/                     # unit/, integration/, live/, plus fakes, strategies and support
scripts/                   # Tagging accuracy check and its label file
docs/
  vision.md                # Input to AI-DLC
  technical-environment.md # Input to AI-DLC
aidlc-docs/                # Generated by AI-DLC
  audit.md                 # Every question, answer and approval, with timestamps
  aidlc-state.md           # Stage progress (completed / skipped / in progress)
  inception/               # Requirements, user stories, plans, application design
  construction/            # Per-unit design, code summaries and plans
```

Application code lives at the repo root (`src/`, `tests/`), never inside `aidlc-docs/`. There are no database migration scripts: tables are created at startup.
