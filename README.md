# Claude correction loop

**Two smoke tests passed. The stock count was still wrong.** A separate examiner caught two errors in ten cases. The controller returned both examples to a fresh builder and checked its fix in a fourth session. All ten cases passed.

[Read the 33-second run](RUN.md) · [Inspect the skill](SKILL.md) · [See exactly what the builder received](failure.json) · [Compare the two attempts](public/trace.json)

## Replay it locally

From a trusted checkout with Python 3.12, run the following command. It needs no account, API key, network connection or third-party packages.

```sh
python -I -B audit.py public/trace.json
```

Expected result is **28 checks, 0 failed**. The audit runs the controller scenarios, verifies the recorded fixture's hashes and reruns both saved functions against the same [ten cases](suite.py). It checks whether the observed answers and decisions match the [published record](public/trace.json). It cannot authenticate a model session or reproduce its timing.

To run the 24 offline scenarios alone, use `python -I -B audit.py`. For the unit tests, use `python -I -B tests/test_audit.py`. One negative test prints an expected `FAIL trace_rejected` while checking rejection of an unrelated file. Check the final unittest result. On the Windows test host nine tests passed and one symlink test was skipped.

## Use the skill

Keep this directory together as `claude-correction-loop` under your project's `.claude/skills/` folder. The [skill](SKILL.md) includes the offline procedure, how to route a failed case, and when to stop. Ask Claude to replay the recorded stock lookup and explain the two wrong answers.

The public [controller](clc_engine.py) is the decision code used in the live test. Its offline adapter supplies scripted builds. For new live jobs you need an authorized host adapter to launch isolated workers and verify receipts. The machine-specific launcher and private session logs are excluded. Installing the skill grants no access to an account.

## Review the design

The initial [store-only bug](seed_candidate.py) was deliberate. The correction prompt also stated the intended store-and-product rule. This tests automatic routing and re-examination on a small controlled task.

The scripts run Python code. Hash checks help detect changes to the fixture. They do not provide isolation. Review the checkout before running it and never use the sample runner for untrusted code.

**What would you put in test 11?** Share a minimal input, the answer you expected and what the repaired function actually returned.
