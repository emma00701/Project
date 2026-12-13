# U3 Repository Layer Summary

**Unit**: U3 Daily, Occasion & Refine
**Plan steps**: 1 (tables), 7 (repository), 8 (tests)
**Stories**: US-3.3, US-4.4, US-8.2, and U3's part of US-1.6, US-7.1 and US-7.2
**Created**: 2026-12-13

U3 adds four tables to U1's SQLite database. They are created at startup; no U1 or U2 table changed and there are no migration scripts.

## 1. Tables (`db/tables.py`)

| Table | Holds | Notes |
|---|---|---|
| `daily_plans` | One plan per date: content as JSON with a format version, created and updated times | `day` is unique, so a save replaces the plan for that date |
| `occasion_plans` | Event date, title, content as JSON, created and updated times | Index on event date for the list |
| `plan_items` | Plan kind, plan ID and item ID for every item a plan shows | Index on item ID answers U2's `is_item_used` without reading plan content |
| `plan_needs` | Plan kind, plan ID, date and the stored `DayNeeds` | Index on date answers U2's `upcoming_needs` |

The two index tables are rewritten in the same transaction as the plan, so they always match the content.

## 2. Repositories

| Class | Methods |
|---|---|
| `PlanRepository` (`db/plans.py`) | Read: `get_daily(day)`, `get_occasion(id)`, `list_occasions(today)`. Save: `save_daily(day, build)`, `create_occasion(event_date, title, build)`, `replace_occasion(id, build)`. U2 contracts: `is_item_used(item_id)`, `upcoming_needs(today)` |
| `WornLog` (`db/worn_log.py`) | `entries(start, end)`: dated (day, item) pairs from U2's `worn_entries` table, read only |

`build` receives the plan ID assigned inside the transaction and returns the finished plan, so its needs and gaps carry the real ID.

## 3. Integrity and Failure Handling

- A plan, its item index, its needs and its gaps are saved in one transaction (BR-PL1). A failed AI request never reaches the repository, so the saved plan stays as it was.
- `save_daily` keeps the plan's ID and created time when it replaces a date's plan. If another tab saves the same date at the same moment, it retries once.
- `replace_occasion` on a missing ID gives `PLAN_NOT_FOUND`.
- Unreadable content (unknown format version, content that doesn't validate, or an ID or date that doesn't match its row) is returned as `UnreadablePlan`. A warning is logged with the plan kind and ID only. `upcoming_needs` skips unreadable needs rather than failing the gaps page.
- `is_item_used` counts every saved plan, past or future (BR-PL2). Once U2 has kept a photo, it stays kept.
- The list order is: upcoming events soonest first, then past events most recent first (BR-OC5).

## 4. Tests

| File | Covers |
|---|---|
| `unit/db/test_u3_plans.py` | Save and read with the item index, replace keeps the ID, a failing build saves nothing, occasion create, replace and not found, unreadable plans and needs, the stored JSON format, the dated worn log, last save wins |
| `unit/property/test_u3_plans_props.py` | Round trips and idempotent saves, last save wins, list order and `upcoming_needs` against a simple model, and a stateful test of saves, replacements and item usage |
| `unit/property/test_u3_models_props.py` | Saved plan models survive JSON round trips |
