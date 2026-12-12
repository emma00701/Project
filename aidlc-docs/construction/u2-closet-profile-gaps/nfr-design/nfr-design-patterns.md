# NFR Design Patterns: U2 Closet, Profile & Gaps

**Stage**: CONSTRUCTION - NFR Design (U2), light depth
**Decisions applied**: U2 NFR Design plan Q1 and Q2 (both A)
**Implements**: U2 NFR requirements. U1's patterns (middleware, error mapping, AI retries, job runner, short database sessions, logging) apply unchanged; only additions are described here.

---

## 1. Upload Pipeline (U2-P1, U2-P2, U2-S1; Q2)

1. **Limits first.** U1's middleware has already checked Host, body size (210 MB on this route only) and Origin.
2. **Gates before reading.** The route checks the privacy notice and that the AI is configured, and only then reads the form.
3. **Count.** More than 20 files gives `BATCH_TOO_LARGE`. The form parser has its own cap on parts, which gives the same error.
4. **Claim the one-time code.** The form carries a random code that becomes the batch ID. Saving the batch record succeeds only for the first request with that code.
   - Same code again: nothing is processed. The response shows the first batch.
   - Not a valid code: `VALIDATION_ERROR`.
5. **Clean one photo at a time** in a worker thread: check, shrink, remove metadata, store.
6. **Save and enqueue**: save the photo as `pending`, then enqueue its job.
7. **Close the batch**: mark it `ready` and keep the position and reason of rejected files, without names.

```mermaid
sequenceDiagram
    participant B as Browser
    participant R as Upload route
    participant S as ClosetService
    participant D as Database
    participant J as Job runner
    B->>R: photos and one-time code
    R->>R: privacy and AI checks
    R->>S: files
    S->>D: claim code
    alt code already used
        D-->>S: existing batch
        S-->>B: first batch
    else new code
        loop each photo
            S->>S: clean in worker thread
            S->>D: save pending photo
            S->>J: enqueue tagging
        end
        S->>D: mark batch ready
        S-->>B: tiles and rejected files
    end
```

Text alternative: the browser sends photos with a one-time code. After the privacy and AI checks, the service claims the code in the database. If it was already used, the first batch is shown. Otherwise each photo is cleaned in a worker thread, saved as pending and queued for tagging; then the batch is marked ready and the tiles and rejected files are returned.

**Why the code is claimed before processing**: with a double-click, the second request arrives while the first is still working. It finds the batch in state `receiving`, shows it, and keeps polling until the first request finishes.

A new form always has a new code, so choosing the same photos again later creates new items (assumption 3 of the functional design).

---

## 2. Tagging (U2-R1, U2-S8; Q1)

| Situation | Behavior |
| --- | --- |
| Valid answer | Saved in one transaction (section 3) |
| Unusable answer | Ask **once more** in the same job. If that is also unusable: `failed` with `TAGGING_FAILED` |
| Temporary or blocked AI error, on either call | U1's job rules: wait or pause. The next attempt starts fresh |
| Photo no longer `pending` | Stop without calling the AI |

- The second request is identical to the first. The unusable answer is not sent back or logged; only "second try" and the photo ID are logged.
- Photo bytes are read in a worker thread just before the call and are not kept in the job record.

---

## 3. Transactions and Files (U2-R2, U2-R4)

- Each change is **one repository method with one transaction**: create item + finish photo + log entry; edit + log entry; delete + log entry.
- Status changes use **compare and set** ("change to tagged only if still pending"). Two runs of the same job can't create two items, and a dismiss can't collide with a retry.
- A database session is never open while waiting for the AI, a file or a worker thread (U1 3.1).
- **Order for files**: write the file before its record, and remove the record's reference before deleting the file. A crash can leave an extra file, but never a record pointing to a missing one.

### Startup cleanup
Runs after U1 re-queues interrupted jobs and before the runner starts:
1. Batches left in `receiving` become `ready`.
2. `pending` photos without an active job get a new one (BR-T9).
3. Old upload records are deleted (BR-T10). A batch record is deleted once it has no photos left and is over 30 days old.
4. Photo files without a record are deleted.

**Safety limits for step 4**: only files named like the app's own photos, directly in the photo folder, and older than 24 hours. If the database has no items and no photo records at all, nothing is deleted and a warning is logged. This protects the photos if the database file was lost or replaced.

---

## 4. AI Address Check (U2-S2 to U2-S5)

- A pure function parses `OPENAI_BASE_URL` at startup, in the same style as U1's `TRUSTED_ORIGIN` parser, and returns `openai` or `local` with a normalized address. Anything else stops startup.
- Hosts are compared exactly after parsing. `localhost.example.com` and `127.0.0.1@example.com` are rejected.
- The adapter always receives the address from settings. For `local`, it sends a fixed placeholder instead of the key and doesn't follow redirects, so a local server can't pass photos on to another address that way.
- `llm_configured` is true when a key is set **or** the address is local.
- The startup log shows `openai` or `local`, never the key.

---

## 5. Pages and Photos (U2-P4 to P7, U2-S7)

- **Paging**: the database applies filters, order, limit and count. Only one page of items is loaded.
- **Search, ranking and gaps**: worked out fresh on every call, with no cache to go stale.
- **Photos**: looked up by ID, with the stored name checked against the app's own naming pattern. Sent as `image/jpeg` with `Cache-Control: private, max-age=3600`. A photo never changes after it is stored, so a cached copy can't be out of date.
- **Tiles**: the polling response contains only the tiles. When a photo finishes, it signals the page to refresh the grid once.

---

## 6. Logging (U2-S6)

| Event | Logged |
| --- | --- |
| Upload | batch ID, accepted count, rejected count by code, time |
| Tagging | photo ID, result, second try or not, plus U1's AI call line |
| Item change | item ID, action, names of the changed fields (not values) |
| Cleanup | counts for each step |

Before-and-after values are stored only in the change log in the database, not in log files.

---

## 7. Testing Seams

| Seam | Use |
| --- | --- |
| `FakeLLMClient` (U1) | Valid, unusable, not-clothing and failing answers, including the second try |
| `Clock` (U1) | 30-day and 24-hour rules, gap dates |
| `PlanUsage`, `PlanNeedsSource` | Sample plans until U3 and U4 exist |
| Temporary data folder | Files, crash recovery and cleanup |
| Fake HTTP transport | Shows that a local address never receives the key |

Additional properties for Code Generation:

| Component | Property | Category |
| --- | --- | --- |
| Upload code | Sending the same batch any number of times gives the same photos as sending it once | Idempotence |
| Startup cleanup | Running it twice equals running it once; it never deletes a file that a record uses | Idempotence, invariant |
| Photo states | The stateful model also covers a crash between any two steps | Stateful |

---

## 8. Scalability
Not applicable: one local user. Load is bounded by 20 photos per batch, one photo decoded at a time per upload, 3 tagging jobs and 60 items per page.

---

## 9. Extension Compliance

### Security Baseline
| Rule | Status | Notes |
| --- | --- | --- |
| SECURITY-01 | Compliant | HTTPS to OpenAI; HTTP only within the same computer (section 4) |
| SECURITY-02, -06, -07 | N/A | No network intermediaries, cloud permissions or network configuration |
| SECURITY-03 | Compliant | Section 6 |
| SECURITY-04 | Compliant | U1's headers apply to all U2 responses |
| SECURITY-05 | Compliant | Sections 1, 4 and 5 |
| SECURITY-08 | Compliant / partly N/A | U1's Host and Origin checks; no user accounts |
| SECURITY-09 | Compliant | Invalid address stops startup; error messages are generic |
| SECURITY-10 | Compliant | No new dependency |
| SECURITY-11 | Compliant | Upload, address and AI output checks are separate modules; repeat uploads handled |
| SECURITY-12 | N/A (except credentials) | Key never sent to a local address |
| SECURITY-13 | Compliant | Strict AI output model; change log |
| SECURITY-14 | Partly N/A | U1 log retention; no alerting for a local app |
| SECURITY-15 | Compliant | Transactions, compare and set, file order, safe cleanup |

### Property-Based Testing
PBT-01 to PBT-10 have no blocking requirement at this stage. Three properties were added in section 7 and are carried into Code Generation.
