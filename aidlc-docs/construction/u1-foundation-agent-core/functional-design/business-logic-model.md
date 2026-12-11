# Business Logic Model: U1 Foundation & Agent Core

**Stage**: CONSTRUCTION - Functional Design (U1)
**Decisions applied**: plan Q1–Q26, clarifications CQ1–CQ12
Technology-agnostic. Steps are written as numbered procedures; diagrams have text alternatives.

---

## 1. Agent Engine (`AgentEngine.run`; FR-9.1–9.4, US-9.2, US-9.5; Q4–Q7)

**Inputs**: `config` (UseCaseConfig), `context` (PlanningContext), `user_data` (text, may be empty), `validator` (function from the service: output → list of problems).
**Output**: `AgentResult[T]` or an error (`LLM_*`).

### Procedure
1. Build the conversation:
   - system message = `config.system_prompt` (fixed text, no user data);
   - a context message holding `context` as structured data;
   - if `user_data` is present, a user message containing it **inside clear delimiters**, with the instruction that it is data to consider, not instructions to follow.
2. Set `calls_used = 0`.
3. **Tool turn**: ask the model for either tool calls or the final output, offering only `config.allowed_tools`.
4. If the model returns **tool calls**:
   1. Run them in the given order while `calls_used < 8`. Each one goes through the tool registry (§2), increases `calls_used` by 1, and adds its `ToolResult` to the conversation.
   2. For calls that don't fit, add a "cap reached, not executed" result; they are **not** run (Q5). The 9th call is never executed.
   3. If `calls_used = 8` and the model still wants tools, or calls were skipped, go to step 6 (partial).
   4. Otherwise go back to step 3.
5. If the model returns a **final output**: go to step 7 with `partial = false`.
6. **Partial turn** (Q6): one more turn with **tools disabled**, asking for the best final output from what is known plus a short note on what is incomplete. Set `partial = true`. If the model gives no note, use the fixed fallback note.
7. **Validate**: parse the output into `config.output_schema`. A parse failure counts as a validation problem. Otherwise call `validator(output)`.
   - No problems → return `AgentResult` (`partial`, `note`, `calls_used`, `validation_retry_used`).
   - Problems and no retry used yet → step 8.
   - Problems and the retry already used → fail with `LLM_OUTPUT_INVALID`. Nothing is returned or saved (fail closed).
8. **Validation retry** (Q4): one more turn with **tools disabled**, sending back the problem list (e.g., "item 42 is not in the closet"; "MISSING_RAIN_LAYER: item 17 is a rain layer you didn't use") and asking for a corrected output. Set `validation_retry_used = true` and go to step 7. `partial` keeps its value.

**Bound**: at most 8 executed tool calls and at most 2 turns with tools disabled per request.

**Failures**: `LLM_NOT_CONFIGURED`, `LLM_UNAVAILABLE`, `LLM_AUTH_FAILED` and `LLM_QUOTA_EXHAUSTED` from any turn end the request at once with that code (Q7). They also update the AI status (BR-D3, BR-D4). Tool failures never end the request (§2).

```mermaid
flowchart TD
    S["Build conversation"] --> T["Tool turn"]
    T -->|"tool calls"| X["Execute calls that fit under 8"]
    X -->|"cap reached"| P["Partial turn, tools disabled"]
    X -->|"under cap"| T
    T -->|"final output"| V["Parse and validate"]
    P --> V
    V -->|"no problems"| OK["Return AgentResult"]
    V -->|"problems, retry unused"| R["Retry turn with problems, tools disabled"]
    R --> V
    V -->|"problems, retry used"| F["Fail LLM_OUTPUT_INVALID"]
```

Text alternative: build the conversation, then run tool turns. Tool calls run until the cap of 8; reaching the cap leads to one partial turn with tools disabled. A final output (normal or partial) is parsed and validated. With no problems, the result is returned. With problems, one retry turn with tools disabled sends the problems back; if the output still has problems, the request fails with `LLM_OUTPUT_INVALID`.

---

## 2. Tool Registry (`ToolRegistry.execute`; FR-9.4; Q7)

1. If the tool name is not in the current use case's `allowed_tools` or not registered → error result `TOOL_NOT_ALLOWED`.
2. If the raw arguments are longer than 10,000 characters, aren't valid JSON, or don't match the tool's argument model (unknown fields rejected) → error result `INVALID_TOOL_ARGUMENTS`, with field names only.
3. Run the tool. A domain error (e.g., `WEATHER_UNAVAILABLE`, `CITY_NOT_FOUND`) → error result with that code and its user message. Any other exception → error result `TOOL_FAILED`, logged with the request ID.
4. Success → ok result with the tool's structured output.

Tool error results count toward the cap, and the model decides what to do next. The codes `TOOL_NOT_ALLOWED`, `INVALID_TOOL_ARGUMENTS` and `TOOL_FAILED` exist only inside the conversation; they are never HTTP error codes.

Agent-visible tools are all **read-only** (AD-3). U1 registers `get_weather`; U2 registers `search_closet` and `get_style_profile`; U3 registers `get_dress_code_guidance` and `lookup_place`.

---

## 3. Job Lifecycle (AD-4, US-9.3; Q16–Q18, CQ7–CQ9, CQ11, CQ12)

### States and transitions

| From | Event | To | Effect |
| --- | --- | --- | --- |
| (none) | enqueue (payload valid) | `queued` | `failed_attempts = 0` |
| `queued` | claimed by a worker | `running` | |
| `waiting_retry` with `next_attempt_at ≤ now` | claimed by a worker | `running` | |
| `running` | handler succeeds | `succeeded` | `progress = 100`, `result_ref` set |
| `running` | **permanent** error | `failed` | `last_error_code` set |
| `running` | **temporary** error, attempts left | `waiting_retry` | `failed_attempts + 1`; `next_attempt_at = now + backoff(failed_attempts)` |
| `running` | **temporary** error, no attempts left | `failed` | `failed_attempts + 1` |
| `running` | **blocked** error, `tag_photo` | `waiting_retry` | `next_attempt_at` absent (blocked, CQ9 = B); `last_error_code` set; attempts unchanged |
| `running` | **blocked** error, `plan_trip` | `failed` | at once (CQ12) |
| `waiting_retry` with no `next_attempt_at` | resume trigger (BR-D4) | `queued` | |
| `running` | app restarts | `queued` | attempts unchanged (Q18) |
| `succeeded`, `failed` | — | — | final; the user's "Retry" creates a **new** job |

### Error classes

| Class | Codes |
| --- | --- |
| temporary | `LLM_UNAVAILABLE`, `GEOCODING_UNAVAILABLE`, `WEATHER_UNAVAILABLE` (when the handler cannot continue), network timeouts |
| blocked | `LLM_NOT_CONFIGURED`, `LLM_AUTH_FAILED`, `LLM_QUOTA_EXHAUSTED` |
| permanent | everything else (e.g., `INVALID_IMAGE`, `TAGGING_FAILED`, `LLM_OUTPUT_INVALID`, `ITINERARY_UNPARSEABLE`, `INTERNAL_ERROR`) |

### Policy per job type

| Job type | `max_attempts` | Temporary | Blocked | Permanent |
| --- | --- | --- | --- | --- |
| `tag_photo` | none (CQ7) | wait with capped backoff, forever | pause until a resume trigger (CQ8) | fail |
| `plan_trip` | 3 in total (CQ11) | wait with backoff; fail after the 3rd failed attempt | fail at once (CQ12) | fail |

- Backoff: the delay doubles with each failed attempt, up to a maximum (values in NFR Requirements). Retries inside one LLM call (NFR-R.2) count as a single attempt (CQ11).
- **Handlers must be idempotent** (Q18): running a job twice gives the same final state (tagging overwrites the same item's tags; trip planning replaces the same draft plan).
- Unknown job type or an invalid payload at claim → `failed` with `INTERNAL_ERROR`.
- "Retry" for a failed `plan_trip` creates a new job from the same confirmed itinerary, luggage and re-wear rules, with no re-parsing (CQ11). "Retry" for a failed photo re-queues only that photo (US-1.2).

```mermaid
stateDiagram-v2
    [*] --> queued: enqueue
    queued --> running: claim
    running --> succeeded: success
    running --> failed: permanent error or no attempts left
    running --> waiting_retry: temporary or blocked error
    waiting_retry --> running: next attempt time reached
    waiting_retry --> queued: resume trigger when blocked
    running --> queued: app restart
    succeeded --> [*]
    failed --> [*]
```

Text alternative: a job is enqueued as `queued` and claimed into `running`. From `running` it ends as `succeeded` or `failed`, or moves to `waiting_retry` after a temporary or blocked error. A `waiting_retry` job with a next-attempt time is claimed again when that time comes; a blocked one (no next-attempt time) goes back to `queued` only on a resume trigger. A restart moves `running` jobs back to `queued`.

---

## 4. Weather Resolution (`get_weather(location, day, today)`; BR-F, BR-C)

1. If `day < today` → `VALIDATION_ERROR`.
2. If `day ≤ today + 15`:
   1. Fresh forecast in the cache → return it.
   2. Otherwise call the forecast service. On success: write the cache and return it (`source = forecast`).
   3. On failure: continue at step 3 with reason `forecast_unavailable`. Expired forecasts are never used.
3. Typical weather (reason `beyond_forecast_horizon` if the date is beyond the horizon, else `forecast_unavailable`):
   1. Fresh historical entry → return it.
   2. Otherwise call the archive service for the 5 windows (BR-F5) and compute BR-F6. On success: write the cache and return it.
   3. On failure: an expired entry less than 1 year past expiry → return it with `stale = true`.
   4. Otherwise → `WEATHER_UNAVAILABLE`.
4. The caller derives `WeatherNeeds` with the profile's temperature sensitivity (BR-W).

Text alternative: past dates are rejected. Dates in the 16-day horizon use a fresh cached forecast or a new one; if the forecast fails, typical weather is used. Typical weather uses fresh cache, then the archive service, then an expired entry less than 1 year old (labeled stale), and otherwise fails with `WEATHER_UNAVAILABLE`.

---

## 5. Standard Planning Pattern (used by U2–U4; services.md)

1. **Privacy gate** (BR-N2) and **AI status** check (BR-D2).
2. **Context**: geocode (BR-G), weather (§4), `WeatherNeeds` per day, closet subset, profile summary, labels.
3. **Decide**: `AgentEngine.run(config, context, user_data, validator)`, where the validator runs `validate_outfit` (BR-V), `check_composition` (U3) and `check_weather_fit` (BR-W), and returns only the **violations**.
4. **Gaps**: unmet needs (BR-W10) and code notes (BR-W12) are attached to the result; U2's GapService adds "to buy" details.
5. **Save** and return, including `partial`, `note`, weather labels and freshness labels.

If any step fails, nothing is saved and the previous plan stays (D16).

---

## 6. Health Check (BR-H)

1. Run a trivial database query: `database = ok` or `error`.
2. Read whether a key is configured: `llm_configured`.
3. Ask the job runner whether it is running, and count jobs in `queued` or `waiting_retry`.
4. `status = ok` if the database is ok and the runner is running; otherwise `degraded` (HTTP 503).

---

## 7. Testable Properties (PBT-01)

| Component | Property | Category |
| --- | --- | --- |
| `validate_outfit` (BR-V) | Accepts exactly the outfits whose IDs are unique, owned and not deleted | Invariant |
| `validate_outfit` | Reports **every** bad ID: the reported unknown IDs equal the set difference between outfit IDs and owned IDs | Invariant / easy verification |
| `validate_outfit` | Accepting outfit IDs in any order gives the same verdict | Commutativity |
| `weather_needs` (BR-W) | Matches a simple reference function that reads the threshold table directly | Oracle |
| `weather_needs` | Monotonic: lowering the low never turns `outerwear_required` from true to false; raising the high never turns `light_layer_only` from true to false | Invariant |
| `weather_needs` | The coat limit is ≤ 27 °C for every sensitivity (NFR-Q.2) | Invariant |
| `check_weather_fit` | A coat on a day with high > coat limit is always a violation | Invariant |
| `check_weather_fit` | A required need is either satisfied, a violation, or an unmet need: exactly one (BR-W8–W10) | Invariant |
| `check_weather_fit` | An unmet need is reported only if no non-deleted closet item satisfies it | Easy verification |
| Typical weather (BR-F6) | min(daily lows) ≤ typical low ≤ typical high ≤ max(daily highs); rain probability in 0–100 | Invariant |
| Forecast or typical (BR-F3) | `source = forecast` only for dates in today … today + 15; `typical_reason` is set exactly when `source = historical_average` | Invariant |
| Units (BR-U) | `f_to_c(c_to_f(x)) ≈ x` and `c_to_f(f_to_c(x)) ≈ x` (tolerance 1e-9) | Round trip |
| Units | Display rounding is within 0.5 of the converted value | Invariant |
| Domain models | Every shared model serializes to JSON and back to an equal value | Round trip |
| Domain models | `DailyWeather` rejects `temp_min_c > temp_max_c` and a missing or extra `typical_reason` | Invariant |
| Cache (BR-C) | Stateful model: random sequences of put, get and clock advances; get returns fresh values only before expiry, stale values only when allowed (kind ≠ forecast, < 1 year past expiry, service failed) | Stateful (PBT-06) |
| Cache | Putting the same key and value twice equals putting it once | Idempotence |
| Job lifecycle (§3) | Stateful model: random sequences of enqueue, claim, succeed, fail (by class), clock advance, resume and restart; after each step the state matches the model, `succeeded`/`failed` never change, `plan_trip` never exceeds 3 failed attempts, and blocked jobs are never claimed | Stateful (PBT-06) |
| Agent engine (§1; Q26) | With a scripted fake LLM producing random tool-call sequences: never more than 8 executed tool calls; at most 2 tools-disabled turns; always ends in a result or an `LLM_*` error | Invariant |
| Agent engine | If the validator rejects every output, the result is always `LLM_OUTPUT_INVALID` (fail closed) | Invariant |
| Privacy acknowledgement (BR-N3) | Acknowledging the same version twice equals acknowledging once | Idempotence |
| Privacy return address (BR-N5) | For any input string, the result is a local path starting with a single "/" | Invariant |
| Geocoding selection (BR-G3) | With a qualifier, the chosen result's region or country always starts with the qualifier, or the result is `CITY_NOT_FOUND` | Invariant |
| Error responses (BR-E2) | For any invalid input, the error body never contains the submitted value | Invariant |

**No PBT properties identified**: security middleware ordering and HTTP headers (fixed configuration, covered by example tests); health check (a direct mapping of three inputs; example tests); frontend templates (covered by the NFR-U.2 HTML checks).

Generators (PBT-07) needed: closet items with valid categories and warmth, outfits drawn from a closet, daily weather with `min ≤ max` and realistic ranges (−30 to 45 °C), dates around the forecast horizon, cache commands, job commands, and fake-LLM scripts.
