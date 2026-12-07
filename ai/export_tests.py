"""
Role: turn each JSON case into a real pytest function.


"""

import argparse
import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from spec_checks import case_errors  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
GENERATED_SPECS = ROOT / "ai" / "generated_specs.json"
EXAMPLE_SPECS = ROOT / "ai" / "examples.json"
SCHEMA_PATH = ROOT / "ai" / "schema.json"
OUTPUT_PATH = ROOT / "tests" / "generated" / "test_generated_integration.py"

HEADER = '''"""Integration tests generated from {source} by ai/export_tests.py. Do not edit."""

from decimal import Decimal
from unittest.mock import Mock, create_autospec

import pytest

from src.orders import OrderService
from src.payment import PaymentGateway, PaymentResult
'''


def mock_setup(mock: dict) -> list[str]:
    behavior = mock["behavior"]
    if behavior == "returns_result":
        r = mock["result"]
        return [f"gateway.charge.return_value = PaymentResult("
                f"accepted={r['accepted']!r}, transaction_id={r['transaction_id']!r})"]
    if behavior == "raises":
        return [f'gateway.charge.side_effect = {mock["exception"]}("gateway failure")']
    if behavior == "returns_invalid":
        return [f"gateway.charge.return_value = {mock['invalid_return']!r}"]
    return []  # unused: the gateway must not be reached


def exported_test(spec: dict, strict: bool = True) -> str:
    """strict=False gives a weak variant (Mock(spec=...), no call assertions),
    used by eval/mutation.py to measure what the strong mocks bring."""
    expected = spec["expected"]
    mock_factory = ("create_autospec(PaymentGateway, instance=True)" if strict
                    else "Mock(spec=PaymentGateway)")
    lines = [
        f"gateway = {mock_factory}",
        "service = OrderService(gateway)",
        f"reference = {spec['reference']!r}",
        f"amount = Decimal({str(spec['amount'])!r})",
        *mock_setup(spec["mock"]),
        "",
    ]
    if expected["error"]:
        lines += [
            f"with pytest.raises({expected['error']}):",
            "    service.create(reference, amount)",
        ]
    else:
        lines += [
            "order = service.create(reference, amount)",
            f"assert order.status == {expected['status']!r}",
            f"assert order.transaction_id == {expected['transaction_id']!r}",
            "assert order.reference == reference",
            "assert order.amount == amount",
        ]
    if strict and expected["gateway_called"]:
        lines.append("gateway.charge.assert_called_once_with(amount=amount, reference=reference)")
    elif strict:
        lines.append("gateway.charge.assert_not_called()")

    doc = spec["description"].replace('"""', "'''")
    body = "\n".join(f"    {line}" if line else "" for line in lines)
    return f'def test_{spec["name"]}():\n    """{doc}"""\n{body}\n'


def render(specs: list, source: str, strict: bool = True) -> tuple[str, int, list]:
    """Return (pytest code, number of exported tests, skipped cases with reasons)."""
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    item_validator = Draft202012Validator(schema["items"])

    tests, skipped = [], []
    for spec in specs:
        problems = [e.message for e in item_validator.iter_errors(spec)]
        if not problems:
            problems = case_errors(spec)
        if problems:
            skipped.append((spec.get("name", "?") if isinstance(spec, dict) else "?", problems))
        else:
            tests.append(exported_test(spec, strict))
    code = HEADER.format(source=source) + "\n\n" + "\n\n".join(tests)
    return code, len(tests), skipped


def main():
    parser = argparse.ArgumentParser(description="Export JSON test specs to pytest.")
    parser.add_argument("--specs", type=Path, default=None,
                        help="default: ai/generated_specs.json if present, else ai/examples.json")
    args = parser.parse_args()
    spec_path = args.specs or (GENERATED_SPECS if GENERATED_SPECS.exists() else EXAMPLE_SPECS)
    print(f"Reading specs from {spec_path}")

    specs = json.loads(spec_path.read_text(encoding="utf-8"))
    source = spec_path.resolve().relative_to(ROOT).as_posix()
    code, exported, skipped = render(specs, source)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(code, encoding="utf-8")
    print(f"Exported {exported}/{len(specs)} tests to {OUTPUT_PATH.relative_to(ROOT)}")
    for name, problems in skipped:
        print(f"  skipped {name}: {'; '.join(problems)}")


if __name__ == "__main__":
    main()
