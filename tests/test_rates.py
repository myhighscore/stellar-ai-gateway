"""A-L3: prices from Stellar. FakeFeeds takes the place of Stellar's server and both price feeds."""

import time
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fake_rpc import PASSPHRASE, read_call
from stellar_sdk import scval
from stellar_sdk.exceptions import ConnectionError as StellarConnectionError

from gateway.rates import OracleRates, PriceUnavailable, Rate

NOW = 1_798_495_562
FIXED_XLM = Decimal("0.118")
ONE_DOLLAR = Decimal(1)


class FakeFeeds:
    """Reflector's prices for XLM and EURC, and RedStone's for XLM."""

    def __init__(self):
        self.reachable = True
        self.base = "USD"
        self.decimals = 14
        self.reflector = {"XLM": ("0.1158", NOW - 200), "EURC": ("1.16", NOW - 200)}
        self.redstone = ("0.1158", NOW - 7200)  # None: its contract refuses to answer

    def simulate_transaction(self, envelope):
        if not self.reachable:
            raise StellarConnectionError("offline")
        function, args = read_call(envelope)
        error, answer = None, scval.to_void()
        if function == "base":
            answer = scval.to_enum("Other", scval.to_symbol(self.base))
        elif function == "decimals":
            answer = scval.to_uint32(self.decimals)
        elif function == "lastprice" and args[0][1] in self.reflector:
            usd, published_at = self.reflector[args[0][1]]
            answer = price_data(usd, self.decimals, timestamp=published_at)
        elif function == "read_price_data_for_feed" and self.redstone is None:
            error = "HostError: Error(Context, InvalidAction)"
        elif function == "read_price_data_for_feed":
            usd, signed_at = self.redstone
            answer = price_data(usd, 8, package_timestamp=signed_at * 1000)
        return SimpleNamespace(error=error, results=[SimpleNamespace(xdr=answer.to_xdr())])


def price_data(usd: str, decimals: int, **published_at: int):
    price = {"price": scval.to_int128(int(Decimal(usd) * 10**decimals))}
    return scval.to_struct(
        price | {name: scval.to_uint64(value) for name, value in published_at.items()}
    )


@pytest.fixture
def feeds(monkeypatch):
    monkeypatch.setattr(time, "time", lambda: NOW)
    return FakeFeeds()


def rates_from(feeds: FakeFeeds) -> OracleRates:
    return OracleRates(feeds, PASSPHRASE, 900, FIXED_XLM)


def test_each_asset_has_its_own_price(feeds):
    feeds.reflector["EURC"] = ("1.16", NOW - 500)
    rates = rates_from(feeds)
    xlm, eurc = Decimal("0.1158"), Decimal("1.16")
    assert rates.get("XLM") == Rate(xlm, xlm, NOW - 200)
    assert rates.get("EURC") == Rate(eurc, xlm, NOW - 500)  # the older of the two prices
    assert rates.get("USDC") == rates.get("DUSD") == Rate(ONE_DOLLAR, xlm, NOW - 200)


@pytest.mark.parametrize("asset", ["XLM", "EURC"])
@pytest.mark.parametrize(
    "price",
    [
        pytest.param(("0.1158", NOW - 901), id="too old"),
        pytest.param(("0.1158", NOW + 61), id="from the future"),
        pytest.param(("0", NOW), id="zero"),
        pytest.param(("-0.1158", NOW), id="negative"),
        pytest.param(None, id="missing"),
    ],
)
def test_a_price_that_is_not_usable_is_refused(feeds, asset, price):  # A-L3-3
    rates = rates_from(feeds)
    del feeds.reflector[asset]
    if price:
        feeds.reflector[asset] = price
    with pytest.raises(PriceUnavailable):
        rates.get(asset)


@pytest.mark.parametrize("published_at", [NOW - 900, NOW + 60])
def test_a_price_at_the_limit_is_accepted(feeds, published_at):
    feeds.reflector["XLM"] = ("0.1158", published_at)
    assert rates_from(feeds).get("XLM").published_at == published_at


def test_dollars_fall_back_to_the_fixed_xlm_price(feeds):  # FR-20: USDC still works
    feeds.reflector["XLM"] = ("0.1158", NOW - 901)
    assert rates_from(feeds).get("USDC") == Rate(ONE_DOLLAR, FIXED_XLM, None)


def test_eurc_needs_the_xlm_price_for_its_fee(feeds):
    del feeds.reflector["XLM"]
    with pytest.raises(PriceUnavailable):
        rates_from(feeds).get("EURC")


def test_stellar_cannot_be_reached(feeds):
    rates = rates_from(feeds)
    feeds.reachable = False
    for asset in ("XLM", "EURC"):
        with pytest.raises(PriceUnavailable):
            rates.get(asset)
    assert rates.get("DUSD") == Rate(ONE_DOLLAR, FIXED_XLM, None)


def test_two_xlm_prices_that_nearly_agree(feeds):  # A-L3-5
    feeds.reflector["XLM"] = ("0.1000", NOW)
    feeds.redstone = ("0.1019", NOW - 25 * 3600)
    assert rates_from(feeds).get("XLM").asset_usd == Decimal("0.1")


@pytest.mark.parametrize(
    "second",
    [
        pytest.param(("0.1030", NOW), id="A-L3-6 higher"),
        pytest.param(("0.0970", NOW), id="lower"),
        pytest.param(("0.1000", NOW - 25 * 3600 - 1), id="too old"),
        pytest.param(None, id="no answer"),
    ],
)
def test_xlm_is_refused_without_a_second_price_that_agrees(feeds, second):  # A-L3-6
    feeds.reflector["XLM"] = ("0.1000", NOW)
    feeds.redstone = second
    with pytest.raises(PriceUnavailable):
        rates_from(feeds).get("XLM")


@pytest.mark.parametrize("decimals", [7, 18])
def test_the_number_of_decimals_comes_from_the_feed(feeds, decimals):  # A-L3-8
    feeds.decimals = decimals
    assert rates_from(feeds).get("EURC").asset_usd == Decimal("1.16")


def test_a_feed_that_is_not_in_dollars_is_refused_at_the_start(feeds):
    feeds.base = "EUR"
    with pytest.raises(SystemExit, match="not in US dollars"):
        rates_from(feeds)
