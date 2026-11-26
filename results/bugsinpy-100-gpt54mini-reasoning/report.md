# APR experiment report: bugsinpy-100-gpt54mini-reasoning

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
| bugsinpy | 11c5f1eea954 | 501 | 100 | oracle-assisted file-level fault localization (file paths of the developer patch) |

## 2. Coverage and task validity

Unavailable = SKIPPED (benchmark metadata, bug not reproduced, reference fix failing) or ENV_ERROR (checkout/dependency/runtime problems). These are excluded from repair-rate denominators.

| dataset | strategy | selected | coverage | evaluable | unavailable | API errors |
|---|---|---|---|---|---|---|
| bugsinpy | direct | 100 | 100/501 (20.0%) | 66 | 34 | 0 |
| bugsinpy | feedback | 100 | 100/501 (20.0%) | 66 | 34 | 0 |

## 3. Repair results (per benchmark)

Plausible = passes the benchmark tests used for validation. Verified rate uses all evaluable tasks as denominator. Incorrect-plausible rate uses plausible patches whose additional check actually ran.

| dataset | strategy | plausible | verified | incorrect plausible | unverified plausible | avg attempts | avg time (s) |
|---|---|---|---|---|---|---|---|
| bugsinpy | direct | 38/66 (57.6%) | 6/66 (9.1%) | 1/38 (2.6%) | 31 | 1.00 | 33.66 |
| bugsinpy | feedback | 49/66 (74.2%) | 6/66 (9.1%) | 2/49 (4.1%) | 41 | 1.71 | 58.93 |

### Final status distribution

| dataset | strategy | PASSED | FAILED | COMPILE_ERROR | INVALID_PATCH | TIMEOUT | ENV_ERROR | API_ERROR | SKIPPED |
|---|---|---|---|---|---|---|---|---|---|
| bugsinpy | direct | 38 | 22 | 0 | 6 | 0 | 0 | 0 | 34 |
| bugsinpy | feedback | 49 | 11 | 0 | 6 | 0 | 0 | 0 | 34 |

### Status of every LLM attempt

| dataset | attempt | PASSED | FAILED | COMPILE_ERROR | INVALID_PATCH | TIMEOUT | ENV_ERROR | API_ERROR | SKIPPED |
|---|---|---|---|---|---|---|---|---|---|
| bugsinpy | 1 | 38 | 22 | 0 | 6 | 0 | 0 | 0 | 0 |
| bugsinpy | 2 | 9 | 10 | 0 | 9 | 0 | 0 | 0 | 0 |
| bugsinpy | 3 | 2 | 11 | 0 | 6 | 0 | 0 | 0 | 0 |

## 4. Direct vs. feedback repair

Both strategies share the identical first attempt; feedback repair adds up to 2 further attempts on the same tasks.

| dataset | direct plausible | feedback plausible | gained by feedback | tasks |
|---|---|---|---|---|
| bugsinpy | 38 | 49 | 11 | ansible-1, fastapi-10, pandas-102, pandas-151, pandas-65, pandas-72, scrapy-7, youtube-dl-16, youtube-dl-33, youtube-dl-4, youtube-dl-6 |

## 5. Time and tokens

| dataset | strategy | input tokens | output tokens | avg input/task | avg output/task |
|---|---|---|---|---|---|
| bugsinpy | direct | 858456 | 186374 | 13006.91 | 2823.85 |
| bugsinpy | feedback | 1581410 | 411477 | 23960.76 | 6234.50 |

Token totals per strategy count the shared first attempt in both strategies.

## 6. Patch overfitting (plausible but incorrect)

| dataset | task | attempt | first counterexample / regression | evidence file |
|---|---|---|---|---|
| bugsinpy | keras-44 | 1 | ["tests.keras.layers.recurrent_test::test_regularizer[GRU]"] | patches/bugsinpy/keras-44/attempt1.correctness.json |
| bugsinpy | youtube-dl-6 | 2 | ["test.test_utils.TestUtil.test_dfxp2srt"] | patches/bugsinpy/youtube-dl-6/attempt2.correctness.json |

## 7. Limitations and caveats

- VERIFIED means identical to the developer fix, or (QuixBugs) no difference from the reference program on generated inputs; it is evidence, not a proof of correctness.
- BugsInPy/Defects4J plausible patches without regressions in held-out tests stay UNVERIFIED.
- QuixBugs graph programs have no input generator: their plausible patches stay UNVERIFIED.
- BugsInPy and Defects4J use oracle-assisted file-level fault localization (see table in section 1).
- Defects4J plausibility uses trigger + relevant tests (`defects4j test -r`); the full suite is the held-out check.
- Tasks are not replaced when unavailable; rates use evaluable tasks as denominator.
- Do not compare a single pooled number across benchmarks; use the per-benchmark rows.
