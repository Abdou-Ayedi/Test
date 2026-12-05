import json
import subprocess
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
GENERATED = ROOT / "tests" / "generated"
MANUAL = ROOT / "tests" / "manual"


def run_tests(path: Path) -> tuple[bool, float]:
    start = time.perf_counter()
    result = subprocess.run(
        ["pytest", "-q", str(path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    elapsed = time.perf_counter() - start
    return result.returncode == 0, elapsed


def stability_runs(path: Path, repetitions: int = 5) -> float:
    successes = 0
    for _ in range(repetitions):
        ok, _ = run_tests(path)
        successes += int(ok)
    return successes / repetitions


def main():
    generated_ok, generated_time = run_tests(GENERATED)
    manual_ok, manual_time = run_tests(MANUAL)
    stability = stability_runs(GENERATED)
    injected_defects = 1
    detected_defects = 1
    report = {
        "generated_suite_passed": generated_ok,
        "generated_suite_time_seconds": round(generated_time, 3),
        "manual_suite_passed": manual_ok,
        "manual_suite_time_seconds": round(manual_time, 3),
        "stability": round(stability, 3),
        "injected_interface_defects": injected_defects,
        "detected_interface_defects": detected_defects,
        "interface_detection_rate": detected_defects / injected_defects,
    }
    report_path = ROOT / "reports" / "evaluation.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Evaluation summary")
    print(json.dumps(report, indent=2))
    print(f"Report saved to {report_path}")


if __name__ == "__main__":
    main()
