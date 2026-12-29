"""A-L3: prices from Stellar."""

import time
from decimal import Decimal

import pytest

from gateway.rates import FixedRates, OracleRates, PriceUnavailable, Rate
from tests.fake_rpc import NOW, PASSPHRASE, FakeFeeds

FIXED_XLM = Decimal("0.118")
ONE_DOLLAR = Decimal(1)


@pytest.fixture
def feeds(monkeypatch):
    monkeypatch.setattr(time, "time", lambda: NOW)
    return FakeFeeds()


def rates_from(feeds: FakeFeeds) -> OracleRates:
    return OracleRates(feeds, feeds, PASSPHRASE, 900, FIXED_XLM)


def test_each_asset_has_its_own_price(feeds):
    feeds.reflector["EURC"] = ("1.16", NOW - 500)
    rates = rates_from(feeds)
    xlm, eurc = Decimal("0.1158"), Decimal("1.16")
    assert rates.get("XLM") == Rate(xlm, xlm, NOW - 200)
    assert rates.get("EURC") == Rate(eurc, xlm, NOW - 500)  # the older of the two prices
    assert rates.get("USDC") == rates.get("DUSD") == Rate(ONE_DOLLAR, FIXED_XLM, None)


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


def test_dollars_use_the_fixed_xlm_price_and_ask_no_feed(feeds, monkeypatch):  # FR-18c, FR-20
    rates = rates_from(feeds)
    monkeypatch.setattr(feeds, "simulate_transaction", None)  # asking would fail
    assert rates.get("USDC") == rates.get("DUSD") == Rate(ONE_DOLLAR, FIXED_XLM, None)


def test_one_wrong_xlm_price_changes_no_payment(feeds):  # H-13
    feeds.reflector["XLM"] = ("0.5790", NOW - 200)  # five times RedStone's 0.1158
    rates = rates_from(feeds)
    for asset in ("XLM", "EURC"):
        with pytest.raises(PriceUnavailable, match="0.579 at Reflector and 0.1158 at RedStone"):
            rates.get(asset)
    assert rates.get("DUSD") == Rate(ONE_DOLLAR, FIXED_XLM, None)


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


@pytest.mark.parametrize("asset", ["XLM", "EURC"])  # EURC needs the XLM price for its fee
@pytest.mark.parametrize(
    "second",
    [
        pytest.param(("0.1030", NOW), id="A-L3-6 higher"),
        pytest.param(("0.0970", NOW), id="lower"),
        pytest.param(("0.1000", NOW - 25 * 3600 - 1), id="too old"),
        pytest.param(None, id="no answer"),
    ],
)
def test_xlm_is_refused_without_a_second_price_that_agrees(feeds, asset, second):  # A-L3-6
    feeds.reflector["XLM"] = ("0.1000", NOW)
    feeds.redstone = second
    with pytest.raises(PriceUnavailable):
        rates_from(feeds).get(asset)


@pytest.mark.parametrize("decimals", [7, 18])
def test_the_number_of_decimals_comes_from_the_feed(feeds, decimals):  # A-L3-8
    feeds.decimals = decimals
    assert rates_from(feeds).get("EURC").asset_usd == Decimal("1.16")


def test_a_feed_that_is_not_in_dollars_is_refused_at_the_start(feeds):
    feeds.base = "EUR"
    with pytest.raises(PriceUnavailable, match="not in US dollars"):
        rates_from(feeds)


def test_only_the_start_waits_for_a_busy_server(feeds):
    """Afterwards a user waits for each price, so the server without retries is asked."""
    patient, quick = FakeFeeds(), FakeFeeds()
    rates = OracleRates(patient, quick, PASSPHRASE, 900, FIXED_XLM)
    patient.reachable = False
    assert rates.get("XLM").published_at == NOW - 200


@pytest.mark.parametrize("asset", ["XLM", "EURC"])
def test_the_fixed_rates_never_call_another_asset_a_dollar(asset):
    with pytest.raises(PriceUnavailable):
        FixedRates(FIXED_XLM).get(asset)
