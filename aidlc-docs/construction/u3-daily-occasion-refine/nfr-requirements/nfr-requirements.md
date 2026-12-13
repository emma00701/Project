# NFR Requirements: U3 Daily, Occasion & Refine

**Stage**: CONSTRUCTION - NFR Requirements (U3)
**Decisions applied**:
- U3 NFR plan Q1 to Q10: all A, except Q8 = B;
- assumptions 1 to 5;
- the approved U3 functional design;
- the timezone proposal.

**Builds on**: `requirements.md` section 5 and the U1 and U2 NFR requirements, which apply unchanged unless stated.

IDs are referenced by tests and by Build and Test.

---

## 1. Scale

| ID | Requirement |
| --- | --- |
| U3-SC1 | One local user, up to 500 closet items (U1). Plans are kept without a limit; hundreds of daily and occasion plans stay small in SQLite (assumption 2) |
| U3-SC2 | Each request sends the **whole closet in a compact form** to the AI (Q3): every non-deleted item with only ID, category, description, colors, pattern, formality, warmth, rain suitability and seasons, plus flags for "recently worn", "in a disliked pair" and "avoided color". There is no item limit. Live runs record input and output token counts |
| U3-SC3 | Fallback if U3-P1's target is missed (Q2, Q3): send the 25 best-ranked items per category (U2 ranking; at most 150 items). Validation always uses the whole closet |

## 2. Performance

| ID | Requirement | Verified by |
| --- | --- | --- |
| U3-P1 | **Targets, measured, not enforced** (Q1), as the median of 5 live runs recorded with the model name and token counts in Build and Test: daily outfit **15 s** or less (NFR-P.1); occasion plan **20 s** or less; refinement **15 s** or less; event parsing **5 s** or less | Live measurement |
| U3-P2 | **Daily target missed** (Q2): apply U3-SC3, then a shorter prompt, measuring after each. If it is still above 15 s, report the real median. It does not block Checkpoint 3 | Build and Test record |
| U3-P3 | U3 uses no agent tools, so each request is one AI turn, plus at most one validation retry (FD C5). Within U1's 60 s deadline (U1-P1) | Unit test: the use case configs have empty `allowed_tools` |
| U3-P4 | Pages without AI respond in **1 s** or less with 500 items and 200 saved plans: `/today` with a saved plan, `/occasions`, `/occasions/{id}` and the review page (U1-P3) | Automated timing tests |
| U3-P5 | `check_composition`, the validators, `recently_worn`, `formality_issues` and `map_place_type` take **50 ms** or less together for one outfit with 500 items | Automated timing test |
| U3-P6 | Place lookups use U1's limiter (at most 1 Nominatim request per second), 10 s timeout and 30-day cache. The cache key is the trimmed, lower-cased "venue, city" (assumption 5) | Unit tests with a fake clock |

## 3. Reliability

| ID | Requirement |
| --- | --- |
| U3-R1 | U1's timeouts, retries and deadline apply without change (U1-R1 to R5, U1-P1) |
| U3-R2 | A plan and its gaps are saved in **one database transaction**. Replacing a plan for the same date or ID is atomic, so no half-saved plan ever exists (BR-PL1) |
| U3-R3 | **Concurrent requests for the same plan** (Q4): no server lock. Each save is atomic, and the last to finish wins. Pages disable their AI buttons while a request runs |
| U3-R4 | If the AI succeeds but saving fails, the request fails with `INTERNAL_ERROR` and the saved plan is unchanged (assumption 4) |
| U3-R5 | Degradation: with no key, an AI outage or quota errors, saved daily and occasion plans still open, and "I wore this" and ratings still work. AI actions return U1's codes and keep the saved plan (NFR-R.3, BR-RG5, BR-RF6) |
| U3-R6 | Nominatim failure or no result gives generic, labeled place guidance; the plan goes ahead (NFR-R.4, BR-PN5) |
| U3-R7 | A broken `knowledge/dress_codes.json` or `knowledge/place_norms.json` stops startup with a clear message (BR-DC1) |

## 4. Security and Privacy

| ID | Requirement | Rule |
| --- | --- | --- |
| U3-S1 | Every U3 POST route uses U1's Origin check and the 1 MB body limit. AI routes call `ensure_ai_allowed` first | SECURITY-05, -08 |
| U3-S2 | Input limits: plans text 1,000 characters; event description and feedback 2,000; city, venue, title and dress-code text 100 (BR-EV5) | SECURITY-05 |
| U3-S3 | User text reaches the AI only as delimited user data (FR-9.4). Every AI output is parsed by a strict model and validated before saving | SECURITY-13, -15 |
| U3-S4 | Logs: use case, outcome, error code, latency, token counts, retry flag and item counts only. Never plans text, event text, parsed event fields, venue, feedback, explanations or prompts (BR-AV7, assumption 1) | SECURITY-03 |
| U3-S5 | The venue and city reach Nominatim only as URL-encoded query parameters to the fixed host, with U1's `User-Agent` (U1-S11) | SECURITY-11 |
| U3-S6 | **AI request limits** (Q5): no app limit. The OpenAI spending limit in the dashboard is the budget control (D21); token counts are logged (NFR-R.7); buttons are disabled while a request runs | SECURITY-11 (accepted risk for a single local user) |
| U3-S7 | **Disclosure of external services** (Q8 = B): (a) the setup documentation gets an "External services" section: city names to Open-Meteo for geocoding, coordinates for forecasts, and venue names with their city to OpenStreetMap Nominatim; (b) the privacy notice gains a line: "Venue names you enter for events, with their city, are looked up on OpenStreetMap (Nominatim)." The notice version goes from 1 to 2, so it must be accepted again before the next AI action (BR-N4). This is a U1 change and needs **team review** (see `tech-stack-decisions.md` section 3). Venue lookups ship only together with the new notice version | Privacy, SECURITY-11 |
| U3-S8 | No secrets, keys or personal data in tests, fixtures or recorded Nominatim responses. Recorded responses contain only public place data | SECURITY-12 |

## 5. Quality of Results

| ID | Requirement |
| --- | --- |
| U3-Q1 | **NFR-Q.2, weather** (Q6): (1) **automated**: 20 weather scenarios (hot, cold, rain, light-layer-only, each with and without suitable items) run against the validator with crafted outfits. They are in CI and must all pass. (2) **live**: the same 20 situations run once each with the real AI. Target: 0 saved outfits that break a weather rule. Requests refused by the validator are counted separately and are not contradictions. Recorded in Build and Test without prompt or response text |
| U3-Q2 | **NFR-Q.3, closet faithfulness**: automated tests show that every saved outfit contains only owned IDs and that to-buy items appear only as gap suggestions. Includes the US-3.2 injection case with the fake LLM |
| U3-Q3 | **AI-judged acceptance criteria** (Q7): one live scenario each for US-3.2, US-3.6 (rain jacket), US-4.2 (garden shoes), US-4.3 (more formal, and why), US-5.5 (Sagrada Família, via an occasion at that venue), US-8.2 (tie; casual Friday) and US-2.3 (disliked pair). Run manually before Checkpoint 3 and judged pass or fail by a teammate against the criterion's wording. A failure leads to a prompt fix and a re-run, **at most twice**; then the real result is reported. Does not block the checkpoint. The record is pass or fail and a one-line note, never prompt or response text |
| U3-Q4 | Live tests follow U1-M4: `@pytest.mark.live`, `RUN_LIVE_TESTS=1`, never in CI, and the key only from `.env` |

## 6. Cross-Unit Requirement: User Timezone

| ID | Requirement |
| --- | --- |
| U3-X1 | Date-sensitive features use the **user's intended timezone**: optional `CLOSETCAST_TIMEZONE` (IANA name, checked at startup), falling back to the computer's timezone. When the result is UTC and the setting is unset, the startup log warns and `/today` shows a note. "Today" is computed DST-safely with `zoneinfo`. Details: `timezone-proposal.md` |
| U3-X2 | **Not implemented until the U1, U2 and U4 reviews are complete** (May Wu, Emma Dai, Katherine Yang sign-offs). U3 code adds no timezone workaround of its own |
| U3-X3 | **Windows timezone data** (Q9 = A): `tzdata` becomes a runtime dependency only on Windows (`sys_platform == "win32"`), pinned in `uv.lock` (version 2026.6 is already locked through development tools) and covered by `pip-audit` and the SBOM. It is added together with U3-X1, after the review |
| U3-X4 | **Until U3-X1 is merged** (Q10 = A): the setup documentation says to start the server in Codespaces with `TZ=America/New_York` (or the user's own zone), which Python reads at startup. Checkpoint 3 browser checks record the timezone used. US-3.3 and J2 are checked under it |

## 7. Maintainability and Testing

| ID | Requirement |
| --- | --- |
| U3-M1 | U1's quality gate and coverage thresholds apply. All non-live U3 tests run with the fake LLM and mocked HTTP, with no key or network |
| U3-M2 | Every property in the U3 functional design (business-logic-model section 8) has a Hypothesis test, with generators in `tests/strategies/` extending U1 and U2's |
| U3-M3 | A test shows `AgentEngine.run` works with an empty `allowed_tools` set: no tool declarations are sent, and the output is validated as usual (FD C5) |
| U3-M4 | Nominatim mapping is tested with recorded responses, including Sagrada Família (to confirm the tags BR-PN2 relies on), a restaurant, a park and "not found" |
| U3-M5 | Curated content (18 guide types, 8 place norms) has tests: every type resolves; every place recommendation ends with "Check the venue's own rules."; the file is checked at startup |
| U3-M6 | Prompts live in `agent/prompts/` (`daily`, `occasion`, `refine`, event parsing) and are covered by tests of what goes into the context (delimiting, no photo references, compact closet fields) |

## 8. Usability and Accessibility

| ID | Requirement |
| --- | --- |
| U3-U1 | WCAG 2.1 AA. U1's HTML check helper runs on every U3 page and state: form, saved plan, incomplete, below dress code, low confidence, generic place guidance, errors, empty lists |
| U3-U2 | While an AI request runs, the button is disabled and "Choosing your outfit…" is announced in an `aria-live` region (assumption 3) |
| U3-U3 | Every label (typical weather, low confidence, incomplete, below dress code, generic guidance, removed from closet) is text, not only color or icon |
| U3-U4 | Every flow works without JavaScript except the in-place rating update (U2), where a full page reload shows the same result |
| U3-U5 | Temperatures in the profile's unit (NFR-U.4); times shown in the effective timezone once U3-X1 exists |

## 9. Carried-Over Checks

| Check | Requirement |
| --- | --- |
| K2, K3, M (from U2) | Verified in a real browser during U3's verification, once plans are saved and rating forms appear. Not passed until then |

---

## 10. Extension Compliance

### Security Baseline

| Rule | Status | Notes |
| --- | --- | --- |
| SECURITY-01 | Compliant | U1-S17. HTTPS to OpenAI, Open-Meteo and Nominatim |
| SECURITY-02, -06, -07 | N/A | No network intermediaries, cloud permissions or network configuration |
| SECURITY-03 | Compliant | U3-S4 |
| SECURITY-04 | Compliant | U1 headers apply to every U3 page |
| SECURITY-05 | Compliant | U3-S1, U3-S2 |
| SECURITY-08 | Compliant / partly N/A | U1 Origin and Host checks; no user accounts |
| SECURITY-09 | Compliant | Existing error catalog; no new codes |
| SECURITY-10 | Compliant | No new runtime dependency for U3 itself; `tzdata` (Windows only, U3-X3) is pinned and audited when added |
| SECURITY-11 | Compliant | Misuse cases in the functional design; U3-S5, U3-S6 (accepted risk), U3-S7 |
| SECURITY-12 | N/A (except credentials) | U3-S8; key only from `.env` |
| SECURITY-13 | Compliant | U3-S3; curated content checked at startup (U3-R7) |
| SECURITY-14 | Partly N/A | U1 log retention; no alerting for a local app |
| SECURITY-15 | Compliant | U3-R2, U3-R4, U3-R5 |

### Property-Based Testing

| Rule | Status | Notes |
| --- | --- | --- |
| PBT-09 | Compliant | Hypothesis, chosen in U1 |
| PBT-08 | Compliant (planned) | U1 profiles and seeds reused |
| PBT-01 | Compliant | Properties in the functional design; U3-M2 |
| PBT-02 to PBT-07, PBT-10 | N/A at this stage | Tests are written in Code Generation |
