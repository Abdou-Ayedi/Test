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

    behavior = mock["behavior"]
    if behavior == "returns_result":
        result = mock["result"]
        expected_status = "confirmed" if result["accepted"] else "cancelled"
        expected_transaction_id = result["transaction_id"] if result["accepted"] else None
        if expected["status"] != expected_status:
            errors.append(f"expected.status must be {expected_status!r} for this payment result")
        if expected["transaction_id"] != expected_transaction_id:
            errors.append(
                f"expected.transaction_id must be {expected_transaction_id!r} for this payment result"
            )
        if expected["error"] is not None:
            errors.append("expected.error must be null when the gateway returns a PaymentResult")
    elif behavior == "raises":
        if expected["error"] != mock["exception"]:
            errors.append("expected.error must match mock.exception when the gateway raises")
        if expected["status"] is not None or expected["transaction_id"] is not None:
            errors.append("expected.status and expected.transaction_id must be null when an error is raised")
    elif behavior == "returns_invalid":
        if expected["error"] != "TypeError":
            errors.append("expected.error must be 'TypeError' when the gateway returns an invalid result")
        if expected["status"] is not None or expected["transaction_id"] is not None:
            errors.append("expected.status and expected.transaction_id must be null for an invalid gateway result")
    elif behavior == "unused":
        if expected["error"] != "ValueError":
            errors.append("expected.error must be 'ValueError' when invalid input prevents the gateway call")
        if expected["status"] is not None or expected["transaction_id"] is not None:
            errors.append("expected.status and expected.transaction_id must be null for invalid input")
        if case["reference"] and case["amount"] > 0:
            errors.append("mock.behavior is 'unused' only when reference is empty or amount is not positive")

    return [f"{case['name']}: {e}" for e in errors]
