# U2 Closet, Profile & Gaps: Code Index

**Unit**: U2 Closet, Profile & Gaps
**Owner**: May Wu
**Plan**: [`u2-closet-profile-gaps-code-generation-plan.md`](../../plans/u2-closet-profile-gaps-code-generation-plan.md)
**Created**: 2026-12-12

Application code is in `src/closetcast/`, the accuracy script is in `scripts/` and tests are in `tests/` at the repository root. This folder holds Markdown summaries only.

## 1. Code Summaries

| Summary | Covers |
|---|---|
| [business-logic-summary.md](business-logic-summary.md) | Rules, tagging, agent tools, services (Steps 2-4, 7-10) |
| [repository-layer-summary.md](repository-layer-summary.md) | Tables, repositories, photo files (Steps 5-6) |
| [api-layer-summary.md](api-layer-summary.md) | JSON routes, AI address, wiring, **what U3 and U4 use** (Steps 1, 9, 12) |
| [frontend-summary.md](frontend-summary.md) | Pages, shared template parts, page behavior (Steps 13-14) |
| [live-tryout-results.md](live-tryout-results.md) | Real photos with the OpenAI model (Step 19) |
| [browser-check-results.md](browser-check-results.md) | Browser and read-only backend check, Step 19 acceptance; K2, K3 and M deferred to U3/U4 (Step 19) |

No database migration scripts and no new dependencies. The app starts the same way as in U1.

## 2. Story-to-Code Map

Test paths are under `tests/`. The API and page tests (`integration/test_closet_api.py`, `integration/test_closet_pages.py`) cover every story below except US-2.3, so they are not repeated.

| Story | Code | Tests | Left to other units |
|---|---|---|---|
| **US-1.1** Upload a batch | `services/closet.py` (`upload_batch`), `db/photos.py`, `api/routes/closet.py`, `web/routes/closet.py` | `unit/services/test_closet_service.py`, `property/test_upload_props.py` | — |
| **US-1.2** Progress and retry | `services/tagging.py`, `services/closet.py` (`batch_status`, `retry`), `closet/tiles.html` | `unit/services/test_tagging.py`, `unit/db/test_photo_repository.py`, `property/test_closet_stateful.py` | — |
| **US-1.3** Review and edit tags | `tools/tagging.py`, `domain/models.py` (`ItemTags`), `db/closet.py` (`save_tags`), `closet/item.html` | `unit/domain/test_closet.py`, `unit/db/test_closet_repository.py`, `property/test_closet_stateful.py` | — |
| **US-1.4** Add by hand | `services/closet.py` (`add_manual`), `closet/item.html` | `unit/db/test_closet_repository.py` | — |
| **US-1.5** Browse and filter | `domain/closet.py`, `db/closet.py` (`page`), `closet/index.html` | `property/test_closet_props.py`, `test_closet_storage_props.py` | — |
| **US-1.6** Delete | `services/closet.py` (`delete_item`), `closet/delete.html` | `unit/services/test_closet_service.py` | "Removed from closet" inside plans (U3, U4) |
| **US-2.1** Style profile | `services/profile.py`, `web/routes/profile.py`, `profile.html` | `unit/services/test_profile_service.py` | Temperatures in recommendations (U3, U4) |
| **US-2.2** Rate an outfit | `services/profile.py` (`rate`), `db/profile.py`, `partials/rating.html` | `unit/services/test_profile_service.py` | Placing the buttons next to outfits (U3, U4) |
| **US-2.3** Ratings matter | `domain/preferences.py`, `tools/closet_search.py`, `tools/style_profile.py`, `services/context_builder.py` | `unit/domain/test_preferences.py`, `unit/tools/test_closet_tools.py`, `property/test_preferences_props.py` | Final check on each outfit (U3) |
| **US-7.1** "To buy" next to an outfit | `domain/gaps.py`, `services/gaps.py` (`find`), `partials/to_buy.html` | `unit/domain/test_gaps.py`, `property/test_gaps_props.py` | Placing the cards next to outfits (U3, U4) |
| **US-7.2** Buying list | `services/gaps.py` (`upcoming`), `services/plan_sources.py`, `tools/search_links.py`, `gaps.html` | `unit/services/test_gaps_service.py`, `unit/tools/test_closet_tools.py` | Registering saved plans (U3, U4) |

## 3. Property-to-Test Map (PBT-01)

Files are in `tests/unit/property/` unless a path is given.

| Property (business-logic-model 7; NFR Design 7) | Category | Test |
|---|---|---|
| U2 models survive JSON | Round trip (PBT-02) | `test_closet_props.py::test_models_survive_json`; `GapSuggestion` in `test_gaps_props.py::test_gap_order_and_text` |
| Saved tags, profile and ratings read back equal | Round trip | `test_closet_storage_props.py` |
| Normalizing twice equals once | Idempotence (PBT-04) | `test_closet_props.py::test_normalizing_twice_changes_nothing` |
| Secondary color differs from primary; type is absent or 1 to 40 allowed characters | Invariant (PBT-03) | `test_closet_props.py::test_normalized_tags` |
| Cleaned photo: long side at most 1024, no metadata, same proportions | Invariant | `test_upload_props.py::test_cleaned_photo` |
| Photo states match a simple model, also when stopped between steps; never two items per photo | Stateful (PBT-06) | `test_closet_stateful.py::PhotoMachine` |
| Closet changes match a model; replaying the log rebuilds the tags; deleted items never return | Stateful (PBT-06) | `test_closet_stateful.py::ClosetMachine` |
| Filters equal a plain check; adding a filter never adds items | Oracle (PBT-05), invariant | `test_closet_props.py` |
| Pages hold every match once, in order | Invariant, oracle | `test_closet_storage_props.py::test_pages_hold_every_match_once_in_order` |
| Pair scores equal a simple count, in any order | Oracle, commutativity | `test_preferences_props.py::test_pair_scores_match_a_simple_count` |
| A rating saved twice equals once; a new one replaces the old | Idempotence | `test_closet_storage_props.py::test_profile_and_ratings_read_back_equal` |
| Ranking keeps every item, ignores input order and is stable | Invariant, idempotence | `test_preferences_props.py::test_ranking_keeps_items_and_ignores_input_order` |
| More disliked pairs never rank first among equals | Invariant | `test_preferences_props.py::test_more_disliked_pairs_never_rank_first` |
| Search: at most 10 per category; shown plus omitted equals matches; listed pairs are disliked and in the result | Invariant | `tests/unit/tools/test_closet_tools.py::test_search_properties` |
| Worn twice equals once | Idempotence | `test_closet_storage_props.py::test_logging_worn_twice_equals_once` |
| Agent profile: at most 10 comments of 300 characters, newest first; at most 20 pairs | Invariant | `test_preferences_props.py::test_profile_view_limits` |
| A need has a gap exactly when it is unmet | Easy verification | `test_gaps_props.py::test_a_need_is_covered_exactly_when_it_is_unmet` |
| Weather gaps equal U1's unmet needs | Oracle | `test_gaps_props.py::test_weather_gaps_equal_u1_unmet_needs` |
| Adding the missing item removes the gap; input order doesn't matter | Invariant, commutativity | `test_gaps_props.py` |
| Covered days never increase down the list; each plan-day once per gap | Invariant | `test_gaps_props.py::test_gap_order_and_text` |
| Search link: fixed host, decodes to the title and attributes, no plan names | Round trip, invariant | `tests/unit/tools/test_closet_tools.py::test_search_link_round_trip`, `test_gaps_props.py::test_gap_order_and_text` |
| Accuracy equals a simple count, stays between 0 and 1, and a missing result never raises it | Oracle, invariant | `test_tagging_accuracy_props.py` |
| Only OpenAI and this computer are accepted as AI address | Invariant | `test_ai_address_props.py` |
| Sending an upload again changes nothing | Idempotence | `test_upload_props.py::test_sending_and_cleaning_again_changes_nothing` |
| Cleanup twice equals once and never deletes a file in use | Idempotence, invariant | same test |

Shared generators are in `tests/strategies/closet.py` (PBT-07). U1's `dev` and `ci` Hypothesis profiles apply (PBT-08, PBT-09).

## 4. Quality Gate (Step 18)

Run on 2026-12-12T20:19:36Z on macOS. Tests use a fake AI and fake HTTP. The formal results are produced in Build and Test.

| Check | Result |
|---|---|
| `ruff check` and `ruff format --check` on `src tests scripts` | passed (197 files) |
| `mypy --strict src tests scripts` | passed (196 source files) |
| `pytest` (`dev` profile) | 678 passed, 5 live tests deselected |
| `pytest` (`ci` profile) | 678 passed, 5 live tests deselected |
| Coverage overall (threshold 60%) | 98% |
| Coverage `domain/` (threshold 80%) | 99% |
| Coverage `tools/` (threshold 80%) | 95% |
| `pip-audit --strict` on the locked dependencies | no known vulnerabilities |

CI runs ruff on `src` and `tests` only. `scripts/evaluate_tagging.py` is type-checked and tested there through its test file.

## 5. First Live Check

On 2026-12-12, `scripts/evaluate_tagging.py` sent two generated drawings to `gpt-6-luna` (no personal photos). OpenAI accepted the strict answer format. A drawn navy shirt was tagged as a navy top, and a drawn table as not clothing. The two calls took 2.3 s together. This shows that the connection and format work; it says nothing about accuracy on real photos.

## 6. Still Open

| Item | When |
|---|---|
| Check live page updates in a real browser | Step 19 (photo tagging is done) |
| Accuracy on 60 labeled photos (target 85%) | Build and Test; needs the labeled photos |
