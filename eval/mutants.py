"""Hand-written mutants of src/orders.py, targeted at the OrderService <-> PaymentGateway interface.

Each mutant is one realistic integration bug, applied as an exact text
replacement (`find` must appear exactly once in the original file).
"""

from dataclasses import dataclass

CHARGE = "        result = self.gateway.charge(amount=amount, reference=reference)\n"
AMOUNT_CHECK = ('        if amount <= 0:\n'
                '            raise ValueError("amount must be positive")\n')
REFERENCE_CHECK = ('        if not reference:\n'
                   '            raise ValueError("reference is required")\n')
TYPE_CHECK = ('        if not isinstance(result, PaymentResult):\n'
              '            raise TypeError("gateway returned an invalid result")\n')


@dataclass(frozen=True)
class Mutant:
    id: str
    category: str
    description: str
    find: str
    replace: str


MUTANTS = [
    Mutant("M01", "interface: call", "charge() arguments swapped",
           CHARGE,
           "        result = self.gateway.charge(amount=reference, reference=amount)\n"),
    Mutant("M02", "interface: call", "amount rounded before being sent to the gateway",
           CHARGE,
           "        result = self.gateway.charge(amount=round(amount), reference=reference)\n"),
    Mutant("M03", "interface: call", "charge() called twice (double payment)",
           CHARGE,
           "        self.gateway.charge(amount=amount, reference=reference)\n" + CHARGE),
    Mutant("M04", "interface: return", "PaymentResult type check removed",
           TYPE_CHECK, ""),
    Mutant("M05", "response handling", "accepted flag inverted",
           "        if not result.accepted:\n", "        if result.accepted:\n"),
    Mutant("M06", "response handling", "transaction_id not stored in the confirmed order",
           'return Order(reference, amount, "confirmed", result.transaction_id)',
           'return Order(reference, amount, "confirmed")'),
    Mutant("M07", "error handling", "gateway exception swallowed, order silently cancelled",
           CHARGE,
           "        try:\n"
           "    " + CHARGE +
           "        except Exception:\n"
           '            return Order(reference, amount, "cancelled")\n'),
    Mutant("M08", "call order", "amount validated AFTER calling the gateway",
           AMOUNT_CHECK + "\n" + CHARGE,
           CHARGE + AMOUNT_CHECK),
    Mutant("M09", "input validation", "zero amount accepted (<= becomes <)",
           "        if amount <= 0:\n", "        if amount < 0:\n"),
    Mutant("M10", "input validation", "empty reference accepted",
           REFERENCE_CHECK, ""),
]


def apply(source: str, mutant: Mutant) -> str:
    count = source.count(mutant.find)
    if count != 1:
        raise ValueError(f"{mutant.id}: pattern found {count} times in orders.py "
                         "(the source changed, update eval/mutants.py)")
    return source.replace(mutant.find, mutant.replace)
