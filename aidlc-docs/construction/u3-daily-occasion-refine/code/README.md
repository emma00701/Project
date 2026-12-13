# U3 Daily, Occasion & Refine: Code Index

**Unit**: U3 Daily, Occasion & Refine
**Owner**: Katherine Yang
**Plan**: [`u3-daily-occasion-refine-code-generation-plan.md`](../../plans/u3-daily-occasion-refine-code-generation-plan.md)
**Created**: 2026-12-13

Application code is in `src/closetcast/` and tests are in `tests/` at the repository root. This folder holds Markdown summaries only.

## 1. Code Summaries

| Summary | Covers |
|---|---|
| [shared-contract-review.md](shared-contract-review.md) | Shared changes for review by all three members: models, tables, privacy notice v2 (Part A, Step 1); `container.py` and `main.py` (Part B, Steps 11, 14, 15). No sign-offs yet |
| [business-logic-summary.md](business-logic-summary.md) | Rules, curated content, place lookup, parsing, prompts, services, implementation decisions (Steps 2 to 6, 9 to 12) |
| [repository-layer-summary.md](repository-layer-summary.md) | Plan tables, `PlanRepository`, dated worn log (Steps 7, 8) |
| [api-layer-summary.md](api-layer-summary.md) | JSON routes, security, wiring (Steps 11, 14) |
| [frontend-summary.md](frontend-summary.md) | Pages, components, script, page errors (Steps 15, 16) |

Still to come in Step 21, with Katherine Yang's go-ahead: `live-results.md` and `browser-check-results.md`.

No database migration scripts and no new dependencies. The app starts the same way as in U1 and U2; in Codespaces, start it with `TZ=America/New_York` until the timezone change is merged (README).

## 2. Story-to-Code Map

Test paths are under `tests/`. The route and page tests (`integration/test_u3_api.py`, `integration/test_u3_pages.py`) cover every story below, so they are not repeated.

| Story | Code | Tests | Left to Step 21 |
|---|---|---|---|
| **US-3.1** Outfit for today | `services/daily.py` (`recommend`), `services/u3_context.py`, `domain/outfit_checks.py`, `domain/composition.py`, `today.html` | `unit/services/test_u3_daily.py`, `unit/domain/test_u3_rules.py`, `property/test_u3_rules_props.py`, `unit/services/test_u3_context.py` (20 weather scenarios) | Live weather situations |
| **US-3.2** Plans text | `agent/prompts/daily.py`, `services/daily.py` | `unit/services/test_u3_daily.py` (delimited text, injection) | AI-judged scenario |
| **US-3.3** Plan ahead and see it later | `db/plans.py` (`save_daily`, `get_daily`), `web/routes/today.py` | `unit/db/test_u3_plans.py`, `property/test_u3_plans_props.py`; J2 in the page tests | Browser J2 |
| **US-3.4** Regenerate | `services/daily.py` (`regenerate`), `REGENERATE_RULE` | `unit/services/test_u3_daily.py`, `property/test_u3_rules_props.py` | — |
| **US-3.5** Another city | `services/u3_context.py` (`location`) | `unit/services/test_u3_daily.py` | — |
| **US-3.6** Variety and "I wore this" | `domain/variety.py`, `db/worn_log.py`, `services/daily.py` (`mark_worn`, `worn_today`) | `unit/domain/test_u3_rules.py`, `unit/services/test_u3_daily.py` | AI-judged rain-jacket scenario |
| **US-4.1** Describe and confirm an event | `tools/parsing.py`, `agent/prompts/event.py`, `services/occasion.py` (`parse`, `guidance_preview`), `occasions/review.html` | `unit/tools/test_u3_parsing.py`, `unit/services/test_u3_occasion.py` | Browser J4 |
| **US-4.2** Outfit for the event | `services/occasion.py` (`plan`), `domain/formality.py`, `knowledge/dress_codes.json` | `unit/services/test_u3_occasion.py`, `unit/test_u3_knowledge.py` | AI-judged garden scenario |
| **US-4.3** No guide entry | `domain/outfit_checks.py` (`GUIDANCE_REQUIRED`, `low_confidence_guidance`) | `unit/services/test_u3_occasion.py` (example 11) | AI-judged "more formal, and why" |
| **US-4.4** Saved occasions | `db/plans.py` (`list_occasions`), `occasions/list.html`, `occasions/plan.html` | `unit/db/test_u3_plans.py`, `property/test_u3_plans_props.py` | Browser J4 |
| **US-5.5** Place recommendations | `tools/places.py`, `domain/places.py`, `knowledge/place_norms.json`, `services/occasion.py` (`_place_norms`) | `unit/tools/test_u3_places.py`, `unit/test_u3_knowledge.py`, `unit/services/test_u3_occasion.py`; `live/test_u3_places_live.py` (passed 2026-12-13) | AI-judged Sagrada Família scenario |
| **US-8.2** Refine | `services/refinement.py`, `agent/prompts/refine.py` | `unit/services/test_u3_daily.py`, `unit/services/test_u3_occasion.py` | AI-judged tie and casual Friday |
| U3's part of **US-1.6** | `db/plans.py` (`is_item_used`), `web/u3_views.py` ("removed from closet") | `property/test_u3_plans_props.py::PlanUsageMachine`; page test | — |
| U3's part of **US-2.2, US-2.3** | U2 `rating_form` on outfit cards; disliked-pair check in `domain/outfit_checks.py` | `unit/domain/test_u3_rules.py`; page test (M at page level) | Browser M; AI-judged disliked pair |
| U3's part of **US-7.1, US-7.2** | Gaps saved with plans; `db/plans.py` (`upcoming_needs`); `to_buy_section` | `unit/services/test_u3_occasion.py`, page test (K2, K3 at page level) | Browser K2, K3 |

## 3. Property-to-Test Map (PBT-01)

Files are in `tests/unit/property/` unless a path is given. Properties are from `functional-design/business-logic-model.md` section 8.

| Property | Category | Test |
|---|---|---|
| U3 models survive JSON | Round trip (PBT-02) | `test_u3_models_props.py::test_u3_models_survive_a_json_round_trip` |
| Daily plans read back equal; saving twice equals once; B after A leaves only B | Round trip, idempotence (PBT-04) | `test_u3_plans_props.py::test_daily_plans_read_back_equal_and_saving_twice_equals_once`, `::test_saving_b_after_a_for_a_date_leaves_only_b` |
| Occasions read back equal; list is upcoming then past | Round trip, oracle (PBT-05) | `test_u3_plans_props.py::test_occasions_read_back_and_list_upcoming_then_past` |
| Well-formed outfits give no composition issues | Invariant (PBT-03) | `test_u3_rules_props.py::test_well_formed_outfits_have_no_issues` |
| Removing an owned required kind gives `MISSING_*`; a kind not owned goes to `missing_categories` | Invariant | `test_u3_rules_props.py::test_removing_a_required_kind` |
| Item order doesn't matter; the light-layer allowance never adds issues | Commutativity, invariant | `test_u3_rules_props.py::test_order_does_not_matter_and_the_allowance_never_adds_issues` |
| Outerwear only when permitted; never a coat under the light-layer allowance | Invariant | `test_u3_rules_props.py::test_outerwear_is_allowed_only_when_permitted`, `::test_a_coat_is_never_allowed_by_the_light_layer_allowance` |
| `recently_worn` matches its definition; larger window never fewer; duplicates and order change nothing | Oracle, invariant, idempotence, commutativity | `test_u3_rules_props.py::test_recently_worn_matches_its_definition` |
| A recently worn item with a free alternative needs an exception | Invariant | `test_u3_rules_props.py::test_recently_worn_with_a_free_alternative_needs_an_exception` |
| An alternative changing only accessories or outerwear is a problem | Invariant | `test_u3_rules_props.py::test_an_alternative_changing_only_accessories_or_outerwear_is_a_problem` |
| Regenerate must differ (any order); refinement need not | Invariant | `test_u3_rules_props.py::test_regenerate_must_differ_but_refinement_need_not` |
| Items within one level are never formality issues | Invariant | `test_u3_rules_props.py::test_items_within_one_level_are_never_issues` |
| Formality agrees with U2's gap finder | Oracle | `test_u3_rules_props.py::test_formality_agrees_with_u2_gaps` |
| All 18 guide types resolve to curated guidance; unknown text to nothing | Easy verification | `tests/unit/test_u3_knowledge.py::test_every_guide_type_resolves_to_curated_guidance`, `::test_unknown_text_resolves_to_nothing` |
| Place mapping: worship first, always one of 8 types; unknown tags give `other` | Invariant | `test_u3_rules_props.py::test_place_mapping_is_total_and_worship_first`, `::test_unknown_tags_are_other` |
| Every place recommendation ends with "Check the venue's own rules." | Invariant | `tests/unit/test_u3_knowledge.py::test_every_recommendation_ends_with_the_venue_rule` |
| Item usage matches a model across saves and replacements | Stateful (PBT-06) | `test_u3_plans_props.py::PlanUsageMachine` |
| `upcoming_needs` returns exactly today-or-later needs | Oracle | `test_u3_plans_props.py::test_upcoming_needs_are_exactly_those_dated_today_or_later` |
| Refinement never accepts guidance and keeps the saved level | Invariant | `test_u3_rules_props.py::test_refinement_never_accepts_guidance_and_keeps_the_saved_level` |
| Missing and past dates are flagged; over 2,000 characters never reaches the AI | Invariant | `tests/unit/tools/test_u3_parsing.py::test_review_highlights_follow_the_date`, `::test_any_description_over_2000_characters_never_reaches_the_ai` |

Generators are in `tests/strategies/u3.py` (PBT-07). Hypothesis runs with the `dev` profile locally and the `ci` profile in the quality gate; failures shrink to the smallest example and print the seed (PBT-08).

## 4. Rule-to-Test Map (other NFR checks)

| Check | Test |
|---|---|
| U3-M3: no agent tools in U3 use cases | `unit/services/test_u3_context.py::test_the_engine_runs_with_no_tools`, `::test_every_u3_use_case_has_no_tools` |
| U3-SC3: per-category fallback (off) | `unit/services/test_u3_context.py::test_the_per_category_fallback_keeps_ranking_and_is_off` |
| U3-Q1 part 1: 20 weather scenarios | `unit/services/test_u3_context.py::test_weather_scenario` |
| U3-Q2: closet faithfulness | `unit/services/test_u3_daily.py::test_injection_in_plans_text_cannot_add_unowned_items`, `unit/services/test_u3_occasion.py::test_an_unowned_item_is_never_saved`, `::test_to_buy_items_appear_only_as_gap_suggestions` |
| U3-P4: pages under 1 s with 500 items and 200 plans | `integration/test_u3_pages.py::test_pages_are_fast_with_500_items_and_200_plans` |
| U3-P1, U3-Q1 part 2, U3-Q3 (live, Step 21) | `live/test_u3_timing.py`, `live/test_u3_scenarios.py` |
