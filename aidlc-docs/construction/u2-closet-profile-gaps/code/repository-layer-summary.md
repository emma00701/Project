# U2 Repository Layer Summary

**Unit**: U2 Closet, Profile & Gaps
**Plan steps**: 5 (tables and repositories), 6 (tests)
**Stories**: US-1.1 to US-1.6, US-2.1, US-2.2
**Created**: 2026-12-12

U2 adds seven tables to U1's SQLite database. They are created at startup; no U1 table changed and there are no migration scripts.

## 1. Tables (`db/tables.py`)

| Table | Holds | Notes |
|---|---|---|
| `closet_items` | Tags, photo file name, source, reviewed and deleted marks | Deleted items stay, so saved plans can still name them. Index on deleted, created time and ID for the closet page |
| `item_changes` | Before and after tags for each create, update and delete | Rows are only ever added |
| `upload_batches` | One row per upload, keyed by the form's one-time code | Rejected files are kept as position and error code; the file name is not stored |
| `photo_uploads` | Status, job, resulting item and error code of each photo | A photo is not a closet item until it is tagged |
| `style_profile` | One row, checked as a `StyleProfile` when read | |
| `ratings` | Current rating per outfit | Key is the sorted item IDs, for example `3,8,15` |
| `worn_entries` | Day and item | The pair is the key, so logging twice stores one row |

Photo files are in `DATA_DIR/photos`, outside the database, under random names.

## 2. Repositories

| Class | Methods |
|---|---|
| `ClosetRepository` (`db/closet.py`) | `get`, `all_items`, `is_empty`, `missing_ids`, `page` (60 per page), `changes`, `add_manual`, `save_tags`, `delete` |
| `PhotoRepository` (`db/photos.py`) | Batches: `claim_batch`, `finish_batch`, `get_batch`, `open_batches`. Photos: `add_photo`, `set_job`, `get`, `photos_of`. Status: `finish_tagged`, `finish_not_clothing`, `fail`, `retry`, `dismiss`. Startup: `close_receiving`, `pending_without_job`, `purge_finished`, `files_in_use` |
| `PhotoFiles` (`db/photos.py`) | `path`, `read`, `delete`, `unused`. Only touches files named like the app's own photos, directly in its folder; links are ignored |
| `ProfileRepository` (`db/profile.py`, extended) | `get_profile`, `save_profile`, `save_rating`, `rating_for`, `ratings`, `log_worn`, `worn_since` |

## 3. Integrity (SECURITY-13, SECURITY-15)

- Creating an item, marking its photo as tagged and writing the change log happen in one transaction.
- A status change includes the expected current status in its `WHERE` clause. A late or repeated job therefore changes nothing.
- The database is updated before a file is deleted. If the app stops in between, the file is left over and the startup cleanup removes it.
- The cleanup deletes only unused files older than 24 hours. If the database has no items and no photo records, it keeps every file, because the database may have been lost or replaced.

## 4. Tests

| File | Covers |
|---|---|
| `unit/db/test_closet_repository.py` | Add, edit, delete, change log, paging |
| `unit/db/test_photo_repository.py` | One-time codes, status changes, interrupted batches, purge, files in use |
| `unit/db/test_profile_repository.py` (extended) | Profile defaults, rating replacement, worn log |
| `unit/property/test_closet_storage_props.py` | Round trips; SQL filters and paging compared with the pure rules |
| `unit/property/test_closet_stateful.py` | Random sequences: photo states with a stop between any two steps, and closet changes replayed from the log |
