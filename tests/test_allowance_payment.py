"""The Layer 1 payment class against a stand-in for Stellar's RPC server.

The stand-in accepts the real transactions the class builds, reads the contract call out of
them, and keeps a balance and an allowance.
"""

import time
from types import SimpleNamespace

import pytest
from stellar_sdk import Account, Asset, Keypair, Network, StrKey, scval, xdr
from stellar_sdk.exceptions import ConnectionError as StellarConnectionError
from stellar_sdk.exceptions import PrepareTransactionException
from stellar_sdk.soroban_rpc import GetTransactionStatus

from gateway.payments.allowance import AllowancePayment
from gateway.payments.base import PaymentRefused, PaymentUnavailable
from tests.conftest import ASSET, Gateway

FEE_OFFERED = 23_039
FEE_CHARGED = 21_000
PASSPHRASE = Network.TESTNET_NETWORK_PASSPHRASE


class FakeRpc:
    def __init__(self):
        self.balance = 50_000_000
        self.allowance = 1_000_000
        self.read_error: str | None = None
        self.reachable = True
        self.loses_transactions = False
        self.reply_is_lost = False
        self.now = int(time.time())
        self.oldest = self.now - 7 * 24 * 3600
        self.results = {}  # hash -> succeeded?
        self.pulls = []  # arguments of each successful transfer_from

    def simulate_transaction(self, envelope):
        self._require_reachable()
        function, _ = read_call(envelope)
        units = self.balance if function == "balance" else self.allowance
        result = SimpleNamespace(xdr=scval.to_int128(units).to_xdr())
        return SimpleNamespace(error=self.read_error, results=[result])

    def load_account(self, address):
        self._require_reachable()
        return Account(address, 1)

    def prepare_transaction(self, envelope):
        self._require_reachable()
        _, args = read_call(envelope)
        if args[3] > min(self.allowance, self.balance):
            error = "HostError: Error(Contract, #9)\n\nEvent log..."
            raise PrepareTransactionException("failed", SimpleNamespace(error=error))
        envelope.transaction.fee = FEE_OFFERED
        return envelope

    def send_transaction(self, envelope):
        if self.loses_transactions:
            raise StellarConnectionError("lost")
        _, args = read_call(envelope)
        succeeded = args[3] <= min(self.allowance, self.balance)
        self.results[envelope.hash_hex()] = succeeded
        if succeeded:
            self.pulls.append(args)
            self.allowance -= args[3]
            self.balance -= args[3]
        if self.reply_is_lost:
            raise StellarConnectionError("lost after sending")

    def get_transaction(self, tx_hash):
        self._require_reachable()
        clock = dict(latest_ledger_close_time=self.now, oldest_ledger_close_time=self.oldest)
        if tx_hash not in self.results:
            return SimpleNamespace(status=GetTransactionStatus.NOT_FOUND, **clock)
        succeeded = self.results[tx_hash]
        status = GetTransactionStatus.SUCCESS if succeeded else GetTransactionStatus.FAILED
        return SimpleNamespace(status=status, result_xdr=result_xdr(succeeded), **clock)

    def _require_reachable(self):
        if not self.reachable:
            raise StellarConnectionError("offline")


def read_call(envelope):
    call = envelope.transaction.operations[0].host_function.invoke_contract
    args = [scval.to_native(arg) for arg in call.args]
    return call.function_name.sc_symbol.decode(), [
        arg.address if hasattr(arg, "address") else arg for arg in args
    ]


def result_xdr(succeeded: bool) -> str:
    code = xdr.TransactionResultCode.txSUCCESS if succeeded else xdr.TransactionResultCode.txFAILED
    return xdr.TransactionResult(
        fee_charged=xdr.Int64(FEE_CHARGED),
        result=xdr.TransactionResultResult(code, results=[]),
        ext=xdr.TransactionResultExt(0),
    ).to_xdr()


@pytest.fixture
def rpc():
    return FakeRpc()


@pytest.fixture
def receiver():
    return Keypair.random().public_key


@pytest.fixture
def payment(rpc, receiver):
    contract = Asset(ASSET, Keypair.random().public_key).contract_id(PASSPHRASE)
    assert StrKey.is_valid_contract(contract)
    return AllowancePayment(rpc, PASSPHRASE, Keypair.random(), receiver, {ASSET: contract})


def test_status_reads_balance_and_cap(payment, wallet):
    status = payment.status(wallet.public_key, ASSET)
    assert (status.payer, status.balance, status.cap_remaining) == (
        wallet.public_key,
        50_000_000,
        1_000_000,
    )


@pytest.mark.parametrize("code", [6, 13])
def test_missing_account_or_trustline_reads_as_zero(payment, rpc, wallet, code):  # A-PRE-5
    rpc.read_error = f"HostError: Error(Contract, #{code})"
    status = payment.status(wallet.public_key, ASSET)
    assert (status.balance, status.cap_remaining) == (0, 0)


def test_other_read_problems_are_not_taken_for_zero(payment, rpc, wallet):
    rpc.read_error = "HostError: Error(Storage, MissingValue)"
    with pytest.raises(PaymentUnavailable):
        payment.status(wallet.public_key, ASSET)
    rpc.read_error, rpc.reachable = None, False
    with pytest.raises(PaymentUnavailable):
        payment.status(wallet.public_key, ASSET)


def test_charge_pulls_from_the_user_to_the_receiver(payment, rpc, wallet, receiver):
    signed = []
    result = payment.charge(
        wallet.public_key, 4_719, ASSET, on_signed=lambda *saved: signed.append(saved)
    )
    assert (result.status, result.fee_stroops) == ("paid", FEE_CHARGED)
    assert signed[0][0] == result.tx_hash
    assert rpc.pulls == [
        [payment._key.public_key, wallet.public_key, receiver, 4_719],
    ]


def test_nothing_is_sent_if_the_hash_cannot_be_saved(payment, rpc, wallet):
    def fail(tx_hash, valid_until):
        raise RuntimeError("disk full")

    with pytest.raises(RuntimeError):
        payment.charge(wallet.public_key, 1, ASSET, on_signed=fail)
    assert rpc.pulls == []


def test_refusals(payment, rpc, wallet):
    with pytest.raises(PaymentRefused) as refusal:
        payment.estimate_fee(wallet.public_key, 1_000_001, ASSET)
    assert refusal.value.code == "contract_error_9"
    result = payment.charge(wallet.public_key, 1_000_001, ASSET, on_signed=lambda *_: None)
    assert (result.status, result.tx_hash, result.error) == ("failed", None, "contract_error_9")


def test_a_lost_reply_is_still_found_on_the_ledger(payment, rpc, wallet):
    rpc.reply_is_lost = True
    result = payment.charge(wallet.public_key, 5, ASSET, on_signed=lambda *_: None)
    assert result.status == "paid"


def test_an_unknown_payment_is_pending_until_stellars_clock_passes_its_expiry(payment, rpc):
    valid_until = rpc.now
    assert payment.resolve("ab" * 32, valid_until).status == "pending"
    rpc.now = valid_until + 6
    assert payment.resolve("ab" * 32, valid_until).error == "expired"


def test_never_call_a_payment_expired_when_stellar_forgot_that_time(payment, rpc):
    valid_until = rpc.oldest - 1
    assert payment.resolve("ab" * 32, valid_until).status == "pending"


def test_billing_works_the_same_with_the_real_payment_class(payment, rpc, tmp_path, wallet):
    """A-STR-2, for the payment classes that exist today."""
    gateway = Gateway(tmp_path / "gateway.db")
    gateway.payment = payment
    gateway.start()
    token = gateway.sign_in(wallet)

    assert gateway.ask(token).status_code == 200
    paid = gateway.wait_for_state(wallet, "paid")
    assert (paid.total_units, paid.fee_actual_stroops) == (4_719, FEE_CHARGED)

    def cancel():
        rpc.allowance = 0

    gateway.provider.before_answer = cancel
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "unpaid")
    assert gateway.ask(token).json()["error"]["code"] == "unpaid_balance"

    gateway.provider.before_answer = lambda: None
    rpc.allowance = 1_000_000
    assert gateway.ask(token).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    assert len(rpc.pulls) == 3
