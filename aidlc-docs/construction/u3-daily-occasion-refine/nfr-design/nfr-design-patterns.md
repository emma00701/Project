# NFR Design Patterns: U3 Daily, Occasion & Refine

**Stage**: CONSTRUCTION - NFR Design (U3)
**Decisions applied**: U3 NFR design plan Q1 to Q6 (all A) and assumptions 1 to 5; U3 NFR requirements; U3 functional design.
**Builds on**: U1 and U2 NFR design. U1 and U2 interfaces are used as they are.

---

## 1. Request Pipeline (U3-P1, U3-P3, U3-R1 to R5)

Every daily, occasion and refinement request follows one pipeline, inside U1's 60 s `Deadline`:

```mermaid
sequenceDiagram
    participant R as Route
    participant S as U3 service
    participant C as Context step
    participant A as AgentEngine
    participant V as U3 validator
    participant G as GapService
    participant P as PlanRepository
    R->>S: request after ensure_ai_allowed
    S->>C: gates, location, weather, compact closet, guidance, place norms
    C-->>S: U3 context
    S->>A: run with no tools
    A->>V: check output
    V-->>A: problems or none
    A-->>S: valid output or LLM_OUTPUT_INVALID
    S->>G: find gaps for the day needs
    S->>P: save plan, index rows and gaps in one transaction
    P-->>R: saved plan, redirect to plan page
```

Text alternative:
1. The route checks the privacy notice and AI configuration (`ensure_ai_allowed`), then calls the U3 service.
2. The service runs the gates (profile, closet) and builds the context: location, weather, the compact closet, and guidance and place norms for occasions.
3. `AgentEngine.run` is called with an empty tool set. The U3 validator checks the output; if there are problems, the engine asks once more, then fails with `LLM_OUTPUT_INVALID`.
4. On success, the service gets gap suggestions from `GapService.find`.
5. `PlanRepository` saves the plan, its index rows and its gaps in one transaction, and the route redirects to the plan page.

Any failure before the save leaves the saved plan untouched.

| Step | Pattern |
| --- | --- |
| Gates | Fail fast before any external call: privacy and configuration (U1), then `PROFILE_MISSING` and `CLOSET_EMPTY`. Input lengths are checked by the request model first |
| Context | Built in code: U1 `ContextBuilder.resolve_location` and `weather_for_days` (public methods), U2 `ClosetSearch.ranked()`, U2 `ProfileService`, and the profile repository's ratings and worn log. No agent tools (U3-P3) |
| Agent | `AgentEngine.run(config, context, user_data, validator)` with empty `allowed_tools`. One turn plus at most one validation retry |
| Validation | Pure functions; all problems for one output are returned together (U1 BR-V3 style), so a single retry can fix all of them |
| Save | `PlanRepository` in one `session_scope()` transaction (section 4) |
| Redirect | Post, redirect, get: a page reload never repeats an AI request |

## 2. Compact Closet Context (U3-SC2, U3-SC3; Q3)

| Element | Design |
| --- | --- |
| Context model | `U3PlanningContext(PlanningContext)`, using the extension point U1 documents ("Units may subclass to add fields"). U1's `closet` field stays empty; U3 adds `items: list[ClosetItemSummary]`, `disliked_pairs`, `target_day`, `previous_outfits`, `guidance`, `place_norms`, `setting` and `event` fields as needed |
| Item form | U2's `ClosetItemSummary`, **unchanged** (Q3). U3 fills it from `ClosetSearch.ranked()`: description (which includes colors and pattern), category, warmth, formality, rain suitability, seasons, `avoided_color` (U2 `has_avoided_color`), and `recently_worn` **from U3's own window** (`recently_worn(worn_since(day - 3), day)`, BR-VA1) |
| Disliked pairs | U2 `disliked_pairs(pair_scores(ratings), ids)` as a separate list of ID pairs |
| Order | U2 ranking order, so the best candidates come first |
| Fallback (U3-SC3) | A function `limit_per_category(items, 25)` exists and is tested, but is **off** by default. It is only switched on (a code constant) if the daily speed target is missed. Validation always uses the whole closet |
| Not sent | Photo references, dates, change log, deleted items, coordinates of the home city |

## 3. Validation and Retry (BR-AV)

| Pattern | Design |
| --- | --- |
| Validator per use case | `daily_validator`, `occasion_validator(refine=False)`, `occasion_validator(refine=True)`. Each is a pure function of (output, closet, needs, preferences, previous plan) returning a list of problem strings |
| Problem text | Rule code and item IDs only, never user text (BR-AV4) |
| Derived fields | `missing`, `below_dress_code` and exception display are computed **after** validation, from the accepted output |
| Fail closed | No partial save; `LLM_OUTPUT_INVALID` from the engine is shown with U1's message, plus the BR-RG6 hint for Regenerate |

## 4. Storage and Transactions (U3-R2, U3-R3; Q1)

| Table | Columns | Notes |
| --- | --- | --- |
| `daily_plans` | `id`, `day` (**unique**), `format_version`, `content` (JSON), `created_at`, `updated_at` | One plan per date (D17) |
| `occasion_plans` | `id`, `event_date`, `title`, `format_version`, `content` (JSON), `created_at`, `updated_at` | `event_date` and `title` are columns, so the list works even if `content` can't be read (section 5) |
| `plan_items` | `plan_kind`, `plan_id`, `item_id` (primary key: all three) | Every item shown in any outfit of the plan. Answers `is_item_used` with one indexed query |
| `plan_needs` | `plan_kind`, `plan_id`, `day`, `needs` (JSON `DayNeeds`); index on `day` | Answers `upcoming_needs(today)` with `day >= today` |

| Pattern | Design |
| --- | --- |
| JSON content | The plan model is written with `model_dump_json()` and read back with strict `model_validate_json()` (SECURITY-13). Gap suggestions are part of the content |
| One transaction | Insert or replace the plan row, delete the plan's old `plan_items` and `plan_needs` rows, and insert the new ones, all in one `session_scope()` (BR-PL1) |
| Replace a daily plan | Upsert on `day`: the `id` is kept, so `PlanRef` stays stable through Regenerate and refinement |
| Concurrency (Q4 of NFR Requirements) | No lock; SQLite serializes the transactions; the last to commit wins |
| Retention | No deletion (U3-SC1) |

## 5. Unreadable Saved Plans (Q2)

| Pattern | Design |
| --- | --- |
| Format version | `FORMAT_VERSION = 1`, stored on every row. A future change that alters the content raises it and may add a converter |
| Reading | If the version is unknown or the JSON doesn't validate, the repository returns an `UnreadablePlan(kind, id, day_or_event_date, title)` instead of raising |
| Display | The plan page shows "This plan can't be displayed. Plan it again." Lists show the date and title from the columns. The daily page treats an unreadable plan for the date as "no outfit" and offers the form; a new request replaces it |
| Logging | One warning with the plan kind and ID only |
| Contracts | `is_item_used` and `upcoming_needs` use the index tables, so they keep working. A `plan_needs.needs` value that can't be read is skipped and logged by ID |
| Never | Crash, delete automatically, or show raw JSON |

## 6. Place Lookup (U3-P6, U3-R6, U3-S5; Q4)

```text
lookup_place(venue, city)
  key = lower(trim(venue)) + ", " + lower(trim(city))
  fresh cache hit?  -- yes --> return it (no waiting)
        | no
        v
  wait for the Nominatim limiter (1 request per second)
        |
        v
  one GET to the fixed Nominatim host, 10 s timeout, no retry
        |
   +----+--------------------+
   |                         |
 success                   failure
   |                         |
 map tags to PlaceType     expired entry under 1 year past expiry?
 store PlaceInfo in cache    -- yes --> return it, labeled as cached
 (or "not found")            -- no  --> PLACES_UNAVAILABLE
   |                                    (service uses generic guidance)
 return PlaceInfo or None
```

Text alternative: the lookup builds a normalized key and returns a fresh cache entry at once. Otherwise it waits for the 1-per-second limiter and makes one request to the fixed Nominatim host with a 10 s timeout and no retry. On success it maps the tags, caches the result (including "not found") and returns it. On failure it uses an expired cache entry if it is under a year past expiry, labeled as cached; otherwise it raises `PLACES_UNAVAILABLE`, and the service shows generic, labeled guidance.

| Pattern | Design |
| --- | --- |
| What is cached | The `PlaceInfo` (display name, place type, confidence) or a "not found" marker; never the raw response |
| Query | `q = "venue, city"`, `format=jsonv2`, `limit=1`, `extratags=1`, all URL-encoded by `httpx`. Host fixed in code |
| Limiter | One `MinIntervalLimiter(1.0)` in the container, shared by U3 and U4 (assumption 3), checked **after** the cache (assumption 2) |
| Retry | None (Q4) |
| Notice v2 | Venue lookups happen only inside occasion planning, which needs the privacy notice. When notice v2 ships, `ensure_ai_allowed` requires accepting it first (BR-N4), so no venue is sent before the user has seen the OpenStreetMap line (U3-S7) |

## 7. Curated Content (U3-R7; assumption 1)

| Pattern | Design |
| --- | --- |
| Loading | At startup, `knowledge/dress_codes.json` and `knowledge/place_norms.json` are read with `json`, validated by strict models, and checked for completeness: all 18 guide types, all 8 place types, and every recommendation ending with "Check the venue's own rules." |
| Failure | Startup stops with a message naming the file and the problem, never file contents beyond the field name |
| Runtime | Immutable objects in memory; lookups are dictionary reads |

## 8. Logging (U3-S4; assumption 5)

One line at the end of each U3 request, logger `closetcast.u3`:

| Field | Example |
| --- | --- |
| `use_case` | `daily`, `occasion`, `refine_daily`, `refine_occasion`, `parse_event` |
| `outcome` | `ok` or the error code |
| `latency_ms`, `retry_used`, `items_in_context`, `gaps` | numbers and flags |

Token counts come from U1's per-call LLM log (U1-S9). Never logged: plans text, event text, parsed fields, venue, city, feedback, explanations, prompts.

## 9. Measurement and Live Scenarios (U3-P1, U3-Q1, U3-Q3; Q5, Q6)

| Element | Design |
| --- | --- |
| Timing module | `tests/live/test_u3_timing.py` (`@pytest.mark.live`, `RUN_LIVE_TESTS=1`). Runs daily, occasion, refinement and parsing 5 times each, and prints the median time and the token counts per type, with the model names. No prompt or response text |
| Scenario module | `tests/live/test_u3_scenarios.py`: the 20 weather situations (U3-Q1) and about 8 AI-judged scenarios (U3-Q3). It prints the saved outfit's item IDs and rule results for a teammate to judge; Build and Test records only pass or fail and a one-line note |
| Inputs (Q6) | Real OpenAI; **fixed weather** and the **recorded Nominatim response** served by a mock `http_transport` (U1 `Overrides`), so the OpenAI client stays real while Open-Meteo and Nominatim are faked; a **synthetic closet and profile** fixture (no photos, no personal data) |
| Not in CI | Live modules are skipped unless `RUN_LIVE_TESTS=1` (U1-M4) |

## 10. Testing Seams (U3-M1 to M6)

| Seam | Use |
| --- | --- |
| U1 `FakeLLMClient` | Returns crafted outputs to test validators, retries and saving without a key |
| U1 `Overrides.clock` | Fixed dates for today, tomorrow, the worn window and past events |
| U1 `Overrides.http_transport` | Recorded Nominatim responses (Sagrada Família, a restaurant, a park, not found) and fixed weather |
| U1 `Overrides.sleep` | The Nominatim limiter without real waiting |
| Pure domain functions | Hypothesis properties from the functional design, with generators in `tests/strategies/u3.py` |
| Empty tool set | A unit test of `AgentEngine.run` with empty `allowed_tools` (U3-M3) |

## 11. Scalability

Not applicable beyond U3-SC1: one local user. The compact closet keeps 500 items to roughly 15,000 to 20,000 input tokens, with a tested fallback (section 2). The index tables keep `is_item_used` and `upcoming_needs` independent of the number of plans.

## 12. Cross-Unit Timezone (U3-X1 to X4)

Not implemented in U3 (U3-X2). U3 code calls only U1's `Clock.today()`, so the change will apply to U3 automatically once the reviewed cross-unit pull request is merged. Until then, Codespaces runs use `TZ=America/New_York` (U3-X4).

---

## 13. Extension Compliance

### Security Baseline

| Rule | Status | Notes |
| --- | --- | --- |
| SECURITY-01 | Compliant | HTTPS to all services; disk encryption per U1-S17 |
| SECURITY-02, -06, -07 | N/A | No network intermediaries, cloud permissions or network configuration |
| SECURITY-03 | Compliant | Section 8 |
| SECURITY-04 | Compliant | U1 headers on every U3 page |
| SECURITY-05 | Compliant | Request models with limits; 1 MB body limit; strict JSON reads |
| SECURITY-08 | Compliant / partly N/A | U1 Origin and Host checks; no user accounts |
| SECURITY-09 | Compliant | Existing error catalog; unreadable plans show a fixed message (section 5) |
| SECURITY-10 | Compliant | No new runtime dependency in U3 |
| SECURITY-11 | Compliant | Fixed Nominatim host and encoded query (section 6); notice v2 gating; misuse cases in the functional design |
| SECURITY-12 | N/A (except credentials) | Key only from `.env`; fixtures contain no secrets or personal data |
| SECURITY-13 | Compliant | Strict models for AI output, curated content and stored plan JSON |
| SECURITY-14 | Partly N/A | U1 log retention; no alerting for a local app |
| SECURITY-15 | Compliant | Single transaction; fail closed; unreadable plans handled without crashing |

### Property-Based Testing

| Rule | Status | Notes |
| --- | --- | --- |
| PBT-01 | Compliant | Properties in the functional design |
| PBT-07 | Compliant (planned) | Generators in `tests/strategies/u3.py` extending U1 and U2 |
| PBT-08, PBT-09 | Compliant (planned) | U1 Hypothesis profiles and seeds |
| PBT-02 to PBT-06, PBT-10 | N/A at this stage | Tests are written in Code Generation |
