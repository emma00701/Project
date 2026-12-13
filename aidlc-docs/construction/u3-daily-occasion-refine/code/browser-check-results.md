# U3 Browser Check Results (Step 21)

**Unit**: U3 Daily, Occasion & Refine
**Checked by**: Katherine Yang, in her own browser
**Environment**: GitHub Codespaces; app started with `TZ=America/New_York uv run closetcast` from branch `u3-daily-occasion-refine` (commit 788f2f8); port 8000 forwarded with visibility **Private** (checked with `gh codespace ports`); real OpenAI API from `.env`
**Timezone used**: America/New_York (Sat Dec 12, about 10:30 pm local at the start)
**OpenAI budget**: at most 10 requests for all checks, counted from the server log (Katherine Yang, 2026-12-13T03:33Z)

Results are recorded only as Katherine confirms them. A check that can't be run stays unchecked. No keys, prompts, AI responses or photos are recorded.

## Results

| Check | What was checked | Result | Confirmed |
|---|---|---|---|
| Privacy Notice v2 | Footer Privacy link shows "Some features also use other services:" with the OpenStreetMap (Nominatim) venue line; the notice asks for acceptance again; accepting returns to the previous page | **Passed** ("Everything worked.") | Katherine Yang, 2026-12-13T03:37:01Z |
| J1 First outfit | Setup by hand (profile, 7 items, no photos). Today shows the "Get outfit" form (not the placeholder); Get outfit succeeds; weather strip, both outfit options, item descriptions and explanations shown; "I wore this" gives "Worn today" after the reload | **Passed** ("No errors."). The busy state (button disabled, "Choosing your outfit…") was not reported separately | Katherine Yang, 2026-12-13T03:47:34Z |
| J2 Plan tomorrow | Tomorrow's outfit generated; weather and forecast time shown; no "I wore this" on tomorrow's plan; Today kept the original outfit and "Worn today"; reopening Tomorrow showed the same saved outfit without regenerating | **Passed** ("No visible errors."). Server log: no AI request on reopening either day; today's plan not changed | Katherine Yang, 2026-12-13T03:52:09Z |
| J2 next morning (saved outfit shown with no AI request) | After midnight New York time (Sun Dec 13, 12:03 am), app restarted with `TZ=America/New_York` (port still Private): Today showed the outfit planned the evening before as Tomorrow, with no new request | **Passed**. Server log: one `GET /today`, 0 OpenAI requests; the Dec 13 plan unchanged since it was saved at 03:50 UTC. Real time, no clock change or other timezone | Katherine Yang, 2026-12-13T05:05:19Z |
| J4 Event with a dress code | Described "Black-tie evening concert at the Sagrada Família in Barcelona on December 20."; review form filled in with the curated Black tie guidance; plan page with Barcelona forecast, "Dress-code guide", place recommendations for a place of worship with the light-layer note, "Below the event's dress code" and to-buy cards; refined with "I'd rather not wear the boots"; listed under Upcoming and reopened without regenerating | **Passed**. Saved plan (read-only check): curated `black_tie`, level 5; place `place_of_worship`, source `matched`; `below_dress_code` true; 2 to-buy cards; forecast weather; refined once | Katherine Yang, 2026-12-13T03:56:41Z |
| K2 (from U2) | `/gaps` lists to-buy cards from U3 plans | **Passed**: `/gaps` listed to-buy cards from the J4 occasion plan | Katherine Yang, 2026-12-13T03:56:41Z |
| K3 (from U2) | `/gaps` says "Your closet covers all your upcoming plans." | **Passed**: the message shown with no to-buy cards, with today's U3 daily plan saved (checked before tomorrow's plan) | Katherine Yang, 2026-12-13T03:52:09Z |
| M (from U2) | Rating on an outfit card updates without a page reload | **Passed**: Like on a Today outfit card updated without a page refresh | Katherine Yang, 2026-12-13T03:47:34Z |

## OpenAI requests used

| After | Requests (running total) |
|---|---|
| Privacy Notice v2 | 0 |
| J1 and M (one daily outfit request, no retry) | 1 |
| K3 (no AI) and J2 (one daily outfit request for tomorrow, no retry) | 2 |
| J4 and K2 (parse, plan and refine, one request each, no retry; reopening and `/gaps` made none) | 5 |

| J2 next morning (separate server run) | 5 (0 new) |

**Total: 5 OpenAI requests of the 10 allowed**, all successful on the first attempt (server log, `llm call` lines and their `attempts`). No live test modules were run.
