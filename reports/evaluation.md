# Evaluation of the AI-generated integration tests

Model(s): openai/gpt-oss-120b, qwen2.5-coder:1.5b - 7 generation runs evaluated (3 older-format runs ignored)

## Summary

| Metric | Value |
|---|---|
| Cases generated (all runs) | 56 |
| Correct cases (pass on the correct code) | 51 (91%) |
| LLM error rate | 8.9% |
| Runs valid on first attempt | 6/7 |
| Defects detected, AI tests | 90% |
| Defects detected, AI tests with weak mocks | 60% |
| Defects detected, manual tests | 50% |
| Flaky tests (AI suite, 10 runs) | 0 |
| Time saved | incomplete: fill in eval/human_time.json |

## 1. LLM error rate

A case is *correct* when its test passes on the correct code: a failing test means the LLM predicted a wrong behavior.

| Run | Attempts | Generated | Schema-valid | Consistent | Correct | Wrong predictions |
|---|---|---|---|---|---|---|
| 20261202_204521_run01 | 1 | 8 | 8 | 8 | 8 | - |
| 20261202_204521_run02 | 1 | 7 | 7 | 7 | 7 | - |
| 20261202_204521_run03 | 1 | 8 | 8 | 8 | 8 | - |
| 20261205_110037_run01 | 1 | 8 | 8 | 8 | 8 | - |
| 20261205_110037_run02 | 1 | 9 | 9 | 9 | 9 | - |
| 20261205_110037_run03 | 1 | 8 | 8 | 8 | 8 | - |
| 20261209_183512_run01 | 2 | 8 | 8 | 3 | 3 | - |

## 2. Stability

### a) Flaky tests

| Suite | Tests | Repetitions | Identical results | Flaky tests |
|---|---|---|---|---|
| ai_current | 8 | 10 | 100% | none |
| manual | 2 | 10 | 100% | none |

### b) LLM variability (scenarios covered per run)

| Run | Cases | accepted | rejected | gateway_exception | invalid_return | invalid_input | Mutation score |
|---|---|---|---|---|---|---|---|
| 20261202_204521_run01 | 8 | 1 | 1 | 2 | 1 | 3 | 100% |
| 20261202_204521_run02 | 7 | 1 | 1 | 1 | 1 | 3 | 100% |
| 20261202_204521_run03 | 8 | 2 | 1 | 1 | 1 | 3 | 90% |
| 20261205_110037_run01 | 8 | 2 | 1 | 1 | 1 | 3 | 90% |
| 20261205_110037_run02 | 9 | 2 | 2 | 1 | 1 | 3 | 90% |
| 20261205_110037_run03 | 8 | 2 | 1 | 1 | 1 | 3 | 90% |
| 20261209_183512_run01 | 3 | 1 | **0** | 2 | **0** | **0** | n/a |

## 3. Interface defect detection (mutation testing)

| Mutant | Bug | ai_current | ai_weak | manual |
|---|---|---|---|---|
| M01 | charge() arguments swapped | killed | **survived** | killed |
| M02 | amount rounded before being sent to the gateway | **survived** | **survived** | killed |
| M03 | charge() called twice (double payment) | killed | **survived** | killed |
| M04 | PaymentResult type check removed | killed | killed | **survived** |
| M05 | accepted flag inverted | killed | killed | killed |
| M06 | transaction_id not stored in the confirmed order | killed | killed | killed |
| M07 | gateway exception swallowed, order silently cancelled | killed | killed | **survived** |
| M08 | amount validated AFTER calling the gateway | killed | **survived** | **survived** |
| M09 | zero amount accepted (<= becomes <) | killed | killed | **survived** |
| M10 | empty reference accepted | killed | killed | **survived** |

## 4. Time

LLM generation: 0.207 min per run. Human times are missing: fill in `eval/human_time.json`.

## 5. Measured limits of the AI

- M02 (amount rounded before being sent to the gateway) survives in 4/6 LLM runs
- scenario 'rejected' missing in 1/7 runs
- scenario 'invalid_return' missing in 1/7 runs
- scenario 'invalid_input' missing in 1/7 runs
- number of cases varies between runs: 3 to 9 (same prompt, same model)
