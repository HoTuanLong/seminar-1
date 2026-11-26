# APR experiment report: quixbugs-all-gpt54mini-reasoning

## 1. Configuration

| key | value |
|---|---|
| created | 2026-11-26T09:14:35 |
| model | azure/gpt-5.4-mini |
| temperature | 0.0 |
| reasoning effort | medium |
| endpoint | https://vita-psyca-dev.vita-cloud-runtime-dev.vsf.services/llm-gateway/v1 |
| strategy | both |
| max attempts (feedback) | 3 |
| sample / seed | all / 42 |
| timeout per test run (s) | 300 |
| finished | True |

| benchmark | commit | available | selected | fault localization |
|---|---|---|---|---|
| quixbugs | 4257f44b0ff1 | 40 | 40 | single-file programs: the buggy file is part of the task definition |

## 2. Coverage and task validity

Unavailable = SKIPPED (benchmark metadata, bug not reproduced, reference fix failing) or ENV_ERROR (checkout/dependency/runtime problems). These are excluded from repair-rate denominators.

| dataset | strategy | selected | coverage | evaluable | unavailable | API errors |
|---|---|---|---|---|---|---|
| quixbugs | direct | 40 | 40/40 (100.0%) | 40 | 0 | 0 |
| quixbugs | feedback | 40 | 40/40 (100.0%) | 40 | 0 | 0 |

## 3. Repair results (per benchmark)

Plausible = passes the benchmark tests used for validation. Verified rate uses all evaluable tasks as denominator. Incorrect-plausible rate uses plausible patches whose additional check actually ran.

| dataset | strategy | plausible | verified | incorrect plausible | unverified plausible | avg attempts | avg time (s) |
|---|---|---|---|---|---|---|---|
| quixbugs | direct | 35/40 (87.5%) | 27/40 (67.5%) | 0/27 (0.0%) | 8 | 1.00 | 8.21 |
| quixbugs | feedback | 38/40 (95.0%) | 30/40 (75.0%) | 0/30 (0.0%) | 8 | 1.18 | 9.94 |

### Final status distribution

| dataset | strategy | PASSED | FAILED | COMPILE_ERROR | INVALID_PATCH | TIMEOUT | ENV_ERROR | API_ERROR | SKIPPED |
|---|---|---|---|---|---|---|---|---|---|
| quixbugs | direct | 35 | 2 | 0 | 3 | 0 | 0 | 0 | 0 |
| quixbugs | feedback | 38 | 1 | 0 | 1 | 0 | 0 | 0 | 0 |

### Status of every LLM attempt

| dataset | attempt | PASSED | FAILED | COMPILE_ERROR | INVALID_PATCH | TIMEOUT | ENV_ERROR | API_ERROR | SKIPPED |
|---|---|---|---|---|---|---|---|---|---|
| quixbugs | 1 | 35 | 2 | 0 | 3 | 0 | 0 | 0 | 0 |
| quixbugs | 2 | 3 | 1 | 0 | 1 | 0 | 0 | 0 | 0 |
| quixbugs | 3 | 0 | 1 | 0 | 1 | 0 | 0 | 0 | 0 |

## 4. Direct vs. feedback repair

Both strategies share the identical first attempt; feedback repair adds up to 2 further attempts on the same tasks.

| dataset | direct plausible | feedback plausible | gained by feedback | tasks |
|---|---|---|---|---|
| quixbugs | 35 | 38 | 3 | max_sublist_sum, next_permutation, powerset |

## 5. Time and tokens

| dataset | strategy | input tokens | output tokens | avg input/task | avg output/task |
|---|---|---|---|---|---|
| quixbugs | direct | 36829 | 13306 | 920.73 | 332.65 |
| quixbugs | feedback | 45566 | 20541 | 1139.15 | 513.52 |

Token totals per strategy count the shared first attempt in both strategies.

## 6. Patch overfitting (plausible but incorrect)

No plausible patch was shown to be incorrect in this run.

## 7. Limitations and caveats

- VERIFIED means identical to the developer fix, or (QuixBugs) no difference from the reference program on generated inputs; it is evidence, not a proof of correctness.
- BugsInPy/Defects4J plausible patches without regressions in held-out tests stay UNVERIFIED.
- QuixBugs graph programs have no input generator: their plausible patches stay UNVERIFIED.
- BugsInPy and Defects4J use oracle-assisted file-level fault localization (see table in section 1).
- Defects4J plausibility uses trigger + relevant tests (`defects4j test -r`); the full suite is the held-out check.
- Tasks are not replaced when unavailable; rates use evaluable tasks as denominator.
- Do not compare a single pooled number across benchmarks; use the per-benchmark rows.
