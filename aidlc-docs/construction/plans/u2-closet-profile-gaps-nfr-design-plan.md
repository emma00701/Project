# NFR Design Plan: U2 Closet, Profile & Gaps

**Stage**: CONSTRUCTION - NFR Design (U2), light depth
**Unit**: U2 Closet, Profile & Gaps (owner: May Wu)
**Inputs**: U2 NFR requirements and functional design (both approved 2026-12-12), U1 NFR design, the U1 code
**Extensions in force**: Security Baseline (enabled), Property-Based Testing (enabled, full)

---

## Part A: Category Review

Each category was checked for open choices. Where U1 or the U2 requirements already decide the pattern, nothing is asked.

| Category | Pattern already decided | Still open |
| --- | --- | --- |
| Resilience | U1's job states, backoff, AI retries and restart recovery; one transaction per change (U2-R2); cleanup at startup (U2-R3, U2-R4) | What to do with one unusable AI answer: **Question 1** |
| Scalability | Not applicable: one local user, up to 500 items. Limits: 20 photos per batch, 3 tagging jobs at a time, 60 items per page | None |
| Performance | Photo work in a worker thread, one at a time (U2-P2); paging in the database; lazy photo loading; browser caching for one hour. Search and gaps are worked out fresh each time, which is fast enough for 500 items (U2-P6) and never out of date | None |
| Security | U1's middleware and upload helper; checked AI address (U2-S2 to S4); photos served by ID (U2-S7); strict AI output model (U2-S8) | Accidental double uploads: **Question 2** |
| Logical components | U1's container, job runner, tool registry, AI adapter and page shell. U2 plugs in through U1's extension point. No new queue, cache or circuit breaker | None |

---

## Part B: Checklist

- [x] A1. Analyze answers; create a clarification file if any answer is unclear
- [x] A2. Check the decisions against earlier documents; list and apply needed updates
- [x] A3. `nfr-design-patterns.md`: upload pipeline, tagging queue, transactions and cleanup, AI address check, photo serving, logging, testing seams
- [x] A4. `logical-components.md`: U2 components, locations, interfaces, startup order, shared-file changes, contracts for U3 and U4
- [x] A5. Validate diagrams; Security Baseline and PBT compliance summary; present the completion message

---

## Part C: Questions

Write the letter after each `[Answer]:` tag. The recommended option comes first.

## Question 1 (Resilience)
Sometimes the AI may return an answer the app can't use, such as a color that isn't on the list. What should happen before the photo shows "failed"?

A) **(Recommended)** Ask the AI one more time automatically within the same job. If the second answer is also unusable, show "failed" with a Retry button. This costs at most one extra AI call per photo.

B) Show "failed" right away and let the user press Retry.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2 (Double uploads)
An impatient double-click on "Upload" could send the same batch twice and create every item twice. How should this be prevented?

A) **(Recommended)** Each time the upload form is shown, it carries a one-time code. If the same code arrives twice, the app shows the first batch instead of creating a second. This also covers refreshing the page after an upload. Choosing the same photos again later still works normally.

B) Only disable the button after the first click. Simpler, but it doesn't cover a page refresh or work without JavaScript.

C) Do nothing. The user deletes the duplicates.

D) Other (please describe after [Answer]: tag below)

[Answer]: A
