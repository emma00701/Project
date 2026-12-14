# U4 Functional Design plan — Trip, Packing & Trip Refinement

Owner: Emma Dai · Construction · AI-DLC v1.0.1 · Awaiting team answers

Read each choice with the team. Record a letter and a short reason for every question. A is a recommendation throughout. X allows a different approach. Nothing is approved yet.

## Scope and evidence

The [unit definition](../../inception/application-design/unit-of-work.md) and [story map](../../inception/application-design/unit-of-work-story-map.md) assign 13 stories to U4. Use the [requirements](../../inception/requirements/requirements.md), [stories](../../inception/user-stories/stories.md) and [component contracts](../../inception/application-design/component-methods.md). The execution plan requires Functional Design, NFR Requirements, NFR Design and Code Generation. Infrastructure Design is skipped.

- US-5.1–5.4, 5.6–5.7. Parse text or PDF after privacy acknowledgement. Review editable dates, cities, places and activities. Use U3 place guidance (US-5.5), label weather per day, show background progress and reopen saved plans without AI.
- US-6.1–6.5. Produce a deterministic checklist of owned items, item-by-day matrix, adjustable rules, visible overflow and separate U2 gap links. Never drop a day.
- US-8.1 and 8.3. Support a single-day swap and trip-wide exclusions. Validate again, recompute packing and gaps and save only the latest successful revision.

## Work sequence

- [x] Check U3 approval, unit boundaries and enabled extensions.
- [ ] Collect all answers and resolve ambiguities before drafting artifacts.
- [ ] Check decisions against requirements and stories. Raise changes before editing upstream documents. Reconcile FR-9.5 with service-only packing and actual agent tools. Carry the pending timezone review to NFR Requirements.
- [ ] Write domain-entities.md for parsed and confirmed days, saved plans, alternatives, packing results, job states and revisions.
- [ ] Write business-logic-model.md for parsing, review, planning, deterministic selection, overflow, saving and refinement. Trace Barcelona to Madrid, a winter overflow and an AI outage.
- [ ] Write business-rules.md with validation, limits, tie breaks, retry behavior and security misuse cases. Cover untrusted text, uploads, localhost requests, tool limits and sensitive logs.
- [ ] Identify properties under PBT-01 including itinerary round trips, repeatable results, coverage, checklist and matrix equality, capacity or explicit overflow, re-wear spacing, failed-save preservation and a brute-force oracle for small cases.
- [ ] Write frontend-components.md covering forms, progress, errors, offline saved views, actions and endpoint mappings.
- [ ] Review Security Baseline and full PBT compliance, check upstream effects, present all four artifacts and wait for explicit team approval. Record decisions before code generation. No application code at this gate.

## Team decisions

### Question 1

How long can one reviewed trip be? This would add a limit to FR-5.2.

A) Up to 14 days, enough for two weeks while keeping review manageable.

B) Up to 30 days for longer trips, with more planning work.

X) Other (describe your choice and reason below)

[Answer]:

### Question 2

If pasted dates disagree with the selected start date, how should review work?

A) Flag the conflict and require the traveler to choose the dates before planning.

B) Shift all dates to the selected start, show the shift and require confirmation.

X) Other (describe your choice and reason below)

[Answer]:

### Question 3

If a traveler removes Wednesday from a Monday–Friday trip, what happens to Thursday?

A) Keep Thursday’s date and allow gaps. Weather and re-wear follow calendar dates.

B) Offer an explicit option to move later days up, with a preview before confirming.

X) Other (describe your choice and reason below)

[Answer]:

### Question 4

What should happen to a day with two cities, for example a morning train from Paris to Lyon?

A) Suggest the destination and flag the day for review. Require one confirmed city.

B) Leave the city blank for the traveler to select. Never infer the primary city.

X) Other (describe your choice and reason below)

[Answer]:

### Question 5

How should text and PDF intake share the 20,000-character limit? Both options extract locally, enforce 5 MB and 20 pages and reject scans without text.

A) Reject longer extracted text and suggest pasting the relevant section. Discard the raw upload after extraction.

B) Let the traveler select a shorter excerpt locally before sending it. Discard the upload after extraction.

X) Other (describe your choice and reason below)

[Answer]:

### Question 6

If forecast, historical averages and usable cache all fail for a day, what should happen?

A) Keep the reviewed itinerary and offer retry. Avoid presenting an outfit as weather-checked.

B) Allow the traveler to supply that day’s high, low and rain status, labeled as manual. Adds scope.

X) Other (describe your choice and reason below)

[Answer]:

### Question 7

How should the trip agent use tools within the eight-call cap? Both options prefetch weather and place guidance for every day and keep packing in code.

A) Provide a ranked closet shortlist and let the agent search the closet for missing options. This gives the agent a useful choice.

B) Use U3’s preloaded context only, with no agent calls to tools. This reduces round trips.

X) Other (describe your choice and reason below)

[Answer]:

### Question 8

What should the optimizer search? It must preserve outfit explanations, owned IDs and U1 validation.

A) Search combinations of validated whole-outfit alternatives per day. State the minimum is over those alternatives and request more if insufficient.

B) Generate all valid combinations from eligible closet items in code and have the agent explain the selected outfits. Broader search may cost more time.

X) Other (describe your choice and reason below)

[Answer]:

### Question 9

How should the optimizer rank feasible five-day carry-on plans? Require five distinct outfits within 12 items whenever possible. Compare distinctness by core clothing and shoes, not accessory changes.

A) Among qualifying plans minimize unique item count, then bulk, then stable IDs. If variety is impossible, explain the shortfall and maximize variety within budget.

B) Use the same qualifying order. If variety is impossible, minimize items first and report the shortfall.

X) Other (describe your choice and reason below)

[Answer]:

### Question 10

Which initial bulk scale should we test? Count each unique item once, including travel-day items. Base points for accessory, top, bottom, dress, shoes and outerwear are 1, 2, 3, 3, 4 and 5. Add 1 for warmth 3 or 2 for warmth 4–5. These are relative scores, not airline measurements.

A) Personal item 16, carry-on 32, checked 60. A light top, bottom and shoes use 9 points.

B) Tighter budgets of 12, 26 and 50. More trips will show overflow.

X) Other (describe your choice and reason below)

[Answer]:

### Question 11

If a top is worn Monday, when is it eligible again under the default two-day rule? Bottoms and outerwear repeat freely. Propose treating dresses like tops and shoes and accessories as freely reusable, with per-trip overrides.

A) Wednesday, two calendar days after Monday.

B) Thursday, after two full intervening days.

X) Other (describe your choice and reason below)

[Answer]:

### Question 12

If no complete set fits, how should the partial checklist be chosen? Always show the full matrix and label each required item as packed or left out, with the extra capacity needed.

A) Maximize complete days covered, breaking ties in favor of earlier days, then lower bulk. Suggest larger luggage or relaxed rules.

B) Prioritize earliest days in order even if fewer days fit. Show the first day with missing pieces.

X) Other (describe your choice and reason below)

[Answer]:

### Question 13

If no valid outfit exists for one day even after retry, what should the traveler see?

A) Show the blocked date and missing categories with a correction path. Keep the previous saved plan intact.

B) Also show valid days as an unsaved preview. Mark the trip incomplete and withhold the final checklist.

X) Other (describe your choice and reason below)

[Answer]:

### Question 14

How should a saved trip handle a change to luggage or re-wear settings?

A) Repack from stored validated alternatives without AI. If an outfit must change, preview it and ask before saving.

B) Keep outfits fixed and show any conflicts. Offer an explicit new planning run to change outfits.

X) Other (describe your choice and reason below)

[Answer]:

### Question 15

If feedback targets day 2 but a replacement conflicts with day 4, what should happen? Both options lock unaffected days, revalidate and repack before replacing the saved version.

A) Try another valid day-2 outfit. If none works, explain the conflict and ask for broader feedback.

B) Show the conflict immediately and let the traveler decide whether to change the request.

X) Other (describe your choice and reason below)

[Answer]:

### Question 16

Which view should open when the traveler returns to a saved trip, including during an AI outage?

A) Day cards first, with a packing tab for checklist, matrix and linked gaps. Useful while traveling.

B) Packing first, with day cards one click away. Useful before departure.

X) Other (describe your choice and reason below)

[Answer]:
