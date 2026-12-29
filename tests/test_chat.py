"""A-PRE, A-PAY and limits, through the HTTP interface with an in-memory payment."""

import threading
import time

import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Keypair

from gateway.chat import MAX_WAITING
from gateway.main import contains_stellar_secret
from gateway.payments.base import ChargeResult, PaymentUnavailable
from gateway.providers.base import ProviderError
from tests.conftest import ASSET
from tests.fake_payment import VALID_UNTIL, SimulatedCrash

WORST_CASE_500_BYTES = 121_140
OWED = "0.0002000 DUSD plus a network fee of up to 0.0118000 DUSD."  # for one answer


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
    assert "0.0118000 is the network fee" in message  # a shorter answer does not lower it
    assert "Grant a higher cap." in message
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
            ASSET,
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


def test_a_payment_is_looked_up_with_the_expiry_it_was_signed_with(
    gateway, wallet, token, monkeypatch
):
    """An earlier one would call it expired while it can still arrive, and charge twice."""
    lookups = []

    def resolve(tx_hash, valid_until):
        lookups.append((tx_hash, valid_until))
        return ChargeResult("pending", tx_hash)

    monkeypatch.setattr(gateway.payment, "resolve", resolve)
    crash_quietly(gateway, monkeypatch)
    gateway.payment.crash_when = "after_send"
    gateway.ask(token)
    sent = gateway.wait_for_state(wallet, "submitted")
    gateway.billing.settle(sent.id)
    assert lookups == [(sent.tx_hash, VALID_UNTIL)]


def test_payment_failed_on_chain(gateway, wallet, token):  # A-PAY-8
    gateway.payment.fails_on_chain = True
    gateway.ask(token)
    assert gateway.wait_for_state(wallet, "unpaid").error == "failed_on_chain"
    gateway.payment.fails_on_chain = False
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    assert len(gateway.payment.payments) == 2


def test_usage_names_the_amount_that_is_still_unpaid(gateway, wallet, token):
    gateway.payment.fails_on_chain = True
    gateway.ask(token)
    gateway.wait_for_state(wallet, "unpaid")
    assert gateway.usage(token)["unpaid"] == "0.0004719"
    gateway.payment.fails_on_chain = False
    gateway.ask(token)  # the unpaid amount is collected first
    gateway.wait_for_state(wallet, "paid")
    assert gateway.usage(token)["unpaid"] is None


def test_stellar_away_after_the_answer_blocks_the_wallet(gateway, wallet, token, monkeypatch):
    def away(*args):
        raise PaymentUnavailable

    with monkeypatch.context() as stellar:
        stellar.setattr(gateway.payment, "estimate_fee", away)  # balance and cap can be read
        assert gateway.ask(token).status_code == 200
        assert gateway.wait_for_state(wallet, "unpaid").error == "stellar_unavailable"
        assert error_of(gateway.ask(token)) == (503, "stellar_unavailable")
        assert gateway.provider.calls == 1

    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    assert [record.state for record in gateway.records(wallet)] == ["paid", "paid"]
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
    assert OWED in reply.json()["error"]["message"]
    assert gateway.provider.calls == 1
    # A new token for the same wallet changes nothing.
    assert error_of(gateway.ask(gateway.sign_in(wallet))) == (402, "unpaid_balance")

    gateway.provider.before_answer = lambda: None
    gateway.payment.cap = 1_000_000
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    assert [record.state for record in gateway.records(wallet)] == ["paid", "paid"]
    assert len(gateway.payment.payments) == 2


def unpaid_message(gateway, wallet, token) -> str:
    """Ask for an answer that will not be paid. Then ask again and return the refusal."""
    gateway.ask(token)
    gateway.wait_for_state(wallet, "unpaid")
    reply = gateway.ask(token)
    assert error_of(reply) == (402, "unpaid_balance")
    return reply.json()["error"]["message"]


def test_the_same_debt_is_named_after_a_payment_that_failed(gateway, wallet, token):
    gateway.payment.fails_on_chain = True  # the record already has the fee of this try
    assert OWED in unpaid_message(gateway, wallet, token)


def test_a_payment_that_never_arrived_is_not_the_users_fault(gateway, wallet, token):
    gateway.payment.arrives, gateway.payment.expired = False, True
    message = unpaid_message(gateway, wallet, token)
    assert f"did not get through on Stellar: {OWED} Repeat your request. It will be" in message
    assert "holds enough" not in message and "permission" not in message


def ask_at_once(gateway, token, times) -> tuple[list[threading.Thread], list]:
    """Send requests in threads. The second list fills with the status of each reply."""
    statuses = []
    threads = [
        threading.Thread(target=lambda: statuses.append(gateway.ask(token).status_code))
        for _ in range(times)
    ]
    for thread in threads:
        thread.start()
    return threads, statuses


def wait_until(condition) -> None:
    deadline = time.monotonic() + 5
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.01)
    assert condition()


def test_only_a_few_requests_of_a_wallet_wait(gateway, wallet, token, monkeypatch):  # EXTRA-5
    may_answer = threading.Event()
    gateway.provider.before_answer = lambda: may_answer.wait(10)
    first, _ = ask_at_once(gateway, token, 1)
    wait_until(lambda: gateway.provider.calls == 1)
    for _ in range(MAX_WAITING + 1):  # each waits until its time is over, and frees its place
        reply = gateway.ask(token)
        assert error_of(reply) == (429, "previous_charge_pending")
        # This wallet has paid for nothing yet, so the sentence must not name a payment of its own.
        assert "is still being answered or paid" in reply.json()["error"]["message"]

    monkeypatch.setattr("gateway.chat.WAIT_FOR_LAST_CHARGE_SECONDS", 10)
    others, statuses = ask_at_once(gateway, token, 10)
    wait_until(lambda: len(statuses) == 10 - MAX_WAITING)
    assert set(statuses) == {429}  # at once, while the first one still has no answer
    may_answer.set()
    for thread in first + others:
        thread.join()
    assert statuses.count(200) == MAX_WAITING
    gateway.wait_for_state(wallet, "paid")
    assert gateway.provider.calls == len(gateway.payment.payments) == 1 + MAX_WAITING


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
    reply = gateway.ask(token)
    gateway.wait_for_state(wallet, "unpaid")
    gateway.payment.fails_on_chain = False
    others_token = gateway.sign_in(Keypair.random())
    others_reply = gateway.ask(others_token)
    assert others_reply.status_code == 200
    for each, answer in ((token, reply), (others_token, others_reply)):
        shown = [record["id"] for record in gateway.usage(each)["records"]]
        assert shown == [answer.json()["id"]]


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

IMAGE = {"type": "image_url", "image_url": {"url": "https://example.com/cat.png"}}


def parts(*texts) -> list[dict]:
    """A content in the other form that OpenAI's API takes: a list of text parts."""
    return [{"type": "text", "text": text} for text in texts]


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"max_tokens": 0}, "invalid_request"),
        ({"max_tokens": 1025}, "invalid_request"),
        ({"max_tokens": True}, "invalid_request"),
        ({"messages": []}, "invalid_request"),
        ({"messages": [{"role": "user", "content": "x"}] * 51}, "invalid_request"),
        ({"messages": [{"role": "tool", "content": "x"}]}, "invalid_request"),
        ({"messages": [{"role": "user", "content": []}]}, "invalid_request"),
        ({"messages": [{"role": "user", "content": [{"type": "text"}]}]}, "invalid_request"),
        ({"messages": [{"role": "user", "content": [{"text": "x"}]}]}, "invalid_request"),
        ({"messages": [{"role": "user", "content": ["x"]}]}, "invalid_request"),
        ({"messages": [{"role": "user", "content": parts("x", 5)}]}, "invalid_request"),
        ({"messages": [{"role": "user", "content": parts("x") * 2 + [IMAGE]}]}, "invalid_request"),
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


def test_text_parts_reach_the_model_as_one_text(gateway, token, monkeypatch):
    seen = []
    answer = gateway.provider.complete

    def remember(model, messages, max_output_tokens):
        seen.extend(messages)
        return answer(model, messages, max_output_tokens)

    monkeypatch.setattr(gateway.provider, "complete", remember)
    messages = [
        {"role": "system", "content": parts("Be brief.")},
        {"role": "user", "content": parts("Hello", "world")},
    ]
    assert gateway.ask(token, messages=messages).status_code == 200
    assert seen == [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "content": "Hello\nworld"},
    ]


def test_the_cover_check_counts_text_parts_as_the_same_plain_text(gateway, token):
    content = parts("x" * 249, "x" * 250)  # 500 bytes with the line break between them
    gateway.payment.balance = WORST_CASE_500_BYTES
    gateway.payment.cap = WORST_CASE_500_BYTES - 1
    assert error_of(gateway.ask(token, content)) == (402, "insufficient_permission")
    gateway.payment.cap = WORST_CASE_500_BYTES
    assert gateway.ask(token, content).status_code == 200


def test_a_part_that_is_not_text_is_named(gateway, token):
    reply = gateway.ask(token, parts("What is this?") + [IMAGE])
    assert error_of(reply) == (400, "invalid_request")
    assert "type 'image_url' is not supported" in reply.json()["error"]["message"]
    assert gateway.provider.calls == 0


def test_large_text_parts_are_refused(gateway, token):
    content = parts("x" * 8_500, "x" * 8_500)
    assert error_of(gateway.ask(token, content)) == (413, "request_too_large")


def test_a_secret_key_in_a_text_part_is_refused(gateway, token, caplog):
    secret = Keypair.random().secret
    reply = gateway.ask(token, parts("My key is", f"{secret}, is it safe?"))
    assert error_of(reply) == (400, "invalid_request")
    assert "Stellar secret key" in reply.json()["error"]["message"]
    assert secret not in reply.text and secret not in caplog.text
    assert gateway.provider.calls == 0


def test_two_text_parts_never_form_a_secret_key(gateway, token):
    """The body is checked before the parts are joined, so joining must not build a key."""
    secret = Keypair.random().secret
    body = {"messages": [{"role": "user", "content": parts(secret[:28], secret[28:])}]}
    request = gateway.chat._parse({"model": "demo-model"} | body)
    assert not contains_stellar_secret(request.messages[0]["content"])


def provoke(code, gateway, wallet, token):
    """Get one refusal, the way a user would."""
    match code:
        case "invalid_request":
            return gateway.ask(token, messages=[])
        case "unsupported_parameter":
            return gateway.ask(token, temperature=0.5)
        case "model_not_found":
            return gateway.ask(token, model="unknown")
        case "invalid_token":
            return gateway.ask("sgw_wrong")
        case "request_too_large":
            return gateway.ask(token, "x" * 17_000)
        case "insufficient_permission":
            gateway.payment.cap = 0
        case "insufficient_balance":
            gateway.payment.balance = 0
        case "unpaid_balance":
            gateway.payment.fails_on_chain = True
            gateway.ask(token)
            gateway.wait_for_state(wallet, "unpaid")
        case "previous_charge_pending":
            gateway.payment.arrives = False
            gateway.ask(token)
            gateway.wait_for_state(wallet, "submitted")
        case "provider_error":
            gateway.provider.error = ProviderError("broken")
        case "stellar_unavailable":
            gateway.payment.reachable = False
    return gateway.ask(token)


# Every code in DEV 4.5 that Layers 1 and 2 can give.
@pytest.mark.parametrize(
    ("code", "status", "kind", "next_step"),
    [
        ("invalid_request", 400, "invalid_request_error", "must be a list of 1 to 50 items"),
        ("unsupported_parameter", 400, "invalid_request_error", "Remove it and try again."),
        ("model_not_found", 400, "invalid_request_error", "Choose one of: demo-model."),
        ("invalid_token", 401, "authentication_error", "Sign in with your wallet"),
        ("insufficient_permission", 402, "payment_required", "Allow a budget, and ask again."),
        ("insufficient_balance", 402, "payment_required", "Add DUSD to this account"),
        ("unpaid_balance", 402, "payment_required", "grant permission again, and repeat"),
        ("request_too_large", 413, "invalid_request_error", "Send shorter or fewer messages."),
        ("previous_charge_pending", 429, "rate_limit_error", "Wait a few seconds and try again."),
        ("provider_error", 502, "api_error", "Try again, or choose another model."),
        ("stellar_unavailable", 503, "api_error", "Try again in a minute."),
    ],
)
def test_every_refusal(gateway, wallet, token, code, status, kind, next_step):  # A-STR-4
    reply = provoke(code, gateway, wallet, token)
    message = reply.json()["error"]["message"]
    assert reply.status_code == status
    assert reply.json() == {"error": {"message": message, "type": kind, "code": code}}
    assert next_step in message


def test_an_unknown_address_has_the_same_shape(gateway):
    reply = gateway.http.get("/nowhere")
    assert error_of(reply) == (404, "not_found")
    assert set(reply.json()["error"]) == {"message", "type", "code"}


def test_a_method_that_an_address_does_not_take_is_named_so(gateway):
    reply = gateway.http.get("/v1/chat/completions")
    assert error_of(reply) == (405, "method_not_allowed")
    assert reply.json()["error"]["message"] == "This address does not take this method."
    # The same for an address that takes only GET, so the sentence names no method.
    assert gateway.http.post("/config").json() == reply.json()


def test_an_error_that_nobody_expected_tells_the_user_no_details(gateway, token):  # NFR-6a
    gateway.provider.error = RuntimeError("private detail")
    reply = gateway.ask(token)
    assert error_of(reply) == (500, "internal_error")
    assert "private detail" not in reply.text
    assert "Try again in a minute." in reply.json()["error"]["message"]
