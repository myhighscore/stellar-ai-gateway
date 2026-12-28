"""A-PRE, A-PAY and limits, through the HTTP interface with an in-memory payment."""

import threading
import time

import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Keypair

from gateway.payments.fake import SimulatedCrash
from gateway.providers.base import ProviderError

WORST_CASE_500_BYTES = 121_140


def error_of(reply):
    return reply.status_code, reply.json()["error"]["code"]


def crash_quietly(gateway, monkeypatch):
    """Let a simulated crash end the charging thread without printing a trace."""
    monkeypatch.setattr(threading, "excepthook", lambda details: None)


# The check before the model


def test_exactly_enough_is_allowed(gateway, wallet, token):  # A-PRE-1
    gateway.payment.balance = gateway.payment.cap = WORST_CASE_500_BYTES
    assert gateway.ask(token, "x" * 500).status_code == 200


def test_cap_one_unit_short(gateway, token):  # A-PRE-2
    gateway.payment.cap = WORST_CASE_500_BYTES - 1
    reply = gateway.ask(token, "x" * 500)
    assert error_of(reply) == (402, "insufficient_permission")
    message = reply.json()["error"]["message"]
    assert "0.0121139" in message and "0.0121140" in message
    assert gateway.provider.calls == 0


def test_balance_one_unit_short(gateway, token):  # A-PRE-3
    gateway.payment.cap = WORST_CASE_500_BYTES
    gateway.payment.balance = WORST_CASE_500_BYTES - 1
    assert error_of(gateway.ask(token, "x" * 500)) == (402, "insufficient_balance")
    assert gateway.provider.calls == 0


def test_stellar_unreachable(gateway, token):  # A-PRE-4
    gateway.payment.reachable = False
    assert error_of(gateway.ask(token)) == (503, "stellar_unavailable")
    assert gateway.provider.calls == 0


# Charging, failures and restarts


def test_normal_charge(gateway, wallet, token):  # A-PAY-1
    reply = gateway.ask(token)
    assert reply.json()["usage"] == {
        "prompt_tokens": 500,
        "completion_tokens": 300,
        "total_tokens": 800,
    }
    record = gateway.wait_for_state(wallet, "paid")
    assert reply.headers["X-Gateway-Request-Id"] == record.id
    assert gateway.payment.payments == {record.tx_hash: 4_719}


def test_crash_before_the_record_is_saved(gateway, wallet, token, monkeypatch):  # A-PAY-2
    def crash(*args):
        raise SimulatedCrash

    monkeypatch.setattr(gateway.billing, "record_answer", crash)
    with pytest.raises(SimulatedCrash):
        gateway.chat.complete(
            wallet.public_key,
            {"model": "demo-model", "messages": [{"role": "user", "content": "Hello"}]},
        )
    gateway.start()
    gateway.chat.recover()
    assert gateway.records(wallet) == [] and gateway.payment.payments == {}


def test_crash_after_saving_before_payment(gateway, wallet, token, monkeypatch):  # A-PAY-3
    monkeypatch.setattr(gateway.chat, "_charge", lambda record_id, lock: None)
    gateway.ask(token)
    assert gateway.records(wallet)[0].state == "answered"
    gateway.start()
    gateway.chat.recover()
    assert gateway.records(wallet)[0].state == "paid"
    assert len(gateway.payment.payments) == 1


def test_crash_after_the_hash_is_saved(gateway, wallet, token, monkeypatch):  # A-PAY-4
    crash_quietly(gateway, monkeypatch)
    monkeypatch.setattr("gateway.chat.RECOVERY_SECONDS", 0)
    gateway.payment.crash_when = "before_send"
    gateway.ask(token)
    first = gateway.wait_for_state(wallet, "submitted")

    gateway.payment.crash_when = None
    gateway.start()
    gateway.chat.recover()
    waiting = gateway.records(wallet)[0]
    assert (waiting.state, waiting.tx_hash) == ("submitted", first.tx_hash)
    assert gateway.payment.payments == {}

    gateway.payment.expired = True
    gateway.chat.recover()
    assert gateway.records(wallet)[0].state == "paid"
    assert len(gateway.payment.payments) == 1


def test_crash_after_sending(gateway, wallet, token, monkeypatch):  # A-PAY-5
    crash_quietly(gateway, monkeypatch)
    gateway.payment.crash_when = "after_send"
    gateway.ask(token)
    first = gateway.wait_for_state(wallet, "submitted")
    gateway.start()
    gateway.chat.recover()
    assert gateway.records(wallet)[0].state == "paid"
    assert list(gateway.payment.payments) == [first.tx_hash]


def test_sent_but_not_found_yet(gateway, wallet, token):  # A-PAY-6
    gateway.payment.arrives = False
    gateway.ask(token)
    gateway.wait_for_state(wallet, "submitted")
    reply = gateway.ask(token)
    assert error_of(reply) == (429, "previous_charge_pending")
    assert reply.headers["Retry-After"] == "5"
    assert gateway.provider.calls == 1


def test_sent_not_found_and_expired(gateway, wallet, token):  # A-PAY-7
    gateway.payment.arrives = False
    gateway.ask(token)
    gateway.wait_for_state(wallet, "submitted")
    gateway.payment.expired = gateway.payment.arrives = True
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    assert len(gateway.payment.payments) == 2  # one for each answer


def test_payment_failed_on_chain(gateway, wallet, token):  # A-PAY-8
    gateway.payment.fails_on_chain = True
    gateway.ask(token)
    assert gateway.wait_for_state(wallet, "unpaid").error == "failed_on_chain"
    gateway.payment.fails_on_chain = False
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    assert len(gateway.payment.payments) == 2


def test_cancel_during_the_answer_blocks_the_wallet(gateway, wallet, token):  # A-PAY-9, 10
    def cancel():
        gateway.payment.cap = 0

    gateway.provider.before_answer = cancel
    assert gateway.ask(token).status_code == 200
    record = gateway.wait_for_state(wallet, "unpaid")
    assert record.tx_hash is None  # nothing was sent, so there is no fee

    reply = gateway.ask(token)
    assert error_of(reply) == (402, "unpaid_balance")
    assert "0.0002000" in reply.json()["error"]["message"]
    assert gateway.provider.calls == 1
    # A new token for the same wallet changes nothing.
    assert error_of(gateway.ask(gateway.sign_in(wallet))) == (402, "unpaid_balance")

    gateway.provider.before_answer = lambda: None
    gateway.payment.cap = 1_000_000
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    assert [record.state for record in gateway.records(wallet)] == ["paid", "paid"]
    assert len(gateway.payment.payments) == 2


def test_two_requests_at_once_from_one_wallet(gateway, wallet, token, monkeypatch):  # A-PAY-11
    monkeypatch.setattr("gateway.chat.WAIT_FOR_LAST_CHARGE_SECONDS", 5)
    running = []
    most_at_once = []

    def slow_answer():
        running.append(1)
        most_at_once.append(len(running))
        time.sleep(0.05)
        running.pop()

    gateway.provider.before_answer = slow_answer
    threads = [threading.Thread(target=gateway.ask, args=(token,)) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    gateway.wait_for_state(wallet, "paid")
    assert max(most_at_once) == 1
    assert len(gateway.payment.payments) == 2


def test_the_app_disconnects_before_it_has_the_answer(gateway, wallet, token):  # A-PAY-13
    app = gateway.http.app

    async def app_without_a_reader(scope, receive, send):
        async def fail(message):
            raise OSError("the other side is gone")

        await app(scope, receive, fail)

    connected = gateway.http
    gateway.http = TestClient(app_without_a_reader, raise_server_exceptions=False)
    gateway.ask(token)
    owed = gateway.wait_for_state(wallet, "paid")
    assert gateway.payment.payments == {owed.tx_hash: owed.total_units}

    gateway.http = connected
    assert gateway.ask(token).status_code == 200  # the wallet is not blocked
    gateway.wait_for_state(wallet, "paid")
    assert len(gateway.payment.payments) == 2


def test_wallets_do_not_see_or_block_each_other(gateway, wallet, token):
    gateway.payment.fails_on_chain = True
    gateway.ask(token)
    gateway.wait_for_state(wallet, "unpaid")
    gateway.payment.fails_on_chain = False
    other = Keypair.random()
    assert gateway.ask(gateway.sign_in(other)).status_code == 200
    assert len(gateway.records(other)) == 1


def test_provider_failure_is_not_charged(gateway, wallet, token):  # A-PROV-4, A-PROV-5
    gateway.provider.error = ProviderError("secret provider detail")
    reply = gateway.ask(token)
    assert error_of(reply) == (502, "provider_error")
    assert "secret provider detail" not in reply.text
    assert gateway.records(wallet)[0].state == "failed"
    assert gateway.payment.payments == {}
    gateway.provider.error = None
    assert gateway.ask(token).status_code == 200  # the wallet is not blocked


# Limits and refusals


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"max_tokens": 0}, "invalid_request"),
        ({"max_tokens": 1025}, "invalid_request"),
        ({"max_tokens": True}, "invalid_request"),
        ({"messages": []}, "invalid_request"),
        ({"messages": [{"role": "user", "content": "x"}] * 51}, "invalid_request"),
        ({"messages": [{"role": "tool", "content": "x"}]}, "invalid_request"),
        ({"messages": [{"role": "user", "content": [{"type": "text"}]}]}, "invalid_request"),
        ({"model": "unknown"}, "model_not_found"),
        ({"model": ["demo-model"]}, "model_not_found"),
        ({"stream": True}, "unsupported_parameter"),
        ({"temperature": 0.5}, "unsupported_parameter"),
        ({"tools": []}, "unsupported_parameter"),
    ],
)
def test_bad_requests(gateway, token, fields, code):
    assert error_of(gateway.ask(token, **fields)) == (400, code)
    assert gateway.provider.calls == 0


@pytest.mark.parametrize("raw", ["", "not json", "[]", '{"model": "\\ud800"}'])
def test_bodies_that_are_not_usable_json(gateway, token, raw):
    headers = {"Authorization": f"Bearer {token}"}
    reply = gateway.http.post("/v1/chat/completions", content=raw, headers=headers)
    assert error_of(reply) == (400, "invalid_request")


def test_large_request(gateway, token):
    assert error_of(gateway.ask(token, "x" * 17_000)) == (413, "request_too_large")


def test_a_pasted_secret_key_is_refused(gateway, token, caplog):
    secret = Keypair.random().secret
    reply = gateway.ask(token, f"My key is {secret}, is it safe?")
    assert error_of(reply) == (400, "invalid_request")
    assert secret not in reply.text and secret not in caplog.text
    assert gateway.provider.calls == 0


def test_every_refusal_has_the_openai_shape(gateway, token):  # A-STR-4
    gateway.payment.cap = 0
    replies = [gateway.ask("sgw_wrong"), gateway.ask(token), gateway.http.get("/nowhere")]
    assert [reply.status_code for reply in replies] == [401, 402, 404]
    for reply in replies:
        assert set(reply.json()["error"]) == {"message", "type", "code"}


def test_smart_account_endpoints_do_not_exist_yet(gateway, token):  # A-STR-3
    headers = {"Authorization": f"Bearer {token}"}
    assert gateway.http.post("/v1/permission/code", headers=headers).status_code == 404
