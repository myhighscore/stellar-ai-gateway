"""The payment interface. Everything outside this folder uses only what is defined here.

Amounts are whole numbers in the asset's smallest unit: 1.0 = 10,000,000 units.
Fees are in stroops, the smallest unit of XLM.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol


@dataclass(frozen=True)
class PermissionStatus:
    payer: str  # G... in Layer 1, C... in Layer 2
    balance: int  # units the payer can actually spend
    cap_remaining: int  # 0 when missing, expired or cancelled
    expires_ledger: int | None  # None when not known


@dataclass(frozen=True)
class ChargeResult:
    status: Literal["paid", "failed", "pending"]
    tx_hash: str | None  # None when no transaction reached a ledger
    fee_stroops: int | None = None  # what the network really charged
    error: str | None = None  # short code, never raw exception text


class PaymentRefused(Exception):
    """Stellar says this payment would fail. Nothing was sent."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class PaymentUnavailable(Exception):
    """Stellar could not be reached, so nothing is known."""


class PaymentMethod(Protocol):
    def status(self, user: str, asset: str) -> PermissionStatus:
        """Read balance and cap. "No permission" is zero; may raise PaymentUnavailable."""
        ...

    def max_fee_stroops(self) -> int:
        """The most network fee a user is ever charged for one payment."""
        ...

    def estimate_fee(self, user: str, amount: int, asset: str) -> int:
        """May raise PaymentRefused or PaymentUnavailable."""
        ...

    def charge(
        self, user: str, amount: int, asset: str, on_signed: Callable[[str, int], None]
    ) -> ChargeResult:
        """Move the money. Calls on_signed(tx_hash, valid_until) just before sending."""
        ...

    def resolve(self, tx_hash: str, valid_until: int) -> ChargeResult:
        """Find out what happened to a payment that was sent, or nearly sent, earlier."""
        ...
