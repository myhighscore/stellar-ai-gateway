"""What both payment classes must do, checked against stand-ins for Stellar's RPC server."""

import time

import pytest
from stellar_sdk import Keypair
from stellar_sdk.exceptions import ConnectionError as StellarConnectionError
from stellar_sdk.soroban_rpc import SendTransactionStatus

from gateway.payments.allowance import TRANSACTION_LIFETIME_SECONDS, AllowancePayment
from gateway.payments.base import ChargeResult, PaymentRefused, PaymentUnavailable
from gateway.payments.smart_account import SmartAccountPayment
from gateway.store import Store
from tests.conftest import ASSET
from tests.fake_rpc import (
    ACCOUNT,
    CONTRACTS,
    FEE_CHARGED,
    GATEWAY_KEY,
    PASSPHRASE,
    RULE_ID,
    TOKEN,
    FakeRpc,
    SmartAccountRpc,
)


@pytest.fixture(params=[FakeRpc, SmartAccountRpc])
def rpc(request):
    """Every test here runs once for each payment class."""
    return request.param()


@pytest.fixture
def receiver():
    return Keypair.random().public_key


@pytest.fixture
def payer(rpc, wallet):
    return ACCOUNT if isinstance(rpc, SmartAccountRpc) else wallet.public_key


@pytest.fixture
def payment(rpc, receiver, tmp_path, wallet):
    common = (rpc, PASSPHRASE, GATEWAY_KEY, receiver, {ASSET: TOKEN})
    if not isinstance(rpc, SmartAccountRpc):
        return AllowancePayment(*common)
    store = Store(tmp_path / "gateway.db")
    store.add_rule_code("gw-code", wallet.public_key, int(time.time()) + 600)
    store.swap_rule_code_for_link("gw-code", wallet.public_key, ASSET, ACCOUNT, RULE_ID)
    return SmartAccountPayment(
        *common, store, CONTRACTS.ed25519_verifier, CONTRACTS.spending_limit_policy
    )


@pytest.fixture
def paying_gateway(gateway, payment):
    """The test gateway, with the real payment class."""
    gateway.payment = payment
    gateway.start()
    return gateway


def error_of(reply):
    return reply.status_code, reply.json()["error"]["code"]


def test_status_reads_balance_and_cap(payment, wallet, payer):
    status = payment.status(wallet.public_key, ASSET)
    assert (status.payer, status.balance, status.cap_remaining) == (payer, 50_000_000, 1_000_000)


@pytest.mark.parametrize("rpc", [FakeRpc], indirect=True)
@pytest.mark.parametrize("code", [6, 13])
def test_missing_account_or_trustline_reads_as_zero(payment, rpc, wallet, code):  # A-PRE-5
    rpc.read_error = f"HostError: Error(Contract, #{code})"
    status = payment.status(wallet.public_key, ASSET)
    assert (status.balance, status.cap_remaining) == (0, 0)


def test_an_expired_grant_reads_as_zero(paying_gateway, payment, rpc, wallet):  # A-PRE-6
    rpc.expire()
    assert payment.status(wallet.public_key, ASSET).cap_remaining == 0
    reply = paying_gateway.ask(paying_gateway.sign_in(wallet))
    assert error_of(reply) == (402, "insufficient_permission")
    assert paying_gateway.provider.calls == 0


def test_other_read_problems_are_not_taken_for_zero(payment, rpc, wallet):
    rpc.read_error = "HostError: Error(Storage, MissingValue)"
    with pytest.raises(PaymentUnavailable):
        payment.status(wallet.public_key, ASSET)
    rpc.read_error, rpc.reachable = None, False
    with pytest.raises(PaymentUnavailable):
        payment.status(wallet.public_key, ASSET)


def test_charge_moves_money_from_the_payer_to_the_receiver(payment, rpc, wallet, payer, receiver):
    signed = []
    result = payment.charge(
        wallet.public_key, 4_719, ASSET, on_signed=lambda *saved: signed.append(saved)
    )
    assert (result.status, result.fee_stroops) == ("paid", FEE_CHARGED)
    assert signed[0][0] == result.tx_hash
    assert [pull[-3:] for pull in rpc.pulls] == [[payer, receiver, 4_719]]


def test_nothing_is_sent_if_the_hash_cannot_be_saved(payment, rpc, wallet):
    def fail(tx_hash, valid_until):
        raise RuntimeError("disk full")

    with pytest.raises(RuntimeError):
        payment.charge(wallet.public_key, 1, ASSET, on_signed=fail)
    assert rpc.pulls == []


def test_refusals(payment, rpc, wallet):
    with pytest.raises(PaymentRefused) as refusal:
        payment.estimate_fee(wallet.public_key, 1_000_001, ASSET)
    assert refusal.value.code == rpc.refusal
    result = payment.charge(wallet.public_key, 1_000_001, ASSET, on_signed=lambda *_: None)
    assert (result.status, result.tx_hash, result.error) == ("failed", None, rpc.refusal)


def test_a_lost_reply_is_still_found_on_the_ledger(payment, rpc, wallet):
    rpc.reply_is_lost = True
    result = payment.charge(wallet.public_key, 5, ASSET, on_signed=lambda *_: None)
    assert result.status == "paid"


def test_a_payment_that_does_not_arrive_is_sent_again(payment, rpc, wallet, monkeypatch):
    waits = []
    monkeypatch.setattr("gateway.payments.allowance.time.sleep", waits.append)
    rpc.lost_sends = [StellarConnectionError("cut off"), SendTransactionStatus.TRY_AGAIN_LATER]
    result = payment.charge(wallet.public_key, 5, ASSET, on_signed=lambda *_: None)
    assert result.status == "paid"
    assert len(rpc.sent) == 3
    assert len(set(rpc.sent)) == 1  # the same transaction each time, so it cannot pay twice
    assert len(rpc.pulls) == 1
    assert sum(waits) == 10  # seconds


def test_why_stellar_refused_a_payment_is_logged_once(payment, rpc, wallet, monkeypatch, caplog):
    def seven_seconds_later(seconds):
        rpc.now += 7

    monkeypatch.setattr("gateway.payments.allowance.time.sleep", seven_seconds_later)
    rpc.gateway_has_xlm = False
    result = payment.charge(wallet.public_key, 5, ASSET, on_signed=lambda *_: None)
    assert (result.status, result.error) == ("failed", "expired")
    assert len(rpc.sent) == 3  # after 0, 35 and 70 seconds, the last one too late
    assert caplog.messages == [
        "Stellar refused a payment by the gateway's account: txINSUFFICIENT_BALANCE"
    ]


def test_a_payment_that_fails_on_the_ledger_is_never_called_paid(payment, rpc, wallet):
    rpc.fails_on_ledger = True
    result = payment.charge(wallet.public_key, 5, ASSET, on_signed=lambda *_: None)
    [tx_hash] = rpc.results
    assert result == ChargeResult("failed", tx_hash, FEE_CHARGED, "failed_on_chain")
    assert rpc.pulls == []


def test_an_unknown_payment_is_pending_until_stellars_clock_passes_its_expiry(payment, rpc):
    valid_until = rpc.now
    assert payment.resolve("ab" * 32, valid_until).status == "pending"
    rpc.now = valid_until + 6
    assert payment.resolve("ab" * 32, valid_until).error == "expired"


def test_never_call_a_payment_expired_when_stellar_forgot_that_time(payment, rpc):
    """From the moment it was signed it could enter a ledger, not only when it expired."""
    signed_with_the_oldest_ledger = rpc.oldest + TRANSACTION_LIFETIME_SECONDS
    assert payment.resolve("ab" * 32, signed_with_the_oldest_ledger - 1).status == "pending"
    assert payment.resolve("ab" * 32, signed_with_the_oldest_ledger).error == "expired"


def test_an_empty_account_is_named(paying_gateway, rpc, wallet, payer):
    """In Layer 2 the wallet may hold enough, but the smart account pays."""
    rpc.balance = 0
    reply = paying_gateway.ask(paying_gateway.sign_in(wallet))
    assert error_of(reply) == (402, "insufficient_balance")
    message = reply.json()["error"]["message"]
    assert f"Your account {payer[:4]}...{payer[-4:]} holds 0.0000000 and" in message


def test_without_xlm_for_the_fee_the_answer_stays_owed(paying_gateway, rpc, wallet):  # A-PAY-12
    gateway, token = paying_gateway, paying_gateway.sign_in(wallet)
    rpc.gateway_has_xlm = False
    rpc.now += 100  # Stellar's clock: a payment that was not accepted has expired at once
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "unpaid")
    assert error_of(gateway.ask(token)) == (402, "unpaid_balance")
    assert gateway.provider.calls == 1
    assert rpc.pulls == []

    rpc.gateway_has_xlm = True
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    assert [record.state for record in gateway.records(wallet)] == ["paid", "paid"]
    assert len(rpc.pulls) == 2  # one for each answer


def test_billing_works_the_same_with_the_real_payment_class(paying_gateway, rpc, wallet):
    """A-STR-2"""
    gateway, token = paying_gateway, paying_gateway.sign_in(wallet)

    assert gateway.ask(token).status_code == 200
    paid = gateway.wait_for_state(wallet, "paid")
    assert (paid.total_units, paid.fee_actual_stroops) == (4_719, FEE_CHARGED)

    def cancel():
        rpc.allowance = 0

    gateway.provider.before_answer = cancel
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "unpaid")
    assert error_of(gateway.ask(token)) == (402, "unpaid_balance")

    gateway.provider.before_answer = lambda: None
    rpc.allowance = 1_000_000
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    assert len(rpc.pulls) == 3
