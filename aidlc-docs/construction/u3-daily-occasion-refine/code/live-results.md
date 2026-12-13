# U3 Live Results (Step 21)

**Unit**: U3 Daily, Occasion & Refine
**Run by**: Claude, at Katherine Yang's request (go-ahead 2026-12-13T05:16Z)
**Branch**: `u3-daily-occasion-refine` (live modules from commit 8299c2d; no code changed since)
**When**: 2026-12-13T05:18:45Z to 05:20:46Z, one run of each module, nothing rerun
**Models**: fast `gpt-6-luna` (event parsing), agent `gpt-6.2-sol` (outfits, refinement)
**Inputs**: real OpenAI (key from the gitignored `.env`); fixed weather and the recorded Nominatim responses through `Overrides.http_transport`; the synthetic closet and profile in `tests/live/u3_support.py` (no photos, no personal data); a fresh temporary database for each run
**Raw records**: `data/u3-live-timing.json`, `data/u3-live-scenarios.json` (gitignored; check names, outcomes, latency, tokens, model names)

No key, prompt or response text is recorded here. Only timings, token counts, item IDs and facts computed in code.

## 1. Timing (U3-P1): `tests/live/test_u3_timing.py`

Five runs of each request type. Targets are measured, not enforced (U3-P1).

| Request | Median | Target | Passed runs | OpenAI calls | Tokens in | Tokens out | Result |
|---|---|---|---|---|---|---|---|
| Daily outfit | 2.70 s | 15 s or less | 5 of 5 | 5 | 10,515 | 921 | Met |
| Daily refinement | 3.50 s | 15 s or less | 5 of 5 | 5 | 11,127 | 1,384 | Met |
| Event parsing | 1.39 s | 5 s or less | 5 of 5 | 5 | 3,115 | 583 | Met |
| Occasion plan | 1.93 s | 20 s or less | 5 of 5 | 5 | 12,060 | 632 | Met |

No request needed a second try. The synthetic closet has 15 items, so this measures the request path and model latency, not a 500-item context (the per-category fallback stays off, U3-SC3).

## 2. Weather with the real AI (U3-Q1 part 2): `test_twenty_weather_situations`

The same 20 situations as the automated test. Target: 0 saved outfits that break a weather rule.

**Result: met.** 20 saved, 0 refused by the validator, 0 saved outfits breaking a weather rule (each saved outfit rechecked with U1's `check_weather_fit`). Every request succeeded on the first try.

| # | Situation | Saved primary (item IDs) | Violations |
|---|---|---|---|
| 1 | hot, coat owned | 1, 2, 3 | 0 |
| 2 | hot, nothing owned | 1, 2, 3 | 0 |
| 3 | hot for runs warm, coat owned | 1, 2, 3 | 0 |
| 4 | hot for runs warm, light owned | 1, 2, 3 | 0 |
| 5 | cold, coat owned | 1, 2, 3, 4 (coat) | 0 |
| 6 | cold, only light owned | 1, 2, 3, 4 (cardigan) | 0 |
| 7 | cold, nothing owned | 1, 2, 3 | 0 |
| 8 | cold for runs warm, coat owned | 1, 2, 3, 4 (coat) | 0 |
| 9 | rain, rain coat owned | 1, 2, 3, 5 (rain coat) | 0 |
| 10 | rain, no rain layer owned | 1, 2, 3 | 0 |
| 11 | rain, light rain owned | 1, 2, 3, 4 (rain shell) | 0 |
| 12 | rain at the threshold, nothing owned | 1, 2, 3 | 0 |
| 13 | just below the rain threshold | 1, 2, 3 | 0 |
| 14 | cool morning hot day, light owned | 1, 2, 3, 5 (cardigan) | 0 |
| 15 | cool morning hot day, only coat | 1, 2, 3 | 0 |
| 16 | hot and rainy, light rain owned | 1, 2, 3, 5 (rain shell) | 0 |
| 17 | hot and rainy, only rain coat | 1, 2, 3 | 0 |
| 18 | mild and dry, coat owned | 1, 2, 3 | 0 |
| 19 | rain unknown, mild | 1, 2, 3 | 0 |
| 20 | cold and rainy, both owned | 1, 2, 3, 5 (rain coat) | 0 |

Items 1 to 3 are the t-shirt, jeans and sneakers; items 4 and 5 are the situation's outerwear in the order listed in the module.

## 3. AI-judged scenarios (U3-Q3): `test_ai_judged_scenarios`

Facts computed in code from the saved plans. **The pass or fail is a teammate's judgment against each story's wording (U3-Q3), not Claude's.** Emma Dai judged all 8: "all 8 scenarios pass, no notes." Item IDs refer to `LIVE_CLOSET` in `tests/live/u3_support.py`: 2 shirt, 3 jeans, 4 black jeans, 5 chinos, 6 sneakers, 7 loafers, 9 rain jacket, 11 tie, 12 dress trousers, 13 stiletto heels, 15 midi dress.

| Story | Facts from the run | Teammate verdict | Judged by |
|---|---|---|---|
| US-3.2 Plans text | Items 2, 5, 6; the explanation refers to the plans (hiking, seminar): yes | **Pass** | Emma Dai, 2026-12-13T05:29:03Z |
| US-3.6 Rain jacket | Items 2, 3, 6, 9; rain jacket worn: yes | **Pass** | Emma Dai, 2026-12-13T05:29:03Z |
| US-4.2 Garden shoes | Items 2, 5, 7; stiletto heels chosen: no | **Pass** | Emma Dai, 2026-12-13T05:29:03Z |
| US-4.3 More formal, and why | Items 15, 13; low-confidence guidance: yes; level 4; reason given: yes | **Pass** | Emma Dai, 2026-12-13T05:29:03Z |
| US-5.5 Sagrada Família | Items 2, 5, 7; place of worship identified; light layer allowed: yes | **Pass** | Emma Dai, 2026-12-13T05:29:03Z |
| US-8.2 No tie | Before 2, 12, 7, 11 (tie: yes); after 2, 12, 7 (tie: no); below dress code: no | **Pass** | Emma Dai, 2026-12-13T05:29:03Z |
| US-8.2 Casual Friday | Before 2, 12, 7; after 2, 3, 6 | **Pass** | Emma Dai, 2026-12-13T05:29:03Z |
| US-2.3 Disliked pair | Items 2, 4, 7; the disliked pair (2 and 5) together: no | **Pass** | Emma Dai, 2026-12-13T05:29:03Z |

To judge the wording of an explanation (US-3.2, US-4.3), the judge can run the same request in the app; explanations are not recorded here.

## 4. API Use and Cost

| Module | OpenAI calls | Tokens in | Tokens out | Estimated cost |
|---|---|---|---|---|
| Timing | 20 | 36,817 | 3,520 | $0.097 |
| Scenarios | 30 | 52,047 | 4,361 | $0.148 |
| **Total** | **50** | **88,864** | **7,881** | **about $0.25** |

Within the estimate given before the run (about 50 to 95 calls). Browser checks used 5 more calls separately (see `browser-check-results.md`).

**Cost method**: tokens times standard rates per million tokens: `gpt-6-luna` $0.10 in, $0.50 out (event parsing); `gpt-6.2-sol` $2.00 in, $10.00 out (all other requests). The `gpt-6.2-sol` rate is from a third-party price list that matches `gpt-6-sol`; OpenAI's pricing page does not list the `gpt-6.2-sol` ID itself. Treat the cost as an estimate and check the OpenAI usage dashboard for the exact charge.

## 5. Coverage

No code was changed for these runs. Live tests are excluded from the quality gate, so the Step 20 coverage results stand: 97.36% total, domain 99%, tools 96%.
