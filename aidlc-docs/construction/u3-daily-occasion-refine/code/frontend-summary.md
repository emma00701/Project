# U3 Frontend Summary

**Unit**: U3 Daily, Occasion & Refine
**Plan steps**: 15 (pages), 16 (page tests)
**Stories**: US-3.1 to US-3.6, US-4.1 to US-4.4, US-5.5, US-8.2, and U3's part of US-1.6 and US-7.1
**Created**: 2026-12-13

The pages use U1's shell and U2's components: server-rendered Jinja2, HTMX for the rating component, and no inline scripts or styles. No navigation entries or libraries were added.

## 1. Pages

| Path | Template | What the user can do |
|---|---|---|
| `/today`, `/today?day=tomorrow` | `today.html` | Get an outfit; see the weather strip, two outfit cards (or one with the reason), to-buy cards; rate; "I wore this" (today only); open Regenerate or "Change this outfit" |
| `/today/regenerate` | `today.html` | The form filled in with the saved city and plans text |
| `/occasions` | `occasions/list.html` | Describe an event; open upcoming or past plans |
| `POST /occasions/parse` | `occasions/review.html` | Correct the parsed details; see the curated guidance for the chosen guide type, or the low-confidence note |
| `/occasions/{id}` | `occasions/plan.html`, `occasions/unreadable.html` | Event summary, weather, guidance, place recommendations, outfit card, to-buy cards, refine form |

`/today` and `/occasions` replace U1's placeholder pages. Successful POSTs redirect to the page, so a reload never repeats an AI request.

## 2. Components (`templates/u3/macros.html`)

| Macro | FD section | Notes |
|---|---|---|
| `weather_strip` | 2.2 | City ("this time only" for an override), high, low, rain chance, "Forecast from 9:40 pm yesterday", U1's labels |
| `outfit_card` | 2.4 | Items with cut-out photos and "removed from closet"; labels "Incomplete: no shoes" and "Below the event's dress code"; explanation; "Why this again" reasons; weather notes; U2's `rating_form`; "I wore this" or "Worn today" |
| `to_buy_section` | 2.5 | U2's `to_buy_card`, after the outfit cards, never inside them |
| `guidance_panel` | 2.9 | "Dress-code guide" or "Low confidence: general guidance from AI" |
| `place_panel` | 2.10 | "Recommendations for this place"; the cardigan note only for an identified place of worship |
| `refine_form` | 2.6 | "Change this outfit", 1 to 2,000 characters |
| `ai_submit`, `counted_textarea` | 2.3, 2.7 | AI buttons are disabled while AI is paused or not configured, and each has an `aria-live` status |

Display values (temperatures, labels, forecast time, incomplete text) are computed in `web/u3_views.py` from the saved plan; the AI never writes them.

## 3. Script (`static/u3.js`)

Loaded only by U3's pages, so U1's and U2's shared files are unchanged. A form marked `data-busy` disables its buttons and writes its status ("Choosing your outfit…") while the request runs. A textarea marked `data-counter` shows the characters used. Without the script every form still works, and the server checks every limit.

## 4. Errors on Pages

| Error | Shown as |
|---|---|
| `CITY_NOT_FOUND` | Next to the city field, with the entered values kept |
| `PROFILE_MISSING`, `CLOSET_EMPTY` | The message with a link to `/profile` or `/closet` |
| AI errors | U1's message; the saved plan stays visible |
| Failed Regenerate | Also "Your closet may not have another outfit for this day." |
| Failed parse | The review form, empty, with the message (BR-EV6) |
| Missing or past event date | Highlighted on the date field |
| Privacy notice not accepted | Redirect to the notice, then back |

## 5. Tests (`integration/test_u3_pages.py`)

Every response is checked with `tests/support/a11y.py` (one `h1`, landmarks, labels, alt text, unique IDs, no inline scripts or styles, `data-testid` on every control).

| Test | Covers |
|---|---|
| J1, J2, J4 | First outfit, rating in place (M at page level), "I wore this"; planning tomorrow and seeing it next morning with no AI request; event parse, review, plan, refine and list |
| Regenerate, refine | Pre-filled form, failure hint with the plan kept, length errors |
| Errors | City, plans and description limits, setup links, privacy redirect, failed parse, past date |
| Labels | Incomplete, single option, below dress code, low confidence, removed from closet, unreadable plan |
| Escaping | Titles, descriptions and AI explanations are escaped |
| K2, K3 | `/gaps` shows U3's to-buy cards, and "covers all your upcoming plans" when nothing is missing |
| Speed | `/today`, `/occasions`, a plan page and `/gaps` under 1 s with 500 items and 200 plans |

The page-level K2, K3 and M tests don't replace the real-browser checks, which Katherine runs in Step 21.
