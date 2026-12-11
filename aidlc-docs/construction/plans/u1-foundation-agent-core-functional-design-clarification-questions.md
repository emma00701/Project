# U1 Functional Design: Clarification Questions

**Stage**: CONSTRUCTION - Functional Design (U1 Foundation & Agent Core), Step 5
**Source**: `u1-foundation-agent-core-functional-design-plan.md` (Q1–Q26 answered)

All 26 answers were read. 23 are option A. Q10, Q15 and Q17 use custom answers. Q10 conflicts with an existing requirement, and some parts of Q10, Q15 and Q17 are open to more than one reading. Functional Design artifacts are generated only after these are resolved (functional-design.md Step 5).

---

## 1. Findings

### Conflict 1: Q10 adjusted coat threshold vs. NFR-Q.2
Q10 refers to "the adjusted coat threshold". Option A moves the coat rule by temperature sensitivity, so for a "runs cold" user the coat limit becomes 30 °C. NFR-Q.2 (a success metric taken from the vision) says **0 outfits with a coat when the high is > 27 °C**. If the limit moves up to 30 °C, a coat at 29 °C is allowed for a "runs cold" user, but the NFR-Q.2 check counts it as a failure. → Clarification Question 1.

### Ambiguity 1: Q10 "lightweight removable layers"
The tag schema has no "removable" attribute. Q8 = A already separates a coat (outerwear, warmth ≥ 3) from light outerwear (warmth 1–2). Which items count as a layer needs to be decided. → Clarification Question 2.

### Ambiguity 2: Q10 "report the limitation"
Not defined: whether it is a "to buy" gap (D13), only a note, and whether the outfit then leaves out outerwear or includes a heavy coat. → Clarification Question 3.

### Ambiguity 3: Q15 labels on expired cache data
Not defined: where the "cached or possibly outdated" label appears (shown to the user, given to the agent only, or saved with the plan), and whether expired entries are used no matter how old they are. → Clarification Questions 4 and 5.

### Ambiguity 4: Q15 "clearly label historical weather when used as a fallback"
D5 already labels typical weather "based on typical weather". Not defined: whether the label must also say **why** typical weather was used (the date is beyond 16 days, or the forecast failed). → Clarification Question 6.

### Ambiguity 5: Q17 "capped exponential backoff"
"Capped" can mean the **delay** has a maximum (with unlimited attempts, as in option A), or that the **number of attempts** has a maximum. → Clarification Question 7.

### Ambiguity 6: Q17 "suspend retries … until the configuration is corrected"
The app reads the key from `.env` only at startup, so a new key needs a restart. Buying more credits happens in the OpenAI dashboard, and the app cannot see that without trying a call. How suspended jobs resume needs to be decided. → Clarification Question 8.

### Conflict 2: Q17 suspension vs. Q16 = A
Q16 = A has the states `queued`, `running`, `waiting_retry`, `succeeded` and `failed`. A suspended job (no next-attempt time, waiting for the user) is either a new state or a variant of `waiting_retry`. → Clarification Question 9.

### Ambiguity 7: Q17 error codes for a rejected key or exhausted credits
The error catalog has `LLM_NOT_CONFIGURED` (no key) and `LLM_UNAVAILABLE` (temporary). A rejected key and exhausted credits have no code of their own, and Q23 = A only covers the "not configured" banner. → Clarification Question 10.

### Ambiguity 8: Q17 "three attempts" for trip planning
Not defined: whether this means 3 in total or 3 retries after the first try, how it relates to the LLM adapter's own retries inside one call (NFR-R.2), and what "retry manually" restarts. → Clarification Question 11.

### Ambiguity 9: Q17 trip planning on a rejected key or exhausted credits
The answer suspends **tagging** in this case but does not say what trip planning does. → Clarification Question 12.

### Other answers: no contradictions, but approved Inception documents must change
These follow directly from answers already given. They will be applied at plan step B2 once the clarifications are approved:

| Answer | Document change |
| --- | --- |
| Q1 = A | `component-methods.md`: `ClosetItem` core fields fixed by U1. FR-1.4: `not_clothing` is a tagging result only, never a stored category |
| Q4 = A, Q6 = A | `services.md` standard planning pattern step 3: the retry is one extra LLM turn with tools disabled; partial outputs are also validated |
| Q16 = A (+ CQ9) | `component-methods.md` JobRepository and JobRunner: job states and `waiting_retry` |
| Q19 = A | **US-9.1** acceptance criteria and **FR-9.6**: the notice covers all data sent to OpenAI, is shown before the first AI action, and is shown again when its version changes. `ProfileRepository.notice_acknowledged()` takes a version |
| Q22 = A | Error code list: add `VALIDATION_ERROR` |
| Q23 = A | C1 Web UI: "AI not configured" banner and disabled AI buttons |
| Q24 = A | **NFR-R.5**: add `job_runner` status and a "no external calls" rule |

---

## 2. Downstream Impact of Q10, Q15 and Q17

| Answer | U2 Closet, Profile & Gaps | U3 Daily, Occasion & Refine | U4 Trip & Packing | Inception documents affected |
| --- | --- | --- | --- | --- |
| **Q10** | `detect_gaps` gains a "light layer" need; the tagging prompt must give warmth 1–2 to light outerwear consistently; the profile's temperature sensitivity becomes an input to the rules (the field already exists in FR-2.1) | `check_composition` gets "outerwear required / light layer only" from U1's weather rules; daily explanations mention layering | Days with large temperature swings need light layers; the optimizer counts their bulk; "Buy before you go" may list a light layer | D8 / FR-3.4 (thresholds), NFR-Q.2 (depends on Clarification Question 1), `component-methods.md` (`check_weather_fit` takes temperature sensitivity) |
| **Q15** | The home city shown in the profile may carry a "saved location" label | `PlaceInfo` gets a freshness label shown on place norms | Each trip day's weather shows freshness and the reason for typical weather; saved plans keep the labels | Shared models `DailyWeather`, `GeoLocation`, `PlaceInfo` gain freshness fields; `CacheRepository.get` can return expired entries with metadata; NFR-P.2, NFR-R.4, **US-9.4** acceptance criteria |
| **Q17** | `tag_photo` must sort errors into temporary, suspend and permanent; the closet page shows "waiting for AI" and "paused" states per photo; US-1.2 progress states | — (synchronous requests; affected only by the new error codes and banner) | `plan_trip` gets a 3-attempt limit and a manual "Retry" action (U4 must add an endpoint and button) | **US-9.3** acceptance criteria, NFR-R.3, error code list, `JobRunner`/`JobRepository` methods, `services.md` degradation table, US-1.2 |

---

## 3. Clarification Questions

Please write the letter after each `[Answer]:` tag. If no option fits, choose the last option (Other) and describe what you want.

### Clarification Question 1
(Conflict 1, Q10 vs. NFR-Q.2) How should temperature sensitivity affect the **coat** limit (no coat when the high is above the limit)?

A) **(Recommended)** The limit can move **down** but never above 27 °C: "runs warm" 24 °C, "normal" and "runs cold" 27 °C. The "outerwear needed" threshold still moves both ways (runs cold: low < 15 °C; normal: < 12 °C; runs warm: < 9 °C). NFR-Q.2 stays unchanged and always holds.

B) The limit moves both ways (runs cold 30 °C, normal 27 °C, runs warm 24 °C). NFR-Q.2 is reworded to measure against each profile's adjusted limit.

C) The coat limit is fixed at 27 °C for everyone; only the "outerwear needed" threshold is adjusted.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

### Clarification Question 2
(Ambiguity 1, Q10) What counts as a "lightweight removable layer"?

A) **(Recommended)** Any `outerwear` item with `warmth` 1–2, the same line Q8 draws between a coat and light outerwear. No new tag. U2's tagging guidance makes sure cardigans, light jackets and shells worn over a top are tagged `outerwear` with warmth 1–2.

B) Add a `layerable` yes/no tag (set by U2's tagging and editable by the user) that can also be set on tops, such as an overshirt.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Clarification Question 3
(Ambiguity 2, Q10) On a day that needs a light layer (cool low, hot high) when the closet has no suitable light layer, what does the outfit do?

A) **(Recommended)** The outfit has no outerwear (a heavy coat is never added above the coat limit). The explanation says something like "Cool morning (9 °C): you have no light layer for it". A "to buy" gap for a light layer is created (D13, U2 `detect_gaps`).

B) The same, but only the note; no "to buy" gap.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Clarification Question 4
(Ambiguity 3, Q15) Where does the "cached, possibly outdated" label for expired cache data appear?

A) **(Recommended)** It is stored with the data (`fetched_at` and `stale = true`), shown to the user next to the affected value (for example "Typical weather (cached data from 2 Oct 2026)", or "Place type from saved data; may be outdated"), saved with the plan, and given to the agent in its context.

B) Given to the agent and written to the logs only; not shown to the user.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Clarification Question 5
(Ambiguity 3, Q15) Is there a maximum age after which an expired entry (geocoding, historical weather or places) is no longer used, even with a label?

A) **(Recommended)** No maximum age. The label always shows the date the data was fetched, so the user can judge it.

B) Expired entries are used only up to 1 year after they expire; older entries count as missing, and the normal failure rules apply.

C) Other (please describe after [Answer]: tag below)

[Answer]: B

### Clarification Question 6
(Ambiguity 4, Q15) Should the typical-weather label say **why** typical weather was used?

A) **(Recommended)** Yes. A `fallback_reason` is stored, giving two labels: "Typical weather: the date is more than 16 days away" and "Typical weather: the forecast is unavailable right now".

B) No. One label, "Based on typical weather", for both cases (as D5 says today).

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Clarification Question 7
(Ambiguity 5, Q17) What does "capped exponential backoff" for photo tagging mean?

A) **(Recommended)** The **delay** between attempts grows and then stops growing at a maximum (the exact values are set in NFR Requirements). The **number** of attempts has no limit while the failure is temporary, so tagging resumes on its own when OpenAI recovers (US-9.3).

B) Both the delay and the number of attempts are capped. After the last attempt the job is `failed`, and the user presses "Retry".

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Clarification Question 8
(Ambiguity 6, Q17) When the key is rejected or the credits run out, how do suspended tagging jobs resume once the problem is fixed?

A) **(Recommended)** Any of these resumes all suspended jobs: (1) restarting the app (needed after changing the key in `.env`); (2) a "Resume AI" button in the banner (after adding credits in the OpenAI dashboard); (3) any later successful OpenAI call by the app. There is no automatic background checking.

B) The app automatically tries one suspended job every 15 minutes and resumes the rest if it succeeds.

C) Only restarting the app resumes them.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

### Clarification Question 9
(Conflict 2, Q17 vs. Q16) How is a suspended job represented? This changes the job state model fixed in Q16.

A) **(Recommended)** Add a `suspended` state with a reason code: `queued`, `running`, `waiting_retry`, `suspended`, `succeeded`, `failed`. `suspended` has no next-attempt time and goes back to `queued` only through the Clarification Question 8 triggers. This amends Q16 = A.

B) Keep Q16's states. A suspended job is `waiting_retry` with no next-attempt time and a reason code.

C) Other (please describe after [Answer]: tag below)

[Answer]: B

### Clarification Question 10
(Ambiguity 7, Q17) Which error codes and UI should a rejected key or exhausted credits get?

A) **(Recommended)** Add two stable codes (502): `LLM_AUTH_FAILED` ("OpenAI rejected the API key") and `LLM_QUOTA_EXHAUSTED` ("OpenAI credits or the spending limit are used up"). When either happens, a banner shows the problem with a "Resume AI" button. AI buttons stay enabled, so a later success clears the banner by itself. `LLM_UNAVAILABLE` stays for temporary outages.

B) No new codes. Both use `LLM_UNAVAILABLE` with a different message; no banner.

C) Add the two codes, and disable AI buttons (like Q23's "not configured" case) until "Resume AI" is pressed or the app restarts.

D) Other (please describe after [Answer]: tag below)

[Answer]: A

### Clarification Question 11
(Ambiguity 8, Q17) What do "three attempts" for trip planning mean?

A) **(Recommended)** 3 attempts **in total** (the first try plus 2 automatic retries with backoff). Retries inside one LLM call (NFR-R.2) count as part of a single attempt. After the 3rd failure the job is `failed` with the last error code. "Retry" starts a new job from the same confirmed itinerary, luggage size and re-wear rules, with no re-parsing.

B) The first try plus 3 automatic retries (4 attempts in total); the rest is the same as A.

C) Other (please describe after [Answer]: tag below)

[Answer]: A

### Clarification Question 12
(Ambiguity 9, Q17) What does trip planning do when the key is rejected or the credits run out?

A) **(Recommended)** It fails at once (no automatic retries, because they cannot succeed) with `LLM_AUTH_FAILED` or `LLM_QUOTA_EXHAUSTED`. The user fixes the problem and presses "Retry". Only tagging jobs are suspended.

B) The trip job is suspended too, like tagging, and resumes through the Clarification Question 8 triggers.

C) Other (please describe after [Answer]: tag below)

[Answer]: A
