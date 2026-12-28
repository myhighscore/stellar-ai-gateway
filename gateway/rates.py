"""What one unit of an asset, and one XLM, is worth in dollars. Always Decimal, never float.

FixedRates needs no network. OracleRates reads two price feeds on Stellar testnet. How they answer
was checked on testnet on 28 December 2026 and in these sources:

- Reflector follows SEP-40. A price is price / 10^decimals(), in dollars if base() says so, and
  lastprice() gives nothing for an asset that it does not know.
  https://github.com/stellar/stellar-protocol/blob/master/ecosystem/sep-0040.md
  https://github.com/reflector-network/reflector-contract/blob/master/oracle/src/price_oracle.rs
- RedStone's adapter has no decimals(). Its two reader contracts in the same folder, which show
  the adapter's prices, both say 8. It fails for a feed that it does not know.
  https://github.com/redstone-finance/redstone-oracles-monorepo/tree/main/packages/stellar-connector/deployments/stellarMultiFeed
"""

import time
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol

from stellar_sdk import Account, SorobanServer, TransactionBuilder, scval, xdr
from stellar_sdk.contract.contract_client import NULL_ACCOUNT
from stellar_sdk.exceptions import SdkError

REFLECTOR = "CCYOZJCOPG34LLQQ7N24YXBM7LL62R7ONMZ3G6WZAAYPB5OYKOMJRN63"
REDSTONE = "CBIHT4HVRIT5OMVLSXZ44J2ZAXYBDDGOSCN3LTN2DOC6SWHDS5IP6BK3"
REDSTONE_DECIMALS = 8
# RedStone writes a new price when it has moved by 0.5%, or else once a day.
REDSTONE_MAX_AGE_SECONDS = 25 * 3600
MAX_AHEAD_SECONDS = 60
MAX_DIFFERENCE = Decimal("0.02")  # between the two XLM prices, as a part of the lower one

DOLLARS = ("USDC", "DUSD")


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
    """One test dollar is one dollar, and the XLM price comes from config/prices.json.

    It has no price for anything that is not a dollar.
    """

    def __init__(self, xlm_usd: Decimal):
        self._rate = Rate(asset_usd=Decimal(1), xlm_usd=xlm_usd, published_at=None)

    def get(self, asset: str) -> Rate:
        if asset not in DOLLARS:
            raise PriceUnavailable(f"no fixed price for {asset}")
        return self._rate


@dataclass(frozen=True)
class FeedPrice:
    usd: Decimal
    published_at: int


class OracleRates:
    """Live prices. Nothing is kept between two calls: a read takes about 0.1 seconds."""

    def __init__(
        self,
        server: SorobanServer,
        quick_server: SorobanServer,
        network_passphrase: str,
        max_age_seconds: int,
        fixed_xlm_usd: Decimal,
    ):
        """May raise PriceUnavailable, because it asks Reflector how to read its prices."""
        self._server = server  # at the start there is time to ask a busy server again
        self._passphrase = network_passphrase
        self._max_age_seconds = max_age_seconds
        self._fixed = FixedRates(fixed_xlm_usd)
        if self._read(REFLECTOR, "base") != ["Other", "USD"]:
            raise PriceUnavailable("Reflector's prices are not in US dollars")
        self._reflector_decimals = self._read(REFLECTOR, "decimals")
        self._server = quick_server  # from now on a user is waiting

    def get(self, asset: str) -> Rate:
        if asset in DOLLARS:
            return self._dollar_rate(asset)
        xlm = self._reflector_price("XLM")
        if asset == "XLM":
            self._compare_with_redstone(xlm.usd)
            return Rate(xlm.usd, xlm.usd, xlm.published_at)
        price = self._reflector_price(asset)
        return Rate(price.usd, xlm.usd, min(price.published_at, xlm.published_at))

    def _dollar_rate(self, asset: str) -> Rate:
        """Only the small network fee needs a price here, so a missing one never stops a user."""
        try:
            xlm = self._reflector_price("XLM")
        except PriceUnavailable:
            return self._fixed.get(asset)
        return Rate(Decimal(1), xlm.usd, xlm.published_at)

    def _reflector_price(self, symbol: str) -> FeedPrice:
        asset = scval.to_enum("Other", scval.to_symbol(symbol))
        found = self._read(REFLECTOR, "lastprice", asset)
        if found is None:
            raise PriceUnavailable(f"Reflector has no price for {symbol}")
        usd = Decimal(found["price"]) / 10**self._reflector_decimals
        return _usable(FeedPrice(usd, found["timestamp"]), self._max_age_seconds)

    def _compare_with_redstone(self, xlm_usd: Decimal) -> None:
        """One wrong feed must not set the price of XLM. RedStone's own price is never charged."""
        found = self._read(REDSTONE, "read_price_data_for_feed", scval.to_string("XLM"))
        usd = Decimal(found["price"]) / 10**REDSTONE_DECIMALS
        signed_at = found["package_timestamp"] // 1000  # it counts in milliseconds
        second = _usable(FeedPrice(usd, signed_at), REDSTONE_MAX_AGE_SECONDS)
        if abs(xlm_usd - second.usd) > MAX_DIFFERENCE * min(xlm_usd, second.usd):
            raise PriceUnavailable(f"XLM is {xlm_usd} at Reflector and {second.usd} at RedStone")

    def _read(self, contract: str, function: str, *args: xdr.SCVal):
        """Call a read-only function by simulating it. Nothing is sent and it is free."""
        transaction = (
            TransactionBuilder(Account(NULL_ACCOUNT, 0), self._passphrase)
            .append_invoke_contract_function_op(contract, function, args)
            .set_timeout(60)
            .build()
        )
        try:
            simulation = self._server.simulate_transaction(transaction)
        except SdkError as error:
            raise PriceUnavailable("Stellar did not answer") from error
        if simulation.error:
            raise PriceUnavailable(f"{function} failed")
        return scval.to_native(simulation.results[0].xdr)


def _usable(price: FeedPrice, max_age_seconds: int) -> FeedPrice:
    """Return the price, or refuse it when it is too old, from the future, or not above zero.

    The age is by this computer's clock, not the ledger's. If the server we ask were stuck, its
    ledger time would stand still together with its prices, and an old price would look new.
    main.py does not start with a slow clock, and a fast one only makes prices look older.
    """
    age = int(time.time()) - price.published_at
    if price.usd <= 0 or not -MAX_AHEAD_SECONDS <= age <= max_age_seconds:
        raise PriceUnavailable(f"a price of {price.usd} dollars, {age} seconds old")
    return price
