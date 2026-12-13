# Component Methods: ClosetCast

Signatures are Python-style and indicative. Types ending in `Request`/`Result`/`Plan` are Pydantic models in `domain/models.py` (fields are defined in Functional Design). All methods are `async` unless marked *(sync, pure)*. **Detailed business rules are deferred to Functional Design**; this document fixes names, inputs, outputs and errors so units can be built in parallel.

---

## Shared Interfaces (Protocols)

```python
class LLMClient(Protocol):
    async def structured(
        self, *, model_role: Literal["fast", "agent"], system: str,
        user_parts: list[TextPart | ImagePart], schema: type[T],
    ) -> T: ...
    async def tool_turn(
        self, *, system: str, messages: list[AgentMessage],
        tools: list[ToolDeclaration], output_schema: type[T],
    ) -> ToolCallRequest | FinalOutput[T]: ...
    # Raises LLMNotConfiguredError, LLMUnavailableError, LLMAuthFailedError,
    #        LLMQuotaExhaustedError, LLMOutputInvalidError (updated 2026-12-11, U1 FD)

class Clock(Protocol):
    def today(self) -> date: ...   # injectable for deterministic tests
```

## C6 Agent Engine

| Method | Input | Output | Notes |
| --- | --- | --- | --- |
| `AgentEngine.run(config, context, user_data, validator)` | `UseCaseConfig`, pre-gathered `PlanningContext`, delimited user text, `validator: Callable[[T], list[str]]` supplied by the service (updated 2026-12-11, U1 FD Q4) | `AgentResult[T]` (`output: T`, `partial: bool`, `note: str \| None`, `tool_calls: int`, `validation_retry_used: bool`) | Enforces the 8-call cap; user data never goes into the system prompt; on validator problems, one corrective turn with tools disabled, then `LLM_OUTPUT_INVALID` |
| `UseCaseConfig` (dataclass) | `name`, `system_prompt`, `allowed_tools`, `output_schema`, `model_role` | — | Configs: `DAILY`, `OCCASION`, `TRIP`, `REFINE` (`GAP_DETAILS` removed; gap text uses templates) (updated 2026-12-12, U2 Functional Design). `REFINE` is one config per plan kind, because a config has one output shape: `refine_daily`, `refine_occasion` (U3), `refine_trip` (U4) (updated 2026-12-12, U3 Functional Design) |

## C7 Tool Registry

| Method | Input | Output |
| --- | --- | --- |
| `register(name, args_model, fn, description)` *(sync)* | tool definition | — |
| `declarations(names)` *(sync)* | allowed tool names | `list[ToolDeclaration]` |
| `execute(name, raw_args)` | name + raw JSON from the LLM | `ToolResult` (ok data or structured error); rejects unknown tools and invalid arguments |

**Agent-visible tools (all read-only)**: `search_closet`, `get_style_profile`, `get_dress_code_guidance`, `get_weather`, `lookup_place`. `geocode`, `optimize_packing` and `build_search_link` are called by services, not exposed to the agent (AD-1, AD-7). Functional Design may adjust the agent-visible subset per use case. U3 (updated 2026-12-12, U3 Functional Design review): `daily`, `occasion`, `refine_daily` and `refine_occasion` have **no** agent tools (empty `allowed_tools`), because code puts the whole ranked closet, profile summary, weather, guidance and place norms in the context. U3 calls `get_dress_code_guidance` and `lookup_place` from code. All the tools stay registered for U4.

## C9 Tools

| Function | Input | Output | Errors |
| --- | --- | --- | --- |
| `geocode(city)` | `str` (≤ 100) | `GeoLocation` (name, country, lat, lon) | `CITY_NOT_FOUND`, `GEOCODING_UNAVAILABLE` |
| `get_weather(location, day, today)` | `GeoLocation`, `date`, `date` | `DailyWeather` (`source`: forecast \| historical_average) | `WEATHER_UNAVAILABLE` |
| `get_forecast(...)` / `get_typical_weather(...)` | as above | `DailyWeather` | used by `get_weather` |
| `lookup_place(name, city)` | `str`, `str` | `PlaceInfo` (place_type, confidence) or `None` | never raises on not-found; `PLACES_UNAVAILABLE` on failure |
| `get_dress_code_guidance(event_or_venue_type)` | `str` | `DressCodeGuidance` (`source`: curated \| llm_low_confidence) | Updated 2026-12-12, U3 Functional Design: the tool returns curated guidance for one of the 18 guide types, or nothing. Low-confidence guidance is produced in the `occasion` agent's output, not by this tool. |
| `search_closet(filters)` | `ClosetFilters` | `ClosetSearchResult` (ranked items, at most 10 per category, plus disliked pairs) (updated 2026-12-12, U2 Functional Design) | `CLOSET_EMPTY` |
| `get_style_profile()` | — | `StyleProfileView` (profile + ratings summary) | `PROFILE_MISSING` |
| `optimize_packing(plan, luggage, rewear_rules)` | `TripPlan`, `LuggageSize`, `RewearRules` | `PackingResult` | — |
| `build_search_link(item)` *(sync)* | `GapSuggestion` | `str` (URL) | — |
| `parse_itinerary(text, start_date)` | `str` (≤ 20,000), `date \| None` | `ParsedItinerary` | `ITINERARY_UNPARSEABLE` |
| `parse_event(text)` | `str` (≤ 2,000) | `ParsedEvent` (missing fields listed) | — |
| `tag_photo(image_bytes, mime)` | bytes, str | `ClothingTags` | `TAGGING_FAILED`, LLM errors |

## C10 Domain *(all sync, pure)*

| Function | Input | Output |
| --- | --- | --- |
| `validate_outfit(outfit, closet_ids)` | `Outfit`, `Iterable[int]` | `Outfit` or raises `UNKNOWN_CLOSET_ITEM` / `DUPLICATE_CLOSET_ITEM` |
| `check_composition(outfit, items, needs)` | `Outfit`, `list[ClosetItem]`, `OutfitNeeds` | `list[CompositionIssue]` (D8) |
| `check_weather_fit(outfit, items, weather, sensitivity)` | `Outfit`, `list[ClosetItem]`, `DailyWeather`, `TemperatureSensitivity` | `WeatherFitResult` (violations and unmet needs; NFR-Q.2; updated 2026-12-11, U1 FD) |
| `weather_needs(weather, sensitivity)` | `DailyWeather`, `TemperatureSensitivity` | `WeatherNeeds` (outerwear required, light layer only, rain layer required) (added 2026-12-11, U1 FD) |
| `recently_worn(worn_log, day, window_days=3)` | … | `set[int]` (A3) |
| `rank_items(items, preferences, recently_worn)` | … | `list[ClosetItem]` (D9, D10) |
| `optimize_packing(days, items, budget, rewear_rules)` | `list[DayOutfit]`, `list[ClosetItem]`, `LuggageBudget`, `RewearRules` | `PackingResult` (checklist, matrix, overflow explanation); deterministic |
| `detect_gaps(needs, items)` | `list[DayNeeds]`, `list[ClosetItem]` (updated 2026-12-12, U2 Functional Design) | `list[Gap]` (type, required attributes, covered days, priority) |
| `c_to_f(c)` / `f_to_c(f)` | `float` | `float` |

## C11 Repositories

| Repository | Key methods |
| --- | --- |
| `ClosetRepository` | `add(item)`, `get(id)`, `list(filters)`, `update(id, changes)` (writes change log), `delete(id)` (soft-marks in plans), `ids()` |
| `ProfileRepository` | `get_profile()`, `save_profile(p)`, `add_rating(r)`, `ratings_summary(limit)`, `preferences()`, `log_worn(date, item_ids)`, `worn_log(since)`, `notice_acknowledged(version)`, `acknowledge_notice(version)` |
| `PlanRepository` | `get_daily(date)`, `save_daily(date, rec)`, `save_occasion(p)`, `get_occasion(id)`, `list_occasions()`, `save_trip(p)`, `get_trip(id)`, `list_trips()`, `save_packing(trip_id, r)`, `save_gaps(plan_ref, gaps)` |
| `JobRepository` | `create(type, payload)`, `claim_next(now)`, `update_progress(id, …)`, `complete(id, result)`, `fail(id, code)`, `schedule_retry(id, code, next_attempt_at \| None)`, `resume_blocked()`, `requeue_running()`, `counts()` (updated 2026-12-11, U1 FD) |
| `CacheRepository` | `get(kind, key, now) → CacheHit \| None` (fresh or expired-within-grace, with `fetched_at` and `stale`), `put(kind, key, value, ttl)` (updated 2026-12-11, U1 FD) |

## C12 Job Runner

| Method | Input | Output |
| --- | --- | --- |
| `enqueue(job_type, payload)` | `"tag_photo" \| "plan_trip"`, Pydantic payload | `job_id` |
| `get(job_id)` | `int` | `JobStatus` (status, progress, result ref, error code) |
| `start()` / `stop()` | — | — (lifespan hooks; `start` resumes pending jobs) |

## C5 Services

| Service | Methods (input → output) |
| --- | --- |
| `ClosetService` | `upload_batch(files) → BatchUploadResult` (≤ 20, validates, stores, enqueues tagging) · `list_items(filters) → list[ClosetItem]` · `update_tags(id, TagUpdate) → ClosetItem` · `add_manual(ManualItem) → ClosetItem` · `delete_item(id) → None` · `batch_status(batch_id) → BatchStatus` · `retry_tagging(photo_id) → JobStatus` · `dismiss_photo(photo_id) → None` (updated 2026-12-12, U2 Functional Design) |
| `TaggingService` (job handler) | `tag(photo_id)` (calls `tag_photo`; creates the item when it is clothing; on `not_clothing`, deletes the photo file and records the result) (updated 2026-12-12, U2 Functional Design) |
| `ProfileService` | `get() → StyleProfile` · `save(ProfileInput) → StyleProfile` (geocodes home city) · `rate(RatingInput) → Rating` · `mark_worn(date, item_ids) → None` · `acknowledge_privacy_notice() → None` |
| `DailyOutfitService` | `get_saved(target: Literal["today","tomorrow"]) → DailyRecommendation \| None` · `recommend(DailyRequest) → DailyRecommendation` (city override, plans; saves by date) · `regenerate(target) → DailyRecommendation` |
| `OccasionService` | `parse(text) → ParsedEvent` · `plan(ConfirmedEvent) → OccasionPlan` · `get(id)` · `list()` |
| `TripService` | `parse(text \| pdf, start_date) → ParsedItinerary` · `start_planning(ConfirmedItinerary, LuggageSize, RewearRules) → job_id` · `plan(job payload) → TripPlan` (job handler) · `get(id)` · `list()` · `update_rewear_rules(id, RewearRules) → PackingResult` |
| `PackingService` | `pack(trip_plan, luggage, rewear_rules) → PackingResult` (wraps the domain optimizer; adds "Buy before you go" from gaps) |
| `GapService` | `find(needs) → list[GapSuggestion]` · `upcoming() → list[GapSuggestion]` (domain detection + template text + search links). U3 and U4 provide `PlanNeedsSource.upcoming_needs(today)` and `PlanUsage.is_item_used(item_id)` (updated 2026-12-12, U2 Functional Design) |
| `RefinementService` | `refine_trip(id, feedback) → TripPlan` · `refine_occasion(id, feedback) → OccasionPlan` · `refine_daily(date, feedback) → DailyRecommendation` (re-validate, re-pack, keep the previous plan on failure) |
| `ContextBuilder` | `for_daily(location, date, plans) → PlanningContext` · `for_occasion(event) → PlanningContext` · `for_trip(itinerary) → PlanningContext` (geocode, weather per day, places, guidance, filtered and ranked closet) |
| `HealthService` | `check() → HealthStatus` (process, DB, LLM key configured: yes or no) |

## C3 / C4 Security

| Function / class | Purpose |
| --- | --- |
| `SecurityHeadersMiddleware` | Adds the NFR-S.3 headers |
| `HostAllowlistMiddleware` | Rejects Hosts other than `127.0.0.1` / `localhost` and the host of the optional `TRUSTED_ORIGIN` (400 `HOST_NOT_ALLOWED`) (updated 2026-12-11, U1 NFR Requirements) |
| `OriginCheckMiddleware` | Rejects state-changing requests whose `Origin` is missing or not in the allowed set (localhost origins plus the optional HTTPS `TRUSTED_ORIGIN`; no wildcards) (403 `ORIGIN_NOT_ALLOWED`); no CSRF token (updated 2026-12-11, U1 NFR Requirements) |
| `BodySizeLimitMiddleware` | Rejects bodies over the configured maximum (413) |
| `RequestIdMiddleware` | Assigns a request ID and binds it to the log context |
| Middleware order (added 2026-12-11, U1 NFR Design) | Outermost first: RequestId → SecurityHeaders → error catcher → HostAllowlist → BodySizeLimit → OriginCheck → routes. The error catcher also applies the shared header function to every response it builds |
| `validate_and_store_image(upload) → StoredImage` | Pillow check, EXIF strip, downscale, UUID name |
| `extract_pdf_text(upload) → str` | Size and page limits, pypdf |

## Error Codes (stable, initial set)
`INVALID_IMAGE`, `IMAGE_TOO_LARGE`, `BATCH_TOO_LARGE`, `PDF_TOO_LARGE`, `PDF_NO_TEXT`, `CITY_NOT_FOUND`, `PROFILE_MISSING`, `CLOSET_EMPTY`, `ITINERARY_UNPARSEABLE`, `EVENT_INCOMPLETE`, `UNKNOWN_CLOSET_ITEM`, `DUPLICATE_CLOSET_ITEM`, `LLM_NOT_CONFIGURED`, `LLM_UNAVAILABLE`, `LLM_OUTPUT_INVALID`, `WEATHER_UNAVAILABLE`, `PLACES_UNAVAILABLE`, `GEOCODING_UNAVAILABLE`, `TAGGING_FAILED`, `JOB_NOT_FOUND`, `PLAN_NOT_FOUND`, and (added 2026-12-11, U1 FD) `VALIDATION_ERROR`, `NOT_FOUND`, `HOST_NOT_ALLOWED`, `ORIGIN_NOT_ALLOWED`, `BODY_TOO_LARGE`, `PRIVACY_NOTICE_REQUIRED`, `LLM_AUTH_FAILED`, `LLM_QUOTA_EXHAUSTED`, `INTERNAL_ERROR`. The full catalog with HTTP status and user message is in `construction/u1-foundation-agent-core/functional-design/domain-entities.md`. Functional Design may add codes; existing codes never change meaning. U2 adds `ITEM_NOT_FOUND` and `PHOTO_NOT_FOUND` (updated 2026-12-12, U2 Functional Design).
