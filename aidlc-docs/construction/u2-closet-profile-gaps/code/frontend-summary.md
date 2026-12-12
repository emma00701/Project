# U2 Frontend Summary

**Unit**: U2 Closet, Profile & Gaps
**Plan steps**: 13 (pages), 14 (page tests)
**Stories**: US-1.1 to US-1.6, US-2.1, US-2.2, US-7.1, US-7.2
**Created**: 2026-12-12

The pages use U1's shell: server-rendered Jinja2, HTMX for partial updates, and no inline scripts or styles.

## 1. Pages

| Path | Template | What the user can do |
|---|---|---|
| `/closet` | `closet/index.html`, `closet/tiles.html` | Upload photos, follow tagging, filter and browse (60 per page) |
| `/closet/new`, `/closet/{id}` | `closet/item.html` | Add an item, edit tags, or confirm that the tags look right |
| `/closet/{id}/delete` | `closet/delete.html` | Confirm before deleting |
| `/profile` | `profile.html` | Home city, sensitivity, units, styles, colors, comfort rules |
| `/gaps` | `gaps.html` | Buying list, most useful first |
| `/` | `home.html` (extended) | Setup prompt until the profile is complete |

`/closet`, `/profile` and `/gaps` replace U1's placeholder pages.

## 1a. Responsive Design (change requests, 2026-12-12)

- `static/app.css` holds the whole look: colors at the top, then frame, buttons and chips, forms, messages, photos, pages. It sits on top of Pico CSS.
- `templates/icons.html` has the `icon(name)` macro. `macros.html` has `chip(...)`, one tappable choice built on a real checkbox or radio button.
- The CSS is mobile first, with steps at 48rem and 64rem. `.narrow` keeps single-column pages readable.
- `NavItem.place` decides whether a page is in the main menu (`"tabs"`) or an icon at the top right (`"top"`).
- For new pages, use `.pill` for links that look like buttons, `.chips`, `.cutout` around item photos, `.rail` for sideways lists, `.empty-screen` for empty pages and `.action-bar` for a Save button that stays visible.

## 2. Parts for U3 and U4 (`macros.html`)

- `to_buy_card`: one gap suggestion, with its reason, the days it covers and a search link.
- `rating_form(item_ids, rating, next_path)`: Like and Dislike with an optional comment.

## 3. Page Behavior

| Behavior | With JavaScript | Without JavaScript |
|---|---|---|
| Tagging progress | Tiles refresh every few seconds and stop when done; the server answers 204 when nothing changed | Reload the page |
| New items | The item grid refreshes when a photo is tagged | Reload the page |
| Type suggestions | Follow the chosen category | The first category's suggestions stay; any text can be typed |
| Rating | Only the rating form updates | The page reloads |

- A form with an error keeps everything the user typed and shows the problem at the field.
- All other text from the user or the AI is escaped when shown.
- The same upload form sent twice shows the first upload again.

## 4. Tests and What Is Still Open

`integration/test_closet_pages.py` covers each page and form, the polling answers, paging, a page request during an upload, and speed with 500 items and 1,000 ratings (pages under 1 s; search and gap detection under 200 ms).

Screenshots of the responsive design were checked with a fake AI and real clothing photos: home, closet and item at 1440, 820 and 500 pixels; add item at 820 and 500; profile, gaps and filters at 1440. **Not yet checked in a real browser:** live tile updates, the grid refresh, switching type suggestions, and the rating update without a reload. These are part of Step 19. *Update 2026-12-12 (Step 19, `browser-check-results.md`): live tile updates, the grid refresh and switching type suggestions passed in a real browser. The rating update without a reload is deferred to U3/U4, because no U2 page shows the rating form.*
