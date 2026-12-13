# Code Generation Plan: U3 Daily, Occasion & Refine

**Stage**: CONSTRUCTION - Code Generation (U3), Part 1 Planning
**This plan is the single source of truth for U3 Code Generation.** Part 2 runs these steps in order and checks each box as soon as the step is done. Nothing outside this plan is generated.

---

## 1. Unit Context

| Item | Value |
| --- | --- |
| Workspace root | The repository root (GitHub Codespaces, Katherine Yang) |
| Code location | `src/closetcast/`, `tests/`, following U1's layered structure. **Never** inside `aidlc-docs/` |
| Documentation | Summaries in `aidlc-docs/construction/u3-daily-occasion-refine/code/` |
| Design inputs | U3 functional design (approved 2026-12-12T23:42:09Z), NFR requirements (approved 2026-12-12T23:53:08Z), NFR design (approved 2026-12-12T23:59:27Z) |
| Depends on | U1 (complete) and U2 (complete); their interfaces are used unchanged |
| Provides to U4 | `lookup_place`, place types and norms, `get_dress_code_guidance`, `check_composition`, `formality_issues`, `recently_worn`, `RefinementService` structure, `PlanRepository` patterns, the shared Nominatim limiter |
| Tables owned | `daily_plans`, `occasion_plans`, `plan_items`, `plan_needs` |
| New dependencies | None |
| Migrations | None. New tables are created at startup; no U1 or U2 table changes |
| Out of scope | Trips, packing and trip refinement (U4); **the timezone change** (separate cross-unit PR after the U1, U2 and U4 reviews, U3-X2); delete for occasion plans; anything not in the approved design |

### Stories

- [x] **US-3.1** Get today's outfit: Steps 2, 3, 7, 9, 10, 12, 14, 15, 16, 21
- [x] **US-3.2** Tailor the outfit to my plans: Steps 9, 10, 12, 14, 15, 16, 21
- [x] **US-3.3** Plan tomorrow the night before: Steps 7, 10, 12, 14, 15, 16, 21
- [x] **US-3.4** Regenerate a saved daily outfit: Steps 3, 10, 12, 14, 15, 16, 21
- [x] **US-3.5** Outfit for a different city: Steps 10, 12, 14, 15, 16, 21
- [x] **US-3.6** Log what I wore and get variety: Steps 2, 3, 10, 12, 14, 15, 16, 21
- [x] **US-4.1** Understand an event's dress code: Steps 4, 6, 10, 12, 14, 15, 16, 21
- [x] **US-4.2** Get an outfit for the event: Steps 2, 3, 4, 10, 12, 14, 15, 16, 21
- [x] **US-4.3** Guidance for an unusual event type: Steps 1, 9, 10, 12, 15, 21
- [x] **US-4.4** Revisit saved occasion plans: Steps 7, 8, 10, 14, 15, 16, 21
- [x] **US-5.5** Dress norms for places: Steps 2, 4, 5, 10, 12, 15, 21. Full trip-day acceptance is verified with U4 (Checkpoint 4)
- [x] **US-8.2** Refine an occasion plan or daily outfit: Steps 3, 9, 10, 12, 14, 15, 16, 21
- Related: US-2.3 final check on outfits (Steps 3, 12); US-1.6 "removed from closet" in plans (Steps 15, 16); US-2.2 and US-7.1 components on outfit cards (Steps 15, 16)

### Branches, commits and reviews

- Approving this plan allows **local** branches and commits. Pushing and opening pull requests is asked separately each time.
- **`u3-shared-contracts`** (from `main`): only the additive shared-contract changes of Step 1. It is a small pull request that needs review by **all three members** (May Wu, Emma Dai, Katherine Yang).
- **`u3-daily-occasion-refine`**: everything else. The approved U3 design documents and AI-DLC records are committed here first, then `u3-shared-contracts` is merged in.
- The changes to `container.py` and `main.py` (Step 11) are shared files too. They are listed in the same review checklist, and the U3 pull request also needs all three reviewers.
- **The timezone change is not in this plan.** It gets its own branch and PR only after the U1, U2 and U4 reviews (`timezone-proposal.md`).
- `.env`, `data/`, keys and test photos are never committed. Tests contain no personal data.

---

## 2. Steps

### Shared change

- [x] **Step 1: Shared contracts** (U3-S7; FD domain-entities; NFR design logical-components 2a)
  - On branch `u3-shared-contracts`, all additive:
    - the U3 models and `U3PlanningContext` in `domain/models.py`;
    - the four U3 tables in `db/tables.py`;
    - privacy notice v2: an optional `other_services` field on `PrivacyNotice`, the OpenStreetMap line in `domain/privacy.py` and `privacy_notice.html`, and the version raised to 2.
  - Tests:
    - JSON round-trip properties for the new models;
    - the tables are created at startup;
    - a user who accepted v1 must accept v2 before the next AI action;
    - the notice page lists the new line;
    - existing U1 and U2 tests unchanged and passing.
  - Write `aidlc-docs/construction/u3-daily-occasion-refine/code/shared-contract-review.md`: every shared file and change, with three **unticked** sign-off boxes.
  - Run the quality gate and commit.
  - Then on `u3-daily-occasion-refine`: commit the approved U3 design documents and AI-DLC records, and merge `u3-shared-contracts`.

### Domain (pure rules)

- [x] **Step 2: Composition, variety, formality and place mapping** (US-3.1, 3.6, 4.2, 5.5; BR-CO, BR-VA, BR-FO, BR-PN2)
  - `domain/composition.py` (`check_composition`, `missing_categories`, `OutfitNeeds`), `domain/variety.py` (`recently_worn`), `domain/formality.py` (`formality_issues`), `domain/places.py` (`map_place_type`).
- [x] **Step 3: Outfit validators** (US-3.1, 3.4, 3.6, 4.2, 8.2, 2.3; BR-AV, BR-AL, BR-DP, BR-RG3, BR-RF3 to RF5, BR-DC5)
  - `domain/outfit_checks.py`: `daily_validator`, `occasion_validator(refine)`, exception matching, the alternative rule, the hard Regenerate rule, and the derived fields (`missing`, `below_dress_code`).
  - Tests for Steps 2 and 3:
    - example tests for all 13 worked examples;
    - `tests/strategies/u3.py`;
    - a Hypothesis test for every domain property in FD business-logic-model section 8.

### Knowledge and tools

- [x] **Step 4: Curated content** (US-4.1, 4.2, 5.5; BR-DC1 to DC6, BR-PN3; U3-R7, U3-M5)
  - `knowledge/dress_codes.json` (18 types; `jacket_allowed` as approved; Religious service and garden party wording), `knowledge/place_norms.json` (8 types, each ending "Check the venue's own rules."), `knowledge/loader.py` (strict models, startup check), `tools/dress_codes.py`.
  - Tests: every type resolves; bad files stop startup with a clear message; the wording rule.
- [x] **Step 5: Place lookup** (US-5.5; BR-PN1, PN5; U3-P6, U3-R6, U3-S5, U3-M4; NFR design section 6)
  - `tools/places.py`: normalized cache key, cache before limiter, one request with no retry, the expired-entry fallback, `PLACES_UNAVAILABLE`.
  - Hand-written Nominatim fixtures in `tests/fixtures/nominatim/`: Sagrada Família, a restaurant, a park, not found.
  - Tests with the mock transport and fake sleep, covering:
    - fresh hit (no wait);
    - limiter spacing;
    - timeout and stale fallback;
    - not found cached;
    - fixed host and encoded query.
  - One optional live test (`@pytest.mark.live`) confirms the real Sagrada Família tags. It is not run in CI.
- [x] **Step 6: Event parsing** (US-4.1; BR-EV1 to EV7)
  - `tools/parsing.py` and `agent/prompts/event.py` (`fast` model, no tools, delimited text, today's date, fixed guide list).
  - Tests with the fake LLM:
    - a full parse;
    - a missing date;
    - a past date;
    - an unknown guide type;
    - over 2,000 characters rejected before any AI call;
    - a parse failure still opening the form.

### Storage

- [x] **Step 7: PlanRepository** (US-3.3, 4.4, 1.6; BR-PL, BR-DL6; NFR design sections 4 and 5)
  - `db/plans.py`: JSON content with format version, `plan_items` and `plan_needs` index tables, one transaction per save, upsert by date keeping the ID, `UnreadablePlan`, `is_item_used`, `upcoming_needs`, occasion list order.
- [x] **Step 8: Storage tests** (US-3.3, 4.4)
  - Round trips; saving twice equals once; replace leaves only the new plan.
  - A stateful test for `PlanUsage`, and an oracle test for `upcoming_needs`.
  - An unreadable plan never crashes and lists still show its date and title.
  - List order; last save wins.

### AI, context and services

- [x] **Step 9: Prompts, use cases and context** (US-3.2, 4.3, 8.2; FD C5; U3-SC2, U3-M3, U3-M6)
  - `agent/prompts/daily.py`, `occasion.py`, `refine.py` with the four configs (`daily`, `occasion`, `refine_daily`, `refine_occasion`), all with **empty** `allowed_tools`.
  - `services/u3_context.py`: compact closet with U2's `ClosetItemSummary`, U3's worn flag, disliked pairs, guidance, place norms with the recommendation instruction, previous outfits, delimited user text.
  - Tests:
    - `AgentEngine.run` works with an empty tool set;
    - the context holds no photo references, dates, deleted items or coordinates;
    - user text is delimited;
    - the 25-per-category fallback works but is off.
- [x] **Step 10: Services** (all U3 stories; BR-DL, BR-RG, BR-WO, BR-OC, BR-RF; U3-R2 to R5; NFR design sections 1 and 8)
  - `services/daily.py`, `services/occasion.py`, `services/refinement.py`. Includes:
    - gates;
    - city override;
    - fresh weather on Regenerate, saved weather on refinement;
    - `GapService.find`;
    - one transaction;
    - `mark_worn` for today only;
    - the place-of-worship allowance only for matched venues;
    - the one log line per request.
- [x] **Step 11: Wiring** (NFR design logical-components 2a and 4)
  - `container.py`:
    - U3 services;
    - one Nominatim `MinIntervalLimiter(1.0)`;
    - the four use cases;
    - `get_dress_code_guidance` and `lookup_place` registered as tools;
    - `plans.add_usage` and `plans.add_needs`.
  - `main.py`: load curated content at startup; mount U3 routes; remove the `/today` and `/occasions` placeholders.
  - Add both files to `code/shared-contract-review.md`.
  - Done 2026-12-13: `container.py` (row B1) in Step 11; `main.py` (row B2) with Steps 14 and 15. Curated content is loaded when the container is built, before the job runner starts.
- [x] **Step 12: Service tests** (all U3 stories; U3-Q1 part 1, U3-Q2)
  - Full flows with the fake LLM, fixed clock and mock transport:
    - gates, `CITY_NOT_FOUND`, override not remembered;
    - Today/Tomorrow by date; a saved plan shown without an AI call;
    - Regenerate must differ (hard) with the hint, and the saved plan kept on failure;
    - refine rules: no must-differ rule, dress-code flag, weather hard, guidance absent;
    - worn today only; recently worn and disliked-pair exceptions shown;
    - `EVENT_INCOMPLETE`; curated and low-confidence guidance;
    - place matched, not found, unavailable and stale; allowance only when matched;
    - below dress code with a to-buy card; incomplete without shoes;
    - gaps saved with the plan, and `/gaps` (K2, K3) fed by U3's needs;
    - last save wins.
  - The **20 automated weather scenarios** (NFR-Q.2 part 1), **closet faithfulness** (NFR-Q.3), and the US-3.2 injection case.
- [x] **Step 13: Business logic and storage summaries**
  - `code/business-logic-summary.md`, `code/repository-layer-summary.md`.

### API and pages

- [x] **Step 14: JSON routes and tests** (US-3.1 to 3.6, 4.1, 4.2, 4.4, 8.2)
  - `api/routes/outfits.py`, `api/routes/occasions.py`.
  - Tests:
    - success and each error code;
    - Origin check;
    - 1 MB body limit;
    - privacy notice v2 required;
    - input limits;
    - no user text in error details.
- [x] **Step 15: Pages** (all U3 stories; FD frontend-components; U3-U1 to U4)
  - `web/routes/today.py`, `web/routes/occasions.py`; templates `today.html`, `occasions/list.html`, `occasions/review.html`, `occasions/plan.html` and partials.
  - Page elements:
    - weather strip; outfit card with U2's `rating_form` and `to_buy_card`;
    - exception reasons; incomplete and below-dress-code labels; "removed from closet";
    - "I wore this"; the guidance panel on the review page and plan page; the place-norms panel;
    - the Regenerate hint; refine form; disabled buttons with an `aria-live` status.
  - No inline scripts or styles; stable `data-testid`s.
- [x] **Step 16: Page tests** (all U3 stories; U3-P4, U3-U1, U3-U4)
  - Journeys J1, J2 and J4 with the fake AI.
  - Forms without JavaScript; escaping of user text.
  - The HTML accessibility check on every page and state.
  - The 1-second timing test with 500 items and 200 plans.
  - Page-level tests for K2, K3 and M. **These don't replace the browser checks.**
- [x] **Step 17: API and frontend summaries**
  - `code/api-layer-summary.md`, `code/frontend-summary.md`.

### Live modules, documentation and verification

- [x] **Step 18: Live test modules** (U3-P1, U3-Q1 part 2, U3-Q3; NFR design section 9)
  - `tests/live/test_u3_timing.py` and `tests/live/test_u3_scenarios.py`, with a synthetic closet and profile fixture, fixed weather and the recorded Nominatim response through `Overrides.http_transport`, and the real OpenAI client.
  - They print medians, token counts, item IDs and rule results, never prompt or response text.
  - Written and checked to be skipped without `RUN_LIVE_TESTS=1`; **not run in this step**.
- [x] **Step 19: Documentation**
  - README:
    - U3 features;
    - an "External services" section (Open-Meteo, OpenStreetMap Nominatim);
    - the interim Codespaces instruction to start with `TZ=America/New_York` (U3-X4);
    - how to run the live modules.
  - `code/README.md`: story, rule and property map.
- [x] **Step 20: Quality gate**
  - ruff, format check, `mypy --strict`, all tests with the `ci` profile, coverage limits and `pip-audit`. Fix anything that fails, and record the results.
  - Result (2026-12-13T03:29:38Z, commit 81fab69 on `u3-daily-occasion-refine`): ruff clean; format check 246 files clean; `mypy --strict` clean (244 files); `HYPOTHESIS_PROFILE=ci pytest --cov` 920 passed, 9 live tests deselected, total coverage 97.36% (limit 60%); `domain/*` 99% and `tools/*` 96% (limit 80%); `pip-audit --strict` no known vulnerabilities (97 packages). Nothing needed fixing.
- [x] **Step 21: Try it for real** (Checkpoint 3)
  - Live runs with the OpenAI key from `.env`: timing (5 runs per request type), the 20 weather scenarios and about 8 AI-judged scenarios. **Before running, the expected number of AI calls is shown and Katherine Yang's go-ahead is asked**, because it costs credits.
  - Browser checks by Katherine Yang, with the port **Private**:
    - journeys J1, J2 and J4;
    - the carried-over **K2, K3 and M**;
    - privacy notice v2.
  - Records:
    - the timezone used is recorded;
    - results go into `code/browser-check-results.md` and `code/live-results.md` without keys, prompts, responses or photos;
    - checks that can't be run stay unchecked, and nothing is marked passed without Katherine's confirmation.
  - Done 2026-12-13: browser checks J1, J2 (including next morning), J4, K2, K3, M and privacy notice v2 passed, confirmed by Katherine Yang (`code/browser-check-results.md`, 5 OpenAI requests); live runs met U3-P1 and U3-Q1 part 2, and Emma Dai judged all 8 U3-Q3 scenarios as passing (`code/live-results.md`, 50 OpenAI requests, about $0.25). Timezone: America/New_York.

---

## 3. Extension Compliance Planned

| Rule | Where |
| --- | --- |
| PBT-01 | Every property in FD business-logic-model section 8 is mapped to Steps 1, 3, 4, 5, 8, 9 and 12, and listed in Step 19 |
| PBT-02, 03, 04, 05 | Round trips (1, 8), invariants (3, 4, 5, 9), idempotence (3, 8), oracles (3, 8) |
| PBT-06 | `PlanUsage` stateful test (8) |
| PBT-07, 08, 09 | `tests/strategies/u3.py` (3); U1's Hypothesis profiles |
| PBT-10 | Example tests beside every property test |
| SECURITY-03 | Log line without user text (10, 12) |
| SECURITY-05, 08 | Request limits, Origin and body limit tested on U3 routes (14, 16) |
| SECURITY-09, 13, 15 | Strict models, fail closed, unreadable plans, single transaction (3, 7, 8, 10, 12) |
| SECURITY-10 | No new dependency; `pip-audit` (20) |
| SECURITY-11 | Fixed Nominatim host, encoded query, notice v2 gating (1, 5, 14) |
| SECURITY-12 | No keys or personal data in fixtures or records (5, 18, 21) |
| SECURITY-01, 04, 14 | Unchanged from U1; headers tested on U3 pages (16) |
| SECURITY-02, 06, 07 | N/A |

## 4. Scope

21 steps, 12 stories. If time runs short, follow the cut order in `unit-of-work.md`. The daily outfit (J1, J2) and the occasion flow (J4) are on the Checkpoint 3 path and are not cut.
