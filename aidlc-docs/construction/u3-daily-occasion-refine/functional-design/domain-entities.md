# Domain Entities: U3 Daily, Occasion & Refine

**Stage**: CONSTRUCTION - Functional Design (U3)
**Decisions applied**:
- U3 plan Q1 to Q21: all A, except Q14 = B (Religious service) and Q18 = B (place norms are recommendations);
- clarifications 1 and 2: both A;
- assumptions 1 to 7, with assumption 1 superseded by the timezone rule (BR-DL1);
- the design review of 2026-12-12: decisions A1, B1 and C1 to C9.

**Builds on**: U1 and U2 `domain-entities.md`. U3 only **adds** models. It changes no existing model, enum value or error code.

---

## 1. Enumerations

| Name | Values | Notes |
| --- | --- | --- |
| `DailyTarget` | `today`, `tomorrow` | A2. Converted to a date with U1's `Clock.today()` (assumption 1) |
| `OutfitRole` | `primary`, `alternative` | Which daily outfit a "worn" mark or rating refers to |
| `ExceptionKind` | `recently_worn`, `disliked_pair` | Reasons the agent may give for breaking a soft rule (BR-VA, BR-DP). Regenerate's "must differ" rule is hard and has no exception (BR-RG3) |
| `EventSetting` | `indoor`, `outdoor`, `unknown` | Default `unknown` (Q12) |
| `GuideType` | 18 keys; see section 4 | Fixed list (Q14, Q15) |
| `GuidanceSource` | `curated`, `llm_low_confidence` | D6 |
| `PlaceType` | `place_of_worship`, `restaurant_bar`, `museum_gallery`, `theater_concert`, `beach`, `park_outdoors`, `office_government`, `other` | The 8 types (Q18, clarification 2) |
| `PlaceNormSource` | `matched`, `not_found`, `unavailable` | Why these norms were chosen (US-5.5, US-9.4). With no venue, an occasion has no place norms at all |
| `CompositionCode` | `BOTTOM_AND_DRESS`, `TOO_MANY_BOTTOMS`, `TOO_MANY_DRESSES`, `TOO_MANY_TOPS`, `TOO_MANY_SHOES`, `TOO_MANY_OUTERWEAR`, `TOO_MANY_ACCESSORIES`, `MISSING_TOP`, `MISSING_BODY`, `MISSING_SHOES`, `OUTERWEAR_NOT_NEEDED` | Section 3 (BR-CO) |

---

## 2. Agent Output (validated before use)

These are the only shapes the agent may return. Each is parsed by Pydantic and then checked by the use case's validator (BR-AV). A failed check is a problem sent back once, then `LLM_OUTPUT_INVALID` (U1).

### OutfitException

| Field | Type | Rules |
| --- | --- | --- |
| `kind` | `ExceptionKind` | required |
| `item_ids` | list of integers | `recently_worn`: exactly one item. `disliked_pair`: exactly the two items of the pair |
| `reason` | text | 1 to 200 characters, for example "Your only rain jacket, and rain is likely." Shown on the page with the explanation (BR-VA3) |

### OutfitChoice

| Field | Type | Rules |
| --- | --- | --- |
| `item_ids` | list of integers | 1 to 10 (U1 `Outfit`) |
| `explanation` | text | 1 to 1,000 characters (U1 `Outfit`). Must mention the weather; for occasions, also the dress code (FR-8.1) |
| `exceptions` | list of `OutfitException` | 0 to 5. Only used for the outfit the soft rules apply to (BR-VA, BR-DP) |

`OutfitChoice.as_outfit()` gives U1's `Outfit`, so `validate_outfit` and `check_weather_fit` are used without change.

### DailyOutput (use cases `daily`, `refine_daily`)

| Field | Type | Rules |
| --- | --- | --- |
| `primary` | `OutfitChoice` | required |
| `alternative` | `OutfitChoice`, optional | Q4 |
| `no_alternative_reason` | text, optional | 1 to 200 characters. Required exactly when `alternative` is absent (Q4) |

### LowConfidenceGuidance

| Field | Type | Rules |
| --- | --- | --- |
| `level` | 1 to 5 | The agent is told to pick the more formal level when unsure (D6) |
| `summary` | text | 1 to 300 characters. When the agent was unsure between two levels, the summary says which more formal level it chose and why (US-4.3) |
| `expected` | list of text | 0 to 6 entries, each 1 to 80 characters |
| `avoid` | list of text | 0 to 6 entries, each 1 to 80 characters |

### OccasionOutput (use cases `occasion`, `refine_occasion`)

| Field | Type | Rules |
| --- | --- | --- |
| `outfit` | `OutfitChoice` | required (Q13) |
| `guidance` | `LowConfidenceGuidance`, optional | Use case `occasion`: required exactly when the event has no guide type, and absent otherwise (Q15). Use case `refine_occasion`: always absent; the saved guidance is kept (BR-DC5) |

### ParsedEvent (event parsing, `fast` model, no tools)

| Field | Type | Rules |
| --- | --- | --- |
| `title` | text, optional | 1 to 100 characters, for example "Friend's wedding" |
| `event_date` | date, optional | Absent when the text has no date. The parser gets today's date so it can resolve "next Saturday" |
| `city` | text, optional | 1 to 100 characters |
| `venue` | text, optional | 1 to 100 characters, for example "St. Paul's Church" |
| `dress_code` | text, optional | 1 to 100 characters, as written, for example "black tie optional" |
| `setting` | `EventSetting` | default `unknown` |
| `guide_type` | `GuideType`, optional | One of the 18, or absent ("none") (Q15) |

Missing and unusable fields are worked out by code, not by the AI (BR-EV3).

---

## 3. Composition (`domain/composition.py`)

### Required categories by outfit type (D8; Q1; review C2)

| Outfit type | Required | Optional | Allowed only when permitted |
| --- | --- | --- | --- |
| Separates | 1 bottom, 1 to 2 tops, 1 pair of shoes | 0 to 3 accessories | 1 outerwear (BR-CO4) |
| Dress or jumpsuit | 1 dress, 1 pair of shoes | 0 to 2 tops, 0 to 3 accessories | 1 outerwear (BR-CO4) |

Q1 says "1 or 2 tops" without naming dresses. Read with D8 ("or a dress"), a dress needs no top. Up to 2 extra tops are allowed, for example a top under a pinafore or slip dress.

Categories are U2's stored `category`, never reclassified from the subcategory (BR-CO10). In U2, sweaters and hoodies are tops; jackets, coats, blazers and cardigans worn as an outer layer are outerwear.

### OutfitNeeds

| Field | Type | Rules |
| --- | --- | --- |
| `weather_requires_outerwear` | boolean | The day's `WeatherNeeds.outerwear_required` (U1). Any outerwear that passes U1's weather rules may be worn |
| `light_layer_allowed` | boolean | True when the dress-code guidance has `jacket_allowed` (BR-CO4), or the occasion venue is identified as a place of worship (BR-CO11). Allows one light layer (outerwear, warmth 1 to 2) when the weather doesn't require outerwear. Never a requirement |

### CompositionIssue

| Field | Type | Rules |
| --- | --- | --- |
| `code` | `CompositionCode` | |
| `message` | text | For the agent and logs only. Lists the item IDs involved |

### MissingCategory
A required kind the outfit lacks because the closet has none: `top`, `body` (bottom or dress) or `shoes`. It is not an issue (Q3). It drives the "Incomplete" label and matches U2's missing-category gap (`GapItem.top`, `bottom`, `shoes`).

---

## 4. Dress-Code Guide (`knowledge/dress_codes.json`)

### DressCodeEntry (curated content)

| Field | Type | Rules |
| --- | --- | --- |
| `type` | `GuideType` | unique |
| `name` | text | for example "Black tie optional" |
| `level` | 1 to 5 | U2 scale: 1 very casual, 2 casual, 3 smart casual, 4 business or cocktail, 5 formal |
| `expected` | list of text | 1 to 6 short points |
| `avoid` | list of text | 0 to 6 short points |
| `notes` | text | up to 300 characters |
| `jacket_allowed` | boolean | Allows **one light layer** (outerwear, warmth 1 to 2, such as a blazer or suit jacket) even when the weather doesn't need outerwear. Never requires one, so outfits without a jacket (for example a dress) are not affected. Coats (warmth 3 or more) stay governed only by U1's weather rules (review C4) |

### The 18 types (Q14 = B)

| # | `GuideType` | Name | Level | `jacket_allowed` |
| --- | --- | --- | --- | --- |
| 1 | `white_tie` | White tie | 5 | yes |
| 2 | `black_tie` | Black tie | 5 | yes |
| 3 | `black_tie_optional` | Black tie optional | 5 | yes |
| 4 | `formal_evening` | Formal / evening | 5 | yes |
| 5 | `cocktail` | Cocktail | 4 | yes |
| 6 | `semi_formal` | Semi-formal | 4 | yes |
| 7 | `business_formal` | Business formal | 4 | yes |
| 8 | `business_casual` | Business casual | 3 | yes |
| 9 | `smart_casual` | Smart casual | 3 | yes |
| 10 | `casual` | Casual | 2 | no |
| 11 | `wedding_guest` | Wedding guest (no dress code stated) | 4 | yes |
| 12 | `garden_party` | Garden or outdoor party | 3 | no |
| 13 | `funeral` | Funeral or memorial | 4 | yes |
| 14 | `job_interview` | Job interview | 4 | yes |
| 15 | `religious_service` | Religious service | 3 | no |
| 16 | `graduation` | Graduation ceremony | 3 | yes |
| 17 | `theater_concert` | Theater, opera or concert | 3 | yes |
| 18 | `beach_resort` | Beach or resort | 2 | no |

`jacket_allowed` is **no** for casual, garden or outdoor party, religious service and beach or resort. Religious service is deliberately left unchanged; the place-of-worship allowance is separate (BR-CO11).

**Religious service** (Q14 = B): notes read "Modest attire may be appropriate depending on the venue and religious tradition. Follow the venue's own guidance." The modesty point is guidance only. Code checks only the level 3 formality (confirmed in clarification 1).

**Garden or outdoor party** (US-4.2): `expected` includes "shoes suited to grass or uneven ground, such as block heels, flats or loafers" and `avoid` includes "stiletto heels".

The exact wording of the points is content, written during Code Generation and reviewed like code.

### DressCodeGuidance (what pages and the agent see)

| Field | Type | Rules |
| --- | --- | --- |
| `source` | `GuidanceSource` | |
| `type` | `GuideType`, optional | Present exactly when `curated` |
| `name` | text | Entry name, or the event's dress-code text when low confidence (default "Event guidance") |
| `level`, `expected`, `avoid`, `notes` | as above | From the entry, or from `LowConfidenceGuidance` |
| `jacket_allowed` | boolean | `false` for low confidence |

---

## 5. Places (`tools/places.py`)

### PlaceInfo (from `lookup_place(name, city)`)

| Field | Type | Rules |
| --- | --- | --- |
| `display_name` | text | up to 200 characters, from Nominatim |
| `place_type` | `PlaceType` | From the mapping (BR-PN2). `other` when the tags don't match |
| `confidence` | `high` or `low` | `high` when the tags matched a type other than `other` |

`lookup_place` returns `None` when nothing is found. It raises `PLACES_UNAVAILABLE` when the service fails and no cache entry is usable (U1 BR-C).

### PlaceNorms

| Field | Type | Rules |
| --- | --- | --- |
| `place_type` | `PlaceType` | |
| `label` | text | for example "Place of worship" |
| `recommendation` | text | Worded as a recommendation and ending with "Check the venue's own rules." (clarification 2) |
| `source` | `PlaceNormSource` | `not_found` and `unavailable` use the `other` entry and are labeled as generic guidance (US-5.5, US-9.4) |
| `venue` | text, optional | The venue as entered |

**Place-of-worship allowance**: when an occasion's venue is identified as `place_of_worship` (`source = matched`), the occasion's `OutfitNeeds.light_layer_allowed` is true, so a light cover-up can be worn (BR-CO11). The allowance is not given for `not_found`, `unavailable` or no venue, and it is not part of the Religious service guide entry.

The norms table (8 entries) is curated content in `knowledge/place_norms.json`, next to the dress-code guide (BR-PN3).

---

## 6. Daily Plans

### DailyRequest

| Field | Type | Rules |
| --- | --- | --- |
| `target` | `DailyTarget` | required |
| `city` | text, optional | 1 to 100 characters after trimming. Blank means the home city (D4) |
| `plans` | text, optional | up to 1,000 characters (FR-3.1) |

### SavedOutfit (one outfit inside a plan)

| Field | Type | Rules |
| --- | --- | --- |
| `item_ids` | list of integers | as `OutfitChoice` |
| `explanation` | text | as `OutfitChoice` |
| `exceptions` | list of `OutfitException` | as accepted by the validator |
| `missing` | list of `MissingCategory` | Computed by code (Q3). Not empty means "Incomplete" |
| `below_dress_code` | boolean | Occasions only; computed by code (BR-FO4, BR-RF4) |

### DailyPlan (`DailyRecommendation` in `component-methods.md`)

| Field | Type | Rules |
| --- | --- | --- |
| `id` | integer | > 0. Used in `PlanRef` |
| `day` | date | Unique: one plan per date (D17) |
| `location` | `GeoLocation` (U1) | The city used for this request |
| `city_input` | text, optional | What the user typed. Absent means the home city. Reused by Regenerate (Q8) |
| `plans` | text, optional | Reused by Regenerate (Q8) |
| `weather` | `DailyWeather` (U1) | As fetched. Never refreshed automatically (Q9). Its `freshness.fetched_at` is shown |
| `labels` | list of text | U1 weather and location labels |
| `primary` | `SavedOutfit` | |
| `alternative` | `SavedOutfit`, optional | |
| `no_alternative_reason` | text, optional | |
| `partial_note` | text, optional | U1 partial-result note (US-9.5). Not expected in U3, which uses no agent tools (BR-AV6); kept for consistency with U1 and U4 |
| `needs` | `DayNeeds` (U2) | Weather need only; `formality` is absent (assumption 4) |
| `gaps` | list of `GapSuggestion` (U2) | Saved when planned (U2 BR-M4) |
| `created_at`, `updated_at` | timestamp | `updated_at` changes on Regenerate and refine |

### WornMark

| Field | Type | Rules |
| --- | --- | --- |
| `role` | `OutfitRole` | The outfit on today's saved plan (Q7) |

---

## 7. Occasion Plans

### EventInput

| Field | Type | Rules |
| --- | --- | --- |
| `description` | text | 1 to 2,000 characters (FR-4.1). Longer is a `VALIDATION_ERROR` |

### ConfirmedEvent (the review form, Q11)

| Field | Type | Rules |
| --- | --- | --- |
| `description` | text | 1 to 2,000 characters, carried from step 1 |
| `title` | text | 1 to 100 characters. Default "Event on <date>" |
| `event_date` | date | **Required**; today or later (Q12) |
| `city` | text, optional | 1 to 100 characters. Blank means the home city (Q12) |
| `venue` | text, optional | 1 to 100 characters |
| `dress_code` | text, optional | 1 to 100 characters |
| `setting` | `EventSetting` | default `unknown` |
| `guide_type` | `GuideType`, optional | Chosen on the form. Absent means "none of these" |

### OccasionPlan

| Field | Type | Rules |
| --- | --- | --- |
| `id` | integer | > 0 |
| `event` | `ConfirmedEvent` | Not changed by refinement (Q20) |
| `location` | `GeoLocation` | |
| `weather` | `DailyWeather` | Forecast, or typical weather with its label (D5) |
| `labels` | list of text | |
| `guidance` | `DressCodeGuidance` | |
| `place_norms` | `PlaceNorms`, optional | Present when a venue was given (Q17) |
| `outfit` | `SavedOutfit` | |
| `partial_note` | text, optional | As for `DailyPlan` (BR-AV6) |
| `needs` | `DayNeeds` | Weather need and `formality = guidance.level` (assumption 4) |
| `gaps` | list of `GapSuggestion` | |
| `created_at`, `updated_at` | timestamp | |

### OccasionSummary (list rows)
`id`, `title`, `event_date`, `city` (display name), `guidance_name`, `upcoming` (true when `event_date` is today or later).

---

## 8. Refinement

### RefineRequest

| Field | Type | Rules |
| --- | --- | --- |
| `feedback` | text | 1 to 2,000 characters after trimming (FR-8.2) |

The feedback is not stored. The revised plan replaces the saved one, and only the latest version is kept (D16).

---

## 9. U2 Contracts Implemented by U3

| U2 contract | U3 implementation | Behavior |
| --- | --- | --- |
| `PlanUsage.is_item_used(item_id)` | `PlanRepository` | True if any saved daily plan (primary or alternative) or occasion plan shows the item, **past or future** (Q19) |
| `PlanNeedsSource.upcoming_needs(today)` | `PlanRepository` | The stored `DayNeeds` of daily plans with `day >= today` and occasion plans with `event_date >= today` |

Implementation notes (review C9; no U2 interface changes):
- The method signatures match U2's protocols exactly, including the parameter name `today`.
- Registration is additive wiring in `container.py` (`plans.add_usage(...)`, `plans.add_needs(...)`), and the plans are stored in new tables in `db/tables.py`. Both are shared files, so they go into the team review.
- A photo kept because a plan showed the item stays kept, even after a later refinement drops the item. Nothing removes it automatically.

`PlanRef` values:
- daily: `kind = daily`, `id = DailyPlan.id`, label "Outfit for Mon 14 Dec";
- occasion: `kind = occasion`, `id = OccasionPlan.id`, label = event title (up to 100 characters).

---

## 10. Errors

U3 adds **no new error codes**. It uses these existing ones from U1 and U2:

| Code | When in U3 |
| --- | --- |
| `VALIDATION_ERROR` | Input too long, past event date, "worn" for a day other than today, bad target |
| `EVENT_INCOMPLETE` | `plan` called without an event date (BR-EV4) |
| `PLAN_NOT_FOUND` | No saved plan for the date or ID being refined, regenerated or opened |
| `PROFILE_MISSING`, `CLOSET_EMPTY` | Before any recommendation (assumption 6) |
| `CITY_NOT_FOUND`, `GEOCODING_UNAVAILABLE`, `WEATHER_UNAVAILABLE` | City and weather (U1) |
| `PLACES_UNAVAILABLE` | Internal only: becomes generic place norms (BR-PN5) |
| `PRIVACY_NOTICE_REQUIRED`, `LLM_*` | AI gate and AI failures (U1) |

---

## 11. Relationships

```mermaid
flowchart LR
    DR["DailyRequest"] --> DS["DailyOutfitService"]
    DS --> DO["DailyOutput"]
    DO --> DP["DailyPlan"]
    EI["EventInput"] --> PE["ParsedEvent"]
    PE --> CE["ConfirmedEvent"]
    CE --> OS["OccasionService"]
    GD["DressCodeGuidance"] --> OS
    PN["PlaceNorms"] --> OS
    OS --> OO["OccasionOutput"]
    OO --> OP["OccasionPlan"]
    RR["RefineRequest"] --> RS["RefinementService"]
    RS --> DP
    RS --> OP
    DP --> DN["DayNeeds"]
    OP --> DN
    DN --> GS["GapSuggestion"]
    DP --> PU["PlanUsage"]
    OP --> PU
```

Text alternative:
- A `DailyRequest` goes to `DailyOutfitService`. The agent returns a `DailyOutput`, which is checked and saved as a `DailyPlan`.
- An `EventInput` is parsed into a `ParsedEvent`, which the user corrects into a `ConfirmedEvent`. `OccasionService` plans it with `DressCodeGuidance` and, if a venue was given, `PlaceNorms`. The agent returns an `OccasionOutput`, which is saved as an `OccasionPlan`.
- A `RefineRequest` revises a `DailyPlan` or an `OccasionPlan` through `RefinementService`.
- Both plan kinds store `DayNeeds`, from which U2's gap finder produces the saved `GapSuggestion`s. Both kinds also answer U2's `PlanUsage`.
