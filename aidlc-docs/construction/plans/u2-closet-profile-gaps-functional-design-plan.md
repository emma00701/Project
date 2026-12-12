# Functional Design Plan: U2 Closet, Profile & Gaps

**Stage**: CONSTRUCTION - Functional Design (U2)
**Unit**: U2 Closet, Profile & Gaps (owner: May Wu)
**Stories**: US-1.1 to US-1.6, US-2.1 to US-2.3, US-7.1, US-7.2
**Inputs**: `unit-of-work.md` (U2), `unit-of-work-dependency.md`, `requirements.md`, `stories.md`, `component-methods.md`, `components.md`, `services.md`, the U1 design documents and the U1 code
**Extensions in force**: Security Baseline (enabled), Property-Based Testing (enabled, full). PBT-01 applies at this stage.

> **Gate note:** U1 was reported approved by May Wu on 2026-12-12T19:15:35Z, with Step 23 (live OpenAI smoke test) still not run. Step 23 stays open and must be run before U3 agent work. U2 development uses a local Ollama model for photo tagging; the product provider stays OpenAI (D19), and the tagging accuracy test (NFR-Q.1) is measured on the OpenAI model. **Update 2026-12-12:** Step 23 has now passed (5 of 5), so Checkpoint 1 is met.

Functional Design covers entities, rules and logic. Upload request limits, tagging concurrency and the upload pipeline belong to U2 NFR Requirements and NFR Design, so they are not asked here.

---

## Part A: Unit Context (Step 1)

| Area | U2 delivers | Used by |
| --- | --- | --- |
| Closet items | Full item model (adds to U1's core fields), manual add, edit, filter, delete, change log | U3, U4 |
| Photo tagging | Batch upload, `tag_photo` job handler, status display, retry | U3, U4 (through the closet) |
| Style profile | Profile form, home city, temperature sensitivity, units | U3, U4 |
| Ratings | Rating component, liked and disliked items and pairs, ratings summary, worn-log storage | U3, U4 |
| Closet search | `search_closet` and `get_style_profile` agent tools, `rank_items` | U3, U4 |
| Gaps | `detect_gaps`, GapService, search links, "to buy" component, `/gaps` page | U3, U4 |

### Already decided (not asked again)

- **Categories**: `top`, `bottom`, `dress`, `outerwear`, `shoes`, `accessory`. Jumpsuits and overalls are `dress`. `not_clothing` is never stored (U1 Q2, FR-1.4).
- **Core fields**: `id`, `category`, `warmth`, `rain_suitable`, `formality`, `deleted` are fixed by U1. U2 only adds fields.
- **Uploads**: at most 20 photos per batch and 10 MB each. A batch of 21 is rejected as a whole; a bad file is rejected alone (US-1.1).
- **AI outage**: photos wait and are tagged automatically later. Only permanent errors show "failed" with Retry (US-1.2).
- **Ratings** never exclude an item if that would leave no valid outfit (FR-2.3).
- **Gaps** are detected in code, not by the LLM (AD-7). No prices and no scraping (FR-7.3).

### Assumptions (tell Claude if any is wrong)

1. A photo that is not tagged yet is not a closet item. It shows as a pending tile and cannot be recommended.
2. Each photo's tagging status is stored with the photo, not only in the job, because job rows are deleted after 30 days (U1-A3).
3. Uploading the same photo twice creates two items. The user can delete one.
4. The change log (FR-1.8) is stored but has no page.
5. Until U3 exists, the rating and "to buy" components are tested with sample outfits.

---

## Part B: Functional Design Execution Checklist (after answers are approved)

- [x] B1. Analyze answers; create a clarification file if any answer is ambiguous or contradictory
- [x] B2. Check every decision against the requirements, stories and application design; list and apply needed document updates
- [x] B3. `domain-entities.md`: full closet item, photo upload and tagging result, filters, style profile, rating, preferences, worn log, change log, gap and gap suggestion; new error codes if needed
- [x] B4. `business-rules.md`: tag values and validation, upload and tagging, edit and delete, profile, rating and ranking, gap detection and priority, search links
- [x] B5. `business-logic-model.md`: upload-to-item flow, `tag_photo` handler, `search_closet`, `get_style_profile`, `rank_items`, `detect_gaps`, GapService
- [x] B6. `frontend-components.md`: closet page, upload and progress tiles, item form, filters, profile form, rating component, "to buy" component, gaps page
- [x] B7. Misuse cases (SECURITY-11): text inside a photo aimed at the AI, malicious uploads, prompt injection through comments and comfort rules, unsafe search links
- [x] B8. "Testable Properties" section (PBT-01) for every U2 component
- [x] B9. Validate Mermaid and ASCII content; include text alternatives
- [x] B10. Security Baseline and PBT compliance summary; present the completion message

---

## Part C: Questions (Step 3)

Write the letter after each `[Answer]:` tag. The recommended option comes first. If nothing fits, choose Other and describe what you want.

### Closet Items and Tags

## Question 1
How should an item's color be recorded? The tagging accuracy test (NFR-Q.1) compares the AI's primary color with the correct one, so colors need to be comparable.

A) **(Recommended)** A fixed list of about 16: black, white, grey, navy, blue, light blue, green, olive, red, burgundy, pink, purple, yellow, orange, brown, beige. One primary color is required; one secondary color is optional. Mostly multicolored items use their most visible color as primary.

B) A shorter list of about 10 basic colors (navy and light blue both count as blue). Easier to get right, but less useful for matching outfits.

C) Free text written by the AI or the user, such as "dusty rose".

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
How should the subcategory (for example "hoodie" or "rain jacket") be recorded?

A) **(Recommended)** Short free text (up to 40 characters), with suggestions for each category shown in the form. Code rules never depend on it; they use category, warmth, formality and rain suitability.

B) A fixed list for each category (about 8 to 10 each), with "other".

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
Which values should pattern and season have?

A) **(Recommended)** Pattern: solid, striped, checked, floral, graphic, other. Season: one or more of spring, summer, fall, winter. All four means "all year".

B) Same seasons, but pattern is only solid or patterned.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
When the AI finishes tagging a photo, when can the new item be recommended?

A) **(Recommended)** Immediately. It shows a "Review tags" badge until the user saves or confirms the tags, but the user doesn't have to review 20 items first.

B) Only after the user confirms its tags.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
What should happen to a photo the AI says is not clothing?

A) **(Recommended)** Delete the stored photo and show "This photo doesn't look like a clothing item", with a link to add the item manually in case the AI was wrong.

B) Keep the photo and let the user either add the item with that photo by filling in the tags, or discard it.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
US-1.6 says a deleted item still appears in saved plans, marked "removed from closet". What should happen to its photo?

A) **(Recommended)** If no saved plan uses the item, delete the photo file. If a plan uses it, keep the photo so the plan still shows it.

B) Always delete the photo. Saved plans show a placeholder image with the item's description.

C) Always keep the photo.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

### Style Profile

## Question 7
How should the user enter preferred styles, colors to avoid and comfort rules?

A) **(Recommended)** Styles: checkboxes (casual, smart casual, business, sporty, streetwear, minimalist, classic, boho). Colors to avoid: checkboxes from the color list in Question 1. Comfort rules: free text (up to 500 characters), such as "no heels".

B) Everything as free text.

C) Everything as checkboxes, including a fixed list of comfort rules.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 8
How strictly should the app apply colors to avoid and comfort rules?

A) **(Recommended)** Colors to avoid: code ranks those items lower but never hides them. Comfort rules: passed to the AI as the user's preferences, because free text can't be checked reliably in code.

B) Colors to avoid: code removes those items from recommendations completely. Comfort rules: passed to the AI.

C) Both are only passed to the AI; code does nothing with them.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 9
US-2.1 says a first-time user is guided to the profile form before their first recommendation. How strict is this?

A) **(Recommended)** The home page shows a setup prompt. The closet works without a profile, but asking for a recommendation needs one (`PROFILE_MISSING`). Only home city is required; the rest has defaults (normal sensitivity, °F).

B) Every page redirects to the profile form until it is saved.

C) The profile is optional, and the app uses defaults and asks for a city each time.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
What should happen if the city lookup service is down when the user saves their profile?

A) **(Recommended)** Save everything except the new home city, keep the previous city if there is one, and show "We couldn't check your city. Try again later."

B) Save nothing, keep the form filled in, and ask the user to try again later.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Ratings and Ranking

## Question 11
A rating applies to a whole outfit, but FR-2.3 stores liked and disliked items and pairs. What should a thumbs down on an outfit with a hoodie, jeans and sneakers record?

A) **(Recommended)** Each pair in the outfit (hoodie + jeans, hoodie + sneakers, jeans + sneakers) gets a small negative score; thumbs up gives a positive one. Single items are not scored, so one bad combination doesn't hurt a favorite item.

B) Both the pairs and each single item are scored.

C) The user picks which items or pair they disliked.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 12
What happens when ratings disagree, or when the user changes a rating?

A) **(Recommended)** Each outfit has one current rating, and a new rating replaces the old one. A pair's score is its thumbs up minus its thumbs down across outfits. Below zero means disliked.

B) The most recent rating that includes the pair decides, and older ratings are ignored.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 13
`search_closet` returns single items, so a disliked pair can't simply be ranked lower in the list. How should the agent learn about disliked pairs?

A) **(Recommended)** Two ways. Items that appear in disliked pairs rank slightly lower among similar items, and the results list the disliked pairs so the agent avoids combining them. U3 can also check the final outfit against the list.

B) Ranking only.

C) List of disliked pairs only, with no effect on ranking.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 14
How much rating history should `get_style_profile` give the AI?

A) **(Recommended)** The 10 most recent ratings that have comments, each comment cut to 300 characters, plus the disliked pairs. Comments are marked as user data, not instructions.

B) All comments ever written.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Gap Finder

## Question 15
Who writes the buying details, such as "waterproof, packable, neutral color to match your navy and grey items"? The team's agreed second scope cut is to use template text instead of the LLM. Today is December 12 and the deadline is December 16.

A) **(Recommended)** Take the scope cut: code fills in a template with the item type, required attributes, the reason, the days covered, and the most common neutral colors in the closet. No AI call, so it always works and is fast to build.

B) The AI writes the details, and the template is used when the AI is unavailable (the original plan).

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 16
When should the app report a gap?

A) **(Recommended)** When no owned item meets a need: a weather need from U1 (outerwear, light layer, rain layer), a missing required category (no shoes, or no bottom), or formality, when the best owned item in a required category is 2 or more levels below what the event needs.

B) Same as A, but formality counts as a gap when it is even 1 level below.

C) Weather needs and missing categories only, without formality. This would not cover the black-tie example in US-7.1.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 17
In what order should the "consider buying" list appear? US-7.2 requires a gap covering 4 days to come before one covering 1 day.

A) **(Recommended)** Most days or events covered first. Ties: missing required category, then rain or cold, then formality. Remaining ties: earliest date. The same need on several days is one entry.

B) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 18
What should the `/gaps` page show?

A) **(Recommended)** Gaps from saved plans dated today or later, combined into one list, with the plans each one affects. With no plans, it explains that gaps appear after planning an outfit, event or trip.

B) Gaps from the most recent plan only.

C) Same as A, plus general gaps in the closet that don't come from any plan (such as "you own no rain jacket").

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 19
Which site should the generic search link open? The link contains only the item type and attributes, never personal data.

A) **(Recommended)** Google web search.

B) DuckDuckGo web search, which tracks less.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Tagging Test Set

## Question 20
Where should the 60 labeled test photos (NFR-Q.1) be kept? The GitHub repository can be read without signing in, so photos committed to it would be public.

A) **(Recommended)** Commit only the label file (file name, category, primary color). Keep the photos in a gitignored folder and share them with the team privately.

B) Commit the photos too. The team confirms that they own every photo, that no people or personal details are visible, and that they are fine with them being public.

C) Use a public, openly licensed clothing photo dataset, and record its license.

D) Other (please describe after [Answer]: tag below)

[Answer]: A
