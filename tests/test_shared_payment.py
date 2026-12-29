"""ANSWERS_PER_PAYMENT above 1: one payment for several answers of a wallet in one asset.

The answer of the fake provider costs 2,000 units of DUSD, and the fee of a payment 2,719.
"""

import dataclasses
import threading
import time
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Keypair, TransactionEnvelope

from gateway.auth import Auth
from gateway.chat import ChatService
from gateway.main import build_app, create_app
from gateway.payments.fake import SimulatedCrash
from gateway.rates import OracleRates
from gateway.settings import load_settings
from tests.conftest import ASSET, ASSETS, Gateway
from tests.fake_rpc import (
    ACCOUNT,
    CONTRACTS,
    NOW,
    PASSPHRASE,
    RECEIVER,
    FakeFeeds,
    FakeRpc,
    SmartAccountRpc,
    read_call,
)
from tests.test_smart_account import link, name_rule, start_layer_2

AI_COST = 2_000
FEE = 2_719
WORST_CASE_500_BYTES = 121_140
FEE_CREDIT = 240  # 23,039 - 21,000 stroops at 0.118 dollars, rounded down
XLM_AI_COST = 17_272  # at 0.1158 dollars
XLM_FEE = 23_039


class SharedGateway(Gateway):
    """The test gateway, with a payment for every three answers."""

    answers_per_payment = 3

    def start(self):
        super().start()
        self.chat = ChatService(
            self.billing, self.store, {"demo": self.provider}, self.answers_per_payment, 60
        )
        app = create_app(
            auth=Auth(self.store),
            chat=self.chat,
            payment=self.payment,
            store=self.store,
            assets=ASSETS,
            public_config={"payment_method": "allowance"},
            linking=self.linking,
        )
        self.http = TestClient(app, raise_server_exceptions=False)

    def start_with(self, answers_per_payment: int):
        self.answers_per_payment = answers_per_payment
        self.start()

    def wait_for_payment(self, key: Keypair):
        """A payment runs in the background and holds the wallet's lock until it has ended."""
        lock = self.chat._wallet_lock(key.public_key)
        assert lock.acquire(timeout=5)
        lock.release()

    def ask_times(self, token: str, times: int, **fields):
        for _ in range(times):
            assert self.ask(token, **fields).status_code == 200

    def oldest_first(self, key: Keypair):
        return self.records(key)[::-1]


@pytest.fixture
def gateway(tmp_path, monkeypatch):
    monkeypatch.setattr("gateway.chat.WAIT_FOR_LAST_CHARGE_SECONDS", 0.2)
    return SharedGateway(tmp_path / "gateway.db")


@pytest.fixture
def feeds(gateway, monkeypatch):
    """Live prices as in test_assets.py: XLM at 0.1158 dollars."""
    monkeypatch.setattr(time, "time", lambda: NOW)
    feeds = FakeFeeds()
    gateway.payment.cap = 10_000_000
    gateway.rates = OracleRates(feeds, feeds, PASSPHRASE, 900, Decimal("0.118"))
    gateway.start()
    return feeds


def error_of(reply):
    return reply.status_code, reply.json()["error"]["code"]


def message_of(reply) -> str:
    return reply.json()["error"]["message"]


def crash_quietly(monkeypatch):
    monkeypatch.setattr(threading, "excepthook", lambda details: None)


def paid_together(gateway, wallet) -> dict[str, list]:
    """The records of each payment, and a check that their totals are what Stellar moved."""
    groups: dict[str, list] = {}
    for record in gateway.oldest_first(wallet):
        assert record.state == "paid"
        groups.setdefault(record.tx_hash, []).append(record)
    for tx_hash, group in groups.items():
        assert sum(each.total_units for each in group) == gateway.payment.payments[tx_hash]
    assert len(groups) == len(gateway.payment.payments)
    return groups


# One payment for three answers


def test_three_answers_are_paid_by_one_payment(gateway, wallet, token):
    gateway.ask_times(token, 2)
    gateway.wait_for_payment(wallet)
    assert [each.state for each in gateway.records(wallet)] == ["answered", "answered"]
    assert gateway.payment.payments == {}
    shown = gateway.usage(token)
    assert (shown["waiting"], shown["unpaid"]) == ("0.0004000", None)
    assert [each["state"] for each in shown["records"]] == ["answered", "answered"]

    gateway.ask_times(token, 1)
    gateway.wait_for_payment(wallet)
    first, second, newest = gateway.oldest_first(wallet)
    assert gateway.payment.payments == {newest.tx_hash: 3 * AI_COST + FEE}
    assert first.tx_hash == second.tx_hash == newest.tx_hash
    for record in (first, second):
        assert (record.state, record.ai_cost_units, record.total_units) == (
            "paid",
            AI_COST,
            AI_COST,
        )
        assert (record.fee_units, record.fee_credit_units, record.fee_actual_stroops) == (0, 0, 0)
    assert (newest.state, newest.ai_cost_units, newest.fee_units) == ("paid", AI_COST, FEE)
    assert (newest.total_units, newest.fee_actual_stroops) == (AI_COST + FEE, 21_000)
    assert gateway.usage(token)["waiting"] is None


def test_the_log_has_one_line_for_a_payment_with_its_answers(gateway, wallet, token, caplog):
    caplog.set_level("INFO", logger="gateway")
    gateway.ask_times(token, 3)
    gateway.wait_for_payment(wallet)
    tx_hash = gateway.records(wallet)[0].tx_hash
    assert caplog.messages.count(f"answers=3 state=paid tx={tx_hash}") == 1


def test_the_fee_credit_is_counted_once_for_each_payment(gateway, wallet, token):
    gateway.ask_times(token, 3)
    gateway.wait_for_payment(wallet)
    assert gateway.store.fee_credit(wallet.public_key, ASSET) == FEE_CREDIT

    gateway.ask_times(token, 3)
    gateway.wait_for_payment(wallet)
    newest = gateway.records(wallet)[0]
    assert (newest.fee_credit_units, newest.fee_units) == (FEE_CREDIT, FEE - FEE_CREDIT)
    assert gateway.payment.payments[newest.tx_hash] == 3 * AI_COST + FEE - FEE_CREDIT
    assert gateway.store.fee_credit(wallet.public_key, ASSET) == FEE_CREDIT
    assert len(paid_together(gateway, wallet)) == 2


def test_two_assets_wait_at_once_and_each_has_its_own_payment(gateway, feeds, wallet, token):
    gateway.ask_times(token, 2)
    gateway.ask_times(token, 2, asset="XLM")
    assert gateway.payment.payments == {}
    assert gateway.usage(token)["waiting"] == "0.0004000"
    assert gateway.usage(token, "XLM")["waiting"] == "0.0034544"

    gateway.ask_times(token, 1)
    gateway.wait_for_payment(wallet)
    assert list(gateway.payment.payments.values()) == [3 * AI_COST + FEE]
    assert gateway.usage(token)["waiting"] is None
    assert gateway.usage(token, "XLM")["waiting"] == "0.0034544"

    gateway.ask_times(token, 1, asset="XLM")
    gateway.wait_for_payment(wallet)
    assert list(gateway.payment.payments.values())[1] == 3 * XLM_AI_COST + XLM_FEE
    groups = paid_together(gateway, wallet)
    assert [{each.asset for each in group} for group in groups.values()] == [{ASSET}, {"XLM"}]


def test_five_requests_at_once_are_each_paid_once(gateway, wallet, token):
    replies = []
    threads = [
        threading.Thread(target=lambda: replies.append(gateway.ask(token))) for _ in range(5)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    answered = [reply.json()["id"] for reply in replies if reply.status_code == 200]
    refused = [error_of(reply) for reply in replies if reply.status_code != 200]
    assert answered and refused == [(429, "previous_charge_pending")] * len(refused)

    gateway.chat.recover()  # pays what still waits
    assert sorted(answered) == sorted(each.id for each in gateway.records(wallet))
    groups = paid_together(gateway, wallet)
    assert all(len(group) <= 3 for group in groups.values())


# The timer


def test_answers_that_have_waited_long_enough_are_paid(gateway, wallet, token):
    gateway.ask_times(token, 2)
    gateway.chat.pay_what_waited()
    assert gateway.payment.payments == {}

    oldest = gateway.oldest_first(wallet)[0]
    gateway.store.update_record(oldest.id, created_at=int(time.time()) - 60)
    gateway.chat.pay_what_waited()
    assert list(gateway.payment.payments.values()) == [2 * AI_COST + FEE]
    assert len(paid_together(gateway, wallet)) == 1


def test_the_timer_does_not_try_a_failed_payment_again(gateway, wallet, token):
    gateway.payment.fails_on_chain = True
    gateway.ask_times(token, 2)
    for record in gateway.records(wallet):
        gateway.store.update_record(record.id, created_at=int(time.time()) - 60)
    gateway.chat.pay_what_waited()
    gateway.chat.pay_what_waited()
    assert len(gateway.payment.failed_on_chain) == 1


def test_the_timer_looks_again_and_again_until_it_is_stopped(gateway, wallet, token, monkeypatch):
    monkeypatch.setattr("gateway.chat.TIMER_SECONDS", 0.01)
    stop = threading.Event()
    timer = threading.Thread(target=gateway.chat.pay_on_time, args=(stop,))
    timer.start()
    gateway.ask_times(token, 1)
    time.sleep(0.1)
    assert gateway.payment.payments == {}
    record = gateway.records(wallet)[0]
    gateway.store.update_record(record.id, created_at=int(time.time()) - 60)
    assert gateway.wait_for_state(wallet, "paid").total_units == AI_COST + FEE
    stop.set()
    timer.join(5)
    assert not timer.is_alive()


@pytest.mark.parametrize(("answers", "timers"), [(1, 0), (3, 1)])
def test_the_timer_runs_while_the_server_runs_and_only_for_shared_payments(
    monkeypatch, tmp_path, answers, timers
):
    stops, started = [], threading.Event()

    def pay_on_time(chat, stop):
        stops.append(stop)
        started.set()

    monkeypatch.setattr("gateway.chat.ChatService.pay_on_time", pay_on_time)
    settings = dataclasses.replace(
        CONTRACTS,
        gateway_secret=Keypair.random().secret,
        demo_issuer_secret=Keypair.random().secret,
        answers_per_payment=answers,
    )
    with TestClient(build_app(settings, FakeRpc(), tmp_path)):
        assert started.wait(5 if timers else 0.2) == bool(timers)
        assert [stop.is_set() for stop in stops] == [False] * timers
    assert [stop.is_set() for stop in stops] == [True] * timers


# Cap and balance must cover what waits, too


def test_cap_and_balance_that_cover_what_waits_and_the_request_are_enough(gateway, wallet, token):
    gateway.start_with(5)
    gateway.ask_times(token, 2)
    gateway.payment.cap = gateway.payment.balance = 2 * AI_COST + WORST_CASE_500_BYTES
    assert gateway.ask(token, "x" * 500).status_code == 200
    gateway.wait_for_payment(wallet)
    assert gateway.payment.payments == {}
    assert gateway.usage(token)["waiting"] == "0.0006000"


@pytest.mark.parametrize(
    ("short", "code"), [("cap", "insufficient_permission"), ("balance", "insufficient_balance")]
)
def test_one_unit_less_pays_what_waits_first_and_refuses_then(gateway, wallet, token, short, code):
    gateway.start_with(5)
    gateway.ask_times(token, 2)
    setattr(gateway.payment, short, 2 * AI_COST + WORST_CASE_500_BYTES - 1)
    reply = gateway.ask(token, "x" * 500)
    assert error_of(reply) == (402, code)
    assert list(gateway.payment.payments.values()) == [2 * AI_COST + FEE]
    assert [each.state for each in gateway.records(wallet)] == ["paid", "paid"]
    # What is left after that payment, and the highest cost of this request alone.
    assert "0.0118420" in message_of(reply) and "up to 0.0121140 DUSD" in message_of(reply)
    assert gateway.provider.calls == 2


def test_what_waits_is_enough_again_after_it_was_paid(gateway, wallet, token):
    """The payment gives back the room that the answers took, when a fee credit pays its fee."""
    gateway.start_with(5)
    gateway.payment.fee_estimate = gateway.payment.fee_actual = 0
    gateway.ask_times(token, 2)
    gateway.payment.cap = 2 * AI_COST + 3_140 + 118_000 - 1

    def more_budget(user, amount, asset, on_signed, charge=gateway.payment.charge):
        result = charge(user, amount, asset, on_signed)
        gateway.payment.cap += 2 * AI_COST  # as when the user allows more at that moment
        return result

    gateway.payment.charge = more_budget
    assert gateway.ask(token, "x" * 500).status_code == 200
    assert list(gateway.payment.payments.values()) == [2 * AI_COST]


def test_answers_that_cannot_be_paid_are_named_with_their_sum(gateway, wallet, token):
    gateway.start_with(5)
    gateway.ask_times(token, 2)
    gateway.payment.cap = 2 * AI_COST - 1
    reply = gateway.ask(token)
    assert error_of(reply) == (402, "unpaid_balance")
    assert message_of(reply) == (
        "2 earlier answers wait to be paid: 0.0004000 DUSD plus a network fee of up to "
        "0.0118000 DUSD. Make sure your account holds enough, grant permission again, and "
        "repeat your request. They will be collected first."
    )
    assert [each.state for each in gateway.records(wallet)] == ["unpaid", "unpaid"]
    assert gateway.usage(token)["unpaid"] == "0.0004000"
    assert gateway.provider.calls == 2 and gateway.payment.payments == {}

    gateway.payment.cap = 1_000_000
    assert gateway.ask(token).status_code == 200
    states = [each.state for each in gateway.oldest_first(wallet)]
    assert states == ["paid", "paid", "answered"]
    assert list(gateway.payment.payments.values()) == [2 * AI_COST + FEE]


# A payment that fails


def test_a_failed_payment_leaves_all_its_answers_unpaid_and_is_collected_first(
    gateway, wallet, token
):
    gateway.payment.fails_on_chain = True
    gateway.ask_times(token, 3)
    gateway.wait_for_payment(wallet)
    failed = gateway.records(wallet)
    assert [each.state for each in failed] == ["unpaid"] * 3
    assert {each.error for each in failed} == {"failed_on_chain"}
    assert {each.tx_hash for each in failed} == gateway.payment.failed_on_chain
    assert gateway.usage(token)["unpaid"] == "0.0008719"

    reply = gateway.ask(token)
    assert error_of(reply) == (402, "unpaid_balance")
    assert "3 earlier answers wait to be paid: 0.0006000 DUSD plus" in message_of(reply)
    assert gateway.provider.calls == 3

    gateway.payment.fails_on_chain = False
    assert gateway.ask(token).status_code == 200
    *collected, newest = gateway.oldest_first(wallet)
    assert gateway.payment.payments == {collected[0].tx_hash: 3 * AI_COST + FEE}
    assert [each.state for each in collected] == ["paid"] * 3
    assert sum(each.total_units for each in collected) == 3 * AI_COST + FEE
    assert (newest.state, gateway.usage(token)["unpaid"]) == ("answered", None)


def test_a_payment_that_never_arrived_is_named_with_its_answers(gateway, wallet, token):
    gateway.payment.arrives = False
    gateway.ask_times(token, 3)
    gateway.wait_for_payment(wallet)
    assert error_of(gateway.ask(token)) == (429, "previous_charge_pending")
    gateway.payment.expired = True  # and the next try does not arrive either
    reply = gateway.ask(token)
    assert error_of(reply) == (402, "unpaid_balance")
    assert message_of(reply) == (
        "The payment for 3 earlier answers did not get through on Stellar: 0.0006000 DUSD plus "
        "a network fee of up to 0.0118000 DUSD. Repeat your request. They will be collected first."
    )
    assert gateway.payment.payments == {} and gateway.provider.calls == 3


def test_stellar_out_of_reach_keeps_the_answers_for_the_next_request(gateway, wallet, token):
    gateway.ask_times(token, 2)
    gateway.payment.reachable = False
    gateway.store.update_record(gateway.records(wallet)[0].id, created_at=0)
    gateway.chat.pay_what_waited()
    assert {each.error for each in gateway.records(wallet)} == {"stellar_unavailable"}
    gateway.payment.reachable = True
    assert gateway.ask(token).status_code == 200
    assert list(gateway.payment.payments.values()) == [2 * AI_COST + FEE]


# Crashes and restarts: each answer is paid exactly once


def test_answers_that_waited_when_the_gateway_stopped_are_paid_at_the_start(gateway, wallet, token):
    gateway.ask_times(token, 2)
    gateway.start()
    gateway.chat.recover()
    assert list(gateway.payment.payments.values()) == [2 * AI_COST + FEE]
    assert len(paid_together(gateway, wallet)) == 1


def test_crash_before_the_hash_is_saved(gateway, wallet, token, monkeypatch):
    crash_quietly(monkeypatch)

    def crash(ids, tx_hash, valid_until):
        raise SimulatedCrash

    monkeypatch.setattr(gateway.store, "mark_group_submitted", crash)
    gateway.ask_times(token, 3)
    gateway.wait_for_payment(wallet)
    assert [each.state for each in gateway.records(wallet)] == ["answered"] * 3
    assert gateway.payment.payments == {}

    gateway.start()
    gateway.chat.recover()
    assert list(gateway.payment.payments.values()) == [3 * AI_COST + FEE]
    assert len(paid_together(gateway, wallet)) == 1


def test_crash_after_the_hash_is_saved(gateway, wallet, token, monkeypatch):
    crash_quietly(monkeypatch)
    monkeypatch.setattr("gateway.chat.RECOVERY_SECONDS", 0)
    gateway.payment.crash_when = "before_send"
    gateway.ask_times(token, 3)
    gateway.wait_for_payment(wallet)
    sent = gateway.records(wallet)
    assert [each.state for each in sent] == ["submitted"] * 3
    assert len({each.tx_hash for each in sent}) == 1

    gateway.payment.crash_when = None
    gateway.start()
    gateway.chat.recover()
    assert gateway.records(wallet) == sent  # not known yet, so nothing is paid again
    assert gateway.payment.payments == {}
    assert error_of(gateway.ask(token)) == (429, "previous_charge_pending")

    gateway.payment.expired = True
    gateway.chat.recover()
    assert list(gateway.payment.payments.values()) == [3 * AI_COST + FEE]
    assert len(paid_together(gateway, wallet)) == 1


def test_crash_after_the_transfer(gateway, wallet, token, monkeypatch):
    crash_quietly(monkeypatch)
    gateway.payment.crash_when = "after_send"
    gateway.ask_times(token, 3)
    gateway.wait_for_payment(wallet)
    sent = gateway.records(wallet)
    assert [each.state for each in sent] == ["submitted"] * 3

    gateway.start()
    gateway.chat.recover()
    assert gateway.payment.payments == {sent[0].tx_hash: 3 * AI_COST + FEE}
    assert len(paid_together(gateway, wallet)) == 1
    assert gateway.store.fee_credit(wallet.public_key, ASSET) == FEE_CREDIT

    gateway.chat.recover()  # a second look changes nothing
    assert gateway.store.fee_credit(wallet.public_key, ASSET) == FEE_CREDIT
    assert len(gateway.payment.payments) == 1


def test_a_payment_that_was_sent_is_finished_by_a_gateway_with_one_answer_per_payment(
    gateway, wallet, token, monkeypatch
):
    """ANSWERS_PER_PAYMENT was set back to 1 between the crash and the start."""
    crash_quietly(monkeypatch)
    gateway.payment.crash_when = "after_send"
    gateway.ask_times(token, 3)
    gateway.wait_for_payment(wallet)
    gateway.start_with(1)
    gateway.chat.recover()
    assert [each.state for each in gateway.records(wallet)] == ["paid"] * 3
    assert len(gateway.payment.payments) == 1
    assert gateway.store.fee_credit(wallet.public_key, ASSET) == FEE_CREDIT
    # The real fee of the one payment is written once, on the newest answer.
    assert [each.fee_actual_stroops for each in gateway.oldest_first(wallet)] == [0, 0, 21_000]


# Layer 3


def test_each_answer_is_priced_again_by_its_own_saved_price(gateway, feeds, wallet, token):
    """XLM is 6% above the price of the first answer at the payment, and 4% above the second's."""
    gateway.start_with(2)
    gateway.ask_times(token, 1, asset="XLM")  # accepted at 0.1158
    feeds.reflector["XLM"] = feeds.redstone = ("0.11803", NOW)

    def price_moves():
        feeds.reflector["XLM"] = feeds.redstone = ("0.122748", NOW)

    gateway.provider.before_answer = price_moves
    gateway.ask_times(token, 1, asset="XLM")
    gateway.wait_for_payment(wallet)
    first, second = gateway.oldest_first(wallet)
    assert (first.xlm_usd, first.rate_time, first.total_units) == ("0.1158", NOW - 200, 17_272)
    assert (second.xlm_usd, second.rate_time, second.ai_cost_units) == ("0.122748", NOW, 16_294)
    assert (second.fee_units, second.total_units) == (XLM_FEE, 16_294 + XLM_FEE)
    assert gateway.payment.payments == {second.tx_hash: 17_272 + 16_294 + XLM_FEE}


def test_the_fee_is_converted_at_the_price_of_the_newest_answer(gateway, feeds, wallet, token):
    """In EURC, with the same prices of XLM: the first answer keeps its saved price."""
    gateway.start_with(2)
    gateway.ask_times(token, 1, asset="EURC")  # accepted at XLM 0.1158
    feeds.reflector["XLM"] = feeds.redstone = ("0.11803", NOW)

    def price_moves():
        feeds.reflector["XLM"] = feeds.redstone = ("0.122748", NOW)

    gateway.provider.before_answer = price_moves
    gateway.ask_times(token, 1, asset="EURC")
    gateway.wait_for_payment(wallet)
    first, second = gateway.oldest_first(wallet)
    assert (first.xlm_usd, first.fee_units, first.total_units) == ("0.1158", 0, 1_725)
    # 23,039 stroops at 0.122748 dollars are 2,438 units of EURC. At 0.1158 they would be 2,300.
    assert (second.xlm_usd, second.fee_units, second.total_units) == ("0.122748", 2_438, 4_163)
    assert gateway.payment.payments == {second.tx_hash: 1_725 + 4_163}


def test_what_waits_in_xlm_is_covered_with_5_percent_more(gateway, feeds, wallet, token):
    gateway.start_with(5)
    gateway.ask_times(token, 1, asset="XLM")
    highest_cost = 1_078_472  # of 500 bytes in XLM, as in test_assets.py
    gateway.payment.cap = highest_cost + 18_136 - 1  # 17,272 and 5%, rounded up
    assert error_of(gateway.ask(token, "x" * 500, asset="XLM")) == (402, "insufficient_permission")
    assert list(gateway.payment.payments.values()) == [XLM_AI_COST + XLM_FEE]  # paid first

    gateway.payment.cap = 10_000_000
    gateway.ask_times(token, 1, asset="XLM")
    gateway.payment.cap = highest_cost + 18_136
    assert gateway.ask(token, "x" * 500, asset="XLM").status_code == 200
    assert len(gateway.payment.payments) == 1


def test_what_waits_in_eurc_is_counted_answer_by_answer(gateway, feeds, wallet, token):
    """The payment rounds each answer up, so the cover must: 1,725 and 5% are 1,811.25 units."""
    gateway.start_with(5)
    gateway.ask_times(token, 2, asset="EURC")
    assert [each.ai_cost_units for each in gateway.records(wallet)] == [1_725, 1_725]
    assert gateway.billing.waiting_units(wallet.public_key, "EURC") == 2 * 1_812  # not 3,623


# Layer 2


def test_a_smart_account_pays_three_answers_with_one_payment(gateway, wallet):
    rpc = SmartAccountRpc()
    start_layer_2(gateway, rpc)
    token = gateway.sign_in(wallet)
    name_rule(gateway, rpc, token)
    assert link(gateway, token).status_code == 200

    gateway.ask_times(token, 2)
    assert rpc.sent == []
    gateway.ask_times(token, 1)
    gateway.wait_for_payment(wallet)
    paid = gateway.records(wallet)
    assert [(each.state, each.payer) for each in paid] == [("paid", ACCOUNT)] * 3
    assert len(rpc.sent) == 1 and len({each.tx_hash for each in paid}) == 1
    transfer = read_call(TransactionEnvelope.from_xdr(rpc.sent[0], PASSPHRASE))
    assert transfer == ("transfer", [ACCOUNT, RECEIVER, sum(each.total_units for each in paid)])


# Settings


@pytest.mark.parametrize(
    "line", ["ANSWERS_PER_PAYMENT=0", "ANSWERS_PER_PAYMENT=21", "PAY_AFTER_SECONDS=4"]
)
def test_settings_outside_their_range_are_refused(tmp_path, line):
    env = tmp_path / ".env"
    env.write_text(line + "\n")
    with pytest.raises(SystemExit, match=f"{line} in .env is not allowed"):
        load_settings(env)


def test_every_answer_has_its_own_payment_unless_the_settings_say_otherwise(tmp_path):
    settings = load_settings(tmp_path / "no such file")
    assert (settings.answers_per_payment, settings.pay_after_seconds) == (1, 60)
