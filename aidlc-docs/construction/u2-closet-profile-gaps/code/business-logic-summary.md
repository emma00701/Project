# U2 Business Logic Summary

**Unit**: U2 Closet, Profile & Gaps
**Plan steps**: 2 to 4 (domain rules), 7 to 10 (tagging, tools, services, wiring)
**Stories**: US-1.1 to US-1.6, US-2.1 to US-2.3, US-7.1, US-7.2
**Created**: 2026-12-12

The rules in `domain/` are pure Python with no I/O. Tools and services apply them. Rule IDs refer to `functional-design/business-rules.md`. The only AI call in U2 is photo tagging.

## 1. Modules

| Module | Purpose |
|---|---|
| `domain/models.py` (extended) | Fixed lists (`Color`, `Pattern`, `Season`, `StyleTag`, ...) and U2 models (`ItemTags`, `TaggingResult`, `ClosetFilters`, `StyleProfile`, `Rating`, `DayNeeds`, `Gap`, `GapSuggestion`, ...) |
| `domain/errors.py` (extended) | `ITEM_NOT_FOUND`, `PHOTO_NOT_FOUND` |
| `domain/closet.py` | Labels, filter rules, page order |
| `domain/preferences.py` | Pair scores, ranking, disliked pairs, the profile shown to the agent |
| `domain/gaps.py` | Gap detection, merging, priority and suggestion text |
| `domain/tagging_accuracy.py` | Accuracy score for the labeled photos |
| `agent/prompts/tagging.py`, `tools/tagging.py` | Tagging prompt; `tag_photo(llm, jpeg)` returns a checked `TaggingResult` |
| `tools/closet_search.py` | `ClosetSearch` and the agent tool `search_closet` |
| `tools/style_profile.py` | `StyleProfileReader` and the agent tool `get_style_profile` |
| `tools/search_links.py` | `build_search_link`. Used by code, not offered to the agent |
| `services/tagging.py` | `tag_photo` job: photo to closet item |
| `services/closet.py` | Upload, progress tiles, retry, dismiss, and item add, edit, confirm, delete |
| `services/profile.py` | Save the profile, rate an outfit, log worn items |
| `services/gaps.py` | `GapService.find` (one plan) and `upcoming` (the gaps page) |
| `services/plan_sources.py` | The two contracts that U3 and U4 implement for their saved plans |
| `services/closet_cleanup.py` | Startup repair and cleanup of uploads |
| `services/context_builder.py` (extended) | `wardrobe()`: the ranked closet and profile text for planning |

## 2. Rule-to-Function Map

| Rules | Function or type | Notes |
|---|---|---|
| BR-PU1 to BR-PU7 | `ClosetService.require_ai_allowed`, `upload_batch` | Privacy notice, then AI configuration, then file count. The one-time code is claimed before any file is processed, so a double submit creates nothing |
| BR-T1 to BR-T8 | `TaggingService.tag`, `PhotoRepository` status methods | Each status change applies only if the photo still has the expected status. One second try for an unusable answer. Any permanent error ends as `failed`, so no photo stays pending behind a finished job |
| BR-T9, BR-T10 | `ClosetCleanup.run` | Runs at startup before the job runner. A failing step is logged and skipped |
| BR-I1 to BR-I9 | `ItemTags`, `ItemTags.description`, `ClosetService` item methods | An edit that changes nothing writes no log entry |
| BR-Q1 to BR-Q3 | `matches`, `filter_items`, `page_order` | The closet page runs the same rules in SQL; a property test compares the two |
| BR-S1 to BR-S5 | `ProfileInput`, `ProfileService.save`, `require_complete` | A lookup outage saves everything except the city |
| BR-R1 to BR-R7 | `Rating`, `pair_scores`, `ProfileService.rate`, `mark_worn` | One current rating per outfit, whatever the order of its items |
| BR-K1 to BR-K5, BR-S6 | `rank_items`, `disliked_pairs`, `ClosetSearch` | Ratings and avoided colors change order only; they never hide an item |
| BR-Y1 to BR-Y4 | `build_profile_view`, `profile_text` | Comments and comfort rules go inside a marked user-data block; the city's coordinates are left out |
| BR-P1 to BR-P8, BR-M1, BR-M2 | `detect_gaps` | Same weather rules as U1's outfit check |
| BR-M3, BR-M4 | `PlanSources.upcoming_needs`, `GapService.upcoming` | Days before today never count |
| BR-X1 to BR-X5 | `describe_gap`, `color_hint`, `build_search_link` | Fixed text and a fixed host. No AI call |
| BR-Z1, BR-Z2 | `tagging_accuracy`, `AccuracyReport` | A missing, failed or "not clothing" result counts as wrong |

## 3. How an AI Error Ends

| What happened | Photo | Job |
|---|---|---|
| Unusable answer, then a good one | `tagged` or `not_clothing` | succeeded |
| Two unusable answers, or the photo file is missing | `failed`, Retry shown | failed |
| AI temporarily unavailable | stays `pending` ("waiting for AI") | retried with U1's waiting times |
| Key rejected or credits used up | stays `pending` ("AI paused") | paused until Resume AI |

## 4. Tests

| File | Covers |
|---|---|
| `unit/domain/test_closet.py`, `test_preferences.py`, `test_gaps.py`, `test_tagging_accuracy.py` | Rule examples, including the suggestion text table |
| `unit/property/test_closet_props.py`, `test_preferences_props.py`, `test_gaps_props.py`, `test_tagging_accuracy_props.py`, `test_upload_props.py` | Properties (mapped in [README.md](README.md)) |
| `unit/services/test_tagging.py` | Every row of section 3, and a second job for a finished photo |
| `unit/services/test_closet_service.py`, `test_profile_service.py`, `test_gaps_service.py`, `test_closet_cleanup.py`, `test_context_builder.py` | Service behavior with a real temporary database |
| `unit/tools/test_closet_tools.py` | Both agent tools through U1's registry, user text marking, search links |

All of these use a fake AI. Tagging quality is measured separately with `scripts/evaluate_tagging.py`.
