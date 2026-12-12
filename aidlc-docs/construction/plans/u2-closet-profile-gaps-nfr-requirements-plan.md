# NFR Requirements Plan: U2 Closet, Profile & Gaps

**Stage**: CONSTRUCTION - NFR Requirements (U2), light depth (execution plan)
**Unit**: U2 Closet, Profile & Gaps (owner: May Wu)
**Inputs**: U2 functional design (approved 2026-12-12), U1 NFR requirements and tech stack decisions, `requirements.md` section 5, the U1 code
**Extensions in force**: Security Baseline (enabled), Property-Based Testing (enabled, full)

---

## Part A: What Is Already Fixed (Step 1)

These come from U1 or the requirements and are **not** asked again.

| Category | Already decided |
| --- | --- |
| Scalability | One local user, up to 500 items, no scaling (U1 section 1) |
| Performance | Non-AI pages in 1 s or less with 500 items; U2 tests its own pages (U1-P3) |
| Tagging speed | 3 photos at a time (`JOB_CONCURRENCY_TAG_PHOTO`); wait 15 s, doubling up to 15 minutes, after a temporary error (U1-R6, U1-R7); 30 s per AI call (U1-R1) |
| Upload limits | 20 photos, 10 MB each, 210 MB per request (U1-S8); 40 megapixels per photo |
| Availability | Runs while the laptop runs; backup of `data/` is documented (U1-A1, U1-A4) |
| Security | Localhost only, Origin and Host checks, security headers, metadata stripped from photos, no user text or photos in logs (U1-S1 to U1-S17) |
| Testing | Quality gate, coverage thresholds, Hypothesis profiles, CI (U1-M1 to U1-M5) |
| Accessibility | WCAG 2.1 AA and the HTML check helper on every page (U1-U1, U1-U2) |
| Tech stack | Fixed by U1. **U2 needs no new runtime dependency** (`python-multipart` for uploads is already locked) |

### Assumptions (tell Claude if any is wrong)

1. Photo files are sent to the browser as private, cacheable for one hour, so the closet page doesn't reload every picture.
2. U2 logs counts, IDs and result codes only. It never logs file names, comments, comfort rules or the home city.

---

## Part B: Checklist

- [x] B1. Analyze answers; create a clarification file if any answer is unclear
- [x] B2. `nfr-requirements.md`: scale, performance, reliability, data retention, security, maintainability and usability for U2
- [x] B3. `tech-stack-decisions.md`: confirm the U1 stack, any setting changes, rejected alternatives
- [x] B4. Apply needed updates to earlier documents
- [x] B5. Security Baseline and PBT compliance summary; present the completion message

---

## Part C: Questions (Step 3)

Write the letter after each `[Answer]:` tag. The recommended option comes first.

## Question 1 (Performance: upload)
When should uploaded photos be checked and shrunk? A test on May's Mac took 0.08 s for one 12-megapixel photo, so about 2 s for a full batch of 20.

A) **(Recommended)** During the upload. The user waits about 2 seconds and sees right away which files were rejected. The work runs off the main loop, so other pages keep responding.

B) In the background after the upload. The page returns sooner, but rejected files only show up later, and original files must be stored for a while.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2 (Performance: tagging)
What speed target should tagging have?

A) **(Recommended)** 20 photos tagged within 2 minutes using the OpenAI model, **measured but not enforced**, like U1's other AI targets. No target for a local Ollama model, which is slower.

B) No target. Only record how long tagging takes.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3 (Performance: closet page)
How should the closet page show a large closet (up to 500 items)?

A) **(Recommended)** 60 items per page with Previous and Next links. Photos load only as they come into view.

B) All items on one page, with photos loading as they come into view.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4 (Security and tech stack: local model)
U2 is being developed with Ollama. Today this works because the OpenAI library reads an `OPENAI_BASE_URL` environment variable by itself. The app doesn't mention it, so photos could go to a different address without anyone noticing. How should this be handled?

A) **(Recommended)** Make it an explicit, optional setting for development. It accepts only OpenAI's own address (the default) or a model on the same computer (`localhost` or `127.0.0.1`). Anything else stops the app at startup, and the startup log names the address in use. OpenAI stays the product's provider (D19).

B) Leave the code as it is and only describe the environment variable in the README.

C) Block it, so the app can only use OpenAI. U2 development would then need an OpenAI key.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5 (Data retention)
How long should U2 keep upload records and the change log? Closet items, ratings and the profile are always kept until the user changes them.

A) **(Recommended)** At startup, delete finished upload records (tagged or not clothing) older than 30 days, like U1's job records. Keep failed photos until the user retries or dismisses them. Keep the change log without a limit, since it is small.

B) Keep everything without a limit.

C) Delete both upload records and change-log entries after 30 days.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6 (Quality: tagging accuracy)
What happens if tagging scores below the 85% target (NFR-Q.1) on the 60 test photos? The deadline is December 16.

A) **(Recommended)** Improve the tagging prompt and run the test again, at most twice. If it is still below 85%, report the real score and the common mistakes in the final results. It does not block U3 or U4.

B) It blocks U2 until the target is reached.

C) Other (please describe after [Answer]: tag below)

[Answer]: A
