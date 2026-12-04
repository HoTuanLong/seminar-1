# LLM-as-a-judge report

Judges: `anthropic-claude-opus-5-5-high`, `gemini-gemini-3.1-pro-preview-high`, `openai-gpt-5.5-medium`
Patches judged by every judge: 132 of 132

## Label distribution per judge

| judge | correct | overfitting | unsure | total |
|---|---|---|---|---|
| anthropic-claude-opus-5-5-high | 100 | 32 | 0 | 132 |
| gemini-gemini-3.1-pro-preview-high | 99 | 33 | 0 | 132 |
| openai-gpt-5.5-medium | 82 | 50 | 0 | 132 |

## Agreement between judges

| judge A | judge B | raw agreement | Cohen's kappa |
|---|---|---|---|
| anthropic-claude-opus-5-5-high | gemini-gemini-3.1-pro-preview-high | 87% | 0.65 |
| anthropic-claude-opus-5-5-high | openai-gpt-5.5-medium | 86% | 0.69 |
| gemini-gemini-3.1-pro-preview-high | openai-gpt-5.5-medium | 86% | 0.67 |

Fleiss' kappa (all judges): **0.67**

Kappa: < 0.2 poor, 0.2-0.4 fair, 0.4-0.6 moderate, 0.6-0.8 substantial, > 0.8 almost perfect.

## Calibration on patches with a known answer

| judge | known patches | agrees with the machine label |
|---|---|---|
| anthropic-claude-opus-5-5-high | 47 | 100% |
| gemini-gemini-3.1-pro-preview-high | 47 | 100% |
| openai-gpt-5.5-medium | 47 | 100% |

## Routing of the UNVERIFIED patches

| route | patches |
|---|---|
| auto | 38 |
| auto + human audit (random sample) | 20 |
| majority 2/3 | 27 |

`human_review.csv` lists 20 patches for people to label (20 of them are a random audit of unanimous verdicts).

## Consensus on the UNVERIFIED patches per dataset

| dataset | correct | overfitting | open |
|---|---|---|---|
| bugsinpy | 19 | 22 | 0 |
| defects4j | 20 | 16 | 0 |
| quixbugs | 8 | 0 | 0 |

## Correct-patch rate implied by the judges (feedback strategy)

| run | evaluable | plausible | VERIFIED | judged correct (unanimous or majority) | open (human queue / not judged) | correct rate |
|---|---|---|---|---|---|---|
| bugsinpy-100-gpt54mini-reasoning | 66 | 49 (74.2%) | 6 | 19 | 0 | 37.9% – 37.9% |
| defects4j-100-gpt54mini-reasoning | 91 | 45 (49.5%) | 9 | 20 | 0 | 31.9% – 31.9% |
| quixbugs-all-gpt54mini-reasoning | 40 | 38 (95.0%) | 30 | 8 | 0 | 95.0% – 95.0% |

The range closes once the human queue is labelled. Unanimous verdicts are accepted only after the random audit confirms the judges agree with people.
