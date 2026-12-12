# Code Generation Plan: U2 Closet, Profile & Gaps

**Stage**: CONSTRUCTION - Code Generation (U2), Part 1 Planning
**This plan is the single source of truth for U2 Code Generation.** Part 2 runs these steps in order and checks each box as soon as the step is done. Nothing outside this plan is generated.

---

## 1. Unit Context

| Item | Value |
| --- | --- |
| Workspace root | The repository root (developed on May Wu's Mac) |
| Code location | `src/closetcast/`, `tests/` and `scripts/`, following U1's layered structure. **Never** inside `aidlc-docs/` |
| Documentation | Summaries in `aidlc-docs/construction/u2-closet-profile-gaps/code/` |
| Design inputs | U2 functional design, NFR requirements and NFR design (all approved 2026-12-12) |
| Depends on | U1 (complete, Checkpoint 1 met) |
| Provides to U3 and U4 | `search_closet`, `get_style_profile`, ProfileService, GapService, rating component, to-buy card, `PlanUsage` and `PlanNeedsSource` contracts |
| Tables owned | `closet_items`, `item_changes`, `upload_batches`, `photo_uploads`, `style_profile`, `ratings`, `worn_entries` |
| New dependencies | None |
| Migrations | None. New tables are created at startup, and no U1 table changes |
| Out of scope | Outfit recommendations, "I wore this" button and plan pages (U3); trips and packing (U4) |

### Stories

- [x] **US-1.1** Upload a batch of photos: Steps 2, 5, 6, 9, 10, 12, 13, 14
- [x] **US-1.2** See tagging progress and retry: Steps 5, 6, 7, 9, 10, 12, 13, 14
- [x] **US-1.3** Review and edit AI tags: Steps 2, 3, 4, 5, 6, 7, 9, 10, 12, 13, 14
- [x] **US-1.4** Add an item manually: Steps 2, 5, 6, 9, 10, 12, 13, 14
- [x] **US-1.5** Browse and filter: Steps 3, 4, 5, 6, 9, 10, 12, 13, 14
- [x] **US-1.6** Delete an item: Steps 5, 6, 9, 10, 12, 13, 14. "Removed from closet" inside plans is shown by U3 and U4
- [x] **US-2.1** Style profile: Steps 2, 5, 6, 9, 10, 12, 13, 14. Temperatures in recommendations are shown by U3 and U4
- [x] **US-2.2** Rate an outfit: Steps 2, 5, 6, 9, 10, 12, 13, 14. The component is placed next to real outfits by U3 and U4
- [x] **US-2.3** Recommendations respect ratings: Steps 3, 4, 8, 10. The final check on outfits is done by U3
- [x] **US-7.1** "To buy" next to an outfit: Steps 3, 4, 8, 9, 10, 13, 14. Placed next to real outfits by U3 and U4
- [x] **US-7.2** Prioritized buying list: Steps 3, 4, 8, 9, 10, 12, 13, 14

### Branches and commits
- Code is written on branches, not on `main`. Approving this plan allows **local** branches and commits. Pushing and opening pull requests is asked separately.
- `u2-ai-address`: only the shared `OPENAI_BASE_URL` change (Step 1), for its own small pull request reviewed by all three members.
- `u2-closet-profile-gaps`: everything else, built on top of that branch.
- `.env`, `data/` and test photos are never committed.

---

## 2. Steps

### Shared change

- [x] **Step 1: AI address setting** (U2-S2 to U2-S5)
  - Branch `u2-ai-address`. Update `config.py` (strict parser, `openai` or `local`), `agent/llm.py` (always pass the address; placeholder key and no redirects for local), the startup log, `.env.example` and the README.
  - Tests: accepted and look-alike addresses; the key never reaches a local address; OpenAI behavior unchanged; property test for the parser.
  - Run the quality gate and commit. Then create `u2-closet-profile-gaps` from it and commit the pending U2 design documents there.

### Domain (pure rules)

- [x] **Step 2: Models and error codes** (US-1.1, 1.3, 1.4, 2.1, 2.2)
  - Add the U2 enumerations, models and optional `ClosetItem` fields to `domain/models.py`, and `ITEM_NOT_FOUND` and `PHOTO_NOT_FOUND` to `domain/errors.py`.
- [x] **Step 3: Business rules** (US-1.3, 1.5, 2.3, 7.1, 7.2)
  - `domain/closet.py` (normalize, describe, filter), `domain/preferences.py` (pair scores, ranking), `domain/gaps.py` (detect, merge, order, text), `domain/tagging_accuracy.py`.
- [x] **Step 4: Domain tests** (US-1.3, 1.5, 2.3, 7.1, 7.2)
  - Example tests, including the worked examples in the functional design.
  - `tests/strategies/closet.py` and property tests for every domain property in business-logic-model section 7.

### Storage

- [x] **Step 5: Tables and repositories** (US-1.1 to 1.6, 2.1, 2.2)
  - Add tables to `db/tables.py`; create `db/closet.py` and `db/photos.py`; extend `db/profile.py`. One transaction per change, compare-and-set status changes, paging in the database.
- [x] **Step 6: Storage tests** (US-1.1 to 1.6, 2.1, 2.2)
  - Example tests, round trips, idempotence, and stateful tests for photo states and for the closet with its change log.

### AI, tools and services

- [x] **Step 7: Photo tagging** (US-1.2, 1.3)
  - `tools/tagging.py` with its prompt in `agent/prompts/`, and `services/tagging.py` (job handler with one second try). Tests with the fake AI: clothing, not clothing, unusable once and twice, outage, rejected key, repeated job.
- [x] **Step 8: Search, profile tool and gaps** (US-2.3, 7.1, 7.2)
  - `tools/closet_search.py`, `tools/style_profile.py`, `tools/search_links.py`, `services/gaps.py`, and the `PlanUsage` and `PlanNeedsSource` contracts with sample plans in `tests/fakes/plans.py`. Tests and properties for each.
- [x] **Step 9: Services and wiring** (US-1.1 to 1.6, 2.1, 2.2, 7.1, 7.2)
  - `services/closet.py`, `services/profile.py`, `services/closet_cleanup.py`; additions to `container.py`, `main.py` and `services/context_builder.py`; upload body limit; `tag_photo` handler and agent tools registered.
- [x] **Step 10: Service tests** (all U2 stories)
  - Upload rules, one-time code, partial rejection, outages, city lookup outcomes, deletes with and without plans, startup cleanup and its safety limits, crash recovery.
- [x] **Step 11: Business logic and storage summaries**
  - `code/business-logic-summary.md`, `code/repository-layer-summary.md`.

### API and pages

- [x] **Step 12: JSON routes and tests** (US-1.1 to 1.6, 2.1, 2.2, 7.2)
  - `api/routes/closet.py`, `profile.py`, `ratings.py`, `gaps.py`. Tests for success, each error code, Origin check, body limit, privacy notice and photo headers.
- [x] **Step 13: Pages** (US-1.1 to 1.6, 2.1, 2.2, 7.1, 7.2)
  - `web/routes/` and templates for the closet, item form, delete confirmation, profile and gaps; photo tiles, item card, rating component and to-buy card; the home page prompt; CSS and JavaScript only in static files. Every control has a label and a stable `data-testid`.
- [x] **Step 14: Page tests** (US-1.1 to 1.6, 2.1, 2.2, 7.1, 7.2)
  - Full flows with the fake AI, forms without JavaScript, paging with filters, escaping of user text, the HTML accessibility check on every page and state, and the 1-second test with 500 items.
- [x] **Step 15: API and frontend summaries**
  - `code/api-layer-summary.md`, `code/frontend-summary.md`.

### Accuracy check, documentation and verification

- [x] **Step 16: Tagging accuracy script** (NFR-Q.1)
  - `scripts/evaluate_tagging.py`, a label file with headers only, and instructions. Add the photo folder to `.gitignore` first.
- [x] **Step 17: Documentation**
  - README: U2 features, Ollama setup, accuracy check, and the gap finder no longer listed as an AI feature. `code/README.md`: story and property map. Remove the last `GAP_DETAILS` mentions.
- [x] **Step 18: Quality gate**
  - ruff, format, `mypy --strict`, all tests with the `ci` profile, coverage limits and `pip-audit`. Fix anything that fails and record the results.
- [x] **Step 19: Try it for real** (Checkpoint 2)
  - Start the app with a temporary data folder. Save a profile and tag a few clothing photos with the OpenAI key (a few cents), then check the pages in a browser. May Wu provides 3 to 5 clothing photos without people in them.
  - Done so far (2026-12-12): two generated drawings were tagged correctly by the OpenAI model through the accuracy script. Six real photos were tagged in the running app (`code/live-tryout-results.md`). The browser check is still open.
  - Record the results without photos or keys. If no photos are available, this step stays unchecked and the completion message says so.
  - **Accepted by Katherine Yang, 2026-12-12T21:57:11Z** (`code/browser-check-results.md`). Browser checks A-J, K1, L and the restart check passed; the read-only backend check passed; all six AI taggings were judged correct. **K2, K3 (gaps page with plans) and M (rating update without a reload) are deferred to U3/U4 and are not passed**, because no U2 page can save plans or show the rating form. This step's acceptance is not the approval of the U2 Code Generation stage.

### Change requests

- [x] **Step 20: App-style design** (requested by May Wu, 2026-12-12)
  - Restyle every page after the pictures provided: phone-like frame, tab bar, cards, chips and cut-out photos. Same features, routes and checks; no new dependency. On its own branch, `u2-app-design`, because it changes the page frame shared by all units.
- [x] **Step 21: Responsive web layout** (requested by May Wu, 2026-12-12)
  - Replace the phone frame with a normal responsive page that uses the laptop's full width, in the same style. Matches the approved scope (web app, no mobile app).

**Not part of this plan's completion:** the full 60-photo accuracy run. It needs the labeled photos and is recorded in Build and Test (U2-Q1).

---

## 3. Extension Compliance Planned

| Rule | Where |
| --- | --- |
| PBT-01 | Every property in the functional design and NFR design is mapped to Steps 1, 4, 6, 7, 8, 10 and 14, and listed in Step 17 |
| PBT-02, 03, 04, 05 | Round trips (4, 6, 8), invariants (1, 4, 8, 10, 14), idempotence (4, 6, 10), oracles (4) |
| PBT-06 | Photo states and closet change log (6), with crashes (10) |
| PBT-07, 08, 09 | Shared generators (4); U1's Hypothesis profiles |
| PBT-10 | Example tests beside every property test |
| SECURITY-03, 05, 09, 11, 13, 15 | Steps 1, 5, 7, 8, 9, 10, 12 |
| SECURITY-04, 08 | U1 middleware, tested on U2 routes (12, 14) |
| SECURITY-10 | No new dependency; `pip-audit` (18) |
| SECURITY-12 | Key never sent to a local address or logged (1) |
| SECURITY-01, 14 | Unchanged from U1 |
| SECURITY-02, 06, 07 | N/A |

## 4. Scope
19 steps plus change requests, 11 stories. If time runs short, the order for cutting follows `unit-of-work.md`; the closet (EPIC-1) and the profile are on the critical path and are never cut.
