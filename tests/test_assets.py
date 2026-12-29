"""Layer 3 through HTTP: paying in EURC or XLM, and what a price that is missing changes."""

import dataclasses
import time
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Keypair

from gateway.main import build_app, build_rates
from gateway.patient_client import PatientClient
from gateway.payments.allowance import AllowancePayment
from gateway.rates import OracleRates
from tests.conftest import ASSET
from tests.fake_rpc import (
    CONTRACTS,
    GATEWAY_KEY,
    NOW,
    PASSPHRASE,
    RECEIVER,
    TOKEN,
    FakeFeeds,
    FakeRpc,
    RpcWithFeeds,
)

PUBLISHED = "2026-12-28T22:02:42Z"  # NOW - 200
ONE_XLM = 10_000_000
# Circle's and Stellar's own contracts, see ARCHITECTURE.md 6.1.
EURC_CONTRACT = "CCUUDM434BMZMYWYDITHFXHDMIVTGGD6T2I5UKNX5BSLXLW7HVR4MCGZ"
XLM_CONTRACT = "CDLZFC3SYJYDZT7K67VZ75HPJVIEUVNIXF47ZG2FB2RMQQVU2HHGCYSC"


@pytest.fixture
def feeds(gateway, monkeypatch):
    """Give the test gateway live prices: XLM at 0.1158 dollars and EURC at 1.16."""
    monkeypatch.setattr(time, "time", lambda: NOW)
    feeds = FakeFeeds()
    gateway.payment.cap = ONE_XLM  # an answer in XLM needs more than 0.1
    gateway.rates = OracleRates(feeds, feeds, PASSPHRASE, 900, Decimal("0.118"))
    gateway.start()
    return feeds


def make_stale(feeds):
    for symbol, (usd, _) in feeds.reflector.items():
        feeds.reflector[symbol] = (usd, NOW - 901)


def error_of(reply):
    return reply.status_code, reply.json()["error"]["code"]


@pytest.mark.parametrize(
    ("asset", "asset_usd", "ai_cost", "fee"),
    [
        ("XLM", "0.1158", "0.0017272", "0.0023039"),  # A-L3-1
        ("EURC", "1.16", "0.0001725", "0.0002300"),  # A-L3-2
    ],
)
def test_an_answer_is_paid_in_the_asset_that_was_named(
    gateway, feeds, wallet, token, asset, asset_usd, ai_cost, fee
):
    assert gateway.ask(token, asset=asset).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    [row] = gateway.usage(token)["records"]
    assert (row["asset"], row["ai_cost"], row["network_fee"]) == (asset, ai_cost, fee)
    assert Decimal(row["asset_usd"]) == Decimal(asset_usd)
    assert Decimal(row["xlm_usd"]) == Decimal("0.1158")
    assert row["rate_time"] == PUBLISHED


def test_a_dollar_is_paid_at_the_fixed_xlm_price_also_with_live_prices(  # FR-18c
    gateway, feeds, wallet, token
):
    feeds.reflector["XLM"] = ("0.5790", NOW - 200)  # H-13: must not reach a dollar payment
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    [row] = gateway.usage(token)["records"]
    assert (row["asset"], row["ai_cost"], row["network_fee"]) == ("DUSD", "0.0002000", "0.0002719")
    assert (row["asset_usd"], row["xlm_usd"], row["rate_time"]) == ("1", "0.118", None)


def test_without_the_header_an_answer_is_paid_in_dollars(gateway, wallet, token):
    assert gateway.ask(token).status_code == 200
    assert gateway.wait_for_state(wallet, "paid").asset == ASSET
    row = gateway.usage(token)["records"][0]
    assert (row["asset_usd"], row["xlm_usd"], row["rate_time"]) == ("1", "0.118", None)


@pytest.mark.parametrize("asset", ["BTC", "xlm", "DUSD, XLM"])
def test_an_unknown_asset_is_refused(gateway, token, asset):  # FR-19f
    reply = gateway.ask(token, asset=asset)
    assert error_of(reply) == (400, "invalid_request")
    assert reply.json()["error"]["message"] == "The asset must be one of: DUSD, EURC, XLM."
    assert gateway.usage(token, asset)["error"]["code"] == "invalid_request"
    assert gateway.provider.calls == 0


@pytest.mark.parametrize(
    ("asset", "highest_cost"),
    [
        # 580 tokens in and 512 out cost $0.000314, and 0.1 XLM for the network. Then 5% more.
        ("XLM", 1_078_472),  # 27,116 + 1,000,000 = 1,027,116
        ("EURC", 107_662),  # 2,707 + 99,828 = 102,535
        ("DUSD", 121_140),  # 3,140 + 118,000 at the fixed price, and nothing more
    ],
)
def test_the_highest_cost_has_5_percent_more_except_in_dollars(  # A-L3-7
    gateway, feeds, token, asset, highest_cost
):
    gateway.payment.balance = highest_cost
    gateway.payment.cap = highest_cost - 1
    reply = gateway.ask(token, "x" * 500, asset=asset)
    assert error_of(reply) == (402, "insufficient_permission")
    message = reply.json()["error"]["message"]
    assert f"could cost up to {Decimal(highest_cost) / ONE_XLM:.7f} {asset}" in message
    assert ("with 5% added" in message) == (asset != "DUSD")
    gateway.payment.cap = highest_cost
    assert gateway.ask(token, "x" * 500, asset=asset).status_code == 200


@pytest.mark.parametrize("asset", ["EURC", "XLM"])
@pytest.mark.parametrize(
    "price",
    [
        pytest.param(("0.1158", NOW - 901), id="too old"),
        pytest.param(("0.1158", NOW + 61), id="from the future"),
        pytest.param(None, id="missing"),
    ],
)
def test_without_a_good_price_only_dollars_are_taken(  # A-L3-3, FR-20a
    gateway, feeds, wallet, token, asset, price
):
    del feeds.reflector["XLM"]
    if price:
        feeds.reflector["XLM"] = price
    reply = gateway.ask(token, asset=asset)
    assert error_of(reply) == (503, "price_unavailable")
    assert reply.json()["error"]["message"].endswith("or pay in DUSD.")
    assert gateway.provider.calls == 0
    assert gateway.ask(token).status_code == 200
    paid = gateway.wait_for_state(wallet, "paid")
    assert (paid.asset, paid.xlm_usd, paid.rate_time) == ("DUSD", "0.118", None)


def test_a_price_that_is_stale_at_the_charge_is_replaced_by_the_earlier_one(  # A-L3-4
    gateway, feeds, wallet, token
):
    gateway.provider.before_answer = lambda: make_stale(feeds)
    assert gateway.ask(token, asset="XLM").status_code == 200
    paid = gateway.wait_for_state(wallet, "paid")
    assert (paid.asset_usd, paid.rate_time, paid.total_units) == ("0.1158", NOW - 200, 40_311)


# The answer costs 0.0002 dollars and the fee is 23,039 stroops. Accepted at XLM 0.1158 and EURC
# 1.16, which is 17,272 + 23,039 = 40,311 units of XLM, or 1,725 + 2,300 = 4,025 of EURC.
# "4.9%" and "5.1%": the higher of the two prices is that much above the lower one.
@pytest.mark.parametrize(
    ("asset", "xlm", "eurc", "used", "total"),
    [
        pytest.param("XLM", "0.1214742", "1.16", "new", 16_465 + 23_039, id="XLM 4.9% up"),
        pytest.param("XLM", "0.1217058", "1.16", "saved", 40_311, id="XLM 5.1% up"),
        pytest.param("XLM", "0.11039", "1.16", "new", 18_118 + 23_039, id="XLM 4.9% down"),
        pytest.param("XLM", "0.11018", "1.16", "saved", 40_311, id="XLM 5.1% down"),
        # 4.9% of the saved price is more: the answer would cost 5.15% more than was accepted.
        pytest.param("XLM", "0.1101258", "1.16", "saved", 40_311, id="XLM 4.9% of the saved"),
        pytest.param("EURC", "0.1158", "1.21684", "new", 1_644 + 2_193, id="EURC 4.9% up"),
        pytest.param("EURC", "0.1158", "1.21916", "saved", 4_025, id="EURC 5.1% up"),
        pytest.param("EURC", "0.1158", "1.10582", "new", 1_809 + 2_413, id="EURC 4.9% down"),
        pytest.param("EURC", "0.1158", "1.1037", "saved", 4_025, id="EURC 5.1% down"),
        pytest.param("EURC", "0.1214742", "1.16", "new", 1_725 + 2_413, id="EURC, XLM 4.9% up"),
        pytest.param("EURC", "0.1217058", "1.16", "saved", 4_025, id="EURC, XLM 5.1% up"),
        pytest.param("EURC", "0.11018", "1.16", "saved", 4_025, id="EURC, XLM 5.1% down"),
    ],
)
def test_the_charge_uses_a_new_price_only_within_5_percent(  # FR-20
    gateway, feeds, wallet, token, asset, xlm, eurc, used, total
):
    def prices_move():
        feeds.reflector["XLM"] = feeds.redstone = (xlm, NOW)
        feeds.reflector["EURC"] = (eurc, NOW)

    gateway.provider.before_answer = prices_move
    gateway.ask(token, asset=asset)
    paid = gateway.wait_for_state(wallet, "paid")
    assert gateway.payment.payments == {paid.tx_hash: total}
    new = (xlm, eurc if asset == "EURC" else xlm, NOW)
    saved = ("0.1158", "1.16" if asset == "EURC" else "0.1158", NOW - 200)
    assert (paid.xlm_usd, paid.asset_usd, paid.rate_time) == (new if used == "new" else saved)


def owe_xlm(gateway, wallet, token):
    """Get an answer in XLM that is not paid."""
    gateway.payment.fails_on_chain = True
    assert gateway.ask(token, asset="XLM").status_code == 200
    gateway.wait_for_state(wallet, "unpaid")


def test_a_debt_in_xlm_does_not_need_a_price_to_ask_in_dollars(gateway, feeds, wallet, token):
    owe_xlm(gateway, wallet, token)
    make_stale(feeds)
    reply = gateway.ask(token)
    assert error_of(reply) == (402, "unpaid_balance")
    assert (
        "0.0017272 XLM plus a network fee of up to 0.1000000 XLM."
        in reply.json()["error"]["message"]
    )

    gateway.payment.fails_on_chain = False
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    answers = [(record.asset, record.total_units) for record in gateway.records(wallet)]
    assert answers == [("DUSD", 2_000 + 2_719), ("XLM", 40_311)]


def test_a_debt_in_xlm_survives_a_restart_without_prices(gateway, feeds, wallet, token):
    owe_xlm(gateway, wallet, token)
    gateway.payment.fails_on_chain = False
    feeds.reachable = False
    gateway.start()
    gateway.chat.recover()
    [paid] = gateway.records(wallet)
    assert (paid.state, paid.total_units, paid.rate_time) == ("paid", 40_311, NOW - 200)


def test_a_new_price_table_does_not_change_an_old_debt(gateway, feeds, wallet, token):
    owe_xlm(gateway, wallet, token)
    gateway.payment.fails_on_chain = False
    feeds.reflector["XLM"] = feeds.redstone = ("0.1000", NOW)
    gateway.billing.prices = dataclasses.replace(gateway.billing.prices, version="new", models={})
    gateway.chat.recover()
    [paid] = gateway.records(wallet)
    assert (paid.state, paid.total_units) == ("paid", 40_311)


def test_usage_shows_one_asset_and_the_answers_in_all(gateway, feeds, wallet, token):
    owe_xlm(gateway, wallet, token)
    in_xlm, in_dollars = gateway.usage(token, "XLM"), gateway.usage(token)
    assert (in_xlm["asset"], in_xlm["unpaid"]) == ("XLM", "0.0040311")
    assert (in_dollars["asset"], in_dollars["unpaid"]) == ("DUSD", None)
    assert in_xlm["records"] == in_dollars["records"]


def test_a_fee_credit_stays_in_its_asset(gateway, feeds, wallet, token):
    gateway.ask(token, asset="XLM")
    gateway.wait_for_state(wallet, "paid")
    user = wallet.public_key
    assert gateway.store.fee_credit(user, "XLM") == 23_039 - 21_000
    assert gateway.store.fee_credit(user, "DUSD") == gateway.store.fee_credit(user, "EURC") == 0


# XLM that an account must keep


@pytest.fixture
def rpc():
    return FakeRpc()


@pytest.fixture
def payment(rpc):
    return AllowancePayment(rpc, PASSPHRASE, GATEWAY_KEY, RECEIVER, {"XLM": TOKEN})


@pytest.mark.parametrize(
    ("account", "kept"),
    [
        pytest.param({}, 10_000_000, id="a new account"),
        pytest.param({"subentries": 3}, 25_000_000, id="three trustlines"),
        pytest.param(
            {"subentries": 3, "sponsoring": 4, "sponsored": 1, "in_offers": 7},
            40_000_007,
            id="reserves of others, and an open offer",
        ),
        pytest.param({"subentries": 1000}, 50_000_000, id="more than it holds"),
    ],
)
def test_xlm_that_the_account_must_keep_is_not_counted(payment, rpc, wallet, account, kept):
    rpc.account = account
    status = payment.status(wallet.public_key, "XLM")
    assert (status.balance, status.cap_remaining) == (50_000_000 - kept, 1_000_000)


def test_a_wallet_that_does_not_exist_holds_no_xlm(payment, rpc, wallet):
    rpc.account = None
    assert payment.status(wallet.public_key, "XLM").balance == 0


def test_locked_xlm_does_not_pay_for_an_answer(gateway, feeds, payment, rpc, wallet, token):
    """FR-19e"""
    rpc.balance, rpc.allowance = 10_000_000 + 1_000_000, 5 * ONE_XLM
    gateway.payment = payment
    gateway.start()
    reply = gateway.ask(token, asset="XLM")
    assert error_of(reply) == (402, "insufficient_balance")
    assert "holds 0.1000000 and" in reply.json()["error"]["message"]
    assert gateway.usage(token, "XLM")["balance"] == "0.1000000"
    assert gateway.provider.calls == 0


# What main.py builds from the settings


@pytest.fixture
def start(monkeypatch, tmp_path, gateway):
    """Start the real gateway on a stand-in for Stellar. gateway.http talks to it."""
    monkeypatch.setattr(time, "time", lambda: NOW)

    def start(stellar, **changes):
        monkeypatch.setattr("gateway.main.SorobanServer", lambda *args: stellar)
        settings = dataclasses.replace(
            CONTRACTS,
            gateway_secret=GATEWAY_KEY.secret,
            demo_issuer_secret=Keypair.random().secret,
            receiver_address=RECEIVER,
            **changes,
        )
        gateway.http = TestClient(build_app(settings, stellar, tmp_path))
        return gateway.http.get("/config").json()["assets"]

    return start


def test_the_log_says_why_a_price_was_refused(gateway, feeds, wallet, token, caplog):
    feeds.reflector["XLM"] = ("0.1158", NOW - 901)
    question = "Where did I leave my keys?"
    assert error_of(gateway.ask(token, question, asset="XLM")) == (503, "price_unavailable")
    assert "No price to charge with: a price of 0.1158 dollars, 901 seconds old" in caplog.text
    assert question not in caplog.text


def test_the_dollar_comes_first_and_xlm_has_no_issuer(start):
    dollar, eurc, xlm = start(RpcWithFeeds())
    assert dollar["code"] == "DUSD"
    assert (eurc["code"], eurc["contract"]) == ("EURC", EURC_CONTRACT)
    assert xlm == {"code": "XLM", "contract": XLM_CONTRACT, "issuer": None}


def test_the_maximum_age_comes_from_the_settings(gateway, start, wallet):  # FR-20a
    start(RpcWithFeeds(), price_max_age_seconds=199)
    token = gateway.sign_in(wallet)
    assert error_of(gateway.ask(token, asset="XLM")) == (503, "price_unavailable")
    start(RpcWithFeeds(), price_max_age_seconds=200)
    assert gateway.ask(token, asset="XLM").status_code != 503


def test_a_slow_answer_about_a_price_does_not_keep_the_user_waiting(monkeypatch):
    """With the other settings for Stellar a request in XLM could wait 15 seconds and more."""
    clients = []
    monkeypatch.setattr("gateway.main.SorobanServer", lambda url, client: clients.append(client))
    build_rates(CONTRACTS, RpcWithFeeds(), Decimal("0.118"))
    [client] = clients
    assert (client.post_timeout, client.num_retries) == (2, 0)
    assert not isinstance(client, PatientClient)


def refusal_in(gateway, wallet, asset):
    reply = gateway.ask(gateway.sign_in(wallet), asset=asset)
    assert error_of(reply) == (400, "invalid_request")
    return reply.json()["error"]["message"]


def test_with_a_smart_account_only_the_dollar_is_taken(gateway, start, wallet):
    assert [asset["code"] for asset in start(RpcWithFeeds(), payment_method="smart_account")] == [
        "DUSD"
    ]
    message = refusal_in(gateway, wallet, "EURC")
    assert message == (
        "The asset must be one of: DUSD. With a smart account, only the dollar can be used."
    )


@pytest.mark.parametrize("problem", [{"reachable": False}, {"base": "EUR"}])
def test_without_a_price_feed_the_gateway_starts_with_dollars(
    gateway, start, wallet, caplog, problem
):
    stellar = RpcWithFeeds()
    vars(stellar.feeds).update(problem)
    assert [asset["code"] for asset in start(stellar)] == ["DUSD"]
    assert "Only dollars can be paid until the next start." in caplog.text
    assert "no prices for other assets" in refusal_in(gateway, wallet, "XLM")
    assert gateway.ask(gateway.sign_in(wallet)).status_code == 200
    assert gateway.wait_for_state(wallet, "paid").xlm_usd == "0.118"


def test_a_debt_in_xlm_is_collected_by_a_gateway_that_takes_only_dollars(gateway, start, wallet):
    stellar = RpcWithFeeds()
    start(stellar)
    token = gateway.sign_in(wallet)
    stellar.fails_on_ledger = True
    assert gateway.ask(token, asset="XLM").status_code == 200
    owed = gateway.wait_for_state(wallet, "unpaid")

    stellar.fails_on_ledger, stellar.feeds.reachable = False, False
    start(stellar)
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    assert [record.asset for record in gateway.records(wallet)] == ["DUSD", "XLM"]
    assert stellar.pulls[0][-1] == owed.total_units


def test_a_refusal_for_an_account_without_eurc_names_the_trustline(gateway, feeds, token):
    gateway.payment.balance = 0
    for asset in ("EURC", "XLM", "DUSD"):
        reply = gateway.ask(token, asset=asset)
        assert error_of(reply) == (402, "insufficient_balance")
        message = reply.json()["error"]["message"]
        assert ("which first needs a trustline for EURC if it has none" in message) == (
            asset == "EURC"
        )
