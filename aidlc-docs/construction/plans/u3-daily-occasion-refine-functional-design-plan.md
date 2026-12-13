# Functional Design Plan: U3 Daily, Occasion & Refine

**Stage**: CONSTRUCTION - Functional Design (U3)
**Unit**: U3 Daily, Occasion & Refine (owner and driver: Katherine Yang)
**Branch**: `u3-daily-occasion-refine`
**Stories**: US-3.1 to US-3.6, US-4.1 to US-4.4, US-5.5, US-8.2 (12). U3 also verifies US-2.3 in daily outfits and places U2's components (US-1.6, US-2.2, US-7.1) on its outfit cards.
**Inputs**:
- inception: `unit-of-work.md` (U3), `unit-of-work-story-map.md`, `unit-of-work-dependency.md`, `requirements.md`, `stories.md`, `components.md`, `component-methods.md`, `services.md`;
- the approved U1 and U2 design documents;
- the U1 and U2 code on `main` (merge commit `57f0f75`).

**Extensions in force**: Security Baseline (enabled) and Property-Based Testing (enabled, full). PBT-01 applies at this stage. Resiliency Baseline is disabled.

Functional Design covers entities, rules and logic. Response-time budgets, Nominatim rate limits and caching details belong to U3 NFR Requirements and NFR Design, so they are not asked here.

---

## Part A: Unit Context (Step 1)

### What U3 delivers

| Area | U3 delivers | Used by |
| --- | --- | --- |
| Daily outfit | `DAILY` use case; DailyOutfitService (today or tomorrow, saved by date, regenerate, city override, plans text); `/today` page | J1, J2 |
| Variety | `recently_worn` rule, "I wore this" on outfit cards | J2 |
| Composition | `check_composition` (D8), used in every outfit validator | U3, U4 |
| Occasion | `parse_event` (event parsing), `OCCASION` use case, OccasionService (parse, plan, list, get); `/occasions` and `/occasions/{id}` pages | J4 |
| Dress-code guide | `knowledge/dress_codes.json` (15 to 20 types) plus loader; `get_dress_code_guidance` tool | U3, U4 |
| Place norms (US-5.5) | `lookup_place` (Nominatim) tool, mapping from place type to norms | U3, U4 (trip planning) |
| Refinement | `REFINE` use case; RefinementService for daily and occasion plans (U4 adds trip methods) | J4 |
| Plan storage | PlanRepository (daily and occasion parts); U3's `PlanUsage` and `PlanNeedsSource` | U2 (delete, gaps page), U4 |
| Context | ContextBuilder extended with places and guidance | U3, U4 |

### What U3 reuses (from the code on `main`)

| Existing piece | Where | How U3 uses it |
| --- | --- | --- |
| `AgentEngine.run(config, context, user_data, validator)` | `agent/engine.py` | Every AI outfit decision. Caps of 8 tool calls and at most 2 tools-disabled turns; one validation retry; fail closed with `LLM_OUTPUT_INVALID`; partial result with a note (US-9.5) |
| `UseCaseConfig`, `UseCaseRegistry` | `agent/usecases.py` | U3 registers `daily`, `occasion` and `refine`. The registry is created with `known_tools=None` today |
| `ToolRegistry` | `agent/tools_registry.py` | Already registered: `get_weather` (U1), `search_closet`, `get_style_profile` (U2). U3 adds `get_dress_code_guidance`, `lookup_place` |
| `LLMClient.structured(...)` | `agent/llm.py` | Event parsing with the `fast` model, with no tools |
| `prompts.delimit_user_data`, `COMMON_RULES` | `agent/prompts/` | Plans text, event descriptions and feedback are passed as delimited data (FR-9.4) |
| `ContextBuilder.wardrobe()`, `.build(city, days, sensitivity, closet=, profile_summary=)` | `services/context_builder.py` | Geocoding, weather per day, `WeatherNeeds`, labels, ranked closet and profile summary. U3 adds places and guidance |
| `Deadline` (60 s) | `services/deadline.py` | Wraps synchronous AI requests |
| `ensure_ai_allowed(container, request)` | `web/routes/pages.py` | Privacy notice gate and `LLM_NOT_CONFIGURED` before any AI action |
| `validate_outfit`, `check_weather_fit`, `weather_needs` | `domain/outfits.py`, `domain/weather_rules.py` | Ownership and weather checks inside U3's validators |
| `ClosetSearch.ranked()` / `search_closet` | `tools/closet_search.py` | Ranks by preferences, avoided colors and recently worn (last 3 days); 10 per category; lists disliked pairs |
| `StyleProfileReader`, `profile_text`, `get_style_profile` | `tools/style_profile.py` | Profile summary for the agent, including rating comments (US-2.3) |
| `ProfileService.require_complete()`, `.mark_worn(day, item_ids)`, `.rate(...)`, `.rating_for(...)` | `services/profile.py` | `PROFILE_MISSING` gate, "I wore this" and ratings |
| `ProfileRepository.worn_since(day)` | `db/profile.py` | Input to `recently_worn` |
| `GapService.find(needs)` | `services/gaps.py` | Gap suggestions saved with each plan (BR-M4) |
| `PlanSources.add_usage(...)`, `.add_needs(...)` | `services/plan_sources.py` | U3 registers a `PlanUsage` (items shown in saved plans) and a `PlanNeedsSource` (upcoming `DayNeeds`) |
| `DayNeeds`, `PlanRef`, `PlanKind`, `GapSuggestion` | `domain/models.py` | Stored with each plan |
| `rating_form(item_ids, rating, next_path)`, `to_buy_card(suggestion)` | `web/templates/macros.html` | Placed on U3's outfit cards |
| Responsive shell, `NAV` (`/today`, `/occasions` are placeholders now), `.pill`, `.chips`, `.cutout`, `.action-bar` | `web/templating.py`, `base.html`, `app.css` | U3's real pages replace the placeholders |
| `MinIntervalLimiter`, `CacheRepository` (places: 30 days), stale fallback | `tools/http.py`, `db/cache.py` | `lookup_place` |
| Error catalog (`CLOSET_EMPTY`, `PROFILE_MISSING`, `WEATHER_UNAVAILABLE`, `CITY_NOT_FOUND`, `LLM_*`, ...) | `domain/errors.py` | U3 adds its own codes additively (e.g. `EVENT_INCOMPLETE`, `PLAN_NOT_FOUND`) |

**Shared contracts.** U3 is expected to add to `domain/models.py`, `domain/errors.py`, `container.py`, `db/tables.py` and `agent/prompts/`. Under the working model, these changes are **additive only** and need a review by all three members. Any non-additive change is called out at the gate before it is made.

### Already decided (not asked again)

| Topic | Decision | Source |
| --- | --- | --- |
| Daily target dates | Today or tomorrow only | FR-3.1, A2 |
| Daily saving | Saved by target date. The saved outfit is shown again without a new AI request; "Regenerate" replaces it | FR-3.6, D17 |
| Daily output | Primary outfit plus one alternative, each with an explanation; the day's high, low and rain chance shown | FR-3.3, US-3.1 |
| City | Profile home city by default; override per request, not remembered | FR-3.2, D4, US-3.5 |
| Plans text | Optional, at most 1,000 characters, passed as delimited data | FR-3.1, FR-9.4 |
| Composition | Top and bottom (or a dress) plus shoes; outerwear only when the weather or dress code requires it; accessories optional | D8, FR-3.4 |
| Weather rules | U1 thresholds, coat limit at most 27 °C, rain at 60% or more | U1 BR-W, NFR-Q.2 |
| Variety | "I wore this" logs items; "recently worn" = the last 3 days | FR-3.5, FR-3.7, D10, A3 |
| Ratings | Used as structured preferences in ranking and as a summary for the agent | D9, U2 BR-K |
| Missing items | Use the best owned item and show a "to buy" card for the affected day | D13, US-7.1 |
| Events | Free text of at most 2,000 characters; parsed by the LLM into a validated model; a missing date is asked for before planning (`EVENT_INCOMPLETE`) | FR-4.1, FR-4.2, US-4.1 |
| Dress-code guidance | Curated guide first (15 to 20 types); otherwise LLM guidance labeled "low confidence" that leans more formal | FR-4.3, D6, D7 |
| Event weather | Forecast within 16 days, otherwise typical weather with its label | FR-4.4, D5 |
| Occasion plans | Saved and listed by event date; still shown when the AI is unavailable | FR-4.5, D17, US-4.4 |
| Place norms | `lookup_place` through Nominatim (at most 1 request per second, cached); place type mapped to norms; not found means generic guidance, labeled | FR-5.4, US-5.5, US-9.4 |
| Refinement | Revises the current saved plan; only the latest version is kept; feedback at most 2,000 characters; re-validated; on failure the previous plan stays | FR-8.2, FR-8.3, D16 |
| Agent rules | Item IDs only; one validation retry; at most 8 tool calls; partial answer with a note; read-only tools; services save | FR-9.1 to FR-9.5, AD-1, AD-3 |
| Gaps | Found in code with `GapService.find` when planning and saved with the plan | U2 BR-M4 |
| Privacy | Notice before the first AI action | US-9.1, U1 |

### Assumptions (tell Claude if any is wrong)

1. "Today" is the date on the computer running ClosetCast (U1's `Clock.today()`). **Superseded 2026-12-12 (design review)**: dates use the user's intended timezone. Codespaces runs in UTC, so the mechanism is an NFR Requirements and team-review item (BR-DL1).
2. Event parsing uses the `fast` model. Daily, occasion and refinement decisions use the `agent` model.
3. The weather shown on a daily or occasion page is computed in code from `DailyWeather`, not written by the AI.
4. Daily and occasion plans store their `DayNeeds`. Daily plans have a weather need and missing categories; occasions also have a formality need. They are exposed through `PlanNeedsSource` for today and later only.
5. The rating form and "I wore this" appear on both the primary and the alternative outfit.
6. A recommendation needs a complete profile (`PROFILE_MISSING` otherwise) and at least one item (`CLOSET_EMPTY` otherwise), as U2 defines.
7. U3 adds no new external services and no new dependencies.

### Carried over from U2 (to be verified during U3, not passed yet)

| Check | Becomes testable when | Verified in |
| --- | --- | --- |
| K2: gaps page lists to-buy cards from upcoming plans, most useful first | U3 registers its `PlanNeedsSource` and saves plans with gaps | U3 browser verification |
| K3: gaps page says "Your closet covers all your upcoming plans." when plans have no gaps | Same | U3 browser verification |
| M: rating updates without a page reload | U3 places `rating_form` on an outfit card | U3 browser verification |
| Review of U2's shared-contract changes by all three members | — | See `aidlc-docs/construction/u2-closet-profile-gaps/shared-contract-review-checklist.md`; not approved by anyone yet |

---

## Part B: Functional Design Execution Checklist (after answers are approved)

- [x] B1. Analyze answers; create a clarification file if any answer is ambiguous or contradictory
- [x] B2. Check every decision against the requirements, stories and application design; list and apply needed document updates
- [x] B3. `domain-entities.md`: daily request and recommendation, outfit option, saved daily plan, event (parsed and confirmed), occasion plan, dress-code guidance and guide entry, place info and norms, refinement request, U3's `DayNeeds` use, `PlanUsage` and `PlanNeedsSource` implementations, new error codes
- [x] B4. `business-rules.md`: composition, variety, ratings in the final check, daily saving and regenerating, city override, "I wore this", event parsing and confirmation, guide lookup and low confidence, formality, place-type mapping, refinement, plan usage and needs, misuse cases
- [x] B5. `business-logic-model.md`: the daily, regenerate, occasion (parse, confirm, plan), refine and "I wore this" flows; the validators passed to `AgentEngine.run`; ContextBuilder extensions; tool use per use case; worked examples
- [x] B6. `frontend-components.md`: `/today` (form, saved outfit, regenerate, refine, worn, rating, to-buy), `/occasions` list, event form and review, occasion plan page, how U2's components are placed
- [x] B7. Misuse cases (SECURITY-11): prompt injection through plans text, event descriptions and feedback; feedback asking for items not owned; very long or repeated requests; place names used to reach other hosts
- [x] B8. "Testable Properties" section (PBT-01) for every U3 component
- [x] B9. Validate Mermaid and ASCII content; include text alternatives
- [x] B10. Security Baseline and PBT compliance summary; present the completion message

---

## Part C: Questions (Step 3)

Please fill in each `[Answer]:` with a letter, or with X and a short description. The recommended option is marked; it is a suggestion, not a decision.

### Composition (D8)

## Question 1
How many items of each kind may one outfit have? D8 sets the minimum but not the maximum.

A) **(Recommended)** Exactly one bottom or one dress (never both); 1 or 2 tops (so a shirt under a sweater is allowed); exactly one pair of shoes; at most one outerwear; up to 3 accessories. At most 10 items in total (the existing `Outfit` limit).

B) Exactly one of each core kind: one top, one bottom or one dress, one pair of shoes, at most one outerwear, any number of accessories.

C) No per-kind limits; only the D8 minimum and the 10-item total.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
D8 says outerwear only "when the weather or dress code requires it". What happens when the agent adds outerwear on a day that doesn't need it (for example, a cardigan on a mild day)?

A) **(Recommended)** Follow D8 literally: outerwear that isn't required is a composition problem, and the agent is asked once to remove it. The validation retry handles it like any other problem.

B) Allow optional outerwear when it isn't required, as long as the coat limit is respected (only light layers above the limit). This reads D8 loosely, and `requirements.md` FR-3.4 would be updated.

C) Allow it, but only light layers (warmth 1 to 2) when not required.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
US-3.1 says a closet with no shoes must not show an incomplete outfit "as if it were complete". D13 says to use the best owned items and show a "to buy" card. What should the daily page show when a required category is missing?

A) **(Recommended)** The outfit from the items owned, clearly marked "Incomplete: no shoes", with a "to buy" card for the missing category next to it. The composition check accepts the missing category only when the closet has no item of that kind.

B) No outfit, only the message that shoes are missing and the "to buy" card.

C) The outfit marked incomplete, without a "to buy" card.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Primary and Alternative

## Question 4
How different must the alternative be from the primary outfit?

A) **(Recommended)** It must differ in at least one core item (top, bottom or dress, or shoes), and both pass the same checks. If the closet can't make a second valid outfit, only the primary is shown, with a short note.

B) It must share no core items with the primary.

C) No rule; the agent decides.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Variety and Ratings in the Final Check

## Question 5
U2 already ranks recently worn items lower. US-3.6 says none of yesterday's items may be in the primary outfit "when other suitable items exist", and that the exception must be explained. How strictly should code check this?

A) **(Recommended)** Code checks the primary outfit. A recently worn item is a problem unless (a) no other non-deleted item of the same category meets the day's needs, or (b) the agent gives a reason in a structured field (for example "only rain jacket"). The reason must then appear in the explanation. The alternative is not checked.

B) Ranking and prompt only: no code check, because U2's ranking already puts recently worn items last.

C) Strict: the primary may never contain a recently worn item when any other item of that category exists.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
US-2.3 says a disliked pair must not be the primary recommendation when other valid options exist, and that the explanation says why when it is used anyway. U2 checks this "with the same list" (BR-K4) but left the final check to U3. How should it work?

A) **(Recommended)** The same as Question 5: code checks the primary outfit for disliked pairs. A disliked pair is a problem unless the agent gives a structured reason, which must appear in the explanation.

B) Prompt and ranking only.

C) Strict: a disliked pair in the primary is always a problem.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### "I Wore This"

## Question 7
Which outfits can be marked "I wore this", and when?

A) **(Recommended)** Either the primary or the alternative of today's saved outfit. The items are logged for that date. Tomorrow's outfit can't be marked until tomorrow. Marking a second outfit on the same day adds its items too: U2's worn log only adds, and there is no undo.

B) As A, but marking one outfit replaces that day's earlier entries. This needs a delete method in U2's `ProfileRepository`, which is a shared-contract change.

C) Any saved daily outfit, for any date, including past ones.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Daily Saving and Regenerating

## Question 8
What does "Regenerate" reuse from the saved request?

A) **(Recommended)** The same target date, city and plans text, shown in the form so they can be changed first. The previous outfits are passed to the agent as "suggest something different", and the new result must not be identical to the old primary.

B) The same inputs, with no attempt to differ.

C) An empty form: the user re-enters everything.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 9
Tomorrow's outfit is saved with last night's forecast. What does the daily page show the next morning?

A) **(Recommended)** The saved outfit with the weather it was planned for and when that forecast was fetched ("Forecast from 9:40 pm yesterday"). No automatic refresh; "Regenerate" gets a fresh one.

B) The saved outfit plus a weather refresh in code (no AI). If the new weather breaks the outfit's weather rules, a warning suggests regenerating.

C) Regenerate automatically if the saved forecast is older than a few hours.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
How long are daily outfits kept after their date has passed?

A) **(Recommended)** Kept, but not shown. The daily page offers only today and tomorrow. Past daily plans still count as "using" their items (Question 19), so their photos are kept. No automatic deletion.

B) Deleted automatically at startup once they are more than 30 days old.

C) Shown in a "past outfits" list.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Occasions

## Question 11
How should parsing and planning an event work?

A) **(Recommended)** Two steps. (1) Parse the description and show an editable review form: event type, date, city, dress code, indoor/outdoor/unknown, and the matched guide entry. Missing required fields are highlighted. (2) "Plan outfit" plans the confirmed event and saves it.

B) One step: parse and plan together. A missing date stops the request (`EVENT_INCOMPLETE`) and the user rewrites the text.

C) Two steps, but the review form shows only the fields that are missing.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 12
Which event fields are required, and what are the defaults?

A) **(Recommended)** The date is required: today or later; there is no upper limit, and typical weather is used beyond 16 days. The city defaults to the home city and is shown, so it can be changed. Dress code, venue name and indoor/outdoor are optional; indoor/outdoor defaults to "unknown", and the weather is then still considered.

B) Date and city are both required; no defaults.

C) Date required, limited to one year ahead; the rest as A.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 13
How many outfits does an occasion plan contain?

A) **(Recommended)** One outfit with its explanation and dress-code guidance. Refinement changes this outfit.

B) A primary and one alternative, like the daily page.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Dress-Code Guide (D6, D7)

## Question 14
Which types should the curated guide cover? Each would have:
- a formality level on U2's 1 to 5 scale: 1 very casual, 2 casual, 3 smart casual, 4 business or cocktail, 5 formal;
- the expected items;
- things to avoid;
- short notes.

Proposed 18 types, with the level in brackets:
1. White tie (5)
2. Black tie (5)
3. Black tie optional (5)
4. Formal / evening (5)
5. Cocktail (4)
6. Semi-formal (4)
7. Business formal (4)
8. Business casual (3)
9. Smart casual (3)
10. Casual (2)
11. Wedding guest, no dress code stated (4)
12. Garden or outdoor party (3)
13. Funeral or memorial (4)
14. Job interview (4)
15. Religious service (3; covered shoulders and knees)
16. Graduation ceremony (3)
17. Theater, opera or concert (3)
18. Beach or resort (2)

A) **(Recommended)** These 18, as listed.

B) These 18 with changes (please list them).

C) A shorter list of about 15 (please say which to drop).

X) Other (please describe after [Answer]: tag below)

[Answer]: B (Religious service (3; modest attire may be appropriate depending on the venue and religious tradition; users should follow venue-specific guidance).

## Question 15
How is an event matched to a guide entry, and where does low-confidence guidance come from?

A) **(Recommended)** The parser picks one guide type from the fixed list, or "none", and the user can change it on the review form. When it is "none", the occasion agent writes guidance in a structured field, which is labeled "low confidence" and must pick the more formal level when unsure (D6). `get_dress_code_guidance` returns curated entries only.

B) Code matches the dress-code text against guide names and synonyms; no AI involved in matching.

C) The agent calls `get_dress_code_guidance` itself, with any text, during planning.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 16
How is the dress code's formality level checked against the outfit?

A) **(Recommended)** Every core item (top, bottom or dress, shoes, and outerwear if worn) must be at most 1 level below the guide's level. This matches U2's gap rule, where 2 or more levels below is a gap. If the closet has nothing close enough, the most formal owned items are used, the outfit is flagged, and a "to buy" card is shown (D13, US-4.2, US-7.1).

B) The average formality of the core items must reach the guide's level.

C) No code check; the agent judges formality, and the gap finder alone flags missing formal items.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

### Place Norms (US-5.5)

## Question 17
Where does U3 use place norms itself? The story is about trips (U4 calls it), but it was moved to U3.

A) **(Recommended)** U3 builds `lookup_place`, the place-type mapping and the norms table, with tests, and uses them for an occasion's venue when the event names one (for example a church wedding). U4 uses them for trip days.

B) U3 builds and tests the capability only. Nothing in U3's pages uses it until U4.

C) As A, and also for places mentioned in daily plans text.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 18
Which place types and norms should the mapping have? Nominatim returns a category and type (for example `amenity=place_of_worship`). They are mapped to a short list.

Proposed:
- **Place of worship**: cover shoulders and knees; no hats indoors for some; modest colors.
- **Upscale restaurant or bar**: smart casual or better.
- **Museum or gallery**: comfortable shoes.
- **Theater or concert hall**: smart casual.
- **Beach**: swimwear acceptable; sandals.
- **Park or hiking**: comfortable, sturdy shoes.
- **Office or government building**: business casual.
- **Other**: generic guidance for the activity, labeled.

A) **(Recommended)** These 8, as listed.

B) These with changes (please list them).

X) Other (please describe after [Answer]: tag below)

[Answer]: B (Place norms are contextual recommendations, not universal dress-code requirements.)

### Plan Usage, Refinement and Lists

## Question 19
U2 asks `PlanUsage.is_item_used(item_id)` before deleting an item's photo. Which U3 plans count as using an item?

A) **(Recommended)** Any saved daily or occasion plan, past or future, that shows the item in an outfit. The photo is kept, so the plan can still show it, marked "removed from closet" (US-1.6).

B) Only plans dated today or later.

C) None: photos of deleted items are always deleted, and plans show the item without a photo.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 20
What may refinement change, and what if the user's feedback conflicts with the dress code or weather (for example, "I'd rather not wear the tie" at a black-tie event)?

A) **(Recommended)** Refinement may change the outfits but not the date, city or event details; those are changed by planning again. The revised outfit must pass every check. A dress-code conflict is allowed: the outfit is flagged and the explanation says it no longer meets the dress code, as in US-8.2. A weather-rule conflict is not allowed (NFR-Q.2 stays at zero violations). The explanation says why.

B) As A, but a dress-code conflict is also rejected.

C) Refinement may change anything, including date and city.

X) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 21
How should the occasions list be ordered, and can plans be deleted?

A) **(Recommended)** Upcoming events first, soonest at the top, then past events, most recent first. No delete button: the stories don't ask for one.

B) All events by date, soonest first, with a delete button.

C) As A, with a delete button.

X) Other (please describe after [Answer]: tag below)

[Answer]: A
