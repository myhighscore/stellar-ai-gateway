"""gateway/sending.py: transactions that are not payments for answers, on a busy testnet."""

from types import SimpleNamespace

import pytest
from stellar_sdk import Account, TransactionBuilder, scval
from stellar_sdk.contract.exceptions import TransactionStillPendingError
from stellar_sdk.exceptions import ConnectionError as StellarConnectionError
from stellar_sdk.soroban_rpc import GetTransactionStatus, SendTransactionStatus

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


def test_after_a_minute_we_give_up_and_say_so(transaction):
    rpc = FakeRpc()
    rpc.lost_sends = [BUSY] * 100
    call = SimpleNamespace(server=rpc, built_transaction=transaction, sign=lambda force: None)
    with pytest.raises(TransactionStillPendingError, match="not on the ledger"):
        submit(call)
    assert len(rpc.sent) == 12  # every five seconds
