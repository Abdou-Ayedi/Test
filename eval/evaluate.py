"""Full evaluation of the AI-generated integration tests.

Measures:
  1. LLM error rate     funnel generated -> schema-valid -> consistent -> correct
                        (a "correct" case passes on the correct code)
  2. Stability          a) flaky tests: same suite run N times
                        b) LLM variability: cases and scenarios per run
  3. Defect detection   mutation testing (eval/mutation.py), strong vs weak mocks
  4. Time               LLM generation time + human review/correction
                        vs. writing the tests by hand (eval/human_time.json)

Outputs reports/evaluation.json and reports/evaluation.md.

Usage:
    python eval/evaluate.py
"""

import json
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ai"))
sys.path.insert(0, str(ROOT / "eval"))

import mutation  # noqa: E402
from export_tests import SCHEMA_PATH, render  # noqa: E402
from mutants import MUTANTS  # noqa: E402
from runner import run_pytest  # noqa: E402
from spec_checks import case_errors  # noqa: E402

RUNS_DIR = ROOT / "ai" / "runs"
HUMAN_TIME = ROOT / "eval" / "human_time.json"
REPORT_JSON = ROOT / "reports" / "evaluation.json"
REPORT_MD = ROOT / "reports" / "evaluation.md"
STABILITY_REPETITIONS = 10

SCENARIOS = ["accepted", "rejected", "gateway_exception", "invalid_return", "invalid_input"]


def scenario(case: dict) -> str | None:
    mock = case.get("mock", {})
    behavior = mock.get("behavior")
    if behavior == "returns_result":
        return "accepted" if mock.get("result", {}).get("accepted") else "rejected"
    return {"raises": "gateway_exception", "returns_invalid": "invalid_return",
            "unused": "invalid_input"}.get(behavior)


def is_current_format(cases) -> bool:
    return any(isinstance(c, dict) and "behavior" in c.get("mock", {}) for c in cases)


# ---------------------------------------------------------------- 1. error rate
def evaluate_run(run_file: Path, item_validator) -> dict:
    run = json.loads(run_file.read_text(encoding="utf-8"))
    cases = run["cases"]
    schema_valid = [c for c in cases if item_validator.is_valid(c)]
    consistent = [c for c in schema_valid if not case_errors(c)]

    code, _, _ = render(cases, f"ai/runs/{run_file.name}")
    outcomes = run_pytest({"test_run.py": code})
    wrong = sorted(t.split("::test_")[-1] for t, o in outcomes.items() if o != "passed")
    attempts = run["attempts"]

    return {
        "run": run_file.stem,
        "model": run["model"],
        "temperature": run["temperature"],
        "attempts": len(attempts),
        "first_attempt_valid": not attempts[0]["errors"],
        "generation_seconds": round(sum(a["latency_seconds"] for a in attempts), 2),
        "tokens": sum((a["tokens"]["prompt"] or 0) + (a["tokens"]["completion"] or 0)
                      for a in attempts),
        "generated": len(cases),
        "schema_valid": len(schema_valid),
        "consistent": len(consistent),
        "correct": len(consistent) - len(wrong),
        "wrong_predictions": wrong,
        "scenarios": dict(Counter(scenario(c) for c in consistent)),
    }


# ---------------------------------------------------------------- 2a. flaky tests
def flaky_check(files: dict[str, str]) -> dict:
    with ThreadPoolExecutor(max_workers=8) as pool:
        reps = list(pool.map(lambda _: run_pytest(files), range(STABILITY_REPETITIONS)))
    tests = set().union(*reps)
    flaky = sorted(t for t in tests if len({r.get(t) for r in reps}) > 1)
    identical = sum(r == reps[0] for r in reps)
    return {
        "repetitions": STABILITY_REPETITIONS,
        "tests": len(tests),
        "flaky_tests": flaky,
        "identical_results_rate": round(identical / STABILITY_REPETITIONS, 3),
    }


# ---------------------------------------------------------------- 4. time
def time_report(runs: list[dict], ai_tests: int) -> dict:
    human = json.loads(HUMAN_TIME.read_text(encoding="utf-8"))
    gen_minutes = sum(r["generation_seconds"] for r in runs) / len(runs) / 60 if runs else None
    report = {"llm_generation_minutes_per_run": round(gen_minutes, 3) if gen_minutes else None,
              "ai_tests": ai_tests, **{k: v for k, v in human.items() if not k.startswith("_")}}

    writing, written = human.get("manual_writing_minutes"), human.get("manual_tests_written")
    review, correction = human.get("ai_review_minutes"), human.get("ai_correction_minutes")
    if None in (writing, written, review, correction, gen_minutes) or not written:
        report["status"] = "incomplete: fill in eval/human_time.json"
        return report

    per_test = writing / written
    manual_equivalent = per_test * ai_tests
    with_ai = gen_minutes + review + correction
    report |= {
        "status": "complete",
        "manual_minutes_per_test": round(per_test, 2),
        "manual_equivalent_minutes": round(manual_equivalent, 1),
        "with_ai_minutes": round(with_ai, 1),
        "time_saved_minutes": round(manual_equivalent - with_ai, 1),
        "time_saved_percent": round(100 * (manual_equivalent - with_ai) / manual_equivalent, 1),
    }
    return report


# ---------------------------------------------------------------- report
def pct(a, b):
    return f"{100 * a / b:.0f}%" if b else "n/a"


def markdown(report: dict) -> str:
    runs, err, stab = report["runs"], report["error_rate"], report["stability"]
    mut, tm = report["mutation"], report["time"]
    suites = mut["suites"]
    out = ["# Evaluation of the AI-generated integration tests", "",
           f"Model(s): {', '.join(sorted({r['model'] for r in runs}))} - "
           f"{len(runs)} generation runs evaluated"
           + (f" ({report['legacy_runs_ignored']} older-format runs ignored)"
              if report["legacy_runs_ignored"] else ""), ""]

    out += ["## Summary", "",
            "| Metric | Value |", "|---|---|",
            f"| Cases generated (all runs) | {err['generated']} |",
            f"| Correct cases (pass on the correct code) | {err['correct']} ({pct(err['correct'], err['generated'])}) |",
            f"| LLM error rate | {err['error_rate_percent']}% |",
            f"| Runs valid on first attempt | {err['first_attempt_valid_runs']}/{len(runs)} |",
            f"| Defects detected, AI tests | {pct(len(suites['ai_current']['killed']), len(MUTANTS))} |",
            f"| Defects detected, AI tests with weak mocks | {pct(len(suites['ai_weak']['killed']), len(MUTANTS)) if 'ai_weak' in suites else 'n/a'} |",
            f"| Defects detected, manual tests | {pct(len(suites['manual']['killed']), len(MUTANTS))} |",
            f"| Flaky tests (AI suite, {stab['ai_current']['repetitions']} runs) | {len(stab['ai_current']['flaky_tests'])} |",
            f"| Time saved | {str(tm.get('time_saved_percent')) + '%' if tm['status'] == 'complete' else tm['status']} |",
            ""]

    out += ["## 1. LLM error rate", "",
            "A case is *correct* when its test passes on the correct code: a failing test means "
            "the LLM predicted a wrong behavior.", "",
            "| Run | Attempts | Generated | Schema-valid | Consistent | Correct | Wrong predictions |",
            "|---|---|---|---|---|---|---|"]
    for r in runs:
        out.append(f"| {r['run']} | {r['attempts']} | {r['generated']} | {r['schema_valid']} | "
                   f"{r['consistent']} | {r['correct']} | {', '.join(r['wrong_predictions']) or '-'} |")

    out += ["", "## 2. Stability", "", "### a) Flaky tests", "",
            "| Suite | Tests | Repetitions | Identical results | Flaky tests |", "|---|---|---|---|---|"]
    for name, s in stab.items():
        out.append(f"| {name} | {s['tests']} | {s['repetitions']} | "
                   f"{s['identical_results_rate'] * 100:.0f}% | {', '.join(s['flaky_tests']) or 'none'} |")
    out += ["", "### b) LLM variability (scenarios covered per run)", "",
            "| Run | Cases | " + " | ".join(SCENARIOS) + " | Mutation score |",
            "|---|---|" + "---|" * len(SCENARIOS) + "---|"]
    for r in runs:
        score = suites.get(f"ai_run:{r['run']}", {}).get("mutation_score")
        cells = " | ".join(str(r["scenarios"].get(s, 0)) if r["scenarios"].get(s) else "**0**"
                           for s in SCENARIOS)
        out.append(f"| {r['run']} | {r['consistent']} | {cells} | "
                   f"{'n/a' if score is None else f'{score * 100:.0f}%'} |")

    out += ["", "## 3. Interface defect detection (mutation testing)", "",
            "| Mutant | Bug | " + " | ".join(k for k in ("ai_current", "ai_weak", "manual") if k in suites) + " |",
            "|---|---|" + "---|" * sum(k in suites for k in ("ai_current", "ai_weak", "manual"))]
    for m in mut["mutants"]:
        cells = " | ".join("killed" if m["id"] in suites[k]["killed"] else "**survived**"
                           for k in ("ai_current", "ai_weak", "manual") if k in suites)
        out.append(f"| {m['id']} | {m['description']} | {cells} |")

    out += ["", "## 4. Time", ""]
    if tm["status"] == "complete":
        out += ["| | Minutes |", "|---|---|",
                f"| Writing {tm['ai_tests']} tests by hand (estimated from your pace) | {tm['manual_equivalent_minutes']} |",
                f"| With AI: generation + review + correction | {tm['with_ai_minutes']} |",
                f"| **Time saved** | **{tm['time_saved_minutes']} ({tm['time_saved_percent']}%)** |"]
    else:
        out += [f"LLM generation: {tm['llm_generation_minutes_per_run']} min per run. "
                "Human times are missing: fill in `eval/human_time.json`."]

    out += ["", "## 5. Measured limits of the AI", ""]
    out += [f"- {line}" for line in report["limits"]] or ["- none detected"]
    return "\n".join(out) + "\n"


def limits(runs: list[dict], suites: dict) -> list[str]:
    found = []
    wrong = [(r["run"], w) for r in runs for w in r["wrong_predictions"]]
    if wrong:
        found.append(f"{len(wrong)} wrong prediction(s) of the code behavior: "
                     + ", ".join(f"{w} ({r})" for r, w in wrong))
    for m in MUTANTS:
        survived_in = [n for n, s in suites.items()
                       if n.startswith("ai_run:") and m.id in s["survived"]]
        if survived_in:
            found.append(f"{m.id} ({m.description}) survives in {len(survived_in)}/"
                         f"{sum(n.startswith('ai_run:') for n in suites)} LLM runs")
    for s in SCENARIOS:
        missing = [r["run"] for r in runs if not r["scenarios"].get(s)]
        if missing:
            found.append(f"scenario '{s}' missing in {len(missing)}/{len(runs)} runs")
    counts = [r["consistent"] for r in runs]
    if counts and min(counts) != max(counts):
        found.append(f"number of cases varies between runs: {min(counts)} to {max(counts)} "
                     "(same prompt, same model)")
    return found


def main() -> int:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    item_validator = Draft202012Validator(schema["items"])

    run_files, legacy = [], 0
    for f in sorted(RUNS_DIR.glob("*.json")):
        if is_current_format(json.loads(f.read_text(encoding="utf-8"))["cases"]):
            run_files.append(f)
        else:
            legacy += 1

    print(f"1/4 Error rate on {len(run_files)} runs...")
    runs = [evaluate_run(f, item_validator) for f in run_files]
    total = {k: sum(r[k] for r in runs) for k in ("generated", "schema_valid", "consistent", "correct")}

    print(f"2/4 Stability ({STABILITY_REPETITIONS} repetitions per suite)...")
    stability = {
        "ai_current": flaky_check({"test_ai.py": (ROOT / "tests/generated/test_generated_integration.py")
                                   .read_text(encoding="utf-8")}),
        "manual": flaky_check({p.name: p.read_text(encoding="utf-8")
                               for p in (ROOT / "tests" / "manual").glob("test_*.py")}),
    }

    print("3/4 Mutation testing...")
    mutation.main()
    mut = json.loads(mutation.REPORT_PATH.read_text(encoding="utf-8"))

    print("4/4 Time...")
    ai_tests = stability["ai_current"]["tests"]
    report = {
        "legacy_runs_ignored": legacy,
        "error_rate": {
            **total,
            "error_rate_percent": round(100 * (1 - total["correct"] / total["generated"]), 1)
            if total["generated"] else None,
            "first_attempt_valid_runs": sum(r["first_attempt_valid"] for r in runs),
        },
        "runs": runs,
        "stability": stability,
        "mutation": mut,
        "time": time_report(runs, ai_tests),
        "limits": limits(runs, mut["suites"]),
    }

    REPORT_JSON.parent.mkdir(parents=True, exist_ok=True)
    REPORT_JSON.write_text(json.dumps(report, indent=2), encoding="utf-8")
    REPORT_MD.write_text(markdown(report), encoding="utf-8")
    print(f"\nReports saved to {REPORT_JSON.relative_to(ROOT)} and {REPORT_MD.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
