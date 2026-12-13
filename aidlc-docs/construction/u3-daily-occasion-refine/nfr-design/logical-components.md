# Logical Components: U3 Daily, Occasion & Refine

**Stage**: CONSTRUCTION - NFR Design (U3)
**Decisions applied**: U3 NFR design plan Q1 to Q6 (all A); `nfr-design-patterns.md`.
**Rule**: U3 adds components and plugs into U1 and U2 through their existing interfaces. No U1 or U2 signature, protocol or existing model field changes.

---

## 1. Component Catalog

| # | Component | Location | Responsibility | Main interface |
| --- | --- | --- | --- | --- |
| C3-1 | U3 models | `domain/models.py` (additions only) | Agent outputs, plans, events, guidance, place info, requests, `U3PlanningContext` | Pydantic models (FD domain-entities) |
| C3-2 | Composition | `domain/composition.py` | D8 composition, missing categories, outerwear permissions | `check_composition`, `missing_categories`, `OutfitNeeds` |
| C3-3 | Variety | `domain/variety.py` | Worn window | `recently_worn` |
| C3-4 | Formality | `domain/formality.py` | Dress-code level check | `formality_issues` |
| C3-5 | Outfit validators | `domain/outfit_checks.py` | Daily and occasion validators; exception matching; alternative and Regenerate rules | `daily_validator`, `occasion_validator` |
| C3-6 | Place mapping | `domain/places.py` | OpenStreetMap tags to `PlaceType` | `map_place_type` |
| C3-7 | Knowledge | `knowledge/dress_codes.json`, `knowledge/place_norms.json`, `knowledge/loader.py` | Curated content, checked at startup | `DressCodeGuide.lookup`, `known_types`, `PlaceNormsTable.for_type` |
| C3-8 | Dress-code tool | `tools/dress_codes.py` | `get_dress_code_guidance` (code call in U3; registered for U4) | `get_dress_code_guidance(type)` |
| C3-9 | Place lookup | `tools/places.py` | Nominatim with cache and limiter, no retry | `lookup_place(name, city)` |
| C3-10 | Event parser | `tools/parsing.py` | Event parsing with the `fast` model; U4 adds the itinerary parser here | `parse_event(text, today)` |
| C3-11 | Prompts | `agent/prompts/daily.py`, `occasion.py`, `refine.py`, `event.py` | System prompts and use case configs, no tools | `DAILY`, `OCCASION`, `REFINE_DAILY`, `REFINE_OCCASION` configs |
| C3-12 | Context step | `services/u3_context.py` | Builds `U3PlanningContext` from U1 and U2 services: compact closet, U3 worn flags, disliked pairs | `daily_context(...)`, `occasion_context(...)` |
| C3-13 | PlanRepository | `db/plans.py` | Plan rows, index tables, format version, unreadable plans; implements `PlanUsage` and `PlanNeedsSource` | `get_daily`, `save_daily`, `get_occasion`, `save_occasion`, `list_occasions`, `is_item_used`, `upcoming_needs` |
| C3-14 | DailyOutfitService | `services/daily.py` | Daily flows and "I wore this" | `get_saved`, `recommend`, `regenerate`, `mark_worn` |
| C3-15 | OccasionService | `services/occasion.py` | Parse, plan, get, list | `parse`, `plan`, `get`, `list` |
| C3-16 | RefinementService | `services/refinement.py` | Daily and occasion refinement (U4 adds trip methods) | `refine_daily`, `refine_occasion` |
| C3-17 | Routes and pages | `api/routes/outfits.py`, `api/routes/occasions.py`, `web/routes/today.py`, `web/routes/occasions.py`; templates `today.html`, `occasions/*.html`, partials | JSON and HTML | U1 shell, U2 macros |
| C3-18 | Test support | `tests/strategies/u3.py`, `tests/fakes/u3.py`, `tests/fixtures/nominatim/*.json`, `tests/live/test_u3_timing.py`, `tests/live/test_u3_scenarios.py` | Generators, synthetic closet, recorded responses, live modules | fixtures |

### Reused without change

| From | Component |
| --- | --- |
| U1 | `AgentEngine`, `UseCaseRegistry`, `ToolRegistry`, `LLMClient`, `ContextBuilder` (`resolve_location`, `weather_for_days`), `Deadline`, `CacheRepository` (`places` kind), `MinIntervalLimiter`, shared HTTP client, `validate_outfit`, `check_weather_fit`, `weather_needs`, `ensure_ai_allowed`, error catalog, `Clock`, `Overrides` |
| U2 | `ClosetSearch.ranked`, `ClosetItemSummary`, `pair_scores`, `disliked_pairs`, `has_avoided_color`, `ProfileService` (`require_complete`, `mark_worn`, `rating_for`), profile repository (`ratings`, `worn_since`), `GapService.find`, `PlanSources`, `rating_form`, `to_buy_card` |

---

## 2. Changes to Shared Files

### 2a. U3 shared-contract pull request (additive; reviewed by May Wu, Emma Dai and Katherine Yang)

| File | Change |
| --- | --- |
| `domain/models.py` | New U3 models only |
| `db/tables.py` | `daily_plans`, `occasion_plans`, `plan_items`, `plan_needs` |
| `container.py` | Create C3-7 to C3-16; one Nominatim `MinIntervalLimiter(1.0)`; register the four use cases (no tools); register `get_dress_code_guidance` and `lookup_place` in `ToolRegistry`; `plans.add_usage(plan_repository)` and `plans.add_needs(plan_repository)` |
| `main.py` | Mount U3 routes; remove the `/today` and `/occasions` placeholders; load curated content at startup (before the job runner starts) |
| `domain/privacy.py`, `PrivacyNotice` in `domain/models.py`, `web/templates/privacy_notice.html` | Privacy notice v2 (U3-S7): an optional `other_services` field (default empty), one line about OpenStreetMap Nominatim, version 1 to 2 |

### 2b. Cross-unit timezone pull request (separate; only after the timezone review)

`config.py`, `domain/clock.py` (`SystemClock` only), `container.py`, `.env.example`, the time display helper, `pyproject.toml` (`tzdata` on Windows), U1 BR-F1. Not part of U3's code generation unless all three reviews are complete (U3-X2).

---

## 3. Contracts for U4

| Contract | Description |
| --- | --- |
| `lookup_place(name, city)` | Returns `PlaceInfo` or `None`; raises `PLACES_UNAVAILABLE`; cached, limited, no retry. U4 uses the same container limiter |
| `map_place_type`, `PlaceType`, `PlaceNormsTable` | 8 types; recommendations only (R7). Whether trip days get the place-of-worship allowance is U4's decision |
| `get_dress_code_guidance(type)` | Curated guidance or nothing |
| `check_composition(outfit, items, OutfitNeeds)`, `missing_categories` | `OutfitNeeds(weather_requires_outerwear, light_layer_allowed)` |
| `formality_issues`, `recently_worn` | Pure functions |
| `OutfitChoice`, `OutfitException` | Agent output building blocks |
| `RefinementService` | U4 adds `refine_trip` with its own config `refine_trip` |
| `PlanRepository` patterns | JSON content with format version, index tables, one transaction, `PlanUsage` and `PlanNeedsSource` registration. U4 adds its own trip tables in the same style |
| `U3PlanningContext` | Example of extending `PlanningContext` |

---

## 4. Startup Order

1. U1 settings and logging; database tables created (including U3's).
2. Curated content loaded and checked (C3-7). A failure stops startup.
3. Container wiring: U1, then U2, then U3 services; plan sources registered; use cases and tools registered.
4. U1 and U2 startup steps (AI status, closet cleanup), then the job runner (unchanged).

---

## 5. Key Interactions

```mermaid
flowchart LR
    W["U3 pages and API"] --> DS["DailyOutfitService"]
    W --> OS["OccasionService"]
    W --> RS["RefinementService"]
    DS --> CX["U3 context step"]
    OS --> CX
    RS --> CX
    CX --> CB["U1 ContextBuilder"]
    CX --> CS["U2 ClosetSearch and profile"]
    OS --> PL["lookup_place"]
    PL --> CR["U1 CacheRepository"]
    PL --> LM["U1 MinIntervalLimiter"]
    OS --> KG["Knowledge guide and norms"]
    DS --> AE["U1 AgentEngine"]
    OS --> AE
    RS --> AE
    AE --> VC["U3 validators"]
    DS --> GS["U2 GapService"]
    OS --> GS
    RS --> GS
    DS --> PR["PlanRepository"]
    OS --> PR
    RS --> PR
    PR --> PS["U2 PlanSources"]
```

Text alternative:
- U3 pages and API call the daily, occasion and refinement services.
- All three build their context through the U3 context step, which uses U1's `ContextBuilder` and U2's closet search and profile.
- The occasion service also uses `lookup_place`, which uses U1's cache and limiter, and the curated guide and norms.
- All three run U1's `AgentEngine` with U3's validators, get gaps from U2's `GapService`, and save through `PlanRepository`, which is registered with U2's `PlanSources`.
