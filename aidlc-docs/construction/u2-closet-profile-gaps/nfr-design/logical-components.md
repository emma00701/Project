# Logical Components: U2 Closet, Profile & Gaps

**Stage**: CONSTRUCTION - NFR Design (U2)
U1 components are named LC1 to LC24 in U1's `logical-components.md`. Interfaces are indicative; Code Generation fixes exact signatures.

---

## 1. Component Catalog

| # | Component | Location | Responsibility | Main interface |
| --- | --- | --- | --- | --- |
| C2-1 | Closet models and tag rules | `domain/models.py` (additions), `domain/closet.py` | Tags, normalization, description, filters, photo states | `normalize_tags`, `describe_item`, `matches` |
| C2-2 | Preferences | `domain/preferences.py` | Pair scores and ranking | `pair_scores`, `rank_items` |
| C2-3 | Gaps | `domain/gaps.py` | Detect, merge, order and describe gaps | `detect_gaps`, `describe_gap` |
| C2-4 | Tagging accuracy | `domain/tagging_accuracy.py` | Score against labels | `tagging_accuracy` |
| C2-5 | Tables | `db/tables.py` (additions) | Items, changes, batches, photos, profile, ratings, worn log | SQLModel tables |
| C2-6 | ClosetRepository | `db/closet.py` | Items and change log; paging | `add`, `get`, `page`, `all_active`, `update`, `delete` |
| C2-7 | PhotoRepository | `db/photos.py` | Batches and photos; compare-and-set changes | `claim_batch`, `add_photo`, `finish_tagged`, `finish_not_clothing`, `fail`, `retry`, `dismiss` |
| C2-8 | ProfileRepository | `db/profile.py` (additions) | Profile, ratings, worn log | `get_profile`, `save_profile`, `save_rating`, `ratings`, `log_worn`, `worn_since` |
| C2-9 | Photo tagger | `tools/tagging.py` | One AI request for one photo | `tag_photo` |
| C2-10 | Closet search tool | `tools/closet_search.py` | Agent tool `search_closet` | registered in LC13 |
| C2-11 | Style profile tool | `tools/style_profile.py` | Agent tool `get_style_profile` | registered in LC13 |
| C2-12 | Search links | `tools/search_links.py` | Build the web search address | `build_search_link` |
| C2-13 | ClosetService | `services/closet.py` | Upload, items, tiles, retry, dismiss | functional design sections 1 and 2 |
| C2-14 | TaggingService | `services/tagging.py` | `tag_photo` job handler with the second try | `tag(job, payload, progress)` |
| C2-15 | ProfileService | `services/profile.py` | Profile, ratings, worn log, completeness | `save`, `rate`, `mark_worn`, `require_complete` |
| C2-16 | GapService | `services/gaps.py` | Suggestions for plans and `/gaps` | `find`, `upcoming` |
| C2-17 | Startup cleanup | `services/closet_cleanup.py` | The four steps in patterns section 3 | `run()` |
| C2-18 | Routes and pages | `api/routes/` and `web/routes/`: `closet.py`, `profile.py`, `gaps.py`; templates | JSON and HTML | U1's shell and macros |
| C2-19 | Accuracy script | `scripts/evaluate_tagging.py` | Tag the local test photos and print the score | run by hand |
| C2-20 | Test support | `tests/strategies/closet.py`, `tests/fakes/plans.py` | Generators; sample plans | fixtures |

---

## 2. Changes to U1's Shared Files

| File | Change | Kind |
| --- | --- | --- |
| `config.py`, `agent/llm.py`, `.env.example` | `OPENAI_BASE_URL` (patterns section 4) | **Separate small pull request**, reviewed by all three |
| `domain/models.py`, `domain/errors.py` | New models, optional item fields, two error codes | Additive |
| `db/tables.py`, `db/profile.py` | New tables and methods | Additive |
| `container.py` | Builds the U2 components; new container fields | Additive |
| `main.py` | Adds the U2 routers to `EXTENSIONS` | Additive |
| `services/context_builder.py` | Can load the ranked closet and profile summary | Additive |
| `domain/privacy.py` | None. The notice already covers photos, tags and the profile summary | — |

All shared changes follow the additive-only rule in `unit-of-work.md`.

---

## 3. Contracts for U3 and U4

| Contract | Provided by | Default in U2 |
| --- | --- | --- |
| `PlanUsage.is_item_used(item_id)` | U3 and U4 plan storage | always false |
| `PlanNeedsSource.upcoming_needs(today)` | U3 and U4 plan storage | empty list |

Several sources can be registered. An item counts as used if **any** source uses it, and the needs of all sources are combined.

U3 and U4 use: `search_closet`, `get_style_profile`, `ProfileService.require_complete`, `ProfileService.mark_worn`, `GapService.find`, the rating component and the to-buy card.

---

## 4. Startup Order

U2 steps are marked; the rest is U1.

1. Settings, now including the AI address check **(U2)**
2. Logging
3. Database and tables, including new tables **(U2)**
4. Purge old cache entries and jobs; re-queue interrupted jobs
5. Build the container, register the two agent tools and the `tag_photo` handler **(U2)**
6. Startup cleanup **(U2)**
7. Start the job runner and serve

If cleanup fails, the error is logged and the app still starts.

Shutdown is unchanged. Interrupted tagging jobs are re-queued at the next start.

---

## 5. Key Interactions

| Path | Flow |
| --- | --- |
| Upload | route, privacy gate (LC20), AI status (LC12), ClosetService, upload helper in a worker thread, PhotoRepository, job runner (LC18) |
| Tagging | job runner, TaggingService, photo tagger, AI adapter (LC10), PhotoRepository |
| Delete item | route, ClosetService, `PlanUsage`, ClosetRepository, then the photo file |
| Save profile | route, ProfileService, geocoder (LC19), ProfileRepository |
| Agent search | engine (LC13), `search_closet`, ClosetRepository and ProfileRepository, `rank_items` |
| Gaps page | route, GapService, `PlanNeedsSource`, ClosetRepository, `detect_gaps`, templates and links |

Text alternative: every path goes from a route or job to one service, which uses repositories and pure domain functions. Only tagging calls the AI, and only saving a changed city calls the geocoder.
