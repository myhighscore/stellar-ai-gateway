"""Send a transaction and wait until it is on the ledger, also when testnet is busy.

For all our transactions except the payments for answers. Those are sent in gateway/payments/,
which also has to find them again after a crash.
"""

import time
from contextlib import suppress

from stellar_sdk import SorobanServer, TransactionEnvelope, xdr
from stellar_sdk.contract import AssembledTransaction
from stellar_sdk.contract.exceptions import TransactionFailedError, TransactionStillPendingError
from stellar_sdk.exceptions import SdkError
from stellar_sdk.soroban_rpc import GetTransactionResponse, GetTransactionStatus

WAIT_SECONDS = 60
SEND_AGAIN_SECONDS = 5


def send(server: SorobanServer, transaction: TransactionEnvelope) -> GetTransactionResponse | None:
    """Send a signed transaction, and again every five seconds until it is on the ledger.

    The SDK sends only once, but a busy server can refuse a transaction or lose it. It is the
    same transaction with the same sequence number, so it can enter the ledger only once.
    Returns None if it is still not there after a minute.
    """
    for _ in range(WAIT_SECONDS // SEND_AGAIN_SECONDS):
        # After an error too we look for it: it may have arrived, and only the answer was lost.
        with suppress(SdkError):
            server.send_transaction(transaction)
        try:
            # The SDK looks this many times, one second apart.
            found = server.poll_transaction(transaction.hash_hex(), SEND_AGAIN_SECONDS + 1)
        except SdkError:
            time.sleep(SEND_AGAIN_SECONDS)
            continue
        if found.status != GetTransactionStatus.NOT_FOUND:
            return found
    return None


def submit(call: AssembledTransaction) -> xdr.SCVal:
    """Sign and send a contract call. Returns the contract's answer, or raises an SdkError."""
    call.sign(force=True)
    tx_hash = call.built_transaction.hash_hex()
    found = send(call.server, call.built_transaction)
    if found is None:
        reason = f"after {WAIT_SECONDS} seconds the transaction is not on the ledger: {tx_hash}"
        raise TransactionStillPendingError(reason, call)
    if found.status == GetTransactionStatus.FAILED:
        raise TransactionFailedError(f"the transaction failed: {tx_hash}", call)
    return xdr.TransactionMeta.from_xdr(found.result_meta_xdr).v4.soroban_meta.return_value
