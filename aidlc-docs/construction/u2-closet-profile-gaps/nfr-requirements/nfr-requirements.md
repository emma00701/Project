# NFR Requirements: U2 Closet, Profile & Gaps

**Stage**: CONSTRUCTION - NFR Requirements (U2), light depth
**Decisions applied**: U2 NFR plan Q1 to Q6 (all A) and assumptions 1 and 2
**Builds on**: `requirements.md` section 5 and U1 NFR requirements. Everything in U1 still applies; this document lists only what U2 adds or makes specific.

---

## 1. Scale

| Item | Assumption |
| --- | --- |
| Closet | Up to 500 items (U1) |
| Photo storage | About 250 KB per cleaned photo, so about 125 MB for 500 items |
| Upload | 1 batch at a time, up to 20 photos of 10 MB |
| Ratings | Up to about 1,000 |

Not a goal: more than one user, or scaling beyond one computer.

---

## 2. Performance

| ID | Requirement | Verification |
| --- | --- | --- |
| U2-P1 | Photos are checked and shrunk **during** the upload (Q1). Target: 5 s or less for 20 typical phone photos on a team laptop. (A first measurement took 0.08 s for one synthetic 12-megapixel photo) | Measured in Build and Test |
| U2-P2 | This work runs off the main event loop, one photo at a time, so other pages keep responding and only one full-size photo is decoded in memory | Integration test: `/health` answers during an upload |
| U2-P3 | 20 photos tagged within **2 minutes** with the configured OpenAI model, **measured, not enforced** (Q2). No target for a local model | Live measurement, recorded with the model name |
| U2-P4 | `/closet`, `/profile`, `/gaps` and the edit page respond in 1 s or less with 500 items (U1-P3) | Automated timing test |
| U2-P5 | `/closet` shows **60 items per page**; photos load only as they come into view (Q3) | Page test |
| U2-P6 | `search_closet` and `detect_gaps` take 200 ms or less with 500 items and 1,000 ratings | Automated timing test |
| U2-P7 | Photos are sent with `Cache-Control: private, max-age=3600` (assumption 1) | Header test |

---

## 3. Reliability

| ID | Requirement |
| --- | --- |
| U2-R1 | Tagging uses U1's job limits, backoff, AI timeout and retries without changes (U1-R1, R3, R6, R7) |
| U2-R2 | Creating an item, finishing its photo and writing the change log are one database transaction (BR-T3). The same applies to edits and deletes (BR-I4) |
| U2-R3 | An interrupted upload or restart never leaves a photo stuck: pending photos without an active job get a new one at startup (BR-T9) |
| U2-R4 | If deleting a photo file fails, the user's action still succeeds and the problem is logged. At startup, photo files with no record are deleted |
| U2-R5 | Without a key or network, browsing, editing, manual items, the profile (except a new city) and gaps all work. Tested with the AI and HTTP set to fail |

---

## 4. Data Retention (Q5)

| Data | Kept |
| --- | --- |
| Items, ratings, profile, worn log, change log | No automatic deletion |
| Deleted items | Tag record kept for saved plans and history. Photo deleted unless a plan uses it (BR-I8) |
| Upload records: tagged, not clothing, or dismissed | Deleted at startup once older than **30 days**. The closet item is not affected |
| Failed photos not dismissed | Kept until the user retries or dismisses them |
| Photos judged not clothing | Deleted at once (BR-T4) |

---

## 5. Security

| ID | Requirement | Rule |
| --- | --- | --- |
| U2-S1 | The upload route alone gets the 210 MB body limit; every other U2 route keeps 1 MB (U1-S8) | SECURITY-05 |
| U2-S2 | **AI address** (Q4): the optional setting `OPENAI_BASE_URL` accepts only `https://api.openai.com/v1` (default) or an `http` address on this computer (`localhost` or `127.0.0.1`, with optional port and path). Anything else, including user info, a query or a look-alike host, stops startup. The message names the setting, not the value | SECURITY-09, -11 |
| U2-S3 | The app always passes the checked address to the AI library, so nothing else in the environment can change it | SECURITY-09, -11 |
| U2-S4 | With a local address, no key is needed, and a configured OpenAI key is **never sent** to it | SECURITY-12 (credentials) |
| U2-S5 | The startup log shows whether the AI is `openai` or `local`, and the model names | SECURITY-03 |
| U2-S6 | Logs contain counts, IDs and result codes only: never file names, comments, comfort rules, the home city or photo data (assumption 2) | SECURITY-03 |
| U2-S7 | Photos are served by ID with a fixed `image/jpeg` type. Missing or deleted photos return 404 | SECURITY-05, -08 |
| U2-S8 | AI tagging output is parsed by the strict `TaggingResult` model. Anything invalid is rejected, never partly saved | SECURITY-13, -15 |
| U2-S9 | Search links open with `rel="noopener noreferrer"`, so Google isn't told which page they came from | SECURITY-11 |
| U2-S10 | Test photos are never committed. Their folder is in `.gitignore` before any photo is added (BR-Z3) | Privacy |

---

## 6. Quality, Testing and Usability

| ID | Requirement |
| --- | --- |
| U2-Q1 | Tagging accuracy (NFR-Q.1) is measured on the configured OpenAI model with 60 photos. Below 85%: improve the prompt and test again, **at most twice**, then report the real score and the common mistakes. It does not block U3 or U4 (Q6) |
| U2-Q2 | Results from a local model may be recorded as development notes, but never as the NFR-Q.1 result |
| U2-M1 | U1's quality gate and coverage thresholds apply. All U2 tests run without a key or network, including the address rules of U2-S2 to S4 |
| U2-M2 | Every property in the U2 functional design section 7 has a Hypothesis test, with shared generators in `tests/strategies/` |
| U2-U1 | WCAG 2.1 AA; U1's HTML check helper runs on every U2 page, including empty, error and pending states |
| U2-U2 | Every flow works without JavaScript except live tile updates, where reloading the page shows the current state |

---

## 7. Extension Compliance

### Security Baseline
| Rule | Status | Notes |
| --- | --- | --- |
| SECURITY-01 | Compliant | Disk encryption (U1-S17). HTTPS to OpenAI; plain HTTP only within the same computer |
| SECURITY-02, -06, -07 | N/A | No network intermediaries, cloud permissions or network configuration |
| SECURITY-03 | Compliant | U2-S5, U2-S6 |
| SECURITY-04 | Compliant | U1 headers apply to every U2 page |
| SECURITY-05 | Compliant | U2-S1, U2-S7; strict models |
| SECURITY-08 | Compliant / partly N/A | U1's Origin and Host checks; no user accounts |
| SECURITY-09 | Compliant | U2-S2, U2-S3; stable error codes |
| SECURITY-10 | Compliant | No new runtime dependency; `pip-audit` in CI |
| SECURITY-11 | Compliant | Misuse cases in the functional design; U2-S2, U2-S9 |
| SECURITY-12 | N/A (except credentials) | U2-S4 |
| SECURITY-13 | Compliant | U2-S8; change log |
| SECURITY-14 | Partly N/A | U1 log retention; no alerting for a local app |
| SECURITY-15 | Compliant | U2-R2, U2-R4, U2-S8 |

### Property-Based Testing
| Rule | Status | Notes |
| --- | --- | --- |
| PBT-09 | Compliant | Hypothesis, chosen in U1 |
| PBT-08 | Compliant (planned) | U1 profiles and seeds are reused |
| PBT-01 | Compliant | Properties listed in the functional design |
| PBT-02 to PBT-07, PBT-10 | N/A at this stage | Tests are written in Code Generation |
