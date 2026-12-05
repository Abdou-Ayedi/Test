from decimal import Decimal
from unittest.mock import Mock

import pytest

from src.orders import OrderService
from src.payment import PaymentGateway, PaymentResult


def test_accepted_payment_confirms_order():
    gateway = Mock(spec=PaymentGateway)
    gateway.charge.return_value = PaymentResult(True, "TX-001")
    service = OrderService(gateway)

    order = service.create("ORD-001", Decimal("49.90"))

    assert order.status == "confirmed"
    assert order.transaction_id == "TX-001"
    gateway.charge.assert_called_once_with(amount=Decimal("49.90"), reference="ORD-001")


def test_rejected_payment_cancels_order():
    gateway = Mock(spec=PaymentGateway)
    gateway.charge.return_value = PaymentResult(False)

    order = OrderService(gateway).create("ORD-002", Decimal("25"))

    assert order.status == "cancelled"
