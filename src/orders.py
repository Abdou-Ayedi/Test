from dataclasses import dataclass
from decimal import Decimal

from src.payment import PaymentGateway, PaymentResult


@dataclass(frozen=True)
class Order:
    reference: str
    amount: Decimal
    status: str
    transaction_id: str | None = None


class OrderService:
    def __init__(self, gateway: PaymentGateway):
        self.gateway = gateway

    def create(self, reference: str, amount: Decimal) -> Order:
        if not reference:
            raise ValueError("reference is required")
        if amount <= 0:
            raise ValueError("amount must be positive")

        result = self.gateway.charge(amount=amount, reference=reference)
        if not isinstance(result, PaymentResult):
            raise TypeError("gateway returned an invalid result")
        if not result.accepted:
            return Order(reference, amount, "cancelled")
        return Order(reference, amount, "confirmed", result.transaction_id)
