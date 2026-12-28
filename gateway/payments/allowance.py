"""Layer 1 payment: the user approves an allowance and the gateway pulls from it.

Contract calls follow https://developers.stellar.org/docs/tokens/token-interface
"""

import logging
import re
import threading
import time
from collections.abc import Callable

from stellar_sdk import (
    Account,
    Keypair,
    SorobanServer,
    TransactionBuilder,
    TransactionEnvelope,
    scval,
    xdr,
)
from stellar_sdk.exceptions import PrepareTransactionException, SdkError
from stellar_sdk.soroban_rpc import GetTransactionStatus

from gateway.payments.base import (
    ChargeResult,
    PaymentRefused,
    PaymentUnavailable,
    PermissionStatus,
)

log = logging.getLogger("gateway")

TRANSACTION_LIFETIME_SECONDS = 60
# Extra wait before we believe an expired payment can no longer appear.
EXPIRY_MARGIN_SECONDS = 5
WAIT_FOR_RESULT_SECONDS = 90
SEND_AGAIN_SECONDS = 5
# The most we offer to get into a ledger, on top of the resource fee. When testnet was full, some
# payments that offered 1,000 never got in. Stellar takes only the lowest offer that did.
INCLUSION_FEE_STROOPS = 10_000
MAX_FEE_STROOPS = 1_000_000  # 0.1 XLM

# An account must keep this much XLM, twice for itself and once for each thing it holds or pays for.
# https://developers.stellar.org/docs/learn/fundamentals/lumens#minimum-balance
BASE_RESERVE_STROOPS = 5_000_000  # 0.5 XLM

# Token contract errors that mean "nothing available", not "broken".
NO_ACCOUNT = "contract_error_6"
NO_TRUSTLINE = "contract_error_13"


class AllowancePayment:
    def __init__(
        self,
        server: SorobanServer,
        network_passphrase: str,
        gateway_key: Keypair,
        receiver: str,
        contracts: dict[str, str],
    ):
        self._server = server
        self._passphrase = network_passphrase
        self._key = gateway_key
        self._receiver = receiver
        self._contracts = contracts  # asset code -> token contract id
        # Stellar numbers each account's transactions in order, so send one at a time.
        self._sending = threading.Lock()

    def status(self, user: str, asset: str) -> PermissionStatus:
        owner = scval.to_address(user)
        spender = scval.to_address(self._key.public_key)
        if asset == "XLM":
            balance = self._spendable_xlm(user)
        else:
            balance = self._read_amount(asset, "balance", [owner])
        return PermissionStatus(
            payer=user,
            balance=balance,
            cap_remaining=self._read_amount(asset, "allowance", [owner, spender]),
            expires_ledger=None,  # the token interface has no call that returns it
        )

    def max_fee_stroops(self) -> int:
        return MAX_FEE_STROOPS

    def estimate_fee(self, user: str, amount: int, asset: str) -> int:
        # The sequence number does not matter, because this transaction is never sent.
        account = Account(self._key.public_key, 0)
        return self._prepare_pull(account, user, amount, asset).transaction.fee

    def charge(
        self, user: str, amount: int, asset: str, on_signed: Callable[[str, int], None]
    ) -> ChargeResult:
        with self._sending:
            try:
                account = self._server.load_account(self._key.public_key)
                transaction = self._prepare_pull(account, user, amount, asset)
            except PaymentRefused as refusal:
                return ChargeResult("failed", None, error=refusal.code)
            except (PaymentUnavailable, SdkError):
                return ChargeResult("failed", None, error="stellar_unavailable")

            transaction.sign(self._key)
            tx_hash = transaction.hash_hex()
            valid_until = transaction.transaction.preconditions.time_bounds.max_time
            on_signed(tx_hash, valid_until)
            return self._send_until_known(transaction, valid_until)

    def resolve(self, tx_hash: str, valid_until: int) -> ChargeResult:
        pending = ChargeResult("pending", tx_hash)
        try:
            found = self._server.get_transaction(tx_hash)
        except SdkError:
            return pending

        if found.status == GetTransactionStatus.NOT_FOUND:
            expired = found.latest_ledger_close_time > valid_until + EXPIRY_MARGIN_SECONDS
            # The server forgets old ledgers (about seven days). The payment can be in any ledger
            # since it was signed. If the server no longer has all of those, "not found" proves
            # nothing, so never charge again.
            signed_at = valid_until - TRANSACTION_LIFETIME_SECONDS
            still_covered = found.oldest_ledger_close_time <= signed_at
            if expired and still_covered:
                return ChargeResult("failed", None, error="expired")
            return pending

        result = xdr.TransactionResult.from_xdr(found.result_xdr)
        fee = result.fee_charged.int64
        if found.status == GetTransactionStatus.SUCCESS:
            return ChargeResult("paid", tx_hash, fee)
        return ChargeResult("failed", tx_hash, fee, error="failed_on_chain")

    def _send_until_known(self, transaction: TransactionEnvelope, valid_until: int) -> ChargeResult:
        """Send the payment, and again every five seconds until we know what became of it.

        A busy server can refuse it or lose it. Sending it again cannot pay twice: it is the same
        transaction with the same sequence number, so it can enter the ledger only once.
        """
        deadline = time.monotonic() + WAIT_FOR_RESULT_SECONDS
        refusal = None
        while True:
            # From here on the payment may exist, whatever send_transaction answers. Only
            # the ledger, or the expiry time, can tell us what happened.
            try:
                sent = self._server.send_transaction(transaction)
                # Keep the first one. Once the payment has expired, the answer is txTOO_LATE.
                refusal = refusal or sent.error_result_xdr
            except SdkError:
                pass
            for _ in range(SEND_AGAIN_SECONDS):
                result = self.resolve(transaction.hash_hex(), valid_until)
                if result.status != "pending" or time.monotonic() > deadline:
                    if refusal and result.error == "expired":
                        # Such as txINSUFFICIENT_BALANCE, when it has no XLM left for the fee.
                        code = xdr.TransactionResult.from_xdr(refusal).result.code.name
                        log.warning("Stellar refused a payment by the gateway's account: %s", code)
                    return result
                time.sleep(1)

    def _spendable_xlm(self, user: str) -> int:
        """XLM without the part that the account must keep, which the token contract counts too."""
        account_id = Keypair.from_public_key(user).xdr_account_id()
        key = xdr.LedgerKey(xdr.LedgerEntryType.ACCOUNT, account=xdr.LedgerKeyAccount(account_id))
        try:
            entries = self._server.get_ledger_entries([key]).entries
        except SdkError as error:
            raise PaymentUnavailable from error
        if not entries:  # this wallet has never held any XLM
            return 0
        account = xdr.LedgerEntryData.from_xdr(entries[0].xdr).account
        reserves = 2 + account.num_sub_entries.uint32
        in_open_offers = 0
        extra = account.ext.v1  # only there if the account has ever needed it
        if extra:
            in_open_offers = extra.liabilities.selling.int64
        if extra and extra.ext.v2:  # reserves that this account pays for others, or they for it
            reserves += extra.ext.v2.num_sponsoring.uint32 - extra.ext.v2.num_sponsored.uint32
        kept = reserves * BASE_RESERVE_STROOPS + in_open_offers
        return max(account.balance.int64 - kept, 0)

    def _read_amount(self, asset: str, function: str, args: list[xdr.SCVal]) -> int:
        """Call a read-only function by simulating it. Nothing is sent and it is free."""
        account = Account(self._key.public_key, 0)
        transaction = self._build_call(account, asset, function, args)
        try:
            simulation = self._server.simulate_transaction(transaction)
        except SdkError as error:
            raise PaymentUnavailable from error
        if simulation.error:
            if _contract_error_code(simulation.error) in (NO_ACCOUNT, NO_TRUSTLINE):
                return 0
            raise PaymentUnavailable
        return scval.from_int128(simulation.results[0].xdr)

    def _prepare_pull(
        self, account: Account, user: str, amount: int, asset: str
    ) -> TransactionEnvelope:
        """Build transfer_from and simulate it, which also sets its fee."""
        args = [
            scval.to_address(self._key.public_key),  # spender
            scval.to_address(user),  # from
            scval.to_address(self._receiver),  # to
            scval.to_int128(amount),
        ]
        transaction = self._build_call(account, asset, "transfer_from", args)
        try:
            return self._server.prepare_transaction(transaction)
        except PrepareTransactionException as error:
            reason = error.simulate_transaction_response.error or ""
            raise PaymentRefused(_contract_error_code(reason)) from error
        except SdkError as error:
            raise PaymentUnavailable from error

    def _build_call(
        self, account: Account, asset: str, function: str, args: list[xdr.SCVal]
    ) -> TransactionEnvelope:
        return (
            TransactionBuilder(account, self._passphrase, base_fee=INCLUSION_FEE_STROOPS)
            .append_invoke_contract_function_op(self._contracts[asset], function, args)
            .set_timeout(TRANSACTION_LIFETIME_SECONDS)
            .build()
        )


def _contract_error_code(message: str) -> str:
    """Turn "HostError: Error(Contract, #9) ..." into "contract_error_9"."""
    match = re.search(r"Error\(Contract, #(\d+)\)", message)
    return f"contract_error_{match.group(1)}" if match else "refused_by_simulation"
