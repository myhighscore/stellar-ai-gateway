"""gateway/sending.py: transactions that are not payments for answers, on a busy testnet."""

from types import SimpleNamespace

import pytest
from stellar_sdk import Account, TransactionBuilder, scval
from stellar_sdk.contract.exceptions import TransactionStillPendingError
from stellar_sdk.exceptions import ConnectionError as StellarConnectionError
from stellar_sdk.soroban_rpc import GetTransactionStatus, SendTransactionStatus

import tools.testnet
from gateway.sending import send, submit
from tests.fake_rpc import GATEWAY_KEY, PASSPHRASE, TOKEN, FakeRpc

CUT_OFF, BUSY = StellarConnectionError("cut off"), SendTransactionStatus.TRY_AGAIN_LATER


@pytest.fixture(autouse=True)
def no_real_waits(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda seconds: None)


@pytest.fixture
def transaction():
    builder = TransactionBuilder(Account(GATEWAY_KEY.public_key, 1), PASSPHRASE).set_timeout(60)
    return builder.append_invoke_contract_function_op(TOKEN, "pay", [scval.to_int128(5)]).build()


def test_a_transaction_that_does_not_arrive_is_sent_again(transaction):
    rpc = FakeRpc()
    rpc.lost_sends = [CUT_OFF, BUSY]
    assert send(rpc, transaction).status == GetTransactionStatus.SUCCESS
    assert len(rpc.sent) == 3
    assert len(set(rpc.sent)) == 1  # the same transaction each time
    assert len(rpc.pulls) == 1


def test_a_transaction_is_found_although_every_answer_to_it_is_lost(transaction):
    rpc = FakeRpc()
    rpc.reply_is_lost = True
    assert send(rpc, transaction).status == GetTransactionStatus.SUCCESS
    assert len(rpc.sent) == 1  # found at once, so there was no need to send it again


def test_after_a_minute_we_give_up_and_say_so(transaction):
    rpc = FakeRpc()
    rpc.lost_sends = [BUSY] * 100
    call = SimpleNamespace(server=rpc, built_transaction=transaction, sign=lambda force: None)
    with pytest.raises(TransactionStillPendingError, match="not on the ledger"):
        submit(call)
    assert len(rpc.sent) == 12  # every five seconds


def test_the_set_up_of_the_accounts_sends_again_too(transaction):
    rpc = FakeRpc()
    rpc.lost_sends = [CUT_OFF, BUSY]
    tools.testnet.submit(rpc, transaction, GATEWAY_KEY)
    assert len(rpc.sent) == 3
    assert len(rpc.pulls) == 1


def test_the_set_up_says_that_testnet_is_busy(transaction):
    rpc = FakeRpc()
    rpc.lost_sends = [BUSY] * 100
    with pytest.raises(SystemExit, match="testnet is busy.*\n.*the same command again") as end:
        tools.testnet.submit(rpc, transaction, GATEWAY_KEY)
    assert transaction.hash_hex() in end.value.code


def test_the_set_up_says_which_transaction_failed(transaction):
    rpc = FakeRpc()
    rpc.fails_on_ledger = True
    with pytest.raises(SystemExit, match=f"did not succeed: {transaction.hash_hex()}"):
        tools.testnet.submit(rpc, transaction, GATEWAY_KEY)
