# Business Logic Model: U3 Daily, Occasion & Refine

**Stage**: CONSTRUCTION - Functional Design (U3)
**Decisions applied**: U3 plan Q1 to Q21, clarifications 1 and 2, and the design review of 2026-12-12 (A1, B1, C1 to C9). The rules are in `business-rules.md`; the models are in `domain-entities.md`.

Every AI recommendation follows the **standard planning pattern** from the application design: context (code), decision (agent), validation (code; one retry; fail closed), gaps (code), save. U3 reuses U1's `AgentEngine`, `ContextBuilder`, `Deadline` and weather rules, and U2's closet search, profile, worn log, gap finder and plan-source contracts. It doesn't change any of them.

---

## 1. Use Cases and Tools

| Use case (`UseCaseConfig.name`) | Model | Output | Allowed tools |
| --- | --- | --- | --- |
| `daily` | agent | `DailyOutput` | none (empty set) |
| `occasion` | agent | `OccasionOutput` | none (empty set) |
| `refine_daily` | agent | `DailyOutput` | none (empty set) |
| `refine_occasion` | agent | `OccasionOutput` | none (empty set) |
| Event parsing (`LLMClient.structured`, not the engine) | fast | `ParsedEvent` | none |

**Context first.** Code puts everything the agent needs into the context before the agent runs:
- the ranked closet (U2 `wardrobe()`, no photo references);
- the profile summary;
- the weather and weather needs;
- the recently worn IDs;
- the disliked pairs;
- the guidance and place norms.

**No agent tools in U3** (review C5). The context already holds the whole ranked closet (`wardrobe()` has no limit) and the profile summary, so `search_closet` (at most 10 per category) and `get_style_profile` would only return a subset of the same data. Each U3 request is therefore one AI turn, plus at most one validation retry. That spends nothing toward the 8-call cap and helps the daily time target.
- `search_closet`, `get_style_profile`, `get_dress_code_guidance` and `lookup_place` stay registered in the shared `ToolRegistry` for U4.
- U3 calls `get_dress_code_guidance` and `lookup_place` from code.
- Code Generation adds a test that `AgentEngine.run` works with an empty `allowed_tools` set: no tool declarations are sent, and the answer is validated as usual.
- If a future closet makes the context too large, NFR Requirements may set a limit and enable `search_closet` then.

The `refine_*` names keep the application design's single `REFINE` use case as one config per plan kind, since a config has one output shape. U4 adds `refine_trip`.

---

## 2. Daily Outfit (`DailyOutfitService`)

### `get_saved(target)`
1. Convert `target` to a date with `Clock.today()` (BR-DL1).
2. Return the saved `DailyPlan` for that date, or nothing. No AI request, no weather request (BR-DL6).

### `recommend(request, previous=None)`
1. **Gates** (BR-DL2): privacy notice accepted, AI configured, profile complete, closet not empty.
2. **Location** (BR-DL3): blank city means the home city; otherwise `ContextBuilder.resolve_location(city)`. `CITY_NOT_FOUND` returns to the form with the message.
3. **Weather**: `weather_for_days(location, [day], sensitivity)` gives the `DailyWeather`, `WeatherNeeds` and labels.
4. **Variety and preferences**:
   - `recently = recently_worn(worn_since(day - 3), day)` (BR-VA1);
   - `pairs = disliked_pairs(...)` from U2.
5. **Context**:
   - the `PlanningContext` from step 3, with the closet and profile summary;
   - `recently_worn` IDs and disliked pairs;
   - for Regenerate, the previous outfits labeled "previous suggestion, suggest something different";
   - the plans text as delimited user data.
6. **Run** `AgentEngine.run(daily, context, user_data=plans, validator=daily_validator)` inside U1's `Deadline`.
7. **Derive** for each outfit: `missing` from composition (BR-CO7) and the unmet weather notes from `check_weather_fit`.
8. **Needs and gaps**: `DayNeeds(plan_ref, day, weather = need kind (BR-PL5), formality = None)`; `gaps = GapService.find([needs])`.
9. **Save**: replace the plan for `day` with the plan and its gaps together (BR-DL6, BR-PL1). Return it.

Any error in steps 1 to 8 leaves the saved plan untouched (BR-RG5).

### `regenerate(target, city, plans)`
1. Requires a saved plan for the date (`PLAN_NOT_FOUND`).
2. Calls `recommend` with the form's city and plans and `previous = saved plan`. The form is pre-filled with the saved values (BR-RG1).
3. The validator adds the hard different-outfit rule (BR-RG3). If the request fails, the saved plan stays and the page shows the BR-RG6 hint.

### `daily_validator(output)` (pure, builds a list of problems)
For each outfit present (primary, alternative):
- `outfit_problems(outfit, owned_ids(closet))` (U1);
- `check_composition(outfit, closet, OutfitNeeds(weather_requires_outerwear = needs.outerwear_required, light_layer_allowed = False))`: daily outfits have no dress code or venue (BR-CO4, review A1);
- `check_weather_fit(outfit, closet, weather, sensitivity).violations`.

Then:
- alternative rule: differs in a core item (BR-AL2); if absent, `no_alternative_reason` is required (BR-AL3);
- primary only: recently worn without case (a) or an exception (BR-VA3); disliked pair without an exception (BR-DP2);
- Regenerate only (not refinement): the primary's set of item IDs equals the previous primary's (BR-RG3, hard, no exception);
- every exception names items that are in the outfit and match its kind. Unused exceptions are problems, so reasons can't be shown for nothing.

### `mark_worn(role)`
1. Today's plan must exist (`PLAN_NOT_FOUND`); `role = alternative` requires one.
2. `ProfileService.mark_worn(today, outfit.item_ids)` (BR-WO2, BR-WO3).

---

## 3. Occasion (`OccasionService`)

### `parse(description)` (step 1, Q11)
1. Length check: at most 2,000 characters, else `VALIDATION_ERROR` with no AI call (BR-EV1).
2. AI gate (privacy, configuration).
3. `LLMClient.structured(fast, system prompt with the 18 guide types and today's date, description as delimited data, ParsedEvent)`.
4. Code marks fields for the review form (BR-EV3):
   - date missing: required;
   - date in the past: flagged;
   - blank city: the home city is shown;
   - unknown guide type: "none of these".
5. Returns the parsed event for the form. Nothing is saved (BR-EV2).

### `plan(confirmed)` (step 2)
1. Checks: date present (`EVENT_INCOMPLETE`), today or later, field limits (BR-EV4, BR-EV5). Gates as BR-DL2.
2. Location: blank city means the home city.
3. Weather for `event_date`: forecast up to 16 days, otherwise typical weather with its label (U1 BR-F).
4. **Guidance**: `get_dress_code_guidance(guide_type)` if set; otherwise the agent must provide it (BR-DC4).
5. **Place norms** (if a venue is given; BR-PN):
   - `lookup_place(venue, city)` gives a `PlaceType`, then the norms entry;
   - nothing found gives `not_found`; `PLACES_UNAVAILABLE` gives `unavailable`; both use generic guidance.
   - No venue gives no place norms.
6. **Context**:
   - weather, needs and labels;
   - closet and profile summary;
   - disliked pairs;
   - guidance, or "no curated guidance: provide low-confidence guidance, leaning formal";
   - place norms with the instruction "recommendations: follow when the closet allows, explain why, add 'Check the venue's own rules.'";
   - setting;
   - description and dress-code text as delimited data.
7. **Run** `AgentEngine.run(occasion, ..., validator=occasion_validator)`.
8. **Derive**:
   - final guidance (curated, or low confidence from the output);
   - `below_dress_code` (BR-FO4);
   - `missing`.
9. **Needs and gaps**: `DayNeeds(plan_ref, event_date, weather kind, formality = guidance.level)`; `GapService.find`.
10. **Save** the plan and its gaps together. Return the new plan's ID; the page redirects to it.

### `occasion_validator(output, refine=False)`
- ownership, composition (`weather_requires_outerwear = needs.outerwear_required`; `light_layer_allowed = guidance.jacket_allowed or place_norms is a matched place_of_worship`, BR-CO4, BR-CO11) and weather violations;
- guidance field (BR-DC5): when planning, present exactly when there is no guide type; when `refine` is true, always absent;
- formality (BR-FO2, BR-FO3), using the curated level or the output guidance's level. When `refine` is true, formality issues are not problems; they only set the flag (BR-RF4);
- disliked pairs without an exception (BR-DP2);
- exceptions must match (as for daily).

### `get(id)`, `list()`
Read-only, no AI (BR-OC6). The list is ordered upcoming soonest-first, then past most-recent-first (BR-OC5).

---

## 4. Refinement (`RefinementService`)

### `refine_daily(day, feedback)`
1. Saved plan for `day` (`PLAN_NOT_FOUND`). Feedback length 1 to 2,000. AI gate.
2. Context = the saved plan's weather, needs, labels, location and plans text (no new weather; BR-RF2), plus:
   - the current closet, profile, recently worn IDs and disliked pairs;
   - the current outfits labeled "current plan";
   - the feedback as delimited data.
3. Run `refine_daily` with the daily validator, without the different-outfit rule (BR-RF3).
4. Recompute `missing` and gaps; keep the same `id` and `day`; replace and save (BR-RF6).

### `refine_occasion(id, feedback)`
1. Saved plan (`PLAN_NOT_FOUND`). Feedback check. AI gate.
2. Context = the saved event, weather, guidance and place norms, plus:
   - the current closet, profile and disliked pairs;
   - the current outfit;
   - the feedback.

   The agent is told to say in its explanation whether the revised outfit still meets the dress code (US-8.2).
3. Run `refine_occasion` with `occasion_validator(refine=True)`. The output must have no guidance. The saved guidance, curated or low confidence, is kept, and its level is used for the dress-code flag (BR-DC5, BR-RF2).
4. Derive `below_dress_code`; recompute gaps; replace and save.

On any failure, the saved plan stays as it was (BR-RF6).

---

## 5. Pure Domain Functions

### `check_composition(outfit, items, needs) -> list[CompositionIssue]`
1. Look up the outfit's items in `items` (unknown IDs skipped; BR-CO8) and count them by category.
2. Apply BR-CO1 to BR-CO5 to the counts.
3. For each required kind the outfit lacks (shoes; body; a top when a bottom is used), report an issue if the closet owns one (BR-CO6). Otherwise leave it to `missing_categories`.

Outerwear (BR-CO4): with `weather_requires_outerwear`, at most one of any kind (U1 judges which). Otherwise, with `light_layer_allowed`, at most one with warmth 1 to 2. Otherwise none. Items are judged by their stored category (BR-CO10).

### `missing_categories(outfit, items) -> list[MissingCategory]`
The required kinds the outfit lacks and the closet doesn't own (BR-CO7).

### `recently_worn(worn_log, day, window_days=3) -> set[int]`
Items with an entry dated `day - window_days` to `day - 1` (BR-VA1).

### `formality_issues(outfit, items, level) -> FormalityResult`
Lists each core item below `level - 1`, and whether that is allowed by BR-FO3 (no better owned option for that part, and it is the most formal for that part).

### `map_place_type(tags) -> PlaceType`
BR-PN2, in order.

### `alternative_differs(primary, alternative, items) -> bool`
BR-AL2.

---

## 6. Flow Diagram (daily request)

```mermaid
flowchart TD
    A["Get outfit or Regenerate"] --> B{"Gates pass?"}
    B -- "no" --> E1["Show error and keep saved plan"]
    B -- "yes" --> C["Resolve city and fetch weather"]
    C --> D["Build context with closet profile worn pairs"]
    D --> F["AgentEngine run with daily validator"]
    F --> G{"Valid after at most one retry?"}
    G -- "no" --> E1
    G -- "yes" --> H["Derive missing categories and needs"]
    H --> I["GapService find"]
    I --> J["Save plan and gaps together replacing the date"]
    J --> K["Show outfits weather and to-buy cards"]
```

Text alternative:
1. The user asks for an outfit or regenerates.
2. If a gate fails (privacy, AI configuration, profile, closet), the error is shown and the saved plan is kept.
3. Otherwise the city is resolved, the weather fetched and the context built, with the closet, profile, recently worn items and disliked pairs.
4. The agent runs with the daily validator. If the output is still invalid after one retry, the error is shown and the saved plan is kept.
5. Otherwise code works out any missing categories and the day's needs, finds the gaps, and saves the plan and gaps together, replacing that date's plan.
6. The page shows the outfits, the weather and the to-buy cards.

---

## 7. Worked Examples

| # | Situation | Result |
| --- | --- | --- |
| 1 | Today: high 30 °C, low 20 °C, rain 10%. Closet has a wool coat | Outerwear not required, so the coat gives `OUTERWEAR_NOT_NEEDED` (BR-CO4) and `COAT_TOO_WARM` (U1). The agent removes it on retry |
| 2 | Today: rain 70%, low 14 °C. Closet has no rain-suitable outerwear | No violation (nothing to wear); unmet need `rain_layer`; the page shows "70% chance of rain: you have no rain layer" and a to-buy card for a rain jacket (US-3.1) |
| 3 | Closet has no shoes | The primary has no shoes: no issue. `missing = [shoes]`, labeled "Incomplete: no shoes", plus a shoes to-buy card (Q3) |
| 4 | Yesterday the user wore jeans #4 and their only rain jacket #9. Today rain is 80%; other jeans #5 exist | #4 in the primary is a problem (#5 is free). #9 is allowed by case (a): no other suitable rain layer; the agent explains it (US-3.6) |
| 5 | Regenerate gives the same three items | Always a problem (BR-RG3). If the retry is the same again, the request fails, the saved plan stays, and the page says "Your closet may not have another outfit for this day." (BR-RG6) |
| 6 | Black-tie event; the most formal top is level 3 (smart casual), with no dress at level 4 or more | Allowed (BR-FO3: most formal owned); `below_dress_code`; formality gap: "suit or formal dress" to-buy (US-4.2) |
| 7 | Refine the black-tie outfit: "I'd rather not wear the tie" | The tie (an accessory) is removed; formality isn't a problem in refinement; the explanation says whether it still meets black tie; flag set if a core item falls below (US-8.2) |
| 8 | Daily refine: "casual Friday" | A more casual outfit passes the daily checks and replaces the saved plan for that date (US-8.2) |
| 9 | Event at "Sagrada Família, Barcelona", high 28 °C, low 20 °C, no rain | Mapped to `place_of_worship`. The agent is told to choose covered shoulders and knees when the closet allows; the explanation says why and adds "Check the venue's own rules." (US-5.5, clarification 1). The allowance lets it add a light cardigan (outerwear, warmth 1) even though the weather needs no outerwear; a wool coat would still be `OUTERWEAR_NOT_NEEDED` and `COAT_TOO_WARM` (BR-CO11) |
| 10 | Venue "Bob's backyard", nothing found | `not_found`: "General guidance (place not identified)"; the plan goes ahead (US-5.5) |
| 11 | "A themed escape-room gala", no guide type chosen | The agent returns `LowConfidenceGuidance` (for example level 4); labeled "Low confidence"; formality checked against level 4 (US-4.3) |
| 12 | Daily, mild office day (high 20 °C, low 14 °C, no rain) and a navy blazer (outerwear, warmth 2) | The weather needs no outerwear, and daily outfits have no dress code, so the blazer is `OUTERWEAR_NOT_NEEDED` (Q2; review A1) |
| 13 | Business casual event, mild day, the same blazer | Allowed by `jacket_allowed` (one light layer); never required (BR-CO4) |

---

## 8. Testable Properties (PBT-01)

| Component | Property | Category |
| --- | --- | --- |
| U3 models (`ParsedEvent`, `ConfirmedEvent`, `DailyPlan`, `OccasionPlan`, `DressCodeGuidance`, `PlaceNorms`) | Serialize to JSON and back to an equal value | Round-trip |
| `PlanRepository` daily | A saved plan reads back equal; saving the same plan for a date twice equals saving it once; saving plan B after plan A for the same date leaves only B | Round-trip, idempotence |
| `PlanRepository` occasion | Saved plans read back equal; list order is upcoming-then-past as in BR-OC5 for any set of dates | Round-trip, invariant |
| `check_composition` | Any outfit built as one body (bottom with 1 to 2 tops, or a dress with 0 to 2 tops), one pair of shoes, 0 to 3 accessories and allowed outerwear gives no issues | Invariant |
| `check_composition` | Removing a required kind that the closet owns always gives the matching `MISSING_*` issue; removing one the closet doesn't own never does, and `missing_categories` lists it instead | Invariant, easy verification |
| `check_composition` | Item order in the outfit doesn't matter | Commutativity |
| `check_composition` | Outerwear when neither the weather nor an allowance permits it, or a coat (warmth 3 or more) under only `light_layer_allowed`, always gives `OUTERWEAR_NOT_NEEDED`; one light layer under `light_layer_allowed` never does | Invariant |
| `check_composition` | Turning `light_layer_allowed` on never adds an issue (a permission only) | Invariant |
| `recently_worn` | The result is exactly the items with an entry in `[day - 3, day - 1]`; entries on `day` or later never count; a larger window never gives fewer items | Oracle, invariant |
| `recently_worn` | Adding a duplicate entry changes nothing; entry order doesn't matter | Idempotence, commutativity |
| Daily validator | An output whose primary repeats a recently worn item with a free alternative of the same category, and no exception, always has a problem; adding the matching exception removes exactly that problem | Invariant |
| Daily validator | An alternative that differs only in accessories or outerwear is always a problem | Invariant |
| Daily validator (Regenerate) | A primary with the same set of item IDs as the previous one, in any order, is always a problem; in refinement it never is | Invariant |
| Formality (`formality_issues`) | When every core item is at most 1 level below, there are no issues; an item 2 or more levels below with a better owned option for that part is always a problem | Invariant |
| Formality | Agrees with U2's `detect_gaps`: if the most formal owned items can't meet the level, U2 reports a formality gap for the same needs | Oracle |
| Dress-code guide | Every one of the 18 `GuideType` values resolves to an entry with `source = curated` and a level from 1 to 5; unknown text resolves to nothing | Easy verification |
| `map_place_type` | Any tag set containing `amenity=place_of_worship` maps to `place_of_worship`; the result is always one of the 8 types; unknown tags give `other` | Invariant |
| Place norms | Every recommendation ends with "Check the venue's own rules." | Invariant |
| `PlanUsage` | An item shown in any saved plan, of any date, is used; after every plan showing it is replaced by plans without it, it is not | Invariant (stateful, PBT-06) |
| `PlanNeedsSource` | Returns exactly the needs of plans dated today or later; never a past day | Oracle |
| Occasion validator (refine) | Any refinement output with a guidance field is a problem; the saved guidance level is always the one used for `below_dress_code` | Invariant |
| Event checks (BR-EV3) | Any parsed result with no date is marked as needing a date; any past date is flagged; a description over 2,000 characters is always rejected before the AI is called | Invariant |

**No PBT properties identified**:
- the agent prompts and the quality of explanations (checked with scenario tests, including US-3.2, US-4.2's garden case, US-4.3's "more formal, and why" case and US-5.5's Sagrada Família case, which are AI outputs);
- the Nominatim call itself (recorded responses in example tests);
- page templates (HTML checks).

**Generators needed (PBT-07)**: extend U1 and U2 strategies with:
- composed outfits (valid, and with one rule broken);
- worn logs around a date;
- formality levels per part;
- OpenStreetMap tag sets;
- parsed events with missing and past dates;
- sequences of plan saves and replacements.
