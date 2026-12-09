from ai.spec_checks import case_errors


def payment_case(accepted, result_transaction_id, expected_transaction_id):
    return {
        "name": "payment_case",
        "reference": "order-1",
        "amount": 10,
        "mock": {
            "behavior": "returns_result",
            "result": {
                "accepted": accepted,
                "transaction_id": result_transaction_id,
            },
        },
        "expected": {
            "status": "confirmed" if accepted else "cancelled",
            "transaction_id": expected_transaction_id,
            "error": None,
            "gateway_called": True,
        },
    }


def test_rejected_payment_cannot_store_gateway_transaction_id():
    case = payment_case(False, "gateway-tx", "gateway-tx")

    errors = case_errors(case)

    assert "expected.transaction_id must be None for this payment result" in errors[0]


def test_accepted_payment_preserves_gateway_transaction_id():
    case = payment_case(True, "gateway-tx", "gateway-tx")

    assert case_errors(case) == []
