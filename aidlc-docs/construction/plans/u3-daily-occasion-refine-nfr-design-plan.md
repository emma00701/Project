# NFR Design Plan: U3 Daily, Occasion & Refine

**Stage**: CONSTRUCTION - NFR Design (U3)
**Unit**: U3 Daily, Occasion & Refine (owner: Katherine Yang)
**Inputs**:
- U3 NFR requirements (approved 2026-12-12T23:53:08Z) and functional design (approved 2026-12-12T23:42:09Z);
- `timezone-proposal.md`;
- U1 and U2 NFR design;
- the code on `main`. U1 already provides `CacheRepository` with a `places` kind (30 days, usable up to 1 year after expiry on failure), `MinIntervalLimiter` (not yet created in the container), the shared HTTP client with U1's `User-Agent`, `Database.session_scope()` transactions and `asyncio.to_thread`.

**Extensions in force**: Security Baseline (enabled), Property-Based Testing (enabled, full)

---

## Part A: Category Review

Each category was checked for open choices. Where U1, U2 or the U3 requirements already decide the pattern, nothing is asked.

| Category | Pattern already decided | Still open |
| --- | --- | --- |
| Resilience | U1 timeouts, retries and 60 s deadline; plan and gaps in one transaction; last save wins; saved plan kept on any failure; generic place guidance on failure (U3-R1 to R6) | Nominatim retry: **Q4**. Saved plans that can no longer be read: **Q2** |
| Scalability | Not applicable: one local user, up to 500 items, hundreds of plans. Fallback context limit (25 per category) already defined (U3-SC3) | None |
| Performance | One AI turn per request, no tools (U3-P3); cache before limiter for places; pure validators (U3-P5) | Plan storage shape: **Q1**. Compact closet model: **Q3**. How speed is measured: **Q5** |
| Security | U1 middleware; delimited user data; strict output models; logging rules (U3-S1 to S8); notice v2 shipped with venue lookups (U3-S7) | Live scenario inputs (no personal data or real weather in records): **Q6** |
| Logical components | U1 container, `AgentEngine`, `UseCaseRegistry`, `ToolRegistry`, `LLMClient`, `ContextBuilder`, `CacheRepository`, `MinIntervalLimiter`, `Deadline`; U2 `ClosetSearch`, `ProfileService`, `GapService`, `PlanSources`. U3 adds services, validators, the knowledge loader, the place lookup and `PlanRepository`. No queue, new cache or circuit breaker | None beyond Q1 and Q3 |

### Assumptions (tell Claude if any is wrong)

1. Curated content (`dress_codes.json`, `place_norms.json`) is read once at startup into immutable models and kept in memory.
2. Place lookups check the cache **before** waiting for the limiter, so cached venues never wait.
3. U3 creates **one** Nominatim `MinIntervalLimiter` (1 s) in the container, shared by U3 and later U4.
4. Validators and context building run on the event loop (they take under 50 ms). Only database calls use U1's existing session pattern.
5. Each U3 request writes one log line at the end, with the fields of U3-S4.

---

## Part B: Checklist

- [x] B1. Analyze answers; create a clarification file if any answer is unclear
- [x] B2. Check the decisions against earlier documents; list and apply needed updates
- [x] B3. `nfr-design-patterns.md`: request pipeline, validation retry, storage and transactions, place lookup with cache and limiter, curated content loading, privacy notice v2 gating, logging, measurement and scenario harness, testing seams
- [x] B4. `logical-components.md`: U3 components, locations, interfaces, startup order, shared-file changes (U3 shared-contract PR and the separate timezone PR), contracts for U4
- [x] B5. Validate diagrams; Security Baseline and PBT compliance summary; present the completion message

---

## Part C: Questions

Write the letter after each `[Answer]:` tag. The recommended option comes first.

## Question 1 (Performance and logical components: storing plans)
How should saved plans be stored in SQLite?

A) **(Recommended)** One row per plan with its content as checked JSON (the Pydantic model), plus two small index tables:
- `plan_items` (plan kind, plan ID, item ID), which answers `is_item_used` quickly;
- `plan_needs` (plan kind, plan ID, day, needs), which answers `upcoming_needs`.

The daily table has a unique date. All three are written in one transaction.

B) Fully split tables (outfits, outfit items, exceptions, gaps, guidance). This is more tables and more code for data that is always read whole.

C) JSON only, with no index tables. `is_item_used` and `upcoming_needs` would read every plan.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2 (Resilience: a saved plan that can't be read)
If a later code change makes an old saved plan's JSON invalid, what should happen when it is opened?

A) **(Recommended)** Each plan row stores a format version. A plan that can't be read shows "This plan can't be displayed. Plan it again." and is logged with its ID only. Lists skip its details but still show its date or title. The app never crashes, and nothing is deleted automatically.

B) Show the generic error page (`INTERNAL_ERROR`).

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3 (Performance: the compact closet for the AI)
U3-SC2 sends every item in a compact form. U2 already has `ClosetItemSummary` with ID, description (which includes colors and pattern), category, warmth, formality, rain suitability, seasons, and "recently worn" and "avoided color" flags. Its "recently worn" flag is based on today, not the plan's date.

A) **(Recommended)** Reuse U2's `ClosetItemSummary` model without changing it. U3 fills it in itself, setting "recently worn" from its own date window (BR-VA1), and sends disliked pairs as a separate list. No U2 change.

B) A new U3 model with separate color and pattern fields and an "in a disliked pair" flag.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4 (Resilience: Nominatim errors)
U1 retries Open-Meteo once, but no rule covers Nominatim. What should a failed lookup do?

A) **(Recommended)** No retry. One attempt with the 10 s timeout. On failure, use an expired cache entry if it is less than a year past expiry (labeled), otherwise generic guidance (BR-PN5). This respects Nominatim's usage policy and keeps occasion planning fast.

B) One retry after 1 s, like Open-Meteo, then the same fallbacks.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5 (Performance: how the speed targets are measured)
U3-P1 needs the median of 5 live runs for daily, occasion, refinement and parsing.

A) **(Recommended)** A live test module (`@pytest.mark.live`, `RUN_LIVE_TESTS=1`) using a fixed synthetic closet and profile. It runs each request type 5 times and prints the median time and token counts per type. It records no prompt or response text. The results are copied into Build and Test with the model names.

B) Time requests by hand in the browser.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6 (Quality: inputs for the live scenarios)
The 20 live weather scenarios (U3-Q1) and the AI-judged scenarios (U3-Q3) need conditions such as a 30 °C day or 80% rain, which real December weather won't give.

A) **(Recommended)** Use the **real AI** with **fixed, injected weather** (a fake weather service) and a **fixed synthetic closet and profile** (no photos, no personal data). Place lookups for US-5.5 use the recorded Nominatim response. Results are repeatable apart from the AI, and nothing private is sent or recorded.

B) Use the real AI with real weather and real place lookups, and choose cities whose current weather fits.

C) Other (please describe after [Answer]: tag below)

[Answer]: A
