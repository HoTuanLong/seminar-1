# APR experiment report: defects4j-100-gpt54mini-reasoning

## 1. Configuration

| key | value |
|---|---|
| created | 2026-11-26T09:14:35 |
| model | azure/gpt-5.4-mini |
| temperature | not sent (reasoning model) |
| reasoning effort | medium |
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
| defects4j | feedback | 100 | 100/854 (11.7%) | 91 | 8 | 1 |

## 3. Repair results (per benchmark)

Plausible = passes the benchmark tests used for validation. Verified rate uses all evaluable tasks as denominator. Incorrect-plausible rate uses plausible patches whose additional check actually ran.

| dataset | strategy | plausible | verified | incorrect plausible | unverified plausible | avg attempts | avg time (s) |
|---|---|---|---|---|---|---|---|
| defects4j | direct | 30/92 (32.6%) | 6/92 (6.5%) | 0/30 (0.0%) | 24 | 1.00 | 36.37 |
| defects4j | feedback | 45/91 (49.5%) | 9/91 (9.9%) | 0/45 (0.0%) | 36 | 2.24 | 82.45 |

### Final status distribution

| dataset | strategy | PASSED | FAILED | COMPILE_ERROR | INVALID_PATCH | TIMEOUT | ENV_ERROR | API_ERROR | SKIPPED |
|---|---|---|---|---|---|---|---|---|---|
| defects4j | direct | 30 | 39 | 3 | 20 | 0 | 0 | 0 | 8 |
| defects4j | feedback | 45 | 17 | 5 | 24 | 0 | 0 | 1 | 8 |

### Status of every LLM attempt

| dataset | attempt | PASSED | FAILED | COMPILE_ERROR | INVALID_PATCH | TIMEOUT | ENV_ERROR | API_ERROR | SKIPPED |
|---|---|---|---|---|---|---|---|---|---|
| defects4j | 1 | 30 | 39 | 3 | 20 | 0 | 0 | 0 | 0 |
| defects4j | 2 | 9 | 23 | 1 | 29 | 0 | 0 | 0 | 0 |
| defects4j | 3 | 6 | 17 | 5 | 24 | 0 | 0 | 1 | 0 |

## 4. Direct vs. feedback repair

Both strategies share the identical first attempt; feedback repair adds up to 2 further attempts on the same tasks.

| dataset | direct plausible | feedback plausible | gained by feedback | tasks |
|---|---|---|---|---|
| defects4j | 30 | 45 | 15 | Closure-25, Closure-31, Codec-3, Collections-9, JacksonCore-7, Jsoup-47, Jsoup-61, JxPath-12, Lang-1, Lang-37, Math-100, Math-48, Math-67, Mockito-36, Time-4 |

## 5. Time and tokens

| dataset | strategy | input tokens | output tokens | avg input/task | avg output/task |
|---|---|---|---|---|---|
| defects4j | direct | 878131 | 329446 | 9544.90 | 3580.93 |
| defects4j | feedback | 2074061 | 937678 | 22680.89 | 10111.65 |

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
