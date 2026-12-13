# U3 Business Logic Summary

**Unit**: U3 Daily, Occasion & Refine
**Plan steps**: 1 (shared models), 2 and 3 (domain rules), 4 to 6 (curated content, place lookup, event parsing), 9 to 12 (prompts, services, wiring, tests)
**Stories**: US-3.1 to US-3.6, US-4.1 to US-4.4, US-5.5, US-8.2, with U3's part of US-1.6, US-2.3, US-7.1 and US-7.2
**Created**: 2026-12-13

The rules in `domain/` are pure Python with no I/O. Services build the context in code, call U1's `AgentEngine` with no agent tools, check the answer with a validator, and save only after it passes. Rule IDs refer to `functional-design/business-rules.md`.

## 1. Modules

| Module | Purpose |
|---|---|
| `domain/models.py` (extended, Step 1) | U3 enums, agent output models (`OutfitChoice`, `DailyOutput`, `OccasionOutput`, `ParsedEvent`, ...), requests, saved plans (`DailyPlan`, `OccasionPlan`, `SavedOutfit`), `U3PlanningContext` |
| `domain/privacy.py` (extended, Step 1) | Notice version 2, which names the OpenStreetMap venue lookup |
| `domain/composition.py` | `check_composition`, `missing_categories`, `alternative_differs` |
| `domain/variety.py` | `recently_worn` over dated worn entries |
| `domain/formality.py` | `formality_issues` with U2's one-level tolerance and the per-part exception |
| `domain/places.py` | `map_place_type`, `result_tags` (OpenStreetMap tags to `PlaceType`) |
| `domain/outfit_checks.py` | The daily and occasion validators, and the code-derived fields of a saved outfit |
| `knowledge/dress_codes.json`, `place_norms.json`, `loader.py` | Curated guide (18 types) and place norms, checked when the app starts |
| `tools/dress_codes.py` | `get_dress_code_guidance`. Called from code; also registered as a read-only tool for U4 |
| `tools/places.py` | `PlaceLookup` (Nominatim, cached, 1 request a second, stale fallback); `lookup_place` tool |
| `tools/parsing.py`, `agent/prompts/event.py` | Event parsing with the fast model; `review_event` |
| `agent/prompts/outfit_rules.py`, `daily.py`, `occasion.py`, `refine.py`, `u3.py` | System prompts and the four use cases `daily`, `occasion`, `refine_daily`, `refine_occasion`, all with no tools |
| `services/u3_context.py` | `U3Context`: gates, wardrobe, recently worn, city, weather, and the compact `U3PlanningContext` |
| `services/daily.py` | `DailyOutfitService`: recommend, Regenerate, view saved, "I wore this" |
| `services/occasion.py` | `OccasionService`: parse, review, plan, list, view |
| `services/refinement.py` | `RefinementService`: refine a daily or occasion plan |
| `services/u3_logging.py` | One log line per request with no user text |

## 2. Rule-to-Function Map

| Rules | Function or type | Notes |
|---|---|---|
| BR-AV1 to BR-AV5 | `daily_validator`, `occasion_validator`, `AgentEngine.run` | One retry with the problems, then `LLM_OUTPUT_INVALID`. Problems name rules and item IDs only |
| BR-AV7 | `request_log` | Use case, outcome, latency, retry, item count and gap count |
| BR-CO1 to BR-CO11 | `check_composition`, `occasion_needs` | Categories as stored; the light-layer permission comes from `jacket_allowed` or a matched place of worship |
| BR-VA1 to BR-VA4 | `recently_worn`, `U3Context.recently_worn`, `daily_problems` | Primary only; an exception is needed unless no free item of that category is suitable |
| BR-DP1 to BR-DP3 | `daily_problems`, `occasion_problems` | Daily primary and the occasion outfit |
| BR-AL1 to BR-AL3 | `DailyOutput`, `alternative_differs` | The model requires an alternative or a reason |
| BR-DL1 to BR-DL9 | `DailyOutfitService`, `U3Context.location`, `day_weather` | The city override is never saved. Dates use the app clock (see section 4) |
| BR-RG1 to BR-RG6 | `DailyOutfitService.regenerate` | Hard `SAME_AS_PREVIOUS`; fresh weather; the saved plan is kept on failure |
| BR-WO1 to BR-WO5 | `mark_worn`, `worn_today` | Today only, through U2's `ProfileService.mark_worn`; no AI checks |
| BR-EV1 to BR-EV7 | `check_description`, `EventParser`, `review_event`, `check_confirmed`, `guidance_preview` | Length is checked before the AI gate. Parsing saves nothing |
| BR-DC1 to BR-DC6 | `load_knowledge`, `get_dress_code_guidance`, `occasion_problems`, `low_confidence_guidance` | `GUIDANCE_REQUIRED` and `GUIDANCE_NOT_EXPECTED` |
| BR-FO1 to BR-FO5 | `formality_issues`, `occasion_level`, `saved_outfit` | Refinement turns formality problems into the `below_dress_code` flag |
| BR-PN1 to BR-PN8 | `PlaceLookup`, `map_place_type`, `Knowledge.norms`, `OccasionService._place_norms` | Not found and unavailable both use the generic entry; a stale result is labeled |
| BR-OC1 to BR-OC7 | `OccasionService.plan`, `list`, `get` | Viewing and listing make no AI request |
| BR-RF1 to BR-RF7 | `RefinementService` | Saved weather, guidance and place norms are reused; no weather fetch; gaps recomputed |
| BR-PL1 to BR-PL7 | `PlanRepository` (see the repository summary) | |
| BR-UI3 | `saved_outfit`, `weather_need_kind` | Weather notes and labels are computed by code |

## 3. How a Request Ends

| What happened | Saved plan | Shown |
|---|---|---|
| Privacy notice not accepted, AI not configured, profile missing, closet empty | Unchanged | The gate's error; no AI or weather call |
| Unknown city | Unchanged | `CITY_NOT_FOUND` |
| Missing event date / past date | Unchanged | `EVENT_INCOMPLETE` / `VALIDATION_ERROR` |
| Unusable answer, then a good one | Saved or replaced | The plan |
| Two unusable answers | Unchanged | `LLM_OUTPUT_INVALID`; after Regenerate, the hint "Your closet may not have another outfit for this day." |
| Venue lookup down | Saved | Generic place guidance, labeled |
| Weather service down | Unchanged | U1's weather error |

## 4. Implementation Decisions and Deviations

These are implementation details within the approved design. None changes a product decision.

| # | Decision | Why |
|---|---|---|
| 1 | Text length limits on AI output models are checked in code (`AfterValidator`), not as schema `minLength`/`maxLength`, and no field has a non-null default | OpenAI strict JSON schema may reject those keywords; the check is the same |
| 2 | U2's `worn_since` returns item IDs without dates, so U3 adds the read-only `db/worn_log.py` (`WornLog.entries(start, end)`) over U2's `worn_entries` table | `recently_worn` needs dates (BR-VA1). No U2 interface changed |
| 3 | The daily plan's label for U2 gap cards is "Daily outfit"; the gap card adds the date | `domain-entities.md` gives "Outfit for Mon 14 Dec". The date is already shown by the card, so the label would repeat it. Recorded here as a wording deviation |
| 4 | Extra saved fields: `DailyPlan.weather_needs`, `OccasionPlan.weather_needs`, `SavedOutfit.weather_notes`, `OccasionSummary.readable`; context additions `ContextOutfit`, `U3PlanningContext.instructions` and `current_outfits` | They hold values the design already computes, so pages need no recomputation |
| 5 | `PlacesUnavailableError` is defined in `tools/places.py`, not in the shared `errors.py` | Only U3's tool raises it, and it never reaches the user (BR-PN5) |
| 6 | `EVENT_INCOMPLETE` is raised as `ClosetCastError(code="EVENT_INCOMPLETE")` | No new shared error class was needed |
| 7 | Curated content is loaded when the container is built, before the job runner starts | A broken file still stops startup (BR-DC1) |
| 8 | The city is given to the agent as the instruction "City: ..." and no coordinates are sent (`locations` is empty) | Data minimization; the agent has no tools that need coordinates |
| 9 | The venue name is removed from `place_norms` in the context, and a low-confidence guidance name is replaced by "Event guidance" | Both are user text; they reach the agent only inside the delimited user data |
| 10 | The repository assigns the plan ID inside the save transaction and passes it to the build step | Needs and gaps carry the real plan ID; plan and gaps are saved together (BR-PL1) |
| 11 | The per-category context limit (25 per category) is present but switched off (`LIMIT_CONTEXT_PER_CATEGORY = False`) | NFR fallback only if context size becomes a problem |
| 12 | Timezone: dates come from U1's clock as before | Per Katherine's instruction, the timezone change is a separate pull request after the U1, U2 and U4 reviews |

## 5. Tests

| File | Covers |
|---|---|
| `unit/domain/test_u3_rules.py` | Worked examples 1 to 7, 9 and 11 to 13 |
| `unit/property/test_u3_models_props.py`, `test_u3_rules_props.py` | Model round trips and rule properties (mapped in [README.md](README.md)) |
| `unit/test_u3_knowledge.py` | Curated content checks and guidance lookup |
| `unit/tools/test_u3_places.py`, `test_u3_parsing.py` | Place lookup with recorded answers; event parsing and review |
| `unit/services/test_u3_daily.py` | Gates, save and view, city override, rain note, incomplete outfit, retry, injection, Regenerate, daily refinement, recently worn, worn today, unreadable plan, log line |
| `unit/services/test_u3_occasion.py` | Parsing, missing and past dates, curated and low-confidence guidance, below dress code, place matched, not found and unavailable, typical weather, occasion refinement, `/gaps` fed by U3 needs (K2, K3 at service level), closet faithfulness |
| `unit/services/test_u3_context.py` | Empty tool set (U3-M3), per-category fallback, the 20 weather scenarios (NFR-Q.2 part 1) |

All of these use a fake AI and recorded network answers. The live checks (Step 21) run only with Katherine's go-ahead.
