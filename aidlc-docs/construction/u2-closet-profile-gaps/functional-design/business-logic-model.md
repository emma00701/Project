# Business Logic Model: U2 Closet, Profile & Gaps

**Stage**: CONSTRUCTION - Functional Design (U2)
Rules (BR-x) are in `business-rules.md`; models are in `domain-entities.md`.

---

## 1. Upload to Closet Item

### Upload (`ClosetService.upload_batch`)
1. Check the privacy notice and the AI status (BR-PU1).
2. Check the batch size (BR-PU2), then claim the form's one-time code. If it was already used, return the first batch (BR-PU7).
3. For each file: check, clean and store it. Record a rejection if it fails (BR-PU3).
4. For each accepted file: save a `pending` photo and enqueue a `tag_photo` job with the photo ID (BR-PU4, BR-PU6).
5. Return `BatchUploadResult`.

### Tag one photo (`TaggingService.tag`, job handler)
1. Load the photo. If it isn't `pending`, stop with success (BR-T7).
2. Read the file. If it's missing, set `failed` (BR-T6).
3. Ask the fast model for a `TaggingResult` (BR-T2). If the answer is unusable, ask once more (BR-T6).
4. Act on the outcome:

| Outcome | Photo | Job (U1 rules) |
| --- | --- | --- |
| Clothing | `tagged`, item created | `succeeded` |
| Not clothing | `not_clothing`, file deleted | `succeeded` |
| Second unusable answer, or missing file | `failed`, `TAGGING_FAILED` | `failed` |
| Temporary AI error | stays `pending` | `waiting_retry` with a next attempt time |
| No key, rejected key or no credits | stays `pending` | `waiting_retry`, paused until resumed |

```mermaid
stateDiagram-v2
    [*] --> pending: photo accepted
    pending --> tagged: clothing
    pending --> not_clothing: not clothing
    pending --> failed: permanent error
    failed --> pending: retry
    tagged --> [*]
    not_clothing --> [*]
```

Text alternative: an accepted photo starts as `pending`. It becomes `tagged` (an item is created), `not_clothing` or `failed`. Retry moves a `failed` photo back to `pending`. `tagged` and `not_clothing` are final.

### Tile status (`batch_status`)
A finished photo shows its stored status. A `pending` photo shows its job's `display_status` from U1 ("queued", "working", "waiting for AI", "AI paused"). Polling stops when no photo is pending.

### Startup recovery
Run BR-T9 after the job runner has re-queued interrupted jobs.

---

## 2. Item Changes

| Operation | Steps |
| --- | --- |
| `add_manual(tags)` | Validate and normalize; create with `source = manual`, `reviewed = true`; log `created` by the user |
| `update_tags(id, tags)` | Load the item (BR-I9); validate and normalize; save; set `reviewed`; log `updated` only if a tag changed (BR-I4) |
| `delete_item(id)` | Load the item; ask `PlanUsage` whether a saved plan uses it; mark it deleted; log `deleted`; then delete the photo file if unused (BR-I8) |

Each database change and its log entry are saved together. The photo file is deleted afterwards; if that fails, the problem is logged and the delete still succeeds.

**Contract `PlanUsage`**: `is_item_used(item_id)` returns true or false. Until U3 and U4 provide it, it returns false, because no plans exist.

---

## 3. Profile

`ProfileService.save(input)`:
1. Validate all fields.
2. If the city is unchanged, save everything.
3. Otherwise look the city up:
   - found: save everything with the new city;
   - `CITY_NOT_FOUND`: save nothing (BR-S3);
   - `GEOCODING_UNAVAILABLE`: save the rest and return a warning (BR-S4).

`ProfileService.require_complete()` raises `PROFILE_MISSING` for recommendation flows (BR-S5; called by U3 and U4).

---

## 4. Preferences, Ranking and Agent Tools

1. **`pair_scores(ratings)`**: for each current rating, add +1 or -1 to every pair of its items (BR-R3, BR-R4).
2. **`rank_items(items, preferences, recently_worn)`**: a pure sort by the BR-K keys.
3. **`search_closet(filters)`**: load non-deleted items; `CLOSET_EMPTY` if there are none; filter; rank; keep 10 per category; add the disliked pairs within the result (BR-K3, BR-K4).
4. **`get_style_profile()`**: build `StyleProfileView` (BR-Y).

Both tools are read-only and are registered in U1's tool registry. U3 and U4 decide which use cases may call them. `ContextBuilder` gains the ranked closet and a text version of the profile view.

---

## 5. Gap Finder

### `detect_gaps(needs, items)` (pure)
1. For each `DayNeeds`: check weather (BR-P3), missing categories (BR-P4), then formality for owned categories (BR-P5 to BR-P7).
2. Merge equal needs and collect the days they cover (BR-M1).
3. Sort (BR-M2).

### `GapService`

| Method | Use |
| --- | --- |
| `find(needs)` | Called by U3 and U4 while planning. Returns suggestions, which are saved with the plan and shown next to the outfit |
| `upcoming()` | Used by `/gaps`. Collects needs from plans dated today or later and compares them with the current closet (BR-M3, BR-M4) |

Each gap becomes a `GapSuggestion` through the template table and `build_search_link` (BR-X). No AI is called.

**Contract `PlanNeedsSource`**: `upcoming_needs(today)` returns `DayNeeds` from saved plans. U3 and U4 store each plan's `DayNeeds` with the plan and provide this. Until then it returns nothing, and U2 tests use sample needs.

### Worked examples

| Need | Closet | Result |
| --- | --- | --- |
| Black-tie event (5) | best dress 2, top 3, bottom 3, shoes 4 | `formal_outfit` at level 5. Shoes are within 1 level, so no gap |
| Cocktail event (4) | dress 4, shoes 2 | `shoes` formality gap only |
| Rain on 4 trip days; formal dinner (5) on 1 day | no rain layer, nothing formal | `rain_layer` (4 days) first, then the formality gap (1 day) |
| Any day | dress, no shoes | `shoes` missing |

---

## 6. Tagging Accuracy Check
`tagging_accuracy(labels, results)` is a pure function (BR-Z1, BR-Z2). A manual script tags the local test photos and prints the score, the mistakes and the model name. It never runs in CI.

---

## 7. Testable Properties (PBT-01)

| Component | Property | Category |
| --- | --- | --- |
| U2 models (`ItemTags`, `ClosetItem`, `StyleProfile`, `Rating`, `DayNeeds`, `GapSuggestion`) | Serialize to JSON and back to an equal value | Round-trip |
| Closet repository | A saved item reads back with equal tags | Round-trip |
| Tag normalization (BR-I2) | Normalizing twice equals normalizing once | Idempotence |
| Tag normalization | Secondary color never equals primary; subcategory is absent or 1 to 40 allowed characters | Invariant |
| Photo cleaning (U1 helper) | Long side is at most 1024, no metadata remains, and the aspect ratio is kept within rounding | Invariant |
| Photo states (BR-T) | Random sequences of tag, fail, retry, re-run, dismiss and restart match a simple model; a photo never yields two items; final states never change | Stateful (PBT-06) |
| Closet with change log (BR-I4, BR-I7) | Random sequences of add, edit and delete match a simple model; replaying the log rebuilds the current tags; deleted items never return | Stateful (PBT-06) |
| Filters (BR-Q) | The result equals a plain check of each item; adding a filter never adds items | Oracle, invariant |
| `pair_scores` (BR-R) | Rating order doesn't matter; scores match a simple count; replacing a rating equals having only the new one | Commutativity, oracle |
| Rating save | Saving the same rating twice equals saving it once | Idempotence |
| `rank_items` (BR-K) | Returns the same items, no more and no fewer | Invariant |
| `rank_items` | Of two items equal on every other key, the one in more disliked pairs is never first | Invariant |
| `rank_items` | Input order doesn't matter; ranking a ranked list changes nothing | Commutativity, idempotence |
| `search_closet` | At most 10 per category; returned plus omitted equals matches; every listed pair is disliked and inside the result | Invariant, easy verification |
| Worn log (BR-R7) | Logging twice equals logging once | Idempotence |
| `StyleProfileView` (BR-Y) | At most 10 comments of at most 300 characters, newest first; at most 20 pairs | Invariant |
| `detect_gaps` (BR-P) | Every unmet need is covered by a gap, and no gap covers a met need | Easy verification |
| `detect_gaps` | Weather gaps equal U1's unmet needs for an outfit without outerwear | Oracle |
| `detect_gaps` | Adding an item that satisfies a gap removes that gap. The order of needs and items doesn't matter | Invariant, commutativity |
| Closet paging (BR-Q5) | All pages together contain every match exactly once, in order | Invariant |
| AI address check (U2-S2) | For any text, the result is the OpenAI address, an address on this computer, or a rejection | Invariant |
| Gap order (BR-M2) | Covered days never increase down the list; each covered plan-day appears once per gap | Invariant |
| `build_search_link` (BR-X4) | Always `https` and the fixed host; decoding the query gives back the title and attributes; plan labels never appear | Round-trip, invariant |
| `tagging_accuracy` (BR-Z) | Between 0 and 1; equals a simple count; a missing result never raises it | Invariant, oracle |

**No PBT properties identified**: `ProfileService.save` (three outcomes of an outside lookup; example tests cover each); page templates (HTML checks, NFR-U.2); the tagging prompt (measured by the accuracy check).

**Generators needed (PBT-07)**: item tags, closets with a realistic category mix, rating histories over a closet, filters with valid ranges, day needs around today, sample images of varied sizes, and photo and closet command sequences. They extend U1's strategies.
