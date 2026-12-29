"""An in-memory payment method for the tests. It never touches Stellar.

Set the attributes to choose what "Stellar" does next.
"""

from collections.abc import Callable
from itertools import count

from gateway.payments.base import (
    ChargeResult,
    PaymentRefused,
    PaymentUnavailable,
    PermissionStatus,
)

VALID_UNTIL = 1_800_000_000


class SimulatedCrash(BaseException):
    """The process died here. Not an Exception, so nothing in the gateway can catch it."""


class FakePayment:
    def __init__(self, balance: int = 50_000_000, cap: int = 1_000_000):
        self.balance = balance
        self.cap = cap
        self.fee_estimate = 23_039
        self.fee_actual = 21_000
        self.reachable = True
        self.arrives = True  # False: the payment is sent but never reaches a ledger
        self.fails_on_chain = False
        self.crash_when: str | None = None  # "before_send" or "after_send"
        self.expired = False  # has Stellar's clock passed the payment's expiry?
        self.payments: dict[str, int] = {}  # successful payments: hash -> units
        self.failed_on_chain: set[str] = set()
        self._numbers = count(1)

    def status(self, user: str, asset: str) -> PermissionStatus:
        self._require_reachable()
        return PermissionStatus(user, self.balance, self.cap, None)

    def max_fee_stroops(self) -> int:
        return 1_000_000

    def estimate_fee(self, user: str, amount: int, asset: str) -> int:
        self._require_reachable()
        if amount > min(self.balance, self.cap):
            raise PaymentRefused("contract_error_9")
        return self.fee_estimate

    def charge(
        self, user: str, amount: int, asset: str, on_signed: Callable[[str, int], None]
    ) -> ChargeResult:
        if amount > min(self.balance, self.cap):
            return ChargeResult("failed", None, error="contract_error_9")
        tx_hash = f"hash-{next(self._numbers)}"
        on_signed(tx_hash, VALID_UNTIL)
        if self.crash_when == "before_send":
            raise SimulatedCrash
        if self.fails_on_chain:
            self.failed_on_chain.add(tx_hash)
        elif self.arrives:
            self.payments[tx_hash] = amount
            self.balance -= amount
            self.cap -= amount
        if self.crash_when == "after_send":
            raise SimulatedCrash
        return self.resolve(tx_hash, VALID_UNTIL)

    def resolve(self, tx_hash: str, valid_until: int) -> ChargeResult:
        if tx_hash in self.payments:
            return ChargeResult("paid", tx_hash, self.fee_actual)
        if tx_hash in self.failed_on_chain:
            return ChargeResult("failed", tx_hash, self.fee_actual, "failed_on_chain")
        if self.expired:
            return ChargeResult("failed", None, error="expired")
        return ChargeResult("pending", tx_hash)

    def _require_reachable(self) -> None:
        if not self.reachable:
            raise PaymentUnavailable
