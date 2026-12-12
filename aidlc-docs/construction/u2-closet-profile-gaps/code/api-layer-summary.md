# U2 API Layer Summary

**Unit**: U2 Closet, Profile & Gaps
**Plan steps**: 1 (AI address), 9 (wiring), 12 (JSON routes and tests)
**Stories**: US-1.1 to US-1.6, US-2.1, US-2.2, US-7.2
**Created**: 2026-12-12

## 1. JSON Routes (`api/routes/`)

| Method and path | Purpose | Main errors |
|---|---|---|
| `GET /api/closet` | One page of items, with filters | `VALIDATION_ERROR` 422 |
| `POST /api/closet` | Add an item by hand (201) | `VALIDATION_ERROR` |
| `GET`, `PUT`, `DELETE /api/closet/{id}` | Read, edit, delete (204) | `ITEM_NOT_FOUND` 404 |
| `POST /api/closet/{id}/confirm` | Tags look right | `ITEM_NOT_FOUND` |
| `POST /api/closet/photos` | Upload 1 to 20 photos | `PRIVACY_NOTICE_REQUIRED`, `LLM_NOT_CONFIGURED`, `BATCH_TOO_LARGE`; `INVALID_IMAGE` and `IMAGE_TOO_LARGE` per file |
| `GET /api/closet/batches/{id}` | Tagging progress | `PHOTO_NOT_FOUND` 404 |
| `POST /api/closet/photos/{id}/retry`, `/dismiss` | Retry or clear one photo | `PHOTO_NOT_FOUND` |
| `GET`, `PUT /api/profile` | Style profile | `CITY_NOT_FOUND`, `VALIDATION_ERROR` |
| `POST /api/ratings` | Rate an outfit | `ITEM_NOT_FOUND`, `VALIDATION_ERROR` |
| `GET /api/gaps` | Prioritized buying list | — |

All routes use U1's error format, security headers, and Host and Origin checks. The two photo upload routes (page and JSON) accept up to 210 MB per request; every other route keeps the 1 MB limit. The privacy notice and AI configuration are checked before the uploaded files are read.

## 2. AI Address (`config.py`, `agent/llm.py`)

`OPENAI_BASE_URL` is checked at startup. Only the official OpenAI address and addresses on this computer are accepted; anything else stops the app without repeating the value.

| Address | Key sent | Network client |
|---|---|---|
| OpenAI (default) | The key from `.env` | The SDK's own client |
| This computer, for example Ollama | A fixed placeholder, never the real key | No redirects; proxy settings ignored |

This change is shared by all units. It is on its own branch, `u2-ai-address`, for review by the whole team.

## 3. Wiring (`container.py`, `main.py`)

- The container builds the U2 services, registers `search_closet` and `get_style_profile` with the agent, and registers the `tag_photo` job.
- `add_closet_profile_gaps` in `main.EXTENSIONS` adds the routes and the upload limits.
- The photo cleanup runs after interrupted jobs are re-queued and before the job runner starts.

## 4. What U3 and U4 Use

| Need | Use |
|---|---|
| Ranked closet and profile text for the first prompt | `container.context_builder.wardrobe()`; raises `CLOSET_EMPTY` |
| Let the agent look things up | Tools `search_closet` and `get_style_profile` |
| Check that the profile is complete | `container.profile.require_complete()`; raises `PROFILE_MISSING` |
| Record what was worn | `container.profile.mark_worn(day, item_ids)` |
| Suggestions for one plan | `container.gaps.find(needs)`. Save the result with the plan |
| Make saved plans count on `/gaps` | `container.plans.add_needs(source)` |
| Keep photos of items used in saved plans | `container.plans.add_usage(source)` |
| "To buy" cards and rating buttons | Template macros `to_buy_card` and `rating_form` (see [frontend-summary.md](frontend-summary.md)) |

Until a unit registers its plans, `/gaps` says there are no upcoming plans, and deleting an item also deletes its photo.

## 5. Tests

- `integration/test_closet_api.py`: every route, error codes, the privacy and configuration order, body limits, and requests from another site.
- `unit/test_config.py`, `unit/agent/test_llm_adapter.py`, `property/test_ai_address_props.py`: the address check, and that a local address never receives the key.
