# Domain Entities: U2 Closet, Profile & Gaps

**Stage**: CONSTRUCTION - Functional Design (U2)
**Decisions applied**: U2 plan Q1 to Q20 (all A) and assumptions 1 to 5
**Builds on**: U1 `domain-entities.md`. U2 only **adds** to shared models.

---

## 1. Enumerations

| Name | Values | Notes |
| --- | --- | --- |
| `Color` | `black`, `white`, `grey`, `navy`, `blue`, `light_blue`, `green`, `olive`, `red`, `burgundy`, `pink`, `purple`, `yellow`, `orange`, `brown`, `beige` | Q1. Fixed order, used for tie-breaks. **Neutrals**: black, white, grey, navy, brown, beige |
| `Pattern` | `solid`, `striped`, `checked`, `floral`, `graphic`, `other` | Q3 |
| `Season` | `spring`, `summer`, `fall`, `winter` | Q3. All four are shown as "all year" |
| `StyleTag` | `casual`, `smart_casual`, `business`, `sporty`, `streetwear`, `minimalist`, `classic`, `boho` | Q7 |
| `PhotoStatus` | `pending`, `tagged`, `not_clothing`, `failed` | Stored with the photo, not only in the job (U1-A3) |
| `ItemSource` | `photo`, `manual` | |
| `ChangeAction` | `created`, `updated`, `deleted` | FR-1.8 |
| `ChangeActor` | `ai`, `user` | Who made the change |
| `RatingValue` | `up`, `down` | FR-2.2 |
| `GapType` | `missing_category`, `weather`, `formality` | Q16 |
| `PlanKind` | `daily`, `occasion`, `trip` | Which kind of plan a need comes from |

---

## 2. Closet

### ItemTags
The editable fields of an item. The AI, the manual form and the edit form all go through this one model.

| Field | Type | Rules |
| --- | --- | --- |
| `category` | `Category` (U1) | required |
| `subcategory` | text, optional | 1 to 40 characters after trimming; letters, digits, spaces, hyphens, apostrophes, `&` and `/` only. Blank means absent (Q2) |
| `primary_color` | `Color` | required |
| `secondary_color` | `Color`, optional | Dropped if equal to the primary color |
| `pattern` | `Pattern` | required |
| `formality` | integer | 1 to 5: 1 = very casual, 2 = casual, 3 = smart casual, 4 = business or cocktail, 5 = formal |
| `warmth` | integer | 1 to 5 (U1 meaning: outerwear 3 or more is a coat) |
| `seasons` | set of `Season` | at least one |
| `rain_suitable` | boolean | required |

### ClosetItem (extends U1's core fields)

| Added field | Type | Rules |
| --- | --- | --- |
| `subcategory`, `primary_color`, `secondary_color`, `pattern`, `seasons` | as in `ItemTags` | Optional in the shared model, so U1 code and tests stay valid. Every **stored** item has the required ones, because items are only created from `ItemTags` |
| `photo_ref` | text, optional | Server-generated file name. Absent for manual items and after the photo is deleted |
| `source` | `ItemSource` | default `manual` |
| `reviewed` | boolean | `false` for a new AI-tagged item (Q4); `true` for manual items and after the user saves or confirms |
| `created_at`, `updated_at` | timestamp | set by the repository |

**Derived**: `description`, for example "navy solid rain jacket" (BR-I6). It is used for alt text and in lists.

### PhotoUpload

| Field | Type | Rules |
| --- | --- | --- |
| `id` | integer | > 0 |
| `batch_id` | random identifier | Shared by the photos of one upload |
| `position` | integer | 1 to 20; order in the batch |
| `photo_ref` | text, optional | Absent once the file is deleted |
| `status` | `PhotoStatus` | BR-T |
| `job_id` | integer | The latest tagging job |
| `item_id` | integer, optional | Set exactly when `status = tagged` |
| `error_code` | text, optional | Set exactly when `status = failed` |
| `dismissed` | boolean | The user removed the finished tile |
| `created_at` | timestamp | |

### UploadBatch (updated 2026-12-12, U2 NFR Design)
`batch_id` (the form's one-time code), `state` (`receiving` or `ready`), `rejected` (position and error code of each rejected file, without names), `created_at`.

### Upload results and status

| Model | Fields |
| --- | --- |
| `BatchUploadResult` | `batch_id`, `repeated` (true when the code was already used), `accepted` (photo IDs), `rejected` (list of `RejectedFile`) |
| `RejectedFile` | `position`, `file_name` (shown once in the response, escaped, never stored or logged), `code` (`INVALID_IMAGE` or `IMAGE_TOO_LARGE`) |
| `PhotoTile` | `photo_id`, `display_status`, `error_code`, `item_id`, `can_retry` |
| `BatchStatus` | `batch_id`, `tiles`, `finished` (true when the batch is `ready` and no photo is pending) |

### TaggingResult (AI output)

| Field | Type | Rules |
| --- | --- | --- |
| `is_clothing` | boolean | `false` is the `not_clothing` result of FR-1.4 |
| `tags` | `ItemTags`, optional | Required exactly when `is_clothing` is true |

### ItemChange (change log)
`id`, `item_id`, `action`, `actor`, `at`, `before` (tag values, absent for `created`), `after` (tag values, absent for `deleted`). Append-only; it has no page (assumption 4).

### ClosetFilters

| Field | Type | Rules |
| --- | --- | --- |
| `categories`, `colors`, `seasons` | sets | Empty means no limit. A color matches primary or secondary |
| `formality_min`, `formality_max`, `warmth_min`, `warmth_max` | 1 to 5, optional | min must not exceed max |
| `rain_suitable` | boolean, optional | `true` keeps only suitable items; absent means no limit |

---

## 3. Profile, Ratings and Worn Log

### StyleProfile

| Field | Type | Rules |
| --- | --- | --- |
| `styles` | set of `StyleTag` | may be empty |
| `avoid_colors` | set of `Color` | may be empty |
| `comfort_rules` | text | up to 500 characters; may be empty |
| `sensitivity` | `TemperatureSensitivity` (U1) | default `normal` |
| `unit` | `TemperatureUnit` (U1) | default `fahrenheit` (Q9) |
| `home_city` | `GeoLocation` (U1), optional | Absent only when the city has never been confirmed (Q10) |
| `home_city_input` | text, optional | What the user typed, to detect a change |

**Complete** means `home_city` is present. There is one profile per installation.

### Rating

| Field | Type | Rules |
| --- | --- | --- |
| `outfit_key` | sorted, unique item IDs | Identifies the outfit. The same items on another day are the same outfit |
| `value` | `RatingValue` | required |
| `comment` | text, optional | up to 2,000 characters |
| `rated_at` | timestamp | time of the latest change |

### Derived preference models

| Model | Fields |
| --- | --- |
| `ItemPair` | two different item IDs, smaller first |
| `Preferences` | `pair_scores` (`ItemPair` to integer), `avoid_colors` |
| `RatedComment` | `value`, `comment` (up to 300 characters), `outfit` (item descriptions), `rated_on` |
| `StyleProfileView` | profile fields, `recent_comments` (up to 10), `disliked_pairs` (up to 20, as item IDs and descriptions) |
| `ClosetItemSummary` | `id`, `description`, `category`, `warmth`, `formality`, `rain_suitable`, `seasons`, `recently_worn`, `avoided_color` |
| `ClosetSearchResult` | `items` (ranked), `disliked_pairs` (both items in the result), `omitted` (number of matches left out by the limit) |

### WornEntry
`day`, `item_id`. At most one entry per item and day.

---

## 4. Gaps

### DayNeeds (input from U3 and U4; sample data in U2)

| Field | Type | Rules |
| --- | --- | --- |
| `plan` | `PlanRef`: `kind`, `id`, `label` (up to 100 characters) | for example occasion 3, "Friend's wedding" |
| `day` | date | |
| `weather` | `WeatherNeedKind` (U1), optional | The layer the day requires, whether or not it is owned (BR-P2) |
| `formality` | 1 to 5, optional | Level the event needs; absent when nothing specific is needed |

### Gap

| Field | Type | Rules |
| --- | --- | --- |
| `type` | `GapType` | |
| `item` | text key | `top`, `bottom`, `shoes`, `outerwear`, `light_layer`, `rain_layer`, `light_rain_layer` or `formal_outfit` |
| `formality` | 1 to 5, optional | |
| `covers` | list of `PlanRef` and day | at least one, no duplicates, ordered by date |

### GapSuggestion
`gap`, `title` (for example "Light rain jacket"), `attributes` (list of short texts), `reason`, `covers_text`, `search_url`. Plain text, built from templates (Q15).

---

## 5. Error Catalog Additions

| Code | HTTP | User message | Raised by |
| --- | --- | --- | --- |
| `ITEM_NOT_FOUND` | 404 | "This item is no longer in your closet." | ClosetService |
| `PHOTO_NOT_FOUND` | 404 | "This photo is no longer available." | ClosetService |

U2 also uses `BATCH_TOO_LARGE`, `INVALID_IMAGE`, `IMAGE_TOO_LARGE`, `TAGGING_FAILED`, `PROFILE_MISSING`, `CLOSET_EMPTY`, `CITY_NOT_FOUND`, `GEOCODING_UNAVAILABLE`, `PRIVACY_NOTICE_REQUIRED` and `VALIDATION_ERROR` as defined in U1.

---

## 6. Relationships

```mermaid
flowchart LR
    PH["PhotoUpload"] -->|"tagged into"| CI["ClosetItem"]
    TR["TaggingResult"] --> PH
    IT["ItemTags"] --> CI
    CI --> CH["ItemChange"]
    RT["Rating"] -->|"item IDs"| CI
    RT --> PR["Preferences"]
    SP["StyleProfile"] --> PR
    PR --> SR["ClosetSearchResult"]
    CI --> SR
    WE["WornEntry"] --> SR
    SP --> PV["StyleProfileView"]
    RT --> PV
    DN["DayNeeds"] --> GP["Gap"]
    CI --> GP
    GP --> GS["GapSuggestion"]
```

Text alternative: a `PhotoUpload` becomes a `ClosetItem` through a `TaggingResult`. Manual and edited items come from `ItemTags`. Each change to an item writes an `ItemChange`. `Rating`s and the `StyleProfile` produce `Preferences`, which rank `ClosetItem`s, together with `WornEntry` records, into a `ClosetSearchResult`. The profile and ratings also form the `StyleProfileView` for the agent. `DayNeeds` compared with the closet produce `Gap`s, which become `GapSuggestion`s.
