# U1 Live Smoke Test Results (Step 23, Checkpoint 1)

**Unit**: U1 Foundation & Agent Core
**Covers**: U1-M4, NFR-M.6
**Run**: 2026-12-12T19:38:59+00:00, on May Wu's Mac
**Models**: fast = `gpt-6-luna`, agent = `gpt-6.2-sol`
**Status**: **passed**, 5 of 5

Command: `RUN_LIVE_TESTS=1 uv run pytest -m live tests/live -v`

| Check | Result | Latency | LLM calls | Tokens in | Tokens out |
| --- | --- | --- | --- | --- | --- |
| 1 structured text (fast) | passed | 1.23 s | 1 | 81 | 33 |
| 2 image to structured (fast) | passed | 1.12 s | 1 | 75 | 30 |
| 3 tool round trip (agent) | passed | 3.03 s | 2 | 960 | 94 |
| 4 Open-Meteo forecast+archive | passed | 0.74 s | 0 | 0 | 0 |
| 5 Open-Meteo geocoding | passed | 0.45 s | 0 | 0 | 0 |

**Total tokens**: 1116 in, 157 out.
**Adapter changes needed**: none. The real API matched the adapter's request and response handling.

## Earlier run

A first run on 2026-12-12T19:36:44Z passed checks 4 and 5. Checks 1 to 3 failed with `LLM_QUOTA_EXHAUSTED`, because the OpenAI account had no credit. After credit was added, the same code passed. That run also showed that the adapter reports exhausted credits with the right error code.

No key, prompt or response content is recorded here.
