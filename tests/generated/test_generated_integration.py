"""Integration tests generated from ai/generated_specs.json by ai/export_tests.py. Do not edit."""

from decimal import Decimal
from unittest.mock import Mock, create_autospec

import pytest

from src.orders import OrderService
from src.payment import PaymentGateway, PaymentResult


def test_accepted_payment_success():
    """Payment accepted with transaction id"""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = 'order123'
    amount = Decimal('100.0')
    gateway.charge.return_value = PaymentResult(accepted=True, transaction_id='tx123')

    order = service.create(reference, amount)
    assert order.status == 'confirmed'
    assert order.transaction_id == 'tx123'
    assert order.reference == reference
    assert order.amount == amount
    gateway.charge.assert_called_once_with(amount=amount, reference=reference)


def test_rejected_payment():
    """Payment rejected by gateway"""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = 'order124'
    amount = Decimal('50.0')
    gateway.charge.return_value = PaymentResult(accepted=False, transaction_id=None)

    order = service.create(reference, amount)
    assert order.status == 'cancelled'
    assert order.transaction_id == None
    assert order.reference == reference
    assert order.amount == amount
    gateway.charge.assert_called_once_with(amount=amount, reference=reference)


def test_gateway_raises_runtime():
    """Gateway raises RuntimeError"""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = 'order125'
    amount = Decimal('75.0')
    gateway.charge.side_effect = RuntimeError("gateway failure")

    with pytest.raises(RuntimeError):
        service.create(reference, amount)
    gateway.charge.assert_called_once_with(amount=amount, reference=reference)


def test_gateway_returns_invalid_dict():
    """Gateway returns invalid object"""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = 'order126'
    amount = Decimal('20.0')
    gateway.charge.return_value = {'error': 'bad'}

    with pytest.raises(TypeError):
        service.create(reference, amount)
    gateway.charge.assert_called_once_with(amount=amount, reference=reference)


def test_empty_reference():
    """Empty reference triggers validation error"""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = ''
    amount = Decimal('10.0')

    with pytest.raises(ValueError):
        service.create(reference, amount)
    gateway.charge.assert_not_called()


def test_zero_amount():
    """Zero amount triggers validation error"""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = 'order127'
    amount = Decimal('0')

    with pytest.raises(ValueError):
        service.create(reference, amount)
    gateway.charge.assert_not_called()


def test_negative_amount():
    """Negative amount triggers validation error"""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = 'order128'
    amount = Decimal('-5')

    with pytest.raises(ValueError):
        service.create(reference, amount)
    gateway.charge.assert_not_called()


def test_accepted_payment_no_txid():
    """Payment accepted without transaction id"""
    gateway = create_autospec(PaymentGateway, instance=True)
    service = OrderService(gateway)
    reference = 'order129'
    amount = Decimal('30.0')
    gateway.charge.return_value = PaymentResult(accepted=True, transaction_id=None)

    order = service.create(reference, amount)
    assert order.status == 'confirmed'
    assert order.transaction_id == None
    assert order.reference == reference
    assert order.amount == amount
    gateway.charge.assert_called_once_with(amount=amount, reference=reference)
