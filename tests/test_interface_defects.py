"""Why the generated tests use create_autospec instead of Mock(spec=...).

Each test simulates an interface drift: the payment provider changes its
contract, but OrderService still calls charge(amount=..., reference=...).
A relevant mock must make OrderService fail, as the real gateway would.
"""

from decimal import Decimal
from unittest.mock import Mock, create_autospec

import pytest

from src.orders import OrderService
from src.payment import PaymentResult


class RenamedArgumentsGateway:
    """Drift: the arguments of charge were renamed."""

    def charge(self, total: Decimal, order_id: str) -> PaymentResult:
        raise NotImplementedError


class RenamedMethodGateway:
    """Drift: charge was renamed to pay."""

    def pay(self, amount: Decimal, reference: str) -> PaymentResult:
        raise NotImplementedError


def test_spec_mock_misses_renamed_arguments():
    """Weak mock: Mock(spec=...) only checks names, so the drift goes unnoticed."""
    gateway = Mock(spec=RenamedArgumentsGateway)
    gateway.charge.return_value = PaymentResult(True, "TX-1")

    order = OrderService(gateway).create("ORD-1", Decimal("10"))

    assert order.status == "confirmed"  # false positive: the real call would fail


def test_autospec_detects_renamed_arguments():
    gateway = create_autospec(RenamedArgumentsGateway, instance=True)
    gateway.charge.return_value = PaymentResult(True, "TX-1")

    with pytest.raises(TypeError, match="argument"):
        OrderService(gateway).create("ORD-1", Decimal("10"))


@pytest.mark.parametrize("factory", [
    lambda: Mock(spec=RenamedMethodGateway),
    lambda: create_autospec(RenamedMethodGateway, instance=True),
])
def test_renamed_method_is_detected(factory):
    gateway = factory()

    with pytest.raises(AttributeError, match="charge"):
        OrderService(gateway).create("ORD-1", Decimal("10"))
