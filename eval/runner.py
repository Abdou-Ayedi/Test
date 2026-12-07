"""Run a test suite in an isolated copy of the project and return per-test outcomes.

Shared by eval/mutation.py and eval/evaluate.py. The real project is never
modified: src/ is copied to a temporary folder, orders.py can be replaced
(mutants), and the test files are written next to it.
"""

import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ORDERS = ROOT / "src" / "orders.py"


def run_pytest(files: dict[str, str], orders_source: str | None = None) -> dict[str, str]:
    """Run {file name: code} and return {test name: "passed" | "failed" | "error"}.

    An empty dict means pytest collected nothing (e.g. a syntax error).
    """
    with tempfile.TemporaryDirectory(prefix="eval_") as tmp:
        tmp = Path(tmp)
        shutil.copytree(ROOT / "src", tmp / "src", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(ROOT / "pyproject.toml", tmp / "pyproject.toml")
        if orders_source is not None:
            (tmp / "src" / "orders.py").write_text(orders_source, encoding="utf-8")
        tests = tmp / "tests"
        tests.mkdir()
        for name, code in files.items():
            (tests / name).write_text(code, encoding="utf-8")

        junit = tmp / "junit.xml"
        subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
             f"--junitxml={junit}", "tests"],
            cwd=tmp, capture_output=True, text=True,
        )
        if not junit.exists():
            return {}
        outcomes = {}
        for case in ET.parse(junit).getroot().iter("testcase"):
            name = f"{case.get('classname', '').split('.')[-1]}::{case.get('name')}"
            if case.find("failure") is not None:
                outcomes[name] = "failed"
            elif case.find("error") is not None:
                outcomes[name] = "error"
            elif case.find("skipped") is not None:
                outcomes[name] = "skipped"
            else:
                outcomes[name] = "passed"
        return outcomes


def all_passed(outcomes: dict[str, str]) -> bool:
    return bool(outcomes) and all(o == "passed" for o in outcomes.values())
