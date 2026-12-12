# Domain Entities: U1 Foundation & Agent Core

**Stage**: CONSTRUCTION - Functional Design (U1)
**Decisions applied**: plan Q1–Q26, clarifications CQ1–CQ12 (see `aidlc-docs/construction/plans/`)
**Contract rule**: every entity here is a **shared contract** (`unit-of-work.md`). Later units may only **add** fields or values, through a PR reviewed by all three members. Existing fields and codes never change meaning.

Types are described in a technology-neutral way. "Text ≤ n" means a string of at most n characters. Every entity is immutable once created unless the text says otherwise.

---

## 1. Enumerations

| Enumeration | Values | Notes |
| --- | --- | --- |
| `Category` | `top`, `bottom`, `dress`, `outerwear`, `shoes`, `accessory` | Q1. Jumpsuits and overalls are `dress` (Q2). `not_clothing` is a tagging **result** only (U2), never a stored category |
| `TemperatureSensitivity` | `runs_cold`, `normal`, `runs_warm` | From the style profile (FR-2.1); input to weather rules (Q10, CQ1). Default `normal` when no profile exists |
| `TemperatureUnit` | `celsius`, `fahrenheit` | Display only (NFR-U.4) |
| `WeatherSource` | `forecast`, `historical_average` | D5 |
| `TypicalWeatherReason` | `beyond_forecast_horizon`, `forecast_unavailable` | CQ6. Set only when `source = historical_average` |
| `WeatherNeedKind` | `outerwear`, `light_layer`, `rain_layer`, `light_rain_layer` | Unmet weather needs handed to U2 `detect_gaps` (Q9, CQ3) |
| `WeatherViolationCode` | `COAT_TOO_WARM`, `MISSING_OUTERWEAR`, `MISSING_RAIN_LAYER` | Internal rule codes sent back to the agent; never shown as error codes |
| `ModelRole` | `fast`, `agent` | D20 |
| `JobType` | `tag_photo`, `plan_trip` | Handlers are registered by U2 and U4 |
| `JobState` | `queued`, `running`, `waiting_retry`, `succeeded`, `failed` | Q16 = A; CQ9 = B (no extra "suspended" state) |
| `ErrorClass` | `temporary`, `blocked`, `permanent` | How the job runner treats a failure (business-logic-model.md §3) |
| `CacheKind` | `forecast`, `historical`, `geocoding`, `places` | NFR-P.2. `places` entries are written by U3 |
| `AIStatus` | `available`, `not_configured`, `paused_auth`, `paused_quota` | Drives the banners (Q23, CQ10) |

---

## 2. Closet and Outfit Core

### ClosetItem (core fields fixed by U1; Q1 = A)
| Field | Type | Rules |
| --- | --- | --- |
| `id` | integer | > 0; assigned by the database; never reused |
| `category` | `Category` | required |
| `warmth` | integer | 1–5. 1–2 = light, 3–5 = warm. Outerwear with warmth ≥ 3 is a **coat** (Q8); outerwear with warmth 1–2 is a **light layer** (CQ2) |
| `rain_suitable` | boolean | required |
| `formality` | integer | 1–5 |
| `deleted` | boolean | default false. A deleted item stays in the database so saved plans can show "removed from closet" (FR-1.7) |

U2 adds the remaining tag fields (subcategory, colors, pattern, seasons, photo reference, name) in its own Functional Design.

### Outfit
| Field | Type | Rules |
| --- | --- | --- |
| `item_ids` | list of integers | 1–10 entries. Must pass `validate_outfit` (business-rules.md BR-V) |
| `explanation` | text ≤ 1,000 | Required (FR-8.1). Plain text; escaped when rendered |

`OutfitRecommendation`, `OccasionPlan`, `TripPlan` and other outputs are defined by U3 and U4. They contain `Outfit` values.

---

## 3. Location, Weather and Freshness

### Freshness (CQ4)
Added to every value that can come from the cache.

| Field | Type | Rules |
| --- | --- | --- |
| `fetched_at` | timestamp (UTC) | When the value was fetched from the upstream service |
| `stale` | boolean | true only when the value came from an **expired** cache entry used because the service failed (BR-C3). Shown to the user, saved with plans, and given to the agent |

### GeoLocation
| Field | Type | Rules |
| --- | --- | --- |
| `name` | text ≤ 100 | e.g., "Portland" |
| `region` | text ≤ 100, optional | first-level region, e.g., "Oregon" |
| `country` | text ≤ 100 | e.g., "United States" |
| `latitude` | number | −90 to 90 |
| `longitude` | number | −180 to 180 |
| `display_name` | text | "name, region, country" (region left out when empty); always shown to the user (Q14) |
| `freshness` | `Freshness` | |

### DailyWeather
| Field | Type | Rules |
| --- | --- | --- |
| `day` | date | ≥ today (BR-W6) |
| `temp_max_c` | number, 1 decimal | stored in °C (NFR-U.4) |
| `temp_min_c` | number, 1 decimal | `temp_min_c ≤ temp_max_c` |
| `precipitation_probability` | integer 0–100, optional | missing means "unknown"; the rain rule then does not apply (BR-W4) |
| `source` | `WeatherSource` | |
| `typical_reason` | `TypicalWeatherReason`, optional | **required** when `source = historical_average`; **absent** when `source = forecast` |
| `freshness` | `Freshness` | |

### WeatherNeeds (derived; BR-W)
| Field | Type | Meaning |
| --- | --- | --- |
| `outerwear_required` | boolean | low below the outerwear threshold, or the rain rule applies |
| `rain_layer_required` | boolean | rain probability ≥ 60% |
| `light_layer_only` | boolean | outerwear is required **and** the high is above the coat limit |
| `outerwear_threshold_c` | number | 15 / 12 / 9 by sensitivity |
| `coat_limit_c` | number | 27 / 27 / 24 by sensitivity |

### WeatherFitResult (output of `check_weather_fit`)
| Field | Type | Meaning |
| --- | --- | --- |
| `violations` | list of (`WeatherViolationCode`, short text) | Something in the closet would satisfy the rule, but the outfit doesn't use it, or the outfit has a coat on a hot day. Sent back to the agent for its one corrective turn |
| `unmet_needs` | list of `WeatherNeedKind` | The closet has nothing suitable. Becomes a "to buy" gap (D13) and a code-written note |
| `notes` | list of text | Code-written notes for the user (CQ3), e.g., "Cool morning (9 °C): you have no light layer for it" |

---

## 4. Agent Entities

### UseCaseConfig
| Field | Type | Rules |
| --- | --- | --- |
| `name` | text | `daily`, `occasion`, `trip`, `refine` (each unit adds its own) (updated 2026-12-12, U2 Code Generation) |
| `system_prompt` | text | Fixed text from `agent/prompts/`. Never contains user data (FR-9.4) |
| `allowed_tools` | set of tool names | Subset of the read-only agent tools |
| `output_schema` | structured model type | Final output type `T` |
| `model_role` | `ModelRole` | |
| `max_tool_calls` | integer | Always 8 (FR-9.2); not configurable per use case |

### PlanningContext
Pre-gathered context (AD-1). U1 defines the common part; units add fields.

| Field | Type | Rules |
| --- | --- | --- |
| `today` | date | from the injectable clock (Q12) |
| `locations` | list of `GeoLocation` | |
| `weather` | list of `DailyWeather` | |
| `weather_needs` | list of (date, `WeatherNeeds`) | |
| `closet` | list of closet item summaries | non-deleted items only |
| `profile_summary` | text, optional | from U2 |
| `labels` | list of text | freshness and fallback labels the agent must mention |

### ToolCall and ToolResult
| Entity | Fields |
| --- | --- |
| `ToolCall` | `call_id` (text from the model), `name` (text), `raw_arguments` (JSON text ≤ 10,000) |
| `ToolResult` | `call_id`; `ok` (boolean); `data` (structured value, when ok) or `error` (`code`, `message` ≤ 200; no internals) |

### AgentResult[T]
| Field | Type | Rules |
| --- | --- | --- |
| `output` | `T` | Always validated by the service's validator before it is returned |
| `partial` | boolean | true when the 8-call cap was reached (US-9.5) |
| `note` | text ≤ 500, optional | required when `partial`; model-written, or the fixed fallback "This plan is incomplete because the request needed too many steps." |
| `tool_calls` | integer | 0–8 |
| `validation_retry_used` | boolean | |

---

## 5. Jobs

### Job
| Field | Type | Rules |
| --- | --- | --- |
| `id` | integer | > 0 |
| `type` | `JobType` | |
| `state` | `JobState` | transitions in business-logic-model.md §3 |
| `payload` | structured value | schema per job type (U2, U4); validated on enqueue and on claim |
| `failed_attempts` | integer | ≥ 0. Counts attempts that ended in an error. A restart does not count (Q18) |
| `max_attempts` | integer, optional | absent = no limit (`tag_photo`, CQ7); 3 for `plan_trip` (CQ11) |
| `next_attempt_at` | timestamp, optional | Only in `waiting_retry`. **Absent in `waiting_retry` means blocked** (CQ9 = B) |
| `last_error_code` | error code, optional | set on every failed attempt; shown to the user |
| `progress` | integer 0–100 | set by the handler |
| `result_ref` | text, optional | e.g., an item ID or trip ID; set on success |
| `created_at`, `updated_at` | timestamps | |

**Derived view `JobStatus`** (returned to polling): `id`, `type`, `state`, `progress`, `display_status`, `last_error_code`, `result_ref`. `display_status` is one of `queued`, `working`, `waiting for AI`, `AI paused`, `done`, `failed`. `waiting_retry` with a next-attempt time shows "waiting for AI"; without one it shows "AI paused".

---

## 6. Cache

### CacheEntry
| Field | Type | Rules |
| --- | --- | --- |
| `kind` | `CacheKind` | |
| `key` | text ≤ 300 | normalized (BR-C2) |
| `value` | structured value | validated against the kind's model on write and on read; an entry that fails validation counts as missing |
| `fetched_at` | timestamp (UTC) | |
| `expires_at` | timestamp (UTC) | `fetched_at` + time-to-live (forecast 3 h; others 30 days) |

**CacheHit** (read result): `value`, `fetched_at`, `stale` (true when `now ≥ expires_at`).

---

## 7. Privacy Notice

| Entity | Fields | Rules |
| --- | --- | --- |
| `PrivacyNotice` | `version` (integer ≥ 1), `items_sent` (list of text) | Fixed in code. Current version: **1** |
| `NoticeAcknowledgement` | `version`, `acknowledged_at` | One row per acknowledged version; stored by ProfileRepository |

---

## 8. Health

### HealthStatus (Q24 = A)
| Field | Type |
| --- | --- |
| `status` | `ok` or `degraded` |
| `database` | `ok` or `error` |
| `llm_configured` | boolean |
| `job_runner` | `running` or `stopped` |
| `queued_jobs` | integer ≥ 0 (jobs in `queued` or `waiting_retry`) |

No key value, versions, paths or external-call results.

---

## 9. Error Catalog

Response body for every error: `{"detail": {"code": <code>, "message": <user message>}}`. `VALIDATION_ERROR` also has `fields: [{"field", "problem"}]` (Q22). Messages never include stack traces, paths, keys, submitted values or upstream responses (SECURITY-09, SECURITY-15).

| Code | HTTP | User message (plain text) | Raised by | Notes |
| --- | --- | --- | --- | --- |
| `VALIDATION_ERROR` | 422 | "Some fields need fixing." | API/web layer | **new** (Q22) |
| `NOT_FOUND` | 404 | "Page not found." | web/API | **new**; unknown routes |
| `HOST_NOT_ALLOWED` | 400 | "Request rejected." | security middleware | **new**; NFR-S.5 |
| `ORIGIN_NOT_ALLOWED` | 403 | "Request rejected." | security middleware | **new**; NFR-S.5 |
| `BODY_TOO_LARGE` | 413 | "The upload is too large." | security middleware | **new**; NFR-S.4 |
| `PRIVACY_NOTICE_REQUIRED` | 409 | "Please read and accept the privacy notice first." | AI services | **new** (Q19, BR-N) |
| `INVALID_IMAGE` | 400 | "This file isn't a supported image (JPEG, PNG or WebP)." | upload validation | |
| `IMAGE_TOO_LARGE` | 413 | "This image is larger than 10 MB." | upload validation | |
| `BATCH_TOO_LARGE` | 400 | "You can upload up to 20 photos at a time." | ClosetService | |
| `PDF_TOO_LARGE` | 413 | "The PDF must be at most 5 MB and 20 pages." | upload validation | |
| `PDF_NO_TEXT` | 400 | "No text could be read from this PDF. Try pasting the text." | upload validation | |
| `CITY_NOT_FOUND` | 422 | "We couldn't find that city. Try adding the region or country." | geocoding | |
| `PROFILE_MISSING` | 409 | "Please set up your style profile first." | U2 | |
| `CLOSET_EMPTY` | 409 | "Add some clothes to your closet first." | U2/U3 | |
| `ITINERARY_UNPARSEABLE` | 422 | "We couldn't read days from this itinerary." | U4 | |
| `EVENT_INCOMPLETE` | 422 | "Some event details are missing." | U3 | |
| `PLAN_NOT_FOUND` | 404 | "This plan no longer exists." | repositories | |
| `JOB_NOT_FOUND` | 404 | "This task no longer exists." | job runner | |
| `UNKNOWN_CLOSET_ITEM` | — | (internal) | `validate_outfit` | Sent to the agent only; reaches the user as `LLM_OUTPUT_INVALID` |
| `DUPLICATE_CLOSET_ITEM` | — | (internal) | `validate_outfit` | Same as above |
| `PLACES_UNAVAILABLE` | — | (internal) | U3 places tool | Triggers generic guidance (NFR-R.4); not shown as an error |
| `TAGGING_FAILED` | — (job) | "This photo couldn't be tagged. Try again." | U2 tagging | Shown in job status |
| `LLM_NOT_CONFIGURED` | 502 | "AI features are not configured." | LLM adapter | |
| `LLM_UNAVAILABLE` | 502 | "The AI service is unavailable right now. Try again later." | LLM adapter | |
| `LLM_AUTH_FAILED` | 502 | "OpenAI rejected the API key." | LLM adapter | **new** (CQ10) |
| `LLM_QUOTA_EXHAUSTED` | 502 | "OpenAI credits or the spending limit are used up." | LLM adapter | **new** (CQ10) |
| `LLM_OUTPUT_INVALID` | 502 | "The AI gave an answer we couldn't use. Try again." | agent engine | |
| `WEATHER_UNAVAILABLE` | 502 | "Weather unavailable. Try again." | weather tool | |
| `GEOCODING_UNAVAILABLE` | 502 | "The city lookup service is unavailable. Try again." | geocoding | |
| `INTERNAL_ERROR` | 500 | "Something went wrong. Try again." | global handler | |

The internal code `OUTSIDE_FORECAST_HORIZON` from the technical-environment example is **not used**: dates beyond the horizon go straight to typical weather (BR-W6).

---

## 10. Relationships

```mermaid
flowchart LR
    CI["ClosetItem"] -->|"referenced by id"| OF["Outfit"]
    GL["GeoLocation"] --> DW["DailyWeather"]
    DW --> WN["WeatherNeeds"]
    WN --> WF["WeatherFitResult"]
    OF --> WF
    CI --> WF
    GL --> PC["PlanningContext"]
    DW --> PC
    WN --> PC
    CI --> PC
    PC --> AR["AgentResult"]
    UC["UseCaseConfig"] --> AR
    FR["Freshness"] --> GL
    FR --> DW
    CE["CacheEntry"] -->|"read as CacheHit"| FR
    JB["Job"] --> JS["JobStatus"]
```

Text alternative: an `Outfit` references `ClosetItem`s by ID. A `GeoLocation` is used to get `DailyWeather`, from which `WeatherNeeds` are derived. `check_weather_fit` combines the `Outfit`, the closet items and `WeatherNeeds` into a `WeatherFitResult`. Locations, weather, needs and closet items form the `PlanningContext`, which the agent engine uses with a `UseCaseConfig` to produce an `AgentResult`. `GeoLocation` and `DailyWeather` carry `Freshness`, which comes from a `CacheEntry` read. A `Job` is shown to the user as a `JobStatus`.
