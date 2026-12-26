"""What one unit of an asset, and one XLM, is worth in dollars. Always Decimal, never float."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol


@dataclass(frozen=True)
class Rate:
    asset_usd: Decimal
    xlm_usd: Decimal  # converts the network fee
    published_at: int | None  # None for the fixed rate


class PriceUnavailable(Exception):
    """No price that is safe to charge with."""


class RateSource(Protocol):
    def get(self, asset: str) -> Rate:
        """May raise PriceUnavailable."""
        ...


class FixedRates:
    """One test dollar is one dollar, and the XLM price comes from config/prices.json."""

    def __init__(self, xlm_usd: Decimal):
        self._rate = Rate(asset_usd=Decimal(1), xlm_usd=xlm_usd, published_at=None)

    def get(self, asset: str) -> Rate:
        return self._rate
