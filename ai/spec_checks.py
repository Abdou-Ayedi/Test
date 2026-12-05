"""Semantic checks on test specs, beyond what JSON Schema can express.

Shared by ai/generate.py (errors are fed back to the LLM) and
ai/export_tests.py (invalid cases are skipped and reported).
"""

import builtins


def is_builtin_exception(name) -> bool:
    obj = getattr(builtins, name, None) if isinstance(name, str) else None
    return isinstance(obj, type) and issubclass(obj, BaseException)


def case_errors(case: dict) -> list[str]:
    """Return the semantic errors of one schema-valid case."""
    errors = []
    mock, expected = case["mock"], case["expected"]

    if mock["behavior"] == "raises" and not is_builtin_exception(mock["exception"]):
        errors.append(f"mock.exception {mock['exception']!r} is not a Python built-in exception")
    if expected["error"] is not None and not is_builtin_exception(expected["error"]):
        errors.append(f"expected.error {expected['error']!r} is not a Python built-in exception")

    if (expected["error"] is None) == (expected["status"] is None):
        errors.append("exactly one of expected.status and expected.error must be null")
    if mock["behavior"] == "unused" and expected["gateway_called"]:
        errors.append("mock.behavior is 'unused' but expected.gateway_called is true")
    if mock["behavior"] != "unused" and not expected["gateway_called"]:
        errors.append(f"mock.behavior is {mock['behavior']!r} but expected.gateway_called is false")
    return [f"{case['name']}: {e}" for e in errors]
