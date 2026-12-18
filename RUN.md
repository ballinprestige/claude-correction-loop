# The test that caught the wrong product

A store had five units of product K1. I asked for K2. The lookup said five.

I deliberately used a version that checked the store and ignored the product. I wanted to know whether a failed check could get back to a builder and through a second review without me copying messages between chats.

I started the controller once. It took **33.16 seconds** from launch to exit, including four separate Claude Code sessions. The ten acceptance cases were written before the run. Nobody changed the test or sent another prompt between steps.

| Elapsed | What happened |
|---|---|
| 0.37–8.90 s | Builder 1 reproduced the [seeded function](public/attempt_1_candidate.py). Both basic checks passed. |
| 9.31–16.82 s | Examiner 1 ran the [ten cases](suite.py). Eight passed. |
| 17.23–25.43 s | The controller gave a fresh builder the old code, the [two mismatches](failure.json) and the requirement to match store and SKU. It [changed the lookup](public/attempt_2_candidate.py). |
| 25.69–33.03 s | A fresh examiner ran the same script and the same ten cases. All ten passed. The controller recorded one acceptance. |

| Case | Expected | First result | Second result |
|---|---:|---:|---:|
| Right store, wrong product | No match | 5 | No match |
| Correct product on the second row | 5 | 3 | 5 |

## What you can check

Run `python -I -B audit.py public/trace.json` from a trusted checkout. Compare the [recorded cases](public/trace.json) with the result you get. The [engine](clc_engine.py) compares actual and expected values, including types. It only requests another build for a measured mismatch. An incomplete report stops the run. This run used one of two allowed corrections.

The offline replay checks the published code and outcomes. It cannot independently prove who ran the original sessions, how long they took, or that nobody intervened. Those details come from local receipts. The machine-specific launcher and private logs stay out of this repo. The exercise covered one small Python function with a clear specification. It didn't test a production service.

## What would you put in test 11?

Try two rows for the same store and product with conflicting counts. Should the lookup choose the first row or refuse to guess? Share the smallest input where you disagree with the result and the rule you would want instead. Keep the recorded fixture intact so others can repeat the original test.
