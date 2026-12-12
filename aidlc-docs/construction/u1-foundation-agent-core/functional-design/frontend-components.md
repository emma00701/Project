# Frontend Components: U1 Foundation & Agent Core

**Stage**: CONSTRUCTION - Functional Design (U1)
**Decisions applied**: Q19–Q21, Q23, Q25, CQ10
**Constraints**: server-rendered HTML with HTMX; no inline scripts or styles (NFR-S.3); WCAG 2.1 AA (NFR-U.1); laptop browsers only (NFR-U.3). U1 builds the shared shell; U2–U4 fill in feature pages.

---

## 1. Component Hierarchy

```text
base layout
+-- skip link ("Skip to main content")
+-- header
|   +-- site name (link to /)
|   +-- main navigation
+-- banner area
|   +-- AI status banner (only when AI status is not "available")
+-- main (one h1 per page)
|   +-- alert area (inline errors)
|   +-- page content (feature pages from U2-U4, or a placeholder)
+-- footer
    +-- Privacy link
    +-- health status text
```

Text alternative: every page uses the base layout. It has a skip link, a header with the site name and main navigation, a banner area for the AI status banner, the main area (alert area plus page content, one `h1`), and a footer with the Privacy link and health status.

---

## 2. Components

### 2.1 Base layout
| Item | Definition |
| --- | --- |
| Inputs | `page_title`, `active_nav`, `ai_status`, `health_ok`, `alerts` (list) |
| Rules | `<html lang="en">`; one `<h1>`; landmarks (`header`, `nav`, `main`, `footer`); vendored Pico CSS, HTMX and `app.js` only |

### 2.2 Main navigation (Q25 = A)
| Link | Path | Built by |
| --- | --- | --- |
| Home | `/` | U1 |
| Today | `/today` | U3 |
| Closet | `/closet` | U2 |
| Occasions | `/occasions` | U3 |
| Trips | `/trips` | U4 |
| Gaps | `/gaps` | U2 |
| Profile | `/profile` | U2 |

- The current page link has `aria-current="page"`.
- The site is a responsive web app. On a laptop, Home, Today, Closet, Occasions and Trips are in the header; below 48rem they move to a bar at the bottom. Gaps and Profile are icon buttons at the top right (updated 2026-12-12, U2 change request: app-style design).
- Until a unit delivers its page, the path shows the **placeholder page** (2.6).

### 2.3 AI status banner (BR-D2, BR-D3; Q23, CQ10)
| AI status | Banner text | Action |
| --- | --- | --- |
| `not_configured` | "AI features are not configured. Add your OpenAI API key to `.env` and restart ClosetCast." | none; AI buttons are disabled |
| `paused_auth` | "OpenAI rejected the API key (LLM_AUTH_FAILED). Fix the key in `.env` and restart, or press Resume AI." | "Resume AI" button (form POST) |
| `paused_quota` | "OpenAI credits or the spending limit are used up (LLM_QUOTA_EXHAUSTED). Add credits, then press Resume AI." | "Resume AI" button (form POST) |
| `available` | (no banner) | — |

- `role="status"` (polite announcement).
- "Resume AI" posts to `/ai/resume`, which sets the status to `available`, resumes blocked jobs (BR-D4) and returns to the same page.

### 2.4 AI action button (shared macro)
| Input | Meaning |
| --- | --- |
| `label`, `action_url`, `ai_status` | When `ai_status = not_configured`: rendered `disabled` with `aria-describedby` pointing to the banner text. Otherwise enabled |

Feature units use this macro for every AI action, so the Q23 rule is applied in one place.

### 2.5 Inline alert (Q21 = A, BR-E4)
| Input | Meaning |
| --- | --- |
| `message`, `code`, `retry_url` (optional) | Rendered at the top of the affected area with `role="alert"`. The message is in normal text, the code in small text "(LLM_UNAVAILABLE)". A "Try again" button appears when `retry_url` is given |

- Returned as an HTMX partial for HTMX requests, and inside the page for normal form posts.
- `VALIDATION_ERROR`: each field problem is shown next to its field, linked with `aria-describedby`; the summary alert lists the fields.

### 2.6 Placeholder page (Q25)
"‹Page name›: coming soon." It uses the base layout and returns HTTP 200. Each unit replaces its placeholder.

### 2.7 Error pages
| Page | When | Content |
| --- | --- | --- |
| 404 | unknown path, `PLAN_NOT_FOUND` on a page route | "Page not found." + link to Home |
| 500 | `INTERNAL_ERROR` | "Something went wrong. Try again." + request ID for reporting; no technical details |

### 2.8 Privacy notice page (Q19, Q20; BR-N)
| Item | Definition |
| --- | --- |
| Path | `GET /privacy-notice?next=<local path>` |
| Content | Heading; plain-language list of everything sent to OpenAI (BR-N1); a link to OpenAI's API data-usage policy; notice version |
| Action | "I understand" button: `POST /privacy-notice` with the version and `next`; stores the acknowledgement (BR-N3), then redirects to `next` if it is a local path (BR-N5), otherwise `/` |
| Already acknowledged | The page shows the notice with "You accepted this notice on ‹date›" and no button (reached from the footer link) |
| Redirect in | Any AI page action without the current acknowledgement redirects here with `next` set to the page the user came from |

### 2.9 Job progress component (shared by U2 tagging and U4 trip planning)
| Item | Definition |
| --- | --- |
| Input | `JobStatus` (or a list of them for a batch) |
| Display | One line per job: label, `display_status` ("queued", "working", "waiting for AI", "AI paused", "done", "failed") and a progress bar (`<progress>` with an accessible label) for `plan_trip` |
| Polling | While any shown job is not in a final state, the partial includes HTMX polling every 2 seconds (FR-1.3). When all are final, the returned partial has no polling attribute, so polling stops |
| Failed | Shows the error message and code, plus a "Retry" button for the owning unit's retry action |
| Accessibility | The container has `aria-live="polite"`; only changes in status text are announced |

### 2.10 Temperature display (BR-U3)
A macro that takes a °C value and the user's unit and returns, e.g., "9 °C" or "48 °F". Weather labels (BR-F8) and stale labels (CQ4) are shown next to the value in plain text.

---

## 3. Interaction Flows

### First AI action (US-9.1)
1. The user presses an AI action (e.g., "Upload photos").
2. The current notice version has not been acknowledged → redirect to `/privacy-notice?next=/closet`.
3. The user reads it and presses "I understand" → acknowledgement stored → redirect to `/closet`.
4. The user repeats the action; it now proceeds.

### No key configured (US-9.3)
1. The app starts without a key; the AI status is `not_configured`.
2. Every page shows the banner; AI buttons are disabled; closet, profile and saved plans work.

### Credits used up (CQ10)
1. An AI request fails with `LLM_QUOTA_EXHAUSTED` → inline alert, and the banner appears on later pages.
2. Tagging jobs show "AI paused".
3. The user adds credits and presses "Resume AI" (or another AI request succeeds) → banner gone, paused jobs resume.

---

## 4. Form Validation (client side)

HTML attributes only (`required`, `maxlength`, `type`) as a convenience. The server always validates again (SECURITY-05). No JavaScript validation.

## 5. Backend Interactions (U1 routes)

| Route | Method | Purpose |
| --- | --- | --- |
| `/` | GET | Home: short intro and links to the main flows |
| `/privacy-notice` | GET, POST | Notice page and acknowledgement |
| `/ai/resume` | POST | "Resume AI" (BR-D4) |
| `/health` | GET | JSON health (BR-H) |
| `/api/jobs/{id}` | GET | JSON `JobStatus` |
| `/jobs/{id}/status` | GET | HTML job progress partial (polling) |
| placeholder paths | GET | Placeholder pages until each unit delivers |

All POST routes are protected by the Origin check (NFR-S.5), designed in NFR Design.
