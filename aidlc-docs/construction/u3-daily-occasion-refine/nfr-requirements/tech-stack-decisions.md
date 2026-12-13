# Tech Stack Decisions: U3 Daily, Occasion & Refine

**Stage**: CONSTRUCTION - NFR Requirements (U3)
**Decision**: U1's stack is used unchanged. U3 itself adds **no new runtime dependency**. The only new dependency, `tzdata` on Windows, belongs to the cross-unit timezone change (U3-X3) and waits for its review.

---

## 1. How U3 Uses the Stack

| Need | Choice |
| --- | --- |
| Outfit decisions | U1's `AgentEngine` with the `agent` model and **no tools** (empty `allowed_tools`) |
| Event parsing | U1's `LLMClient.structured` with the `fast` model, no tools |
| Validation | Pure Python in `domain/` (`composition`, `variety`, formality), plus U1's `validate_outfit` and `check_weather_fit` |
| Curated content | `knowledge/dress_codes.json` and `knowledge/place_norms.json`, loaded with the standard `json` module into strict Pydantic models at startup |
| Place lookup | U1's shared `httpx` client, `MinIntervalLimiter` and `CacheRepository` (places kind, 30 days) |
| Storage | New SQLModel tables for daily plans, occasion plans and the items they show, created at startup like U1 and U2's. Writes in one transaction (U3-R2) |
| Pages | Jinja2 with HTMX (vendored) and Pico CSS; U2's `rating_form` and `to_buy_card` macros |
| Tests | pytest, Hypothesis, U1's fake LLM and mocked HTTP; recorded Nominatim responses |

## 2. Settings

| Setting | Default | Notes |
| --- | --- | --- |
| *(none new for U3)* | | U3 uses U1's model, timeout and Nominatim settings |
| `CLOSETCAST_TIMEZONE` (**proposed**, cross-unit) | unset: the computer's timezone | U3-X1. Added only after the U1, U2 and U4 reviews |

## 3. Shared Files U3 Must Change (team review required)

Under the team's shared-contract rule, these changes are **additive** and go into a small separate pull request reviewed by all three members (May Wu, Emma Dai, Katherine Yang).

| File | Change | Group |
| --- | --- | --- |
| `container.py` | Wire U3 services; register `PlanUsage` and `PlanNeedsSource`; register the `daily`, `occasion`, `refine_daily` and `refine_occasion` use cases; register `get_dress_code_guidance` and `lookup_place` in the tool registry | U3 shared-contract PR |
| `db/tables.py` | New tables for daily and occasion plans | U3 shared-contract PR |
| `domain/models.py` | New U3 models only (no changes to existing ones) | U3 shared-contract PR |
| `main.py` | Mount U3 routes; replace the `/today` and `/occasions` placeholders | U3 shared-contract PR |
| `domain/privacy.py`, `domain/models.py` (`PrivacyNotice`), `web/templates/privacy_notice.html` | **Privacy notice v2** (U3-S7): an additive optional field for services other than OpenAI, one line about OpenStreetMap, version 1 to 2. Venue lookups ship only with this change | U3 shared-contract PR, **U1 content** |
| `config.py`, `domain/clock.py`, `container.py`, `.env.example`, display helper, `pyproject.toml` (`tzdata` for Windows), U1 BR-F1 | **Timezone** (U3-X1 to X3) | Separate cross-unit PR, **after** the timezone review (`timezone-proposal.md`) |

Interfaces of U1 and U2 stay unchanged: no signatures, protocols or existing model fields change.

## 4. Windows Timezone Data (Q9)

| Option | Decision |
| --- | --- |
| `tzdata` on Windows only (`tzdata; sys_platform == "win32"`) | **Chosen** (Q9 = A). Already locked at 2026.6 through development tools, so the lock file adds no new package, only a runtime marker |
| `tzdata` on every platform | Rejected: unnecessary on macOS and Linux, where system data is used first |
| No Windows support | Rejected: the setup instructions cover Windows (NFR-S.1) |

## 5. Rejected Alternatives

| Alternative | Reason |
| --- | --- |
| Agent tools (`search_closet`, `get_style_profile`) for U3 | Redundant with the context; extra calls and latency (FD C5) |
| Top-25-per-category closet by default | Hides items; kept only as the fallback if the speed target is missed (Q3) |
| Server lock per plan | Not needed for one local user; atomic saves are enough (Q4) |
| App limit on AI requests | The OpenAI spending limit already controls cost (Q5) |
| Disclosure in setup docs only | Chosen against: the notice is updated as well (Q8 = B) |
| A code workaround for the timezone in U3 | Rejected: the `TZ` variable covers Codespaces until the cross-unit change (Q10) |
| A geocoding-based timezone (from the home city) | Not proposed: it would change U1's location model and U2's profile; the setting is simpler |
