# U2 Shared-Contract Review Checklist

**Purpose**: U2 (Closet, Profile & Gaps) changed files that all units share. The working model says shared-contract changes are additive only and reviewed by all three members. U2 was merged into `main` on 2026-12-12 without a pull request, so this review was never recorded. It was carried forward to U3/U4.

**Range**: from U1 final `a367053` to `main` at `57f0f75` (`git diff a367053 57f0f75 -- <file>`). In total: 16 files, +1,018 / −74 lines.

**Status**: REVIEWED. All three sign-offs recorded on 2026-12-13 (Katherine Yang, May Wu, Emma Dai), each from the reviewer's own statement in `aidlc-docs/audit.md`. Each reviewer ticks their own box. Nobody ticks a box for someone else.

## How to review

For each file:
1. Read the diff.
2. Confirm the change is additive: new names, optional parameters with defaults, and no changed meanings for existing callers.
3. If it isn't additive, check that the impact is understood for U3 and U4.
4. Note any concern in the "Notes" column, or in a comment on the review PR.

## Files

| # | File | Lines | What changed (summary) | Additive? (claimed) | Notes |
| --- | --- | --- | --- | --- | --- |
| 1 | `src/closetcast/domain/models.py` | +492 −4 | Closet, upload, tagging, profile, rating, worn log, gap and plan-source models (`PlanRef`, `DayNeeds`, `GapSuggestion`, `Level`, ...). The removed lines are imports and a docstring | Yes | |
| 2 | `src/closetcast/domain/errors.py` | +26 −0 | New codes: `ITEM_NOT_FOUND`, `PHOTO_NOT_FOUND`, `BATCH_TOO_LARGE`, `TAGGING_FAILED`, `PROFILE_MISSING`, `CLOSET_EMPTY` | Yes | |
| 3 | `src/closetcast/agent/llm.py` | +30 −6 | **Behavioural**: local AI address support, `LOCAL_PLACEHOLDER_KEY`, `local_http_client` (no redirects, `trust_env` off) | Check | |
| 4 | `src/closetcast/agent/usecases.py` | +2 −2 | Docstring; `gap_details` use case removed (gaps are found in code) | Check | |
| 5 | `src/closetcast/agent/prompts/tagging.py` | +32 | New tagging prompt (U2's own) | Yes | |
| 6 | `src/closetcast/container.py` | +62 −4 | U2 services wired in; `PlanSources` (`container.plans`) | Yes | |
| 7 | `src/closetcast/config.py` | +54 −3 | `OPENAI_BASE_URL`, `parse_ai_address`, `AIAddress` | Check | |
| 8 | `src/closetcast/jobs/runner.py` | +3 | `asyncio.sleep(0)` so queued jobs drain | Check (behavioural fix) | |
| 9 | `src/closetcast/db/tables.py` | +97 −3 | New tables: items, uploads, jobs, profile, ratings, worn log, change log | Check (schema) | |
| 10 | `src/closetcast/db/profile.py` | +92 −6 | Profile repository: `log_worn` (adds only), `worn_since` | Yes | |
| 11 | `src/closetcast/services/context_builder.py` | +25 −2 | Constructor gained optional `closet`, `profile` arguments; `wardrobe()` | Yes (optional, defaults `None`) | |
| 12 | `src/closetcast/web/templating.py` | +14 −3 | `NavItem` changed (`place`: tabs/top) | Check (signature) | |
| 13 | `src/closetcast/web/templates/base.html` | +49 −38 | Responsive restyle of the shared shell | Check (layout) | |
| 14 | `src/closetcast/web/templates/macros.html` | +16 | `to_buy_card`, `rating_form` | Yes | |
| 15 | `src/closetcast/main.py` | +20 −3 | U2 routes mounted | Yes | |
| 16 | `.env.example` | +4 | `OPENAI_BASE_URL` documented | Yes | |

"Check" means the change alters existing behaviour, a signature or the layout. The reviewer should confirm it is acceptable rather than take it as additive.

## Points for U3 and U4

- U3 depends on #1, #6, #10, #11 and #14. Nothing in them needs to change for U3; U3 only adds to them.
- U4 should confirm that #11 (ContextBuilder) and #12 (navigation) suit trip pages.

## Sign-off

- [x] May Wu (U2 owner): reviewed. Date: 2026-12-13 Notes: "No further concerns."
- [x] Katherine Yang (U3 owner): reviewed. Date: 2026-12-13 Notes: none
- [x] Emma Dai (U4 owner): reviewed. Date: 2026-12-13 Notes: "No further concerns."

The review is complete when all three boxes are ticked by the reviewers themselves. Record each sign-off in `aidlc-docs/audit.md` with the reviewer's own words.
