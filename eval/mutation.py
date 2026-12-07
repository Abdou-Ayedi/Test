"""Mutation testing: does each test suite detect the bugs of eval/mutants.py?

For every (suite, mutant) pair, the project is copied to a temporary folder,
src/orders.py is replaced by the mutant and the suite is run with pytest.
A failing suite "kills" the mutant (bug detected). The real code is never touched.

Suites compared:
  ai_current   tests/generated/ (the exported AI tests)
  ai_weak      same AI specs, exported with Mock(spec=...) and no call assertions
  manual       tests/manual/ (human reference)
  ai_run:<id>  each valid LLM run in ai/runs/ (variability between generations)

Usage:
    python eval/mutation.py
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ai"))
sys.path.insert(0, str(ROOT / "eval"))

from export_tests import GENERATED_SPECS, render  # noqa: E402
from mutants import MUTANTS, apply  # noqa: E402
from runner import ORDERS, all_passed, run_pytest  # noqa: E402

REPORT_PATH = ROOT / "reports" / "mutation.json"


def collect_suites() -> dict[str, dict[str, str]]:
    """Return {suite name: {test file name: code}}."""
    suites = {
        "ai_current": {"test_ai.py": (ROOT / "tests/generated/test_generated_integration.py")
                       .read_text(encoding="utf-8")},
        "manual": {p.name: p.read_text(encoding="utf-8")
                   for p in (ROOT / "tests" / "manual").glob("test_*.py")},
    }
    if GENERATED_SPECS.exists():
        specs = json.loads(GENERATED_SPECS.read_text(encoding="utf-8"))
        weak, _, _ = render(specs, "ai/generated_specs.json", strict=False)
        suites["ai_weak"] = {"test_ai_weak.py": weak}

    for run_file in sorted((ROOT / "ai" / "runs").glob("*.json")):
        run = json.loads(run_file.read_text(encoding="utf-8"))
        if not run.get("valid"):
            continue
        code, exported, _ = render(run["cases"], f"ai/runs/{run_file.name}")
        if exported:  # runs made with an older schema export nothing
            suites[f"ai_run:{run_file.stem}"] = {"test_run.py": code}
    return suites


def is_killed(baseline: dict[str, str], mutant: dict[str, str]) -> bool:
    """Killed if a test that passes on the correct code does not pass on the mutant.
    Tests that already fail on the correct code (wrong AI predictions) are ignored."""
    return any(mutant.get(test) != "passed"
               for test, outcome in baseline.items() if outcome == "passed")


def main() -> int:
    original = ORDERS.read_text(encoding="utf-8")
    mutated = {m.id: apply(original, m) for m in MUTANTS}
    suites = collect_suites()

    jobs = {(s, "baseline"): (files, original) for s, files in suites.items()}
    jobs |= {(s, m.id): (files, mutated[m.id]) for s, files in suites.items() for m in MUTANTS}
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {key: pool.submit(run_pytest, *args) for key, args in jobs.items()}
    results = {key: f.result() for key, f in futures.items()}

    report = {
        "mutants": [{"id": m.id, "category": m.category, "description": m.description}
                    for m in MUTANTS],
        "suites": {},
    }

    for suite in suites:
        baseline = results[(suite, "baseline")]
        killed = [m.id for m in MUTANTS if is_killed(baseline, results[(suite, m.id)])]
        report["suites"][suite] = {
            "baseline_passed": all_passed(baseline),
            "failing_on_correct_code": [t for t, o in baseline.items() if o != "passed"],
            "killed": killed,
            "survived": [m.id for m in MUTANTS if m.id not in killed],
            "mutation_score": round(len(killed) / len(MUTANTS), 3) if baseline else None,
        }

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")

    names = list(suites)
    # ai_run:20261202_204521_run01 -> 1202-2045/r01
    short = [f"{n[11:15]}-{n[16:20]}/r{n[-2:]}" if n.startswith("ai_run:") else n
             for n in names]
    width = max(len(m.description) for m in MUTANTS) + 6
    print(f"{'Mutant':<{width}}" + "".join(f"{s:>16}" for s in short))
    for m in MUTANTS:
        row = "".join(f"{'KILLED' if m.id in report['suites'][n]['killed'] else 'survived':>16}"
                      for n in names)
        print(f"{m.id}  {m.description:<{width - 4}}{row}")
    print(f"{'Mutation score':<{width}}" + "".join(
        f"{str(len(report['suites'][n]['killed'])) + '/' + str(len(MUTANTS)):>16}"
        for n in names))
    for n in names:
        if not report["suites"][n]["baseline_passed"]:
            failing = report["suites"][n]["failing_on_correct_code"]
            print(f"NOTE: {n} has {len(failing)} test(s) failing on the correct code "
                  f"(wrong AI prediction, ignored for the score): {failing}")
    print(f"Report saved to {REPORT_PATH.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
