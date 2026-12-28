"""After a restart: the payments that the last run left open."""

import dataclasses
import threading

import pytest
from stellar_sdk import Keypair

from gateway.main import build_app
from gateway.payments.base import PaymentRefused, PaymentUnavailable
from tests.fake_rpc import CONTRACTS, FakeRpc


@pytest.mark.parametrize(
    "error",
    [PaymentRefused("contract_error_9"), PaymentUnavailable(), RuntimeError("a bug")],
    ids=lambda error: type(error).__name__,
)
def test_a_wallet_that_cannot_pay_does_not_keep_the_others_from_paying(gateway, monkeypatch, error):
    monkeypatch.setattr(gateway.chat, "_charge", lambda record_id, lock: None)  # a crash
    wallets = [Keypair.random(), Keypair.random()]
    for wallet in wallets:
        assert gateway.ask(gateway.sign_in(wallet)).status_code == 200
    gateway.start()
    errors = [error]  # only for the wallet that comes first, whichever that is

    def estimate_fee(user, amount, asset):
        if errors:
            raise errors.pop()
        return 23_039

    monkeypatch.setattr(gateway.payment, "estimate_fee", estimate_fee)
    gateway.chat.recover()
    states = [gateway.records(wallet)[0].state for wallet in wallets]
    assert "paid" in states


def test_the_gateway_starts_before_they_are_finished(monkeypatch, tmp_path):
    """Finishing them can take two minutes for each wallet."""
    started, order = threading.Event(), []

    def slow_recovery(chat):
        started.wait(10)  # over at once, unless the start waits for this
        order.append("payments finished")

    monkeypatch.setattr("gateway.chat.ChatService.recover", slow_recovery)
    settings = dataclasses.replace(
        CONTRACTS,
        gateway_secret=Keypair.random().secret,
        demo_issuer_secret=Keypair.random().secret,
    )
    build_app(settings, FakeRpc(), tmp_path)
    order.append("gateway started")
    started.set()
    assert order[0] == "gateway started"
