# U2 Live Try-out Results (Step 19, Checkpoint 2)

**Run**: 2026-12-12T20:26:57Z, on macOS, with a temporary data folder
**Model**: `gpt-6-luna` (OpenAI)
**Status**: photo tagging done; the browser check is recorded in `browser-check-results.md` (Step 19 accepted 2026-12-12; K2, K3 and M deferred to U3/U4)

Six clothing photos from May Wu were uploaded in one batch to the running app over HTTP. One was cropped first to remove the people in it. The photos are not in the repository.

| Photo | Result | Formality | Warmth | Rain |
|---|---|---|---|---|
| Puffer jacket | beige solid puffer jacket (outerwear) | 2 | 4 | no |
| Wool coat | grey solid coat (outerwear) | 3 | 4 | no |
| Sleeveless top | grey solid sleeveless top (top) | 2 | 2 | no |
| Sweater | brown solid sweater (top) | 2 | 3 | no |
| T-shirt | grey solid t-shirt (top) | 2 | 2 | no |
| Shell jacket | blue and white solid jacket (outerwear) | 1 | 3 | **no** |

- All six were accepted and tagged within about 6 seconds. No errors or warnings were logged, and no key was found in the log.
- Saving the profile looked up Ithaca, New York correctly.
- The closet, item, profile, gaps and home pages answered with status 200.

**To review**
- The shell jacket looks waterproof but was marked as not suitable for rain. The crop removed its hood, which may have mattered. The user can correct this in the tag form. A wrong value here makes the gap finder suggest a rain jacket the user already owns.
- White was recorded as a second color for the shell jacket because of its logo.
- The puffer jacket is between beige, grey and olive, so its label needs a human decision.

This is a try-out, not the accuracy measurement. That needs 60 labeled photos (Build and Test).
