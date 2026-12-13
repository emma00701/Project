# U3 Shared-Contract Review Checklist

**Unit**: U3 Daily, Occasion & Refine (owner: Katherine Yang)
**Reviewers needed**: May Wu, Emma Dai and Katherine Yang (all three)
**Rule**: shared-contract changes are additive. No U1 or U2 model, enum value, error code, table or interface changes. Each change is listed here with what to check.

This checklist covers two review rounds:

| Part | Branch | Contents |
| --- | --- | --- |
| A | `u3-shared-contracts` (from `main`) | Code Generation Step 1: U3 models, U3 tables, privacy notice v2 |
| B | `u3-daily-occasion-refine` | Code Generation Step 11: wiring in `container.py` and `main.py` |

**Not in either part**: the timezone change (`timezone-proposal.md`). It gets its own branch and pull request only after the U1, U2 and U4 reviews (U3-X2).

---

## Part A: `u3-shared-contracts`

| # | File | Change | Additive? | What to check |
| --- | --- | --- | --- | --- |
| A1 | `src/closetcast/domain/models.py` | New section "U3: daily, occasion and refinement", placed before "health". Enums: `DailyTarget`, `OutfitRole`, `ExceptionKind`, `EventSetting`, `GuideType` (18), `GuidanceSource`, `PlaceType` (8), `PlaceNormSource`, `PlaceConfidence`, `MissingCategory`. Agent output: `OutfitException`, `OutfitChoice`, `DailyOutput`, `LowConfidenceGuidance`, `OccasionOutput`, `ParsedEvent`. Guidance and places: `DressCodeGuidance`, `PlaceInfo`, `PlaceNorms`. Requests: `DailyRequest`, `WornMark`, `EventInput`, `ConfirmedEvent`, `RefineRequest`. Saved plans: `SavedOutfit`, `DailyPlan`, `OccasionPlan`, `OccasionSummary`, `UnreadablePlan`. Context: `ContextOutfit`, `U3PlanningContext(PlanningContext)` | Yes | Names don't clash with U4's planned models. `U3PlanningContext` uses U1's documented extension point and leaves `closet` empty. U4 can reuse `OutfitChoice`, `OutfitException`, `PlaceInfo` and `PlaceType` |
| A2 | `src/closetcast/domain/models.py` | Import of `BeforeValidator` from pydantic | Yes | No behavior change |
| A3 | `src/closetcast/domain/models.py` | `PrivacyNotice.other_services: tuple[str, ...] = ()` | Yes (optional field with a default) | Existing `PrivacyNotice(version, items_sent)` calls still work |
| A4 | `src/closetcast/db/tables.py` | New tables `daily_plans` (`day` unique), `occasion_plans` (`event_date` indexed, `title`), `plan_items` (primary key: kind, plan, item; index on item), `plan_needs` (primary key: kind, plan, day; index on day). Created at startup by the existing `create_tables()` | Yes | No foreign key to `closet_items` on `plan_items`, on purpose: deleted items stay in the closet table anyway (FR-1.7). U4 adds its own trip tables in the same style |
| A5 | `src/closetcast/domain/privacy.py` | **U1 content change** (U3-S7): `NOTICE.version` goes from 1 to 2, and `other_services` gets one line: "Venue names you enter for events, with their city, are looked up on OpenStreetMap (Nominatim)." The six OpenAI items are unchanged | Content change to U1 | Everyone who accepted version 1 is asked to accept again before the next AI action (BR-N4). This is the intended effect: venue lookups ship only with this notice |
| A6 | `src/closetcast/web/templates/privacy_notice.html` | Shows the `other_services` list under "Some features also use other services", only when the list isn't empty | Yes | Page passes the accessibility check |
| A7 | `tests/unit/domain/test_privacy.py` | **U1 test change**: expects version 2, plus a new test for the OpenStreetMap line | Follows A5 | Only the version number changed in the existing test |
| A8 | `tests/unit/services/test_privacy_service.py` | **U1 test change**: the "version bump" check now bumps to `current + 1` instead of a hard-coded 2, so it still tests BR-N4 | Follows A5 | Same rule tested |
| A9 | `tests/strategies/u3.py`, `tests/unit/property/test_u3_models_props.py`, `tests/integration/test_u3_privacy_notice.py` | New U3 tests: JSON round trips for the new models, model rules, the notice v2 page and "accepted v1 is not enough" | New files | None |

**Checks run on the branch** (2026-12-13): ruff, ruff format check and `mypy --strict` clean; `HYPOTHESIS_PROFILE=ci pytest --cov`: 696 passed, total coverage 90.88% (limit 60%); domain 99% and tools 95% (limits 80%).

### Part A sign-off

- [x] May Wu (U2 owner): approved 2026-12-13. Notes: "No further concerns."
- [x] Emma Dai (U4 owner): approved 2026-12-13. Notes: "No further concerns."
- [x] Katherine Yang (U3 owner): approved 2026-12-13. Notes: none

---

## Part B: wiring on `u3-daily-occasion-refine` (Code Generation Step 11)

Row B2 (`main.py`) was added in Code Generation Step 14 and completed in Step 15, when the page routes exist.

| # | File | Change | Additive? | What to check |
| --- | --- | --- | --- | --- |
| B1 | `src/closetcast/container.py` | New `AppContainer` fields `knowledge`, `plan_store`, `places`, `daily`, `occasions` and `refinement`. The curated content is loaded with `load_knowledge()` when the container is built, so a bad file stops startup. A `PlanRepository` is created and registered with U2's `plans.add_usage` and `plans.add_needs`. One Nominatim `MinIntervalLimiter` (1 request a second) and a `PlaceLookup`. The tools `get_dress_code_guidance` and `lookup_place` are registered, and the four U3 use cases are added. | Yes. `engine`, `context_builder`, `deadline`, `profile` and `gaps` are now made as local variables before the `AppContainer(...)` call, so U3 can share the same objects. Their constructor arguments are unchanged. No U1 or U2 field, type or call was removed or renamed. | U2's gaps page and item deletion now see U3 plans through the registered usage and needs contracts (`has_plans`, `is_item_used`). The tool registry has two more tools; no U2 use case lists them. The U1 and U2 tests pass unchanged (881 passed, 2026-12-13). |
| B2 | `src/closetcast/main.py` | New extension `add_daily_occasions`, added to `EXTENSIONS` after U2's. It mounts the U3 JSON routers (`/api/outfits/daily`, `/api/occasions`) and, from Step 15, the `/today` and `/occasions` page routers. The import of `api.routes` now lists `occasions` and `outfits`. | Yes. Startup order, middleware, error handlers and U2's extension are unchanged. U3 routes get U1's default 1 MB body limit; no route gets a larger one. | The `/today` and `/occasions` placeholders disappear because `add_placeholders` runs last and skips claimed paths; no placeholder code changed. Every U3 POST route is covered by U1's Origin check (tests in `tests/integration/test_u3_api.py`). |

### Part B sign-off

- [x] May Wu (U2 owner): approved 2026-12-13. Notes: "No further concerns."
- [x] Emma Dai (U4 owner): approved 2026-12-13. Notes: "No further concerns."
- [x] Katherine Yang (U3 owner): approved 2026-12-13. Notes: none
