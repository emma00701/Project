# Frontend Components: U2 Closet, Profile & Gaps

**Stage**: CONSTRUCTION - Functional Design (U2)
**Constraints**: U1's base layout, alerts, AI button and job polling are reused. Server-rendered HTML with HTMX, no inline scripts or styles, WCAG 2.1 AA, laptop browsers.

---

## 1. Component Hierarchy

```text
/closet
+-- upload form (AI button, photo picker)
+-- upload results and photo tiles
+-- filter form
+-- item grid
|   +-- item card
+-- empty or no-match message

/closet/new, /closet/{id}
+-- item form

/profile
+-- profile form

/gaps
+-- suggestion list
|   +-- to-buy card
+-- empty message

/ (home)
+-- profile setup prompt

shared with U3 and U4
+-- rating component
+-- to-buy card
```

Text alternative: the closet page has an upload form, photo tiles, a filter form and a grid of item cards. Adding and editing use one item form. The profile page has one form. The gaps page lists to-buy cards. The home page gains a profile setup prompt. U3 and U4 reuse the rating component and the to-buy card.

---

## 2. Components

### 2.1 Upload form
| Item | Definition |
| --- | --- |
| Input | `ai_status` |
| Fields | File picker for several photos; hint "Up to 20 JPEG, PNG or WebP photos, 10 MB each, one item per photo" |
| Action | `POST /closet/photos`, with U1's AI button. Redirects to the privacy notice first if needed |
| Result | Tiles for accepted photos, and a list of rejected files with the reason for each |

### 2.2 Photo tile
| Status | Shows | Actions |
| --- | --- | --- |
| queued, working | photo, status text | none |
| waiting for AI, AI paused | photo, status text | none (the banner has "Resume AI") |
| tagged | item description | "Review tags" |
| not clothing | "This photo doesn't look like a clothing item." | "Add it manually", "Dismiss" |
| failed | "This photo couldn't be tagged. Try again." | "Retry", "Dismiss" |

The tile list polls every 2 seconds while a photo is pending and announces changes politely (U1 2.9). When a photo finishes, the item grid refreshes.

### 2.3 Item card
Photo or placeholder with the description as alt text, the description as a heading, formality, warmth and rain labels in words, and a "Review tags" badge while unreviewed. The card links to the edit page.

### 2.4 Filter form
Category, color, formality range, warmth range and "rain suitable". Submits with GET, so a filtered view can be bookmarked. Shows the number of matches and "Clear filters". Below the grid, "Previous" and "Next" links move between pages of 60 items and keep the filters (updated 2026-12-12, U2 NFR Requirements).

### 2.5 Item form (add and edit)
| Field | Control | Required |
| --- | --- | --- |
| Category | select | yes |
| Subcategory | text, 40 characters, with suggestions for the category | no |
| Primary color, secondary color | select with color names | primary only |
| Pattern | select | yes |
| Formality, warmth | select from 1 to 5, each with a word label | yes |
| Seasons | checkboxes | at least one |
| Rain suitable | checkbox | no |

- Edit shows the photo. "Save" also confirms the tags, and "Tags look right" confirms them without changes.
- "Delete" opens a confirmation page, so it works without JavaScript: "Remove this item from your closet? Saved plans will show it as removed."
- Errors appear next to their fields, and entered values stay.

### 2.6 Profile form
| Field | Control |
| --- | --- |
| Home city (required) | text, 100 characters; the confirmed name is shown, for example "Ithaca, New York, United States" |
| Temperature sensitivity | radio: runs cold, normal, runs warm |
| Units | radio: °F, °C |
| Preferred styles, colors to avoid | checkboxes |
| Comfort rules | text area, 500 characters, example "no heels" |

### 2.7 Profile setup prompt (home page)
Shown until the profile is complete: "Set up your style profile to get outfit recommendations", with a link to `/profile`.

### 2.8 Rating component (for U3 and U4)
| Item | Definition |
| --- | --- |
| Input | item IDs, current rating (optional) |
| Controls | "Like" and "Dislike" buttons with a pressed state, and an optional comment (2,000 characters) |
| Action | `POST /ratings`; the component is replaced with the saved state |

### 2.9 To-buy card (for the gaps page, U3 and U4)
Labeled "To buy" in text as well as style, and placed outside the list of owned items (US-7.1). Shows the title, attributes, reason, days or events covered, and "Search the web for this", which opens Google in a new tab and says so.

### 2.10 Gaps page
Heading "Consider buying", then to-buy cards in priority order. With nothing to show:
- no upcoming plans: "Gaps appear here after you plan an outfit, event or trip.";
- plans but no gaps: "Your closet covers all your upcoming plans."

---

### 2.11 Responsive design (updated 2026-12-12, U2 change requests)
- **Layout**: full width up to 80rem. Narrow screens get one column and a menu at the bottom; from 48rem the menu is in the header and the item photo sits next to its tags; from 64rem the home page shows its plan links beside the main panel.
- **Closet**: "Add clothes" and "Filters" open panels. Category is a row of chips above the items and keeps the other filters; it is no longer a dropdown.
- **Item form**: category, main color, formality, warmth, seasons and rain are chips. Pattern and second color stay dropdowns. Save stays visible at the bottom.
- **Home**: the question "What should I wear today?", the profile prompt, links to events and trips, and the 8 newest items.
- **Photos** blend into a grey tile, so photos with a white background look like cut-outs. Backgrounds are not removed.
- The design is light only. It uses the device's own font and no new library.

## 3. Interaction Flows

### First-time setup (journey J1)
1. Home shows the setup prompt; the user saves the profile and sees the confirmed city.
2. On `/closet`, the user uploads photos and accepts the privacy notice the first time. U1 sends the user back to `/closet`, where they choose the photos again.
3. Tiles update as photos are tagged, and items appear with "Review tags".
4. The user corrects any wrong tags.

### AI unavailable
Tiles show "waiting for AI" or "AI paused". Browsing, editing, manual items, the profile and gaps keep working.

---

## 4. Routes

| Route | Method | Purpose |
| --- | --- | --- |
| `/closet` | GET | Grid, filters and current tiles |
| `/closet/photos` | POST | Upload a batch |
| `/closet/batches/{batch_id}` | GET | Tiles partial (polling) |
| `/closet/photos/{id}/retry`, `/closet/photos/{id}/dismiss` | POST | Retry or dismiss |
| `/closet/photos/{id}/image`, `/closet/{id}/image` | GET | Photo by ID |
| `/closet/new` | GET, POST | Add manually |
| `/closet/{id}` | GET, POST | Edit |
| `/closet/{id}/confirm` | POST | Confirm the tags |
| `/closet/{id}/delete` | GET, POST | Confirmation page, then delete |
| `/profile` | GET, POST | Profile |
| `/ratings` | POST | Save a rating |
| `/gaps` | GET | Gap list |

JSON versions live under `/api/closet`, `/api/profile`, `/api/ratings` and `/api/gaps` and use the same services. All POST routes have U1's Origin check. The server validates everything; HTML attributes are only a convenience.
