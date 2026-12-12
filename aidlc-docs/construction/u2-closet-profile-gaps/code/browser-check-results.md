# U2 Browser Check (Step 19, Checkpoint 2)

**Unit**: U2 Closet, Profile & Gaps
**Tester**: Katherine Yang, in a GitHub Codespace (port 8000 Private), with a temporary data folder
**Status**: Step 19 accepted by Katherine Yang. K2, K3 and M are deferred to U3/U4, not passed. U2 Code Generation is **awaiting formal approval** from the designated approver.

This record holds the browser results that `live-tryout-results.md` left open. It contains no photos, keys, prompts or responses.

Result values:
- **passed**: seen in the browser and matches the expected behaviour.
- **failed**: seen in the browser and does not match.
- **not yet reported**: not tested yet.
- **blocked (U3/U4)**: cannot be tested in a browser until U3 or U4 adds the feature it depends on. Never counted as passed.

## 1. Checks

| # | Check | Result | Notes |
|---|---|---|---|
| A | Home page: setup prompt, no "AI not configured" banner | **passed** (reported by Katherine Yang, 2026-12-12) | |
| B | Privacy notice: "I understand" | **passed** (reported by Katherine Yang, 2026-12-12) | |
| C | Profile saved, home city found | **passed** (reported by Katherine Yang, 2026-12-12) | |
| D | Upload 3 to 5 own photos in one batch | **passed** (reported by Katherine Yang, 2026-12-12) | |
| E | Live tile updates and grid refresh without a reload | **passed** (reported by Katherine Yang, 2026-12-12) | Never checked in a real browser before |
| F | Edit tags; "tags look right" | **passed** (reported by Katherine Yang, 2026-12-12) | |
| G | Type suggestions follow the category without a reload | **passed** (reported by Katherine Yang, 2026-12-12) | Never checked in a real browser before |
| H | Add an item by hand | **passed** (reported by Katherine Yang, 2026-12-12) | |
| I | Filters | **passed** (reported by Katherine Yang, 2026-12-12) | |
| J | Delete with confirmation | **passed** (reported by Katherine Yang, 2026-12-12) | |
| K1 | `/gaps` with no saved plans shows the empty state | **passed** (reported by Katherine Yang, 2026-12-12) | Shows "Gaps appear here after you plan an outfit, event or trip." This is the correct result at this stage (section 2) |
| K2 | `/gaps` with upcoming plans shows to-buy cards, most useful first, with reason, days covered and search link | **blocked (U3/U4)** | No plans can exist yet. Covered by automated tests only (section 2) |
| K3 | `/gaps` with plans that the closet fully covers shows "Your closet covers all your upcoming plans." | **blocked (U3/U4)** | Same reason as K2 |
| L | Narrow window (about 500 px): bottom menu, usable layout | **passed** (reported by Katherine Yang, 2026-12-12) | |
| M | Rating updates without a reload | **blocked (U3/U4)** | No U2 page shows `rating_form`; U3 and U4 place it next to real outfits |
| P | Results kept after a restart with the same data folder | **passed** (reported by Katherine Yang, 2026-12-12; confirmed by the backend check in section 4) | App stopped 21:50:37Z and started again 21:50:49Z with the same data folder |

## 2. Why K2, K3 and M Are Blocked (checked in the code)

**GapService and the to-buy card are implemented.**
- `services/gaps.py`: `GapService.find(needs)` turns plan-day needs into `GapSuggestion`s, using `detect_gaps` and `describe_gap` in `domain/gaps.py` and `build_search_link`. No AI is called (BR-X1). `GapService.upcoming()` builds the gaps page report.
- `partials/to_buy.html`, through the `to_buy_card` macro, displays one suggestion. `gaps.html` uses it for the list.

**What triggers gap detection.** Gaps are worked out only from the needs of saved upcoming plans:
1. `GapService.upcoming()` asks `PlanSources.upcoming_needs(today)` for those needs.
2. `PlanSources` combines every registered `PlanNeedsSource`. U3 (daily and occasion plans) and U4 (trips) register theirs with `container.plans.add_needs(...)`.
3. Nothing in the code calls `add_needs` yet. So the list of needs is always empty, `has_plans` is false, and the page shows the empty state.
4. U3 and U4 will also call `GapService.find(needs)` while planning, and save the result with the plan (BR-M4).

**The empty state is expected.** The source comment in `services/plan_sources.py` says: "Until U3 and U4 register theirs, there are no plans." The gaps page cannot show suggestions in a browser until U3 saves its first plan.

**Automated coverage of the blocked parts.** These tests replace U3/U4 with a fake plan source. They passed on 2026-12-12 and are not browser checks:
- `tests/integration/test_closet_pages.py`: the gaps page lists the to-buy cards in priority order; user text is escaped; search links contain no plan names or places; the "closet covers all your upcoming plans" message appears once the closet is complete; the page loads in under 1 s with 500 items and a 14-day plan.
- `tests/unit/services/test_gaps_service.py`, `tests/unit/domain/test_gaps.py`, `tests/unit/property/test_gaps_props.py`: past days are ignored, needs from all sources are combined, and suggestions come from the current closet.

**Follow-up for U3.** When U3 registers its `PlanNeedsSource` and shows `to_buy_card` and `rating_form` next to its outfits, K2, K3 and M become testable in a browser. They should then be checked as part of U3's verification.

## 3. Photo Tagging Results

Six photos were uploaded in two batches: 1 photo, then 5. All were tagged by `gpt-6-luna` on the first attempt. The values below are read from the database after the restart. They are the AI's tags, except where the tester edited them.

| Item | Category | Type | Main color | Second color | Pattern | Formality | Warmth | Seasons | Rain | Tester's verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | top | sweater | beige | navy | graphic | 3 | 3 | spring, fall, winter | no | **correct** (Katherine Yang) |
| 2 | accessory | handbag | black | — | other | 2 | 1 | all | no | **correct** (Katherine Yang) |
| 3 | bottom | jeans | grey | — | solid | 2 | 3 | spring, fall, winter | no | **correct** (Katherine Yang) |
| 4 | outerwear | cardigan | beige | — | solid | 3 | 3 | spring, fall | no | **correct** (Katherine Yang) |
| 5 | top | long-sleeve t-shirt | pink | — | graphic | 2 | 2 | spring, summer, fall | no | **correct** (Katherine Yang) |
| 6 | AI: **accessory**. Now outerwear: an intentional test edit by the tester (see below) | scarf | blue | — | solid | 2 | 4 | fall, winter | no | **correct** (Katherine Yang) |

**Verdict: all six AI taggings correct** (Katherine Yang, 2026-12-12). For item 6, the verdict applies to the AI's tags, including category `accessory`.

**Scarf clarification (item 6).** The tester changed the category from `accessory` to `outerwear` on purpose, to test manual tag editing (check F). It is not an AI tagging error. It is not a reason to change the classification rules or the category of scarves. The `outerwear` value exists only in this temporary test data.

Item 7 (blue jeans) was added by hand and then deleted.

## 4. Read-only Backend Check (after the restart)

Done on 2026-12-12 after the restart. The database was opened read-only (SQLite `mode=ro`); the photo folder and log were only read. Nothing was changed.

| # | Check | Result | Details |
|---|---|---|---|
| 4.1 | Item counts and tag values | **passed** | `closet_items`: 7 rows. Items 1-6 have `source = photo` and a photo; all have `deleted = false` and `reviewed = true`. Item 7 has `source = manual`, no photo and `deleted = true` (kept as a deleted record, as designed). Tag values are in section 3 |
| 4.2a | Change log: edited item | **passed** | Item 6: one `updated` entry by `user`, category `accessory` to `outerwear`; `updated_at` matches the entry |
| 4.2b | Change log: confirmed item | **passed, with a limitation** | As designed (BR-I3, BR-I4), "tags look right" only sets `reviewed = true` and writes no log entry. All six photo items have `reviewed = true`, so each was saved or confirmed. The data cannot show which one was confirmed rather than saved with no change |
| 4.2c | Change log: deleted item | **passed** | Item 7: a `created` entry by `user`, then a `deleted` entry by `user` |
| 4.2d | Change log: tagged items | **passed** | Items 1-6: one `created` entry each by `ai`. 9 entries in total, no unexpected ones |
| 4.3 | Upload and photo states | **passed** | `upload_batches`: 2, both `ready`, nothing rejected. `photo_uploads`: 6, all `tagged`, none dismissed, no error codes, each linked to its item and job. `jobs`: 6 `tag_photo`, all `succeeded`, 0 failed attempts, progress 100 |
| 4.4 | Saved profile | **passed** | Home city Ithaca, New York, United States (geocoded, not stale); sensitivity `normal`; unit `celsius`; styles smart casual, minimalist, classic; no avoided colors or comfort rules. Privacy notice version 1 acknowledged. One geocoding cache entry |
| 4.5 | Photo files | **passed** | 6 files referenced and 6 present under `$DATA_DIR/photos`, none missing and none extra. Each item's photo is the same file as its upload. All are JPEG, 683 x 1024, with **no EXIF data** |
| 4.6 | Log: errors | **passed** | 153 JSON lines, all INFO; no warnings or errors. Requests: 75 x 200, 13 x 304, 11 x 303; no 4xx or 5xx; no error codes. Startup cleanup found nothing to fix after the restart |
| 4.6 | Log: exposure | **passed** | The key in `.env` does not appear in the log, and no `sk-` key pattern is found. No `base64` or `data:image` content. No prompt, instruction, input or output text fields. The 6 `llm call` lines show only use case, model, result, attempts, tokens and latency |

**AI usage**: 6 calls to `gpt-6-luna` for `tag_photo`. 1,721 input tokens each (10,326 in total) and 162 to 239 output tokens (1,089 in total), at 1.6 to 2.2 s per call.

## 5. Notes for the Team Review

1. **The confirmed item can't be told apart in the data** (4.2b). This is the designed behaviour, not a failure: confirming writes no change-log entry. The tester's browser observation (F, passed) is the evidence for the confirm action.
2. **Scarf (item 6): resolved.** The category change was an intentional test of manual editing, not an AI error (section 3). No change to the classification rules is needed. The weather-rule effect described earlier applies only to this temporary test data.
3. **Per-photo verdicts: done.** All six AI taggings are correct (section 3).
4. **K2, K3 and M are deferred to U3/U4.** They are not passed and are not counted as passed. They should be checked in a browser during U3's verification (K2, K3 and M on U3's outfit and occasion pages), and again in U4 for trips.

## 6. Acceptance

**Step 19 accepted by Katherine Yang** (2026-12-12T21:57:02Z), who took over the remaining U2 verification. She is satisfied with the browser and backend verification results:
- passed: A-J, K1, L, the restart check P, and backend checks 4.1-4.6;
- all six AI taggings correct;
- **K2, K3 and M explicitly deferred to U3/U4, not passed.**

This acceptance completes Step 19 (Checkpoint 2). It is **not** the approval of the U2 Code Generation stage. That approval must come explicitly from the designated approver; until then, U2 stays awaiting formal approval.
