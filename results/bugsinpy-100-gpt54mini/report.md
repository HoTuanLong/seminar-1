# APR experiment report: bugsinpy-100-gpt54mini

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
| bugsinpy | direct | 20/66 (30.3%) | 0/66 (0.0%) | 1/20 (5.0%) | 19 | 1.00 | 20.81 |
| bugsinpy | feedback | 28/66 (42.4%) | 0/66 (0.0%) | 3/28 (10.7%) | 25 | 2.33 | 44.13 |

### Final status distribution

| dataset | strategy | PASSED | FAILED | COMPILE_ERROR | INVALID_PATCH | TIMEOUT | ENV_ERROR | API_ERROR | SKIPPED |
|---|---|---|---|---|---|---|---|---|---|
| bugsinpy | direct | 20 | 38 | 1 | 7 | 0 | 0 | 0 | 34 |
| bugsinpy | feedback | 28 | 33 | 0 | 5 | 0 | 0 | 0 | 34 |

### Status of every LLM attempt

| dataset | attempt | PASSED | FAILED | COMPILE_ERROR | INVALID_PATCH | TIMEOUT | ENV_ERROR | API_ERROR | SKIPPED |
|---|---|---|---|---|---|---|---|---|---|
| bugsinpy | 1 | 20 | 38 | 1 | 7 | 0 | 0 | 0 | 0 |
| bugsinpy | 2 | 4 | 36 | 1 | 5 | 0 | 0 | 0 | 0 |
| bugsinpy | 3 | 4 | 33 | 0 | 5 | 0 | 0 | 0 | 0 |

## 4. Direct vs. feedback repair

Both strategies share the identical first attempt; feedback repair adds up to 2 further attempts on the same tasks.

| dataset | direct plausible | feedback plausible | gained by feedback | tasks |
|---|---|---|---|---|
| bugsinpy | 20 | 28 | 8 | ansible-4, ansible-5, pandas-114, pandas-77, scrapy-23, scrapy-7, thefuck-30, youtube-dl-21 |

## 5. Time and tokens

| dataset | strategy | input tokens | output tokens | avg input/task | avg output/task |
|---|---|---|---|---|---|
| bugsinpy | direct | 858456 | 23971 | 13006.91 | 363.20 |
| bugsinpy | feedback | 2255678 | 52780 | 34176.94 | 799.70 |

Token totals per strategy count the shared first attempt in both strategies.

## 6. Patch overfitting (plausible but incorrect)

| dataset | task | attempt | first counterexample / regression | evidence file |
|---|---|---|---|---|
| bugsinpy | thefuck-30 | 2 | ["tests.rules.test_fix_file::test_get_new_command[test0]"] | patches/bugsinpy/thefuck-30/attempt2.correctness.json |
| bugsinpy | scrapy-7 | 2 | ["tests.test_http_request.FormRequestTest.test_from_response_checkbox"] | patches/bugsinpy/scrapy-7/attempt2.correctness.json |
| bugsinpy | youtube-dl-6 | 1 | ["test.test_utils.TestUtil.test_dfxp2srt"] | patches/bugsinpy/youtube-dl-6/attempt1.correctness.json |

## 7. Limitations and caveats

- VERIFIED means identical to the developer fix, or (QuixBugs) no difference from the reference program on generated inputs; it is evidence, not a proof of correctness.
- BugsInPy/Defects4J plausible patches without regressions in held-out tests stay UNVERIFIED.
- QuixBugs graph programs have no input generator: their plausible patches stay UNVERIFIED.
- BugsInPy and Defects4J use oracle-assisted file-level fault localization (see table in section 1).
- Defects4J plausibility uses trigger + relevant tests (`defects4j test -r`); the full suite is the held-out check.
- Tasks are not replaced when unavailable; rates use evaluable tasks as denominator.
- Do not compare a single pooled number across benchmarks; use the per-benchmark rows.
