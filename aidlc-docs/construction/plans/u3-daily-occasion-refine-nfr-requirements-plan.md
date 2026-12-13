# NFR Requirements Plan: U3 Daily, Occasion & Refine

**Stage**: CONSTRUCTION - NFR Requirements (U3)
**Unit**: U3 Daily, Occasion & Refine (owner: Katherine Yang)
**Inputs**:
- the U3 functional design (approved 2026-12-12T23:42:09Z);
- `u3-daily-occasion-refine/timezone-proposal.md`;
- U1 and U2 NFR requirements and tech stack decisions;
- `requirements.md` section 5;
- the code on `main` (`57f0f75`).

**Extensions in force**: Security Baseline (enabled), Property-Based Testing (enabled, full)

---

## Part A: What Is Already Fixed (Step 1)

These come from the requirements, U1 or U2, and are **not** asked again.

| Category | Already decided |
| --- | --- |
| Scale | One local user, up to 500 items, no scaling (U1 section 1) |
| Daily speed | 15 s or less, **measured, not enforced**: median of 5 live runs, recorded in Build and Test (NFR-P.1, U1-P2) |
| Deadline and timeouts | 60 s overall for synchronous AI requests (U1-P1); 30 s for the `fast` model, 45 s for the `agent` model (U1-R1); 10 s for Open-Meteo and Nominatim (NFR-R.1) |
| Retries | OpenAI 3 attempts in total; Open-Meteo 2 attempts (U1-R3, U1-R4) |
| Places | Nominatim at most 1 request per second through U1's `MinIntervalLimiter`; places cached 30 days; an expired entry may be used for up to 1 year when the service fails, labeled (NFR-P.2, U1 BR-C) |
| Non-AI pages | 1 s or less with 500 items (U1-P3). U3 adds timing tests for `/today` with a saved plan and `/occasions` |
| Security | Localhost only, Origin and Host checks, security headers, 1 MB body limit for U3 routes, no user text or prompts in logs (U1-S1 to S17, U3 BR-AV7) |
| Degradation | Saved plans open without the AI; AI errors keep the saved plan (NFR-R.3, U3 BR-RG5, BR-RF6) |
| Testing | Quality gate, coverage at least 80% for `domain/` and `tools/` and 60% overall, Hypothesis profiles, CI, fake LLM in every non-live test (U1-M1 to M5) |
| Accessibility | WCAG 2.1 AA; U1's HTML check helper on every page; manual axe run before milestones (U1-U1 to U3) |
| Tech stack | Fixed by U1. U3's functional design needs **no new runtime dependency** (the timezone change is separate; see Question 9) |
| Timezone | A cross-unit requirement: optional `CLOSETCAST_TIMEZONE`, falling back to the computer's timezone, with a visible warning when that is UTC. **Not implemented until the U1, U2 and U4 reviews are complete** (`timezone-proposal.md`) |

### Assumptions (tell Claude if any is wrong)

1. U3 logs per request: use case, outcome, error code, latency, token counts, retry flag and item counts. Never plans text, event text, venue, feedback, explanations or prompts (BR-AV7, U1-S9).
2. Daily and occasion plans are kept without a limit (FD BR-DL8). Even hundreds of plans stay small in SQLite, so there is no retention rule.
3. While an AI request runs, the button shows "Choosing your outfit…" in an `aria-live` region, using U1's AI button. No progress bar.
4. If the AI succeeds but saving fails, the request fails with `INTERNAL_ERROR` and the saved plan stays. The AI cost of that request is lost; this is rare and accepted.
5. The Nominatim cache key is the trimmed, lower-cased "venue, city" text.

---

## Part B: Checklist

- [x] B1. Analyze answers; create a clarification file if any answer is unclear
- [x] B2. `nfr-requirements.md`: performance, scale and context size, reliability, security and privacy, quality measurement, maintainability, usability, cross-unit timezone requirement
- [x] B3. `tech-stack-decisions.md`: confirm the U1 stack, the Windows `tzdata` decision, settings, shared files U3 must change, rejected alternatives
- [x] B4. Apply needed updates to earlier documents
- [x] B5. Security Baseline and PBT compliance summary; present the completion message

---

## Part C: Questions (Step 3)

Write the letter after each `[Answer]:` tag. The recommended option comes first and is only a suggestion.

## Question 1 (Performance: occasion and refinement)
NFR-P.1 sets a target only for daily outfits (15 s). What about occasion plans and refinements?

A) **(Recommended)** Occasion plans: 20 s or less, because they add a place lookup. Refinements: 15 s or less. Event parsing: 5 s or less. All are **measured, not enforced**, as the median of 5 live runs recorded in Build and Test, like the daily target.

B) No targets. Only record the measured times.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2 (Performance: if the daily target is missed)
What happens if the median daily time is above 15 s?

A) **(Recommended)** Try two fixes, in order: a shorter context (Question 3, option B), then a shorter prompt. Measure again after each. If it is still above 15 s, report the real median in the results. It doesn't block Checkpoint 3.

B) It blocks Checkpoint 3 until the target is met.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3 (Performance and cost: closet in the context)
The design puts the whole closet in the context and gives the agent no tools. At 500 items, that is roughly 15,000 to 20,000 input tokens per request, and twice that when the one validation retry is used. How should the closet be sent?

A) **(Recommended)** Every non-deleted item in a **compact form**, with only the fields the rules need:
- ID, category, description, colors, pattern, formality, warmth, rain suitability, seasons;
- flags for "recently worn", "disliked pair" and "avoided color".

There is no limit. Live runs record the token counts. Option B is the fallback if Question 2's target is missed.

B) The 25 best-ranked items per category (U2's ranking), so at most 150 items. Validation still uses the whole closet.

C) Every item in full form (all stored fields except photos and dates), as `wardrobe()` returns today.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4 (Reliability: two requests for the same plan)
Two clicks or two tabs could send two AI requests for the same date or event. What should happen?

A) **(Recommended)** No lock on the server. Each save is atomic and the last one to finish wins. The page disables its buttons while a request runs, so this only happens with two tabs. It's simple, and nothing is ever half-saved.

B) One AI request per plan at a time. A second request waits for the first to finish, then runs.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5 (Security and cost: limiting AI requests)
Regenerate, refine and new plans each cost an AI call. Should the app limit how many are made?

A) **(Recommended)** No app limit. The OpenAI spending limit set in the dashboard is the budget control (D21), the token counts are logged (NFR-R.7), and buttons are disabled while a request runs.

B) An app limit, for example 30 AI requests per hour, after which requests are refused with a message.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6 (Quality: weather metric NFR-Q.2)
NFR-Q.2 requires 0 weather-contradicting outfits over 20 scenarios. U3 produces the first real outfits. How is it measured?

A) **(Recommended)** Two parts:
1. **Automated**: 20 weather scenarios (hot, cold, rain, light-layer-only, each with and without suitable items), run against the validator with crafted outfits. These are in CI and must all pass.
2. **Live**: the same 20 weather situations run once each with the real AI. Any outfit that was saved and broke a weather rule counts as a failure, and the target is 0. Requests refused by the validator count separately; they are safe, not contradictions.

Recorded in Build and Test without prompt or response text.

B) Only the automated part.

C) Only the live part.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7 (Quality: AI-judged acceptance criteria)
Some acceptance criteria depend on what the AI writes or chooses. Code can't check them:
- US-3.2: the explanation refers to the day's plans;
- US-3.6: it explains reusing the only rain jacket;
- US-4.2: shoes suit a garden;
- US-4.3: it chooses the more formal level and says why;
- US-5.5: at Sagrada Família, shoulders and knees are covered, with an explanation;
- US-8.2: the explanation says whether the outfit still meets the dress code.

How are they tested?

A) **(Recommended)** One live scenario per criterion (about 8), run manually before Checkpoint 3. A teammate judges each as pass or fail against the criterion's wording. A failure leads to a prompt fix and a re-run, **at most twice**, and then the real result is reported. It doesn't block the checkpoint. The record is pass or fail and a one-line note, never prompt or response text.

B) Each scenario run 3 times; it passes if at least 2 of the 3 runs pass.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 8 (Privacy: venue names sent to OpenStreetMap)
U3 is the first unit to send venue names, with the city, to OpenStreetMap's Nominatim service. The privacy notice lists only what goes to OpenAI, and city names already go to Open-Meteo without a mention. How should this be disclosed?

A) **(Recommended)** In the setup documentation, add an "External services" section saying:
- city names go to Open-Meteo;
- venue names and cities go to OpenStreetMap Nominatim;
- forecasts are requested by coordinates.

The privacy notice isn't changed, so no one has to accept it again.

B) Also add a line to the privacy notice and raise its version, so the notice must be accepted again (BR-N4). This changes U1 content, so it needs team review.

C) Other (please describe after [Answer]: tag below)

[Answer]: B

## Question 9 (Tech stack: Windows timezone data)
The timezone proposal uses Python's `zoneinfo`, which needs timezone data. macOS and Linux (including Codespaces) have it; Windows doesn't. `tzdata` (version 2026.6) is already in `uv.lock`, but only through development tools (`pip-audit`, `cyclonedx-bom`), so the running app doesn't have it.

A) **(Recommended)** Add `tzdata` as a runtime dependency **only on Windows** (`sys_platform == "win32"`). It stays pinned in `uv.lock` and is covered by `pip-audit` and the SBOM (NFR-S.7). It is added together with the timezone change, after the cross-unit review.

B) Add `tzdata` for every platform. The app then always has timezone data, but on macOS and Linux the system data is still used first.

C) Don't support Windows for timezones: document that the setting needs macOS, Linux or Codespaces.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10 (Timezone: until the cross-unit change exists)
The timezone change waits for the U1, U2 and U4 reviews. Until then, U3 would use UTC dates in Codespaces, and US-3.3 and journey J2 would fail in the evening. Python reads the standard `TZ` environment variable when the server starts, so a temporary measure needs no code change.

A) **(Recommended)** Until the change is merged:
- the setup documentation says to start the server in Codespaces with `TZ=America/New_York` (or the user's own zone);
- Checkpoint 3 browser checks record which timezone was used;
- U3 adds no workaround in its code.

B) No temporary measure. Run the Checkpoint 3 checks before 7 pm Ithaca time.

C) Other (please describe after [Answer]: tag below)

[Answer]: A
