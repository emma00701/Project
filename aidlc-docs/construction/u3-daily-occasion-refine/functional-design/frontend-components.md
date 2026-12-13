# Frontend Components: U3 Daily, Occasion & Refine

**Stage**: CONSTRUCTION - Functional Design (U3)

**Constraints**:
- U1's base layout, alerts and AI button are reused, as are U2's responsive shell, chips, cut-out photo tiles, `rating_form` and `to_buy_card`.
- Server-rendered HTML with HTMX; no inline scripts or styles (NFR-S.3).
- WCAG 2.1 AA.
- U3 replaces the `/today` and `/occasions` placeholders. It adds no navigation entries and no new library.

---

## 1. Component Hierarchy

```text
/today?day=today|tomorrow
+-- day switch (Today | Tomorrow)
+-- weather strip
+-- [no plan]  daily form ("Get outfit")
+-- [plan]     outfit card (primary)
|              +-- item list (photo, description, "removed from closet")
|              +-- explanation and exception reasons
|              +-- incomplete label
|              +-- rating component (U2)
|              +-- "I wore this" (today only)
|              outfit card (alternative) or "no alternative" note
|              partial note
|              to-buy section
|              +-- to-buy card (U2)
|              actions: Regenerate (opens pre-filled form), Change this outfit (refine form)

/occasions
+-- "Plan an event" form (description)
+-- upcoming list, past list
+-- empty message

/occasions/review  (after parsing)
+-- review form (title, date, city, venue, dress code, setting, guide type)

/occasions/{id}
+-- event summary
+-- weather strip
+-- dress-code guidance (curated or "Low confidence")
+-- place norms (when a venue was given)
+-- outfit card (with "Below the event's dress code" when flagged)
|   +-- rating component (U2)
+-- to-buy section
+-- refine form
```

Text alternative:
- **Today page**: a Today/Tomorrow switch and a weather strip, then either the "Get outfit" form or the saved plan. A saved plan shows:
  - the primary and alternative outfit cards (items, explanation, labels, rating, "I wore this");
  - any note;
  - the to-buy section;
  - Regenerate and refine actions.
- **Occasions page**: a form to describe an event and lists of upcoming and past plans.
- **Review page**: after parsing, a form to correct the event details.
- **Occasion plan page**: the event, the weather, the dress-code guidance and the place norms, then one outfit card with rating, the to-buy section and a refine form.

---

## 2. Components

### 2.1 Day switch
Two links, "Today" and "Tomorrow", with the current one marked `aria-current="page"`. Only these two days exist (A2).

### 2.2 Weather strip

| Shows | Rule |
| --- | --- |
| City (display name) | Marked "(this time only)" when the city was overridden (D4) |
| High, low, rain chance | In the profile's unit (U1 BR-U); "Rain chance unknown" when missing |
| Source | "Forecast from <time>" (BR-DL7), or U1's typical-weather label for occasions far ahead |
| Labels | U1 stale or typical-weather labels in text |

### 2.3 Daily form

| Field | Control | Validation (server is authoritative) |
| --- | --- | --- |
| City | text, placeholder = home city | optional, up to 100 characters |
| Plans for the day | textarea with a character counter | optional, up to 1,000 characters |
| Submit | U1 AI button: "Get outfit", or "Regenerate" when pre-filled | Disabled while running, with a "Choosing your outfit…" status |

Errors:
- `CITY_NOT_FOUND`: shown next to the city field ("We couldn't find that city. Check the spelling."), with the entered values kept (US-3.5).
- `PROFILE_MISSING`: links to `/profile`.
- `CLOSET_EMPTY`: "Add some clothes to your closet first", linking to `/closet`.
- AI errors: U1's message; the saved plan stays visible.
- A failed Regenerate also shows "Your closet may not have another outfit for this day." (BR-RG6).

### 2.4 Outfit card

| Part | Definition |
| --- | --- |
| Heading | "Your outfit", "Another option" or "Event outfit" |
| Items | One row per item: cut-out photo (alt text = description) or a category icon, the description, and "removed from closet" for deleted items (US-1.6) |
| Labels | "Incomplete: no shoes" (BR-CO7); "Below the event's dress code" (BR-FO4). Text, not only color |
| Explanation | Plain text, escaped |
| Exception reasons | "Why this again: <reason>" for each exception (BR-AV3) |
| Unmet weather notes | U1 notes such as "70% chance of rain: you have no rain layer" |
| Rating | U2 `rating_form(item_ids, rating, next_path)`. Updates in place with HTMX, with no reload (U2 check M) |
| "I wore this" | Button; today's plan only; replaced by "Worn today" (BR-WO4) |

### 2.5 To-buy section
Heading "Not in your closet: to buy", placed after the outfit cards, never inside them (US-7.1). Each saved suggestion is a U2 `to_buy_card`. Hidden when there are no gaps.

### 2.6 Refine form ("Change this outfit")
A textarea (1 to 2,000 characters, counter) with the hint "For example: casual Friday, or no tie". An AI button labeled "Update outfit". On success the page reloads the replaced plan. On failure the current plan stays and the error is shown (BR-RF6).

### 2.7 Event form (`/occasions`)
A textarea "Describe the event" (1 to 2,000 characters, counter) with an AI button labeled "Read event details". A longer description shows the validation message without an AI call.

### 2.8 Review form (`/occasions/review`)

| Field | Control | Rules |
| --- | --- | --- |
| Title | text | 1 to 100 characters |
| Date | date input | **Required**, today or later; highlighted when missing or past (BR-EV3) |
| City | text, pre-filled with the parsed city or the home city | up to 100 characters |
| Venue | text | optional, up to 100 characters |
| Dress code | text | optional, up to 100 characters |
| Setting | radio: indoor, outdoor, don't know | default "don't know" |
| Guide type | select: the 18 names, plus "None of these" | default from parsing |
| Description | carried in a hidden field, shown read-only in a collapsed section | unchanged |
| Submit | AI button "Plan my outfit" | |

Below the form, the guidance panel (§2.9) shows the curated guidance for the parsed guide type (BR-EV7, US-4.1). It is looked up in code with no AI call. With "None of these", it reads "No guide entry for this event. Low-confidence guidance will come with your outfit." If the user changes the guide type, the plan page shows the guidance for the confirmed type.

If parsing failed, the page still opens with an empty form and the message, so the user can fill it in (BR-EV6).

### 2.9 Guidance panel
Shows the name, level in words ("Formal"), expected points, points to avoid and notes. A curated entry is labeled "Dress-code guide". Low-confidence guidance is labeled "Low confidence: general guidance from AI" (US-4.3).

### 2.10 Place-norms panel
Shows the venue and the place type label ("Place of worship"), then the recommendation, which ends with "Check the venue's own rules." Generic guidance is labeled "General guidance (place not identified)" (US-5.5, US-9.4). For an identified place of worship, the panel adds "A light layer such as a cardigan can be added to cover shoulders." (BR-CO11). The panel is headed "Recommendations for this place", never "Rules".

### 2.11 Occasions list

| Section | Order | Row |
| --- | --- | --- |
| Upcoming | soonest first | title, date, city, dress code name |
| Past | most recent first | same, in muted text |

Empty state: "No events yet. Describe one above to plan an outfit." There is no delete control (Q21).

---

## 3. Interaction Flows

### Journey J1 (first outfit) and J2 (plan tomorrow the night before)
1. `/today` with no plan shows the form. The user adds plans text and clicks "Get outfit".
2. The page shows the weather, two outfit cards, any to-buy cards and the actions.
3. J2: the user switches to "Tomorrow" and asks the night before. Next morning, "Today" shows the same saved outfit without any AI request, with "Forecast from 9:40 pm yesterday".
4. The user rates an outfit (in place) and clicks "I wore this".

### Journey J4 (event with a dress code)
1. On `/occasions`, the user describes the event and clicks "Read event details".
2. The review form shows the parsed fields, with the date highlighted if missing, and the curated guidance for the parsed type. The user corrects fields and clicks "Plan my outfit".
3. `/occasions/{id}` shows the guidance, place norms, outfit and to-buy cards.
4. The user writes "I'd rather not wear the tie" and clicks "Update outfit". The revised outfit replaces the plan, and the explanation says whether it still meets the dress code.
5. Later, the plan opens from the list without any AI request.

### AI unavailable (journey J5)
Saved daily and occasion plans still open. Get outfit, Regenerate, parse, plan and refine show U1's AI error, and any saved plan stays as it was (US-3.4, US-9.3).

---

## 4. Routes

| Route | Method | Purpose |
| --- | --- | --- |
| `/today` | GET | `?day=today` (default) or `tomorrow`; saved plan or form |
| `/today` | POST | Get outfit (target, city, plans) |
| `/today/regenerate` | GET, POST | Pre-filled form, then regenerate (BR-RG1) |
| `/today/refine` | POST | Refine the plan for the target day |
| `/today/worn` | POST | `role = primary` or `alternative`; today only |
| `/occasions` | GET | Event form and lists |
| `/occasions/parse` | POST | Step 1; renders the review form |
| `/occasions` | POST | Step 2; plans the confirmed event and redirects to `/occasions/{id}` |
| `/occasions/{id}` | GET | Saved plan |
| `/occasions/{id}/refine` | POST | Refine |

**JSON API**:
- `/api/outfits/daily/{date}`: GET the saved plan;
- `/api/outfits/daily`: POST a request;
- `/api/outfits/daily/{date}/regenerate`, `/refine`, `/worn`: POST;
- `/api/occasions/parse`: POST;
- `/api/occasions`: GET or POST;
- `/api/occasions/{id}`: GET;
- `/api/occasions/{id}/refine`: POST.

All of them use the same services. Every POST route has U1's Origin check, and AI routes check the privacy notice first (`ensure_ai_allowed`). Successful POSTs redirect to the plan page (post, redirect, get), so a reload never repeats an AI request.

---

## 5. Carried-Over Browser Checks (from U2)

These become testable once U3's pages work. They are recorded in U3's browser verification, not here:

| Check | How U3 enables it |
| --- | --- |
| K2 | Saved daily and occasion plans register `PlanNeedsSource`, so `/gaps` lists their to-buy cards |
| K3 | Plans whose needs are all covered give "Your closet covers all your upcoming plans." |
| M | `rating_form` on U3's outfit cards updates without a page reload |
