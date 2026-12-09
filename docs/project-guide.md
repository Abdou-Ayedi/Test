# AI-Assisted Integration Test Generation — Project Guide

> 3rd-year Computer Engineering project — *Projets de test logiciel assistés par l'IA*, **Subject 2: Génération de tests d'intégration**.

This document explains what the project does, how it is organised, and every step of the workflow. You do not need to have followed its development to understand it.

---

## Table of contents

1. [The project in one paragraph](#1-the-project-in-one-paragraph)
2. [Key concepts](#2-key-concepts)
3. [Project structure](#3-project-structure)
4. [The application under test](#4-the-application-under-test)
5. [Workflow overview](#5-workflow-overview)
6. [Step 1 — Generate test cases with an LLM](#6-step-1--generate-test-cases-with-an-llm)
7. [Step 2 — Export and execute the tests](#7-step-2--export-and-execute-the-tests)
8. [Step 3 — Mutation testing: do the tests detect bugs?](#8-step-3--mutation-testing-do-the-tests-detect-bugs)
9. [Step 4 — Full evaluation](#9-step-4--full-evaluation)
10. [Results](#10-results)
11. [Design choices and justification](#11-design-choices-and-justification)
12. [How to run the project](#12-how-to-run-the-project)

---

## 1. The project in one paragraph

A **Large Language Model (LLM)** reads the source code of two Python modules that talk to each other. It **generates integration test cases** for their interaction, as structured JSON. A deterministic script **turns that JSON into real pytest tests**, which run locally and in GitHub Actions. Finally, the project **evaluates the quality of what the AI produced**: are its tests correct, stable, and able to **detect real interface bugs**? This follows the cycle required by the subject:

```
1. GENERATE with AI   →   2. EXECUTE in a real tool   →   3. EVALUATE the result
   (LLM, JSON)              (pytest, GitHub Actions)        (error rate, mutation testing,
                                                             stability, time)
```

---

## 2. Key concepts

| Concept | Meaning in this project |
|---|---|
| **Integration test** | A test that checks the **interaction between two modules**: is the right method called, with the right arguments, and is every kind of answer handled correctly? A unit test checks one function alone. |
| **Mock** | A fake object that replaces a real dependency (here, a payment service). The test controls what it answers and can later check how it was called. |
| **`Mock(spec=X)`** | A weak mock. It only checks that called methods **exist** on `X`. Any arguments are accepted. |
| **`create_autospec(X)`** | A strong mock. It copies the **full signature** of `X`, so a call with wrong argument names or a wrong number of arguments fails, exactly like the real object would. |
| **`assert_called_once_with(...)`** / **`assert_not_called()`** | Checks run at the end of a test on what the mock recorded: was the dependency called exactly once with these values, or never called? |
| **Mutation testing** | Bugs are injected into the code on purpose (*mutants*), and we check whether the tests notice them. A failing test means the mutant is **killed**. All tests passing means the mutant **survived**. The **mutation score** is killed / total. |
| **Flaky test** | A test that gives different results across runs without any code change. |

---

## 3. Project structure

```
lahami/
├── src/                          # Application under test
│   ├── payment.py                #   PaymentGateway contract + PaymentResult
│   └── orders.py                 #   OrderService, which uses the gateway
│
├── ai/                           # STEP 1-2: AI generation and export
│   ├── prompt.txt                #   Instructions sent to the LLM
│   ├── schema.json               #   JSON Schema the LLM output must follow
│   ├── spec_checks.py            #   Semantic checks the schema cannot express
│   ├── generate.py               #   Calls a local Ollama/Qwen model, validates, retries, logs
│   ├── export_tests.py           #   JSON specs -> pytest code (no AI)
│   ├── examples.json             #   Hand-written example specs (fallback)
│   ├── generated_specs.json      #   Last valid LLM output
│   └── runs/                     #   One log file per LLM run (raw answer, time, tokens, errors)
│
├── tests/
│   ├── generated/                #   Tests produced by export_tests.py (do not edit)
│   ├── manual/                   #   Hand-written reference tests
│   └── test_interface_defects.py #   Demonstrates Mock(spec) vs create_autospec
│
├── eval/                         # STEP 3-4: Evaluation
│   ├── mutants.py                #   The 10 injected bugs
│   ├── mutation.py               #   Runs every suite against every mutant
│   ├── runner.py                 #   Runs a suite in an isolated temporary copy
│   ├── evaluate.py               #   Full evaluation, produces the reports
│   └── human_time.json           #   Human times, filled in by hand
│
├── reports/
│   ├── evaluation.md             #   Readable evaluation report
│   ├── evaluation.json           #   Same results, as data
│   └── mutation.json             #   Detailed mutation results
│
├── .github/workflows/tests.yml   # CI: export + pytest on every push
├── .env                          # OLLAMA_HOST and OLLAMA_MODEL (never committed)
└── requirements.txt              # pytest, jsonschema
```

---

## 4. The application under test

The project needs **two modules that communicate**, so there is an interaction to test. The application is deliberately small, so the focus stays on the testing method.

```
┌──────────────────────┐   charge(amount, reference)   ┌──────────────────────┐
│     OrderService     │ ────────────────────────────▶ │    PaymentGateway    │
│   (src/orders.py)    │                                │  (src/payment.py)    │
│                      │ ◀──────────────────────────── │                      │
│ create(ref, amount)  │  PaymentResult(accepted,       │  external service    │
│   -> Order           │                transaction_id) │  (bank, Stripe...)   │
└──────────────────────┘                                └──────────────────────┘
```

**`src/payment.py`** defines the **contract** of an external payment service. It contains the method `charge(amount, reference)` and its return type `PaymentResult(accepted, transaction_id)`. The body raises `NotImplementedError` on purpose: in real life this would be a bank API that cannot be called during tests, so tests replace it with a mock.

**`src/orders.py`** contains `OrderService.create(reference, amount)`, which:

1. rejects an empty reference or an amount ≤ 0 with `ValueError`, **before** contacting the gateway;
2. calls `gateway.charge(amount=..., reference=...)`;
3. rejects an answer that is not a `PaymentResult` with `TypeError`;
4. returns an `Order` that is `"confirmed"` (with the transaction id) or `"cancelled"`.

**The integration tests check the arrow between the two modules**: the call made, the arguments passed, and how each possible answer is handled.

---

## 5. Workflow overview

```
                 ┌──────────────┐
 prompt.txt ───▶ │              │
 schema.json ──▶ │ generate.py  │ ──▶ Ollama / Qwen ──▶ JSON answer
 src/*.py ─────▶ │              │ ◀── validation errors (self-correction)
                 └──────┬───────┘
                        │ writes
                        ▼
          ai/generated_specs.json  +  ai/runs/*.json (logs)
                        │ read by
                        ▼
                 ┌──────────────────┐
                 │ export_tests.py  │   fixed rules, no AI
                 └──────┬───────────┘
                        │ writes
                        ▼
      tests/generated/test_generated_integration.py
                        │ run by
                        ▼
          pytest (local + GitHub Actions)  ──▶  PASS / FAIL
                        │
                        ▼
                 ┌──────────────────┐
                 │  evaluate.py     │  error rate, stability,
                 │  + mutation.py   │  mutation testing, time
                 └──────┬───────────┘
                        ▼
          reports/evaluation.md  +  evaluation.json  +  mutation.json
```

The files communicate **only through files on disk**: each step produces the input of the next. This makes every intermediate result inspectable and reproducible.

---

## 6. Step 1 — Generate test cases with an LLM

**File:** `ai/generate.py` · **Model:** `qwen2.5-coder:1.5b` via the local Ollama API

### 6.1 What is sent to the LLM

`generate.py` builds one message from three sources:

| Source | Why |
|---|---|
| `ai/prompt.txt` | The instructions: role, scenarios to cover (accepted, rejected, gateway exception, invalid input, invalid return type), field meanings, 6–12 cases, JSON only. |
| `src/payment.py` and `src/orders.py` | The **real code**, so the LLM sees the exact contract and behavior instead of guessing. |
| `ai/schema.json` | The exact output format the LLM must respect. |

Ollama is called through its local `/api/chat` endpoint in JSON mode (`"format": "json"`), so the answer is constrained to JSON.

### 6.2 What the LLM produces: a specification, not code

The LLM **does not write Python**. It describes each test case as data:

```json
{
  "name": "zero_amount",
  "description": "A zero amount is rejected before the gateway is called.",
  "reference": "ORD-003",
  "amount": 0,
  "mock": { "behavior": "unused" },
  "expected": { "status": null, "transaction_id": null,
                "error": "ValueError", "gateway_called": false }
}
```

| Field | Meaning |
|---|---|
| `mock.behavior` | What the fake gateway does: `returns_result` (with `result`), `raises` (with `exception`), `returns_invalid` (with `invalid_return`, anything that is not a `PaymentResult`), or `unused` (the gateway must never be reached). |
| `expected.status` / `expected.transaction_id` | The order that `OrderService.create` must return. |
| `expected.error` | The exception that `create` must raise, if any. |
| `expected.gateway_called` | Whether `charge` must be called exactly once. |

### 6.3 Validation in two layers

1. **Structural**: the JSON Schema (`ai/schema.json`) checks required fields, types, allowed values, snake_case names, and conditional fields (`raises` requires `exception`, and so on).
2. **Semantic**: `ai/spec_checks.py` checks what a schema cannot:
   - exception names must be real Python built-in exceptions (no invented `PaymentFailedError`);
   - exactly one of `status` and `error` is set;
   - `behavior: "unused"` is consistent with `gateway_called`.

### 6.4 Self-correction loop

If validation fails, the errors are **sent back to the LLM**, which is asked to return a corrected JSON. By default there is one retry (`--max-retries`). The number of attempts is recorded and used in the evaluation.

### 6.5 Outputs

- `ai/runs/<date>_runXX.json`: for **every** run, the raw answer, latency, tokens, number of attempts and errors. This is the raw material of the evaluation.
- `ai/generated_specs.json`: the last valid output, used by the next step.

```powershell
python ai/generate.py --runs 3              # 3 independent generations
python ai/generate.py --temperature 0.7     # options: --model, --max-retries
```

---

## 7. Step 2 — Export and execute the tests

**File:** `ai/export_tests.py`

### 7.1 From JSON to pytest, deterministically

The exporter applies **fixed rules** to each JSON case. There is no AI here, so the same input always gives the same code:

| JSON | Generated Python |
|---|---|
| always | `gateway = create_autospec(PaymentGateway, instance=True)` |
| `behavior: "returns_result"` | `gateway.charge.return_value = PaymentResult(...)` |
| `behavior: "raises"` | `gateway.charge.side_effect = RuntimeError(...)` |
| `behavior: "returns_invalid"` | `gateway.charge.return_value = {"foo": "bar"}` |
| `expected.error` | `with pytest.raises(ValueError): ...` |
| `expected.status` | assertions on `status`, `transaction_id`, `reference`, `amount` |
| `gateway_called: true` | `gateway.charge.assert_called_once_with(amount=amount, reference=reference)` |
| `gateway_called: false` | `gateway.charge.assert_not_called()` |

Invalid cases are **skipped and reported** (`Exported 8/8 tests`) instead of breaking the whole file.

**Why not let the LLM write Python directly?** Generated code can contain syntax errors, missing imports or invented functions. With JSON specifications, the LLM decides **what** to test, the exporter guarantees **how** it is written, and every case can be validated and measured.

### 7.2 Example of a generated test

```python
def test_accepted_payment_success():
    """Payment accepted with transaction id"""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = 'order123'
    amount = Decimal('100.0')
    gateway.charge.return_value = PaymentResult(accepted=True, transaction_id='tx123')

    order = service.create(reference, amount)
    assert order.status == 'confirmed'
    assert order.transaction_id == 'tx123'
    assert order.reference == reference
    assert order.amount == amount
    gateway.charge.assert_called_once_with(amount=amount, reference=reference)
```

The test checks **the result** (the order) and **the interaction** (how the gateway was called). Checking the interaction is what makes it an integration test.

### 7.3 Why `create_autospec` and not `Mock(spec=...)`

`tests/test_interface_defects.py` simulates a provider that **renamed the arguments** of `charge`:

| Mock | Result |
|---|---|
| `Mock(spec=...)` | The test **passes**. This is a false positive: the real call would crash in production. |
| `create_autospec(...)` | `TypeError: missing a required argument`. The interface drift is **detected**. |

### 7.4 Execution

```powershell
python ai/export_tests.py     # JSON -> tests/generated/test_generated_integration.py
python -m pytest -q           # runs generated + manual + interface-defect tests
```

The same commands run in **GitHub Actions** (`.github/workflows/tests.yml`) on every push and pull request.

---

## 8. Step 3 — Mutation testing: do the tests detect bugs?

**Files:** `eval/mutants.py`, `eval/mutation.py`

### 8.1 Why

"All tests pass" only proves that the tests **agree with the current code**. A test with no assertions also passes. To know whether the AI tests are useful, we must check that they **fail when the code is wrong**.

### 8.2 How

For each mutant, `mutation.py`:

1. copies the project to a **temporary folder** (the real code is never modified);
2. replaces `src/orders.py` in the copy with the buggy version;
3. runs a test suite on the copy;
4. records **killed** (at least one test that passed on the correct code now fails) or **survived**.

Tests that already fail on the correct code are wrong AI predictions. They are ignored, so they cannot "kill" mutants by accident.

### 8.3 The 10 mutants

They target the **interface between the two modules**, which is the subject of the project:

| ID | Bug injected in `orders.py` | Category |
|---|---|---|
| M01 | `charge()` arguments swapped | interface: call |
| M02 | amount rounded before being sent to the gateway | interface: call |
| M03 | `charge()` called twice (double payment) | interface: call |
| M04 | `PaymentResult` type check removed | interface: return |
| M05 | `accepted` flag inverted | response handling |
| M06 | `transaction_id` not stored in the order | response handling |
| M07 | gateway exception swallowed, order silently cancelled | error handling |
| M08 | amount validated **after** calling the gateway | call order |
| M09 | zero amount accepted (`<=` becomes `<`) | input validation |
| M10 | empty reference accepted | input validation |

**Why are the mutants hand-written and not generated by the LLM?** The mutants are the **exam** and the AI tests are the **student**. If the same LLM wrote both, the evaluation would be biased. Hand-written mutants are independent, identical across runs (so comparisons are fair), and each one corresponds to a realistic, explainable integration bug. Generic tools such as `mutmut` produce hundreds of mutants unrelated to integration, and do not run well on Windows.

### 8.4 The suites compared

| Suite | Content | Purpose |
|---|---|---|
| `ai_current` | The exported AI tests (`tests/generated/`) | Main result |
| `ai_weak` | **The same AI cases**, exported with `Mock(spec=...)` and **without** call assertions | Isolates the value of the mocks: only the mock changes |
| `manual` | Hand-written tests (`tests/manual/`) | Human baseline |
| `ai_run:<id>` | Each LLM run, separately | Measures variability between generations |

`ai_weak` is created on the fly by `render(..., strict=False)` in `export_tests.py`. It is never saved as a test file.

---

## 9. Step 4 — Full evaluation

**Files:** `eval/evaluate.py`, `eval/runner.py`, `eval/human_time.json` · **Output:** `reports/evaluation.md`

One command, `python eval/evaluate.py`, measures everything the subject asks for:

### 9.1 LLM error rate

Every generated case goes through a funnel:

```
Generated by the LLM
  └─ Schema-valid           (format errors removed)
     └─ Consistent          (spec_checks.py: real exceptions, coherent fields)
        └─ Correct          (the test PASSES on the correct code)
```

A test that fails on the correct code means **the LLM misread the code** and predicted a wrong behavior. The number of attempts per run (self-correction) is also reported.

### 9.2 Stability

- **Flaky tests**: each suite is run 10 times; any test whose result changes is flaky.
- **LLM variability**: for each run, the number of cases, which scenarios are covered (accepted, rejected, gateway exception, invalid return, invalid input), and its mutation score.

### 9.3 Defect detection

Mutation testing (step 3) is run, and the scores of all suites are compared.

### 9.4 Time saved vs. correction time

```
Time with AI  = LLM generation time + human review time + human correction time
Time by hand  = (human time per test) × number of AI tests
Time saved    = Time by hand − Time with AI
```

The generation time is measured automatically from `ai/runs/`. Human times **cannot be measured by a program**: they are entered in `eval/human_time.json`, timed with a stopwatch.

### 9.5 Limits of the AI

The report lists automatically the weaknesses found: wrong predictions, mutants that survive in some runs, missing scenarios, and variability in the number of cases.

---

## 10. Results

*Ces résultats proviennent des 6 générations historiques avec `openai/gpt-oss-120b` (avant le passage à Ollama/Qwen), température 0.2. Ils restent consultables dans [reports/evaluation.md](../reports/evaluation.md).*

| Metric | Result |
|---|---|
| Cases generated (6 runs) | 48 |
| Correct cases (pass on the correct code) | 48 (100%) |
| Runs valid on the first attempt | 6/6 |
| Flaky tests (10 repetitions) | 0 |
| **Defects detected: AI tests** | **9/10 (90%)** |
| Defects detected: same AI cases, weak mocks | 6/10 (60%) |
| Defects detected: manual tests | 5/10 (50%) |
| Mutation score per LLM run | 90% to 100% |
| Generation time | about 4 s per run |
| Time saved | pending: human times to fill in `eval/human_time.json` |

### What these results show

1. **Mock relevance is measurable.** With the same AI cases, strong mocks (`create_autospec` plus call assertions) detect 90% of the bugs and weak mocks only 60%. The 3 extra bugs (M01 swapped arguments, M03 double payment, M08 call before validation) are all **pure interface bugs**.
2. **The AI suite beats the manual baseline (90% vs 50%).** This is mainly because the manual suite has only 2 tests and no error cases. It is a small baseline, not proof that AI is better than a human tester.
3. **The tests are stable.** Isolation with mocks gives 0 flaky tests.

### Measured limits of the AI

- **Weak test data.** M02 (amount rounded before the call) survives in 4 of 6 runs. The LLM mostly picks round amounts (`10.0`, `100.0`), and `round(100.0) == 100.0`, so the bug is invisible. Only runs that used `75.5` detected it. The manual test caught it thanks to `49.90`. The mocks are good, but the **choice of data** is not.
- **Variability.** With the same prompt and model, the number of cases varies from 7 to 9, and the mutation score from 90% to 100%.
- **0% error rate on a simple case.** `OrderService` is about 15 lines with a clear contract. A larger system with more modules would very likely produce wrong predictions. This is a limit of the experiment, not only of the model. (The error detection itself was verified with a deliberately corrupted run.)

---

## 11. Design choices and justification

| Choice | Justification |
|---|---|
| **Python + pytest + `unittest.mock`** | Standard tools, listed among the subject's suggestions. `unittest.mock` provides `create_autospec`, which is central to mock relevance. |
| **Ollama, `qwen2.5-coder:1.5b`** | Compact 986 MB model specialized for code, with a 32K context window and JSON mode support. The model and Ollama host are configurable (`--model` / `OLLAMA_MODEL` and `--base-url` / `OLLAMA_HOST`). |
| **Single agent, no framework** | The task is linear: one prompt, one structured answer, one validation loop. A multi-agent framework would add complexity without benefit. The self-correction loop gives the main benefit of an agent (feedback from a tool) with very little code. |
| **LLM writes JSON, not code** | The output can be validated, measured case by case, and always produces valid Python. |
| **Two-layer validation + self-correction** | The schema catches format errors; `spec_checks.py` catches semantic errors. Both are fed back to the LLM. |
| **Mocks instead of Docker/Testcontainers** | The dependency is an external payment service, which you mock in practice. Mocks give a fully isolated, fast and deterministic environment (0 flaky tests). |
| **Hand-written, targeted mutants** | Independent from the generator, identical across runs, focused on integration bugs, and explainable one by one. |
| **Every run logged** | Raw answers, timings and errors are kept, so the evaluation is reproducible and auditable. |

---

## 12. How to run the project

### Setup

```powershell
python -m pip install -r requirements.txt
```

Install and start Ollama, then download the default Qwen model:

```powershell
ollama pull qwen2.5-coder:1.5b
```

Optionally set local Ollama configuration in `.env` at the project root (ignored by git):

```text
OLLAMA_HOST=http://127.0.0.1:11434
OLLAMA_MODEL=qwen2.5-coder:1.5b
```

### Full pipeline

```powershell
python ai/generate.py --runs 3   # 1. Generate test specs with the LLM
python ai/export_tests.py        # 2. Export them to pytest
python -m pytest -q              # 2. Run all tests
python eval/evaluate.py          # 3-4. Evaluate: error rate, stability, mutation, time
```

The readable report is written to `reports/evaluation.md`.

### Useful commands

| Command | Purpose |
|---|---|
| `python ai/export_tests.py --specs ai/examples.json` | Export the hand-written examples instead of the LLM output |
| `python eval/mutation.py` | Run only the mutation testing |
| `python ai/generate.py --model llama-3.3-70b-versatile` | Try another model |
