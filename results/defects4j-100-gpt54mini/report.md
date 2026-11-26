# APR experiment report: defects4j-100-gpt54mini

## 1. Configuration

| key | value |
|---|---|
| created | 2026-11-24T14:43:05 |
| model | azure/gpt-5.4-mini |
| temperature | 0.0 |
| reasoning effort | off |
| endpoint | https://vita-psyca-dev.vita-cloud-runtime-dev.vsf.services/llm-gateway/v1 |
| strategy | both |
| max attempts (feedback) | 3 |
| sample / seed | 100 / 42 |
| timeout per test run (s) | 300 |
| finished | True |

| benchmark | commit | available | selected | fault localization |
|---|---|---|---|---|
| defects4j | 8c16da823084 | 854 | 100 | oracle-assisted file-level fault localization (defects4j export classes.modified) |

## 2. Coverage and task validity

Unavailable = SKIPPED (benchmark metadata, bug not reproduced, reference fix failing) or ENV_ERROR (checkout/dependency/runtime problems). These are excluded from repair-rate denominators.

| dataset | strategy | selected | coverage | evaluable | unavailable | API errors |
|---|---|---|---|---|---|---|
| defects4j | direct | 100 | 100/854 (11.7%) | 92 | 8 | 0 |
| defects4j | feedback | 100 | 100/854 (11.7%) | 92 | 8 | 0 |

## 3. Repair results (per benchmark)

Plausible = passes the benchmark tests used for validation. Verified rate uses all evaluable tasks as denominator. Incorrect-plausible rate uses plausible patches whose additional check actually ran.

| dataset | strategy | plausible | verified | incorrect plausible | unverified plausible | avg attempts | avg time (s) |
|---|---|---|---|---|---|---|---|
| defects4j | direct | 13/92 (14.1%) | 2/92 (2.2%) | 0/13 (0.0%) | 11 | 1.00 | 49.42 |
| defects4j | feedback | 16/92 (17.4%) | 2/92 (2.2%) | 0/16 (0.0%) | 14 | 2.71 | 108.22 |

### Final status distribution

| dataset | strategy | PASSED | FAILED | COMPILE_ERROR | INVALID_PATCH | TIMEOUT | ENV_ERROR | API_ERROR | SKIPPED |
|---|---|---|---|---|---|---|---|---|---|
| defects4j | direct | 13 | 55 | 8 | 16 | 0 | 0 | 0 | 8 |
| defects4j | feedback | 16 | 59 | 4 | 13 | 0 | 0 | 0 | 8 |

### Status of every LLM attempt

| dataset | attempt | PASSED | FAILED | COMPILE_ERROR | INVALID_PATCH | TIMEOUT | ENV_ERROR | API_ERROR | SKIPPED |
|---|---|---|---|---|---|---|---|---|---|
| defects4j | 1 | 13 | 55 | 8 | 16 | 0 | 0 | 0 | 0 |
| defects4j | 2 | 1 | 63 | 4 | 11 | 0 | 0 | 0 | 0 |
| defects4j | 3 | 2 | 59 | 4 | 13 | 0 | 0 | 0 | 0 |

## 4. Direct vs. feedback repair

Both strategies share the identical first attempt; feedback repair adds up to 2 further attempts on the same tasks.

| dataset | direct plausible | feedback plausible | gained by feedback | tasks |
|---|---|---|---|---|
| defects4j | 13 | 16 | 3 | Cli-26, Math-106, Math-70 |

## 5. Time and tokens

| dataset | strategy | input tokens | output tokens | avg input/task | avg output/task |
|---|---|---|---|---|---|
| defects4j | direct | 878131 | 38809 | 9544.90 | 421.84 |
| defects4j | feedback | 2653330 | 103297 | 28840.54 | 1122.79 |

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
