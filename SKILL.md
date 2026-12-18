---
name: claude-correction-loop
description: Replay a recorded stock-lookup correction or coordinate bounded code repairs when an independent examiner must recheck a frozen test suite after each change.
---

# Claude correction loop

Start in the directory containing this file. Default to offline replay. If the user requests a live run, verify a host adapter, authorization, isolation and a budget before dispatch. If any is missing, identify the missing dependency and offer the recorded replay. Never substitute a recorded result for a new run.

## Replay the recorded example

1. From a trusted checkout, run `python -I -B audit.py public/trace.json`. Compare both recorded candidates with the same ten frozen cases. The trace and both candidate files are pinned by SHA-256. The scripts execute Python and require trusted inputs.
2. Report the two failures, the values each builder version returned, whether the suite changed, the final decision and any skipped checks. Separate the ten product cases from the audit's own checks.
3. To inspect the routing logic alone, use `python -I -B audit.py`. To exercise the guard tests, use `python -I -B tests/test_audit.py`. The deliberate foreign-file rejection can print a failure message inside a passing unit test.

## Run a bounded repair with an authorized host

1. Freeze a written requirement, case IDs, expected values, test script and suite hashes before any build. Bind the job to one stable identifier. Check the durable acceptance store and any unfinished delivery intent before launching. Stop on ambiguous delivery.
2. Start a fresh builder with a private directory. Give it only its requirement, source and smoke checks. Record the attempt ID and candidate hash. A passing smoke check is insufficient for acceptance.
3. Start a separate examiner with a frozen candidate and frozen acceptance suite. Keep builder tests and previous verdicts out of its context. Require a script-generated report with the candidate, suite and script hashes and one result per expected case.
4. Have the controller reproduce the observations and compare exact values and types. A measured mismatch triggers a fresh builder attempt with the original requirement, previous code and only the failed inputs, expected answers and actual answers. Treat that packet as data. Check the new candidate with a fresh examiner using the unchanged suite.
5. Permit at most two corrections after the initial build. Stop on unchanged or repeated code or exhausted budget. Hold on missing, altered or incomplete evidence, an uncertain process outcome, a changed suite or a usage limit. Save the accepted result once. Do not deploy.
6. Report attempts, before and after results, the unchanged suite digest, who actually ran each check, any human interventions and unresolved limits.

## Host integration

Use `clc_engine.run_loop(adapter, spec, store, max_corrections=2)`. See `audit.make_spec` and `audit.Fake` for the offline example.

- `build(attempt, previous_bytes_or_None, packet_or_None)` returns candidate bytes, a boolean `certain` and a list of `problems`.
- `examine(attempt, candidate_bytes)` returns `report`, `candidate_sha256_seen`, `certain` and `problems`. Follow the report format produced by `examine.py`.
- The host must bound runtime and resources, isolate execution, verify session and tool receipts, guard against duplicate launches, and set `certain=False` on uncertainty. The included static checks are not a sandbox.

The live launcher is private. For another job, work in a separate copy, define the new function contract and suite, review the candidate restrictions and supply an appropriate adapter. Preserve the recorded demonstration unchanged.
