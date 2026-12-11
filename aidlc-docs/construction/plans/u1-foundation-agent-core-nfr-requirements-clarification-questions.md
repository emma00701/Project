# U1 NFR Requirements: Clarification Questions

**Stage**: CONSTRUCTION - NFR Requirements (U1 Foundation & Agent Core), Step 5
**Source**: `u1-foundation-agent-core-nfr-requirements-plan.md` (Q1–Q19 answered)

All 19 answers were read. Q1–Q8 and Q10–Q19 are option A and are consistent with each other and with the approved documents. **Q9** is answered `C` ("Other"), but nothing was written after the `[Answer]:` tag, so the choice is unknown. NFR artifacts are generated only after it is resolved (nfr-requirements.md Step 5).

---

## Incomplete Answer: Q9 (protection against cross-site requests, NFR-S.5)

Background: ClosetCast runs on `127.0.0.1` with no login. Any website open in the same browser could try to send a form POST to `http://127.0.0.1:8000` (for example, to delete closet items). NFR-S.5 requires blocking this with an `Origin` check or a CSRF token. The options below repeat Q9's choices and add a middle option, in case "Other" was chosen because rejecting requests **without** an `Origin` header seemed too strict for tests or command-line use.

### Clarification Question 1
Which protection should state-changing requests (POST, PUT, PATCH, DELETE) use?

A) `Origin` check only, strict: `Origin` must be `http://127.0.0.1:8000` or `http://localhost:8000` (port from settings); a missing `Origin` is rejected with 403 `ORIGIN_NOT_ALLOWED`. Tests and `curl` users must send the header. (Q9 option A.)

B) `Origin` check plus a CSRF token (a cookie plus a hidden form field, and an HTMX request header). (Q9 option B.)

C) `Origin` check, relaxed for non-browser clients: a **foreign** `Origin` is always rejected. A **missing** `Origin` is allowed only when the browser's `Sec-Fetch-Site` header is also missing (which means a non-browser client such as `curl` or a test). Requests that browsers mark as `cross-site` are always rejected.

D) Other (please describe after [Answer]: tag below)

[Answer]: D — Follow option A, but allow an explicitly configured trusted HTTPS origin for GitHub Codespaces development. Keep localhost as the default, reject missing or untrusted origins, and prohibit wildcard origins. Configure the host allowlist consistently with the trusted origin.
