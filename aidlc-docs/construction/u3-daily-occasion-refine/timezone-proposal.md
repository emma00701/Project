# Cross-Unit Item: User Timezone for Dates (for NFR Requirements and Team Review)

**Raised by**: U3 Functional Design review (Katherine Yang, 2026-12-12)
**Status**: Proposal approved by Katherine Yang (U3 owner) for NFR Requirements on 2026-12-12. **Not implemented.** The cross-unit review is pending.
**Affects**: U1 (owner: whole team), U2 (May Wu), U3 (Katherine Yang), U4 (Emma Dai)

---

## 1. Problem

U1's `SystemClock.today()` returns `date.today()` (`src/closetcast/domain/clock.py`), which uses the server process's timezone. In GitHub Codespaces that is **UTC**. For a user in Ithaca, "today" moves to the next date at 7 pm in winter (8 pm in summer).

Consequences:
- **U3**: Today/Tomorrow, saving by date, "I wore this", the 3-day "worn recently" window and past-event checks all use the wrong date in the evening. US-3.3 ("it is evening… Tomorrow") and journey J2 fail in Codespaces.
- **U2**: the "worn recently" ranking (`tools/closet_search.py`) and upcoming plans on `/gaps` use the same clock.
- **U4**: trip days, too.

Other existing behaviour:
- Weather requests already use `timezone=auto` (`tools/weather.py`), so each forecast day follows the city's own calendar.
- Stored timestamps are UTC.
- A laptop that runs ClosetCast locally has no problem.

U3's rule BR-DL1 requires dates to follow the user's intended timezone, never silently UTC.

## 2. Proposal

| Topic | Proposal |
| --- | --- |
| Source | A new optional setting `CLOSETCAST_TIMEZONE` in `.env`, holding a timezone name such as `America/New_York`. It is read by pydantic-settings like the other U1 settings, and documented in `.env.example` with an example value |
| Validation | Checked at startup with `zoneinfo`. An unknown name stops startup with an error that names the setting but not its value (U1 error style) |
| Fallback | If the setting is unset, the computer's own timezone. That is correct on a laptop |
| Never silent | If the setting is unset and the effective timezone is UTC (as in Codespaces), the startup log warns and `/today` shows "Dates use UTC. Set CLOSETCAST_TIMEZONE in .env." |
| How "today" is computed | The current UTC time converted with `zoneinfo` to the effective timezone, then its calendar date. `zoneinfo` handles daylight saving time |
| Date arithmetic | Unchanged. U3 only adds or subtracts whole days from dates (tomorrow, the 3-day window), so a daylight-saving change can't skip or repeat a date |
| Times shown | Timestamps such as "Forecast from 9:40 pm" are converted from UTC to the effective timezone for display. Storage stays UTC |
| Another city | The date stays the user's date; only the place changes (U1 BR-F1). For a city in another timezone, the forecast for that calendar date is used |
| Jobs, cache, database | Unchanged: UTC instants (`Clock.now()`) |

## 3. Changes Needing Cross-Unit Review

No interface changes. The `Clock` protocol (`now()`, `today()`) stays as it is; only the `SystemClock` implementation behind it changes.

| File (unit) | Change | Reviewer focus |
| --- | --- | --- |
| `src/closetcast/config.py` (U1) | New optional `CLOSETCAST_TIMEZONE` setting and its validation | Whole team |
| `src/closetcast/domain/clock.py` (U1) | `SystemClock.today()` uses the effective timezone; the protocol is unchanged | Whole team |
| `src/closetcast/container.py` (U1, shared) | Passes the effective timezone to `SystemClock` | Whole team |
| `.env.example` (U1) | Documents the setting | Whole team |
| Time display helper (`web/templating.py`, shared) | Converts UTC timestamps for display | May Wu (U2 pages show timestamps) |
| U2 behaviour, no code change | The "worn recently" ranking and `/gaps` upcoming plans follow the new date automatically. Check that U2's tests use the injected clock and are unaffected | **May Wu** |
| U1 `business-rules.md` BR-F1 | Wording: "local date in the user's intended timezone (`CLOSETCAST_TIMEZONE`, else the computer's)" | Whole team |
| U4 trip dates | Trip days use the same clock | Emma Dai |

**Open point for NFR Requirements**: `zoneinfo` needs the operating system's timezone data. Linux and macOS include it; Windows would need the `tzdata` package, which is a new dependency (NFR-S.7, SECURITY-10).

**Testing (PBT)**: a property test that, for any UTC instant in the effective timezone (including the days around daylight-saving changes), `today()` equals that instant's local calendar date, and that consecutive days never skip or repeat. Example tests cover the startup validation and the UTC warning.

## 4. Sign-Off (each reviewer ticks their own box; nobody ticks for someone else)

- [ ] Katherine Yang (U3): proposal approved for NFR Requirements on 2026-12-12; implementation review pending
- [ ] May Wu (U2): reviewed. Date: ______ Notes: ______
- [ ] Emma Dai (U4): reviewed. Date: ______ Notes: ______

Until all three boxes are ticked, the U1 changes above are not made. U3's NFR Requirements stage records the decision and its dependency. Checkpoint 3 browser checks (US-3.3, J2) must run with the timezone set, or before 7 pm Ithaca time.
