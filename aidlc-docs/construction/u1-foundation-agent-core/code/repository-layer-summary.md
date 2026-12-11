# U1 Platform and Repository Layer Summary

**Unit**: U1 Foundation & Agent Core
**Plan steps**: 6 (settings, logging, database), 7 (repositories), 8 (tests)
**Stories**: US-9.1 (notice acknowledgement), US-9.3 (jobs), US-9.4 (cache)
**Created**: 2026-12-11

## 1. Modules

| Module | Logical component | Purpose |
|---|---|---|
| `src/closetcast/config.py` | LC1 Settings | `Settings` (pydantic-settings, reads `.env`), the strict `parse_trusted_origin` parser, computed `allowed_origins` / `allowed_hosts`, `load_settings()` (raises `SettingsError` naming each invalid setting, never its value), `describe()` (safe startup summary) |
| `src/closetcast/logging_config.py` | LC2 Logging | `JsonFormatter` (one JSON object per line), `redact()`, `configure_logging(settings)` (console plus daily rotating file with 90 backups; Uvicorn access log off), `log_context(request_id=..., job_id=...)` |
| `src/closetcast/db/session.py` | LC15 Database | `Database`: engine with WAL, `busy_timeout` 5000 ms and foreign keys; `create_tables()`, `session_scope()` (commit, roll back, always close), `ping()`, `dispose()` |
| `src/closetcast/db/tables.py` | — | `JobRow` (`jobs`), `CacheEntryRow` (`cache_entries`, primary key kind + key), `NoticeAcknowledgementRow` (`notice_acknowledgements`); `UTCDateTime` stores UTC and returns aware datetimes, and refuses naive ones |
| `src/closetcast/db/cache.py` | CacheRepository | `get(kind, key, now=None)`, `put(kind, key, value, ttl=None)`, `purge_expired(now=None)`, `count()` |
| `src/closetcast/db/jobs.py` | JobRepository | `create`, `get`, `claim_next(now=None, types=None)`, `update_progress`, `complete`, `fail`, `schedule_retry`, `apply_failure(outcome)`, `resume_blocked`, `requeue_running`, `counts`, `next_due_at`, `purge_finished` |
| `src/closetcast/db/profile.py` | ProfileRepository (U1 part) | `notice_acknowledged(version)`, `acknowledge_notice(version)`. U2 adds the profile methods |

## 2. Key Behaviour

**Settings (U1-S2, U1-S4, U1-S6, U1-S12)**
- Allowed origins are `http://127.0.0.1:<port>` and `http://localhost:<port>`, plus `TRUSTED_ORIGIN` when it is set.
- Allowed hosts are `127.0.0.1:<port>` and `localhost:<port>`, plus the host of `TRUSTED_ORIGIN`.
- `TRUSTED_ORIGIN` accepts only `https://<dns-name>[:port]`. It rejects paths, a trailing "/", queries, fragments, user info, wildcards, brackets, spaces, and ports of 0 or above 65535. It is lowercased, and port 443 is dropped, because browsers omit it in `Origin`.
- The key is a `SecretStr`; a blank key means "not configured".
- Model names and `NOMINATIM_CONTACT` must be printable ASCII, so header injection is impossible.

**Logging (U1-S9, U1-S10, U1-A5)**
- Every line has `ts`, `level`, `logger` and `message`, plus `request_id` and `job_id` from context variables when they are set.
- Values under the keys `api_key`, `authorization`, `cookie`, `prompt`, `content`, `text`, `image`, `input`, `output` and `body` are replaced with `[redacted N chars]`, recursively.
- `httpx`, `httpcore` and `openai` loggers are set to WARNING, because their request lines can contain URLs with user text.

**Database (nfr-design-patterns 3.1)**
- Each repository method uses its own short session. No session is held across an `await`.

**Cache (BR-C1 to BR-C6)**
- Time-to-live: forecast 3 h; other kinds 30 days.
- `get` returns a fresh entry, or an expired non-forecast entry less than 365 days past expiry, marked `stale`. Otherwise it returns `None`.
- The caller uses a stale hit only after the upstream service fails (U1 services, Step 10).
- `put` replaces the existing entry.
- `purge_expired` deletes entries 365 days or more past expiry.

**Jobs (business-logic-model section 3)**
- Every transition is a compare-and-set on the current state, inside one short session. As a result:
  - only `running` jobs can be completed, failed or rescheduled;
  - final states never change;
  - a job is claimed only once.
- `claim_next` takes the oldest job that is either `queued` or `waiting_retry` with `next_attempt_at ≤ now`. Blocked jobs (`waiting_retry` with no time) are never claimed.
- `apply_failure` stores what `domain.jobs.after_failure` computed; this repository does not repeat the retry policy.
- `purge_finished` deletes `succeeded` and `failed` jobs whose last update is more than 30 days old.

**Notice acknowledgement (BR-N3, BR-N4)**
- One row per version. Acknowledging again returns the stored row unchanged.
- If two requests acknowledge at the same moment, the primary-key conflict is handled by re-reading the stored row.

## 3. Tests

| File | Covers |
|---|---|
| `tests/unit/test_config.py` | Defaults; Codespaces origin adds exactly one origin and one host; port changes; accepted and rejected `TRUSTED_ORIGIN` values; invalid values stop startup without echoing the value; key read from an env file is secret and not in `describe()`/`repr`; blank key |
| `tests/unit/property/test_trusted_origin_props.py` | Every accepted value is an exact lowercase HTTPS origin with no path, query, fragment, user info or wildcard; valid origins are accepted and parsing is stable (PBT-03) |
| `tests/unit/test_logging_config.py` | JSON fields; request/job context set and reset; redaction of nested sensitive keys; traceback logged; file handler writes JSON, keeps 90 backups, is idempotent; Uvicorn access log disabled |
| `tests/unit/db/test_session.py` | WAL, busy timeout and foreign keys; tables created; aware UTC round trip; naive datetimes refused; rollback on error; ping |
| `tests/unit/db/test_cache_repository.py` | Miss, fresh hit, separate kinds, forecast never stale, stale window for other kinds (to the second), replace, custom TTL, key length, purge boundary |
| `tests/unit/db/test_job_repository.py` | Create, FIFO claim, claim by type, due retries, blocked never claimed until resumed, final states immutable, running required, progress clamped, `plan_trip` 10 s / 20 s / failed after 3, restart keeps attempts, counts, purge |
| `tests/unit/db/test_profile_repository.py` | Per-version, idempotent acknowledgement |
| `tests/unit/property/test_cache_stateful.py` | Stateful model (PBT-06) with put (once or twice: idempotence), clock advances from 1 s to 1 year, get, and purge. After each step the repository matches a dictionary model |
| `tests/unit/property/test_job_repository_stateful.py` | Stateful model (PBT-06) with enqueue, claim, succeed, fail (temporary, blocked and permanent codes through `after_failure`), attempts to change final jobs, clock advances, resume and restart. Checks after each step: state, attempts and next time match the model; final states never change; `plan_trip` ≤ 3 failed attempts; blocked jobs never claimed |
| `tests/unit/property/test_acknowledgement_props.py` | Acknowledgement idempotence for any sequence of versions |

Test isolation:
- `tests/conftest.py` removes every ClosetCast setting from the environment for each test.
- `tests/support/settings.make_settings` never reads `.env`.
- The stateful machines use 50 examples × 30 steps, because each example builds its own SQLite file.

### Results (2026-12-11)

- `uv run pytest tests/unit`: 217 passed (dev profile, ~13 s); 217 passed with `HYPOTHESIS_PROFILE=ci` (~18 s).
- `uv run ruff check`, `uv run ruff format --check` and `uv run mypy --strict src tests`: clean.

### Open point for Step 22

`allowed_hosts` contains both the localhost entries and the `TRUSTED_ORIGIN` host. The real Codespaces run (Step 22) will record which `Host` header the forwarding proxy actually delivers.
