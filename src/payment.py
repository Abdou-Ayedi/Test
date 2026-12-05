from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class PaymentResult:
    accepted: bool
    transaction_id: str | None = None


class PaymentGateway:
    def charge(self, amount: Decimal, reference: str) -> PaymentResult:
        raise NotImplementedError
