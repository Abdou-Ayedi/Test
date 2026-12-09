"""Integration tests generated from ai/generated_specs.json by ai/export_tests.py. Do not edit."""

from decimal import Decimal
from unittest.mock import Mock, create_autospec

import pytest

from src.orders import OrderService
from src.payment import PaymentGateway, PaymentResult


def test_valid_reference_and_amount():
    """Charge is successful, transaction ID is stored in the Order."""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = '12345'
    amount = Decimal('100.0')
    gateway.charge.return_value = PaymentResult(accepted=True, transaction_id='1234567890')

    order = service.create(reference, amount)
    assert order.status == 'confirmed'
    assert order.transaction_id == '1234567890'
    assert order.reference == reference
    assert order.amount == amount
    gateway.charge.assert_called_once_with(amount=amount, reference=reference)


def test_invalid_reference():
    """Charge fails due to invalid reference."""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = ''
    amount = Decimal('100.0')

    with pytest.raises(ValueError):
        service.create(reference, amount)
    gateway.charge.assert_not_called()


def test_invalid_amount():
    """Charge fails due to invalid amount."""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = '12345'
    amount = Decimal('0.0')

    with pytest.raises(ValueError):
        service.create(reference, amount)
    gateway.charge.assert_not_called()


def test_gateway_exception():
    """Charge fails due to a gateway exception."""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = '12345'
    amount = Decimal('100.0')
    gateway.charge.side_effect = TimeoutError("gateway failure")

    with pytest.raises(TimeoutError):
        service.create(reference, amount)
    gateway.charge.assert_called_once_with(amount=amount, reference=reference)


def test_gateway_returns_invalid_result():
    """Charge fails due to a gateway returning an invalid result."""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = '12345'
    amount = Decimal('100.0')
    gateway.charge.return_value = "{'status': 'error'}"

    with pytest.raises(TypeError):
        service.create(reference, amount)
    gateway.charge.assert_called_once_with(amount=amount, reference=reference)


def test_gateway_returns_accepted_payment():
    """Charge is successful and transaction ID is stored in the Order."""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = '12345'
    amount = Decimal('100.0')
    gateway.charge.return_value = PaymentResult(accepted=True, transaction_id='1234567890')

    order = service.create(reference, amount)
    assert order.status == 'confirmed'
    assert order.transaction_id == '1234567890'
    assert order.reference == reference
    assert order.amount == amount
    gateway.charge.assert_called_once_with(amount=amount, reference=reference)
