# Tech Stack Decisions: U2 Closet, Profile & Gaps

**Stage**: CONSTRUCTION - NFR Requirements (U2)
U2 uses the stack fixed by U1 and adds **no new runtime or development dependency**.

## 1. How U2 Uses the Stack

| Need | Choice |
| --- | --- |
| Photo upload | FastAPI form uploads with `python-multipart` (already locked) |
| Photo checking | U1's Pillow helper, run in a worker thread (U2-P2) |
| Photo storage | Files in `data/images/`, with references in SQLite |
| Tagging | U1's `LLMClient.structured` with the `fast` model, in U1's job runner |
| New tables | SQLModel tables created at startup, like U1's |
| Live tile updates | HTMX polling, reusing U1's component |
| Lazy photo loading | The browser's built-in `loading="lazy"` |
| Search links | Python's standard URL encoding |
| Accuracy check | A script in the repository; labels in CSV, read with the standard library |

## 2. Settings

| Setting | Default | Notes |
| --- | --- | --- |
| `OPENAI_BASE_URL` (**new**) | `https://api.openai.com/v1` | Optional, for development (U2-S2 to S5) |

Page size (60), search limit (10 per category) and retention (30 days) are constants in code.

**Local development with Ollama**: set `OPENAI_BASE_URL=http://127.0.0.1:11434/v1`, both model names to a local vision model, and `OPENAI_TIMEOUT_FAST_S` higher than 30. In a trial on 2026-12-12, `mimo-v2.6:9b` passed the text and image checks but skipped tools in agent requests, so it suits U2's tagging and not the agent work of U3 and U4. OpenAI remains the product's provider (D19).

## 3. Shared Files U2 Must Change

`config.py`, `agent/llm.py`, `.env.example` and the startup log belong to U1. Under the team's shared-contract rule, the `OPENAI_BASE_URL` change goes in a small separate pull request reviewed by all three members. With the setting absent, OpenAI users see no change.

## 4. Rejected Alternatives

| Alternative | Reason |
| --- | --- |
| Leave `OPENAI_BASE_URL` undocumented in the app | Photos could go to another address unnoticed (Q4) |
| Allow any address | Same risk, and it would add providers against D19 |
| Check photos in the background | Rejections would show late, and originals would have to be stored (Q1) |
| All items on one page | Slower and harder to navigate with 500 items (Q3) |
| Thumbnails as separate files | Photos are already about 250 KB and load only when visible |
