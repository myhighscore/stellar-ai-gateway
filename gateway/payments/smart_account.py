"""Layer 2 payment: the user's money is in a smart account, and the gateway is a limited signer.

One rule on the account lets the gateway's key approve transfers of one token, up to a daily
budget. The account and the spending-limit policy are OpenZeppelin's programs:
https://github.com/OpenZeppelin/stellar-contracts/tree/v0.8.0/packages/accounts/src
"""

from typing import Any

from stellar_sdk import (
    Account,
    Address,
    Keypair,
    SorobanServer,
    TransactionBuilder,
    TransactionEnvelope,
    scval,
    xdr,
)
from stellar_sdk.auth import AuthorizationSigner, authorization_payload_hash, authorize_entry
from stellar_sdk.exceptions import PrepareTransactionException, SdkError
from stellar_sdk.utils import sha256

from gateway.payments.allowance import (
    TRANSACTION_LIFETIME_SECONDS,
    AllowancePayment,
    _contract_error_code,
)
from gateway.payments.base import PaymentRefused, PaymentUnavailable, PermissionStatus
from gateway.store import Store

# A signature outlives its 60-second transaction: 20 ledgers are about 100 seconds.
SIGNATURE_LIFETIME_LEDGERS = 20

# The account and its two policies answer with these when they do not know the rule.
RULE_NOT_FOUND = ("contract_error_3000", "contract_error_3220", "contract_error_3240")


class SmartAccountPayment(AllowancePayment):
    """Only reading the permission and preparing the transaction differ from Layer 1."""

    def __init__(
        self,
        server: SorobanServer,
        network_passphrase: str,
        gateway_key: Keypair,
        receiver: str,
        contracts: dict[str, str],
        store: Store,
        verifier: str,
        policy: str,
    ):
        super().__init__(server, network_passphrase, gateway_key, receiver, contracts)
        self._store = store
        self._verifier = verifier
        self._policy = policy

    def status(self, user: str, asset: str) -> PermissionStatus:
        link = self._store.smart_account(user, asset)
        if link is None:
            return PermissionStatus(user, balance=0, cap_remaining=0, expires_ledger=None)

        balance = self._read_amount(asset, "balance", [scval.to_address(link["payer"])])
        rule, _ = self.read_rule(link["payer"], link["rule_id"])
        limits, latest_ledger = self.read_limits(link["payer"], link["rule_id"])
        if rule is None or limits is None:
            return PermissionStatus(link["payer"], balance, 0, None)
        expired = is_expired(rule, latest_ledger)
        cap = 0 if expired else budget_left(limits, latest_ledger)
        return PermissionStatus(link["payer"], balance, cap, rule["valid_until"])

    def read_rule(self, account: str, rule_id: int) -> tuple[dict | None, int]:
        """Return the rule, or None if there is no such rule, and the latest ledger."""
        return self._read_contract(account, "get_context_rule", [scval.to_uint32(rule_id)])

    def read_limits(self, account: str, rule_id: int) -> tuple[dict | None, int]:
        """Return the rule's budget with its payments, or None, and the latest ledger."""
        args = [scval.to_uint32(rule_id), scval.to_address(account)]
        return self._read_contract(self._policy, "get_spending_limit_data", args)

    def read_recipients(self, policy: str, account: str, rule_id: int) -> list[Address] | None:
        """Who a recipient policy lets this rule pay. None if it does not know the rule."""
        args = [scval.to_uint32(rule_id), scval.to_address(account)]
        recipients, _ = self._read_contract(policy, "get_recipients", args)
        return recipients

    def program_hash(self, contract: str) -> str | None:
        """Which program a contract runs. None if it does not exist or has no program hash."""
        instance = xdr.SCVal(xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE)
        try:
            found = self._server.get_contract_data(contract, instance)
        except SdkError as error:
            raise PaymentUnavailable from error
        if found is None:
            return None
        data = xdr.LedgerEntryData.from_xdr(found.xdr).contract_data
        wasm_hash = data.val.instance.executable.wasm_hash
        return wasm_hash.hash.hex() if wasm_hash else None

    def _prepare_pull(
        self, account: Account, user: str, amount: int, asset: str
    ) -> TransactionEnvelope:
        """Build transfer, sign it for the smart account, and simulate it with that signature."""
        link = self._store.smart_account(user, asset)
        if link is None:
            raise PaymentRefused("no_smart_account")
        args = [
            scval.to_address(link["payer"]),  # from
            scval.to_address(self._receiver),  # to
            scval.to_int128(amount),
        ]
        transaction = self._build_call(account, asset, "transfer", args)
        signer = smart_account_signer(link["payer"], link["rule_id"], self._key, self._verifier)
        try:
            return prepare_signed(self._server, transaction, signer, self._passphrase)
        except PrepareTransactionException as error:
            reason = error.simulate_transaction_response.error or ""
            raise PaymentRefused(_contract_error_code(reason)) from error
        except SdkError as error:
            raise PaymentUnavailable from error

    def _read_contract(
        self, contract: str, function: str, args: list[xdr.SCVal]
    ) -> tuple[Any, int]:
        """Simulate a read-only call. Returns its answer (None: no such rule) and the ledger."""
        transaction = (
            TransactionBuilder(Account(self._key.public_key, 0), self._passphrase)
            .append_invoke_contract_function_op(contract, function, args)
            .set_timeout(TRANSACTION_LIFETIME_SECONDS)
            .build()
        )
        try:
            simulation = self._server.simulate_transaction(transaction)
        except SdkError as error:
            raise PaymentUnavailable from error
        if not simulation.error:
            return scval.to_native(simulation.results[0].xdr), simulation.latest_ledger
        if _contract_error_code(simulation.error) in RULE_NOT_FOUND:
            return None, simulation.latest_ledger
        raise PaymentUnavailable


def is_expired(rule: dict, latest_ledger: int) -> bool:
    """An expired rule can still be read, so its last ledger has to be compared."""
    return rule["valid_until"] is not None and rule["valid_until"] < latest_ledger


def budget_left(limits: dict, latest_ledger: int) -> int:
    """What the policy still allows. Payments older than its rolling period no longer count."""
    period_start = latest_ledger - limits["period_ledgers"]
    spent = sum(
        payment["amount"]
        for payment in limits["spending_history"]
        if payment["ledger_sequence"] > period_start
    )
    return max(limits["spending_limit"] - spent, 0)


def ed25519_signer(verifier: str, key: Keypair) -> xdr.SCVal:
    """How the account names a signer: the contract that checks its signatures, and its key."""
    return scval.to_enum(
        "External", [scval.to_address(verifier), scval.to_bytes(key.raw_public_key())]
    )


def smart_account_signer(
    account: str, rule_id: int, key: Keypair, verifier: str
) -> AuthorizationSigner:
    """Return a function that signs for the account, using one of its rules.

    The formats are AuthDigestPreimage and AuthPayload in the account's storage.rs.
    """
    rule_ids = scval.to_vec([scval.to_uint32(rule_id)])

    def sign(preimage: xdr.HashIDPreimage) -> xdr.SCVal:
        to_sign = scval.to_struct(
            {
                "account": scval.to_address(account),
                "context_rule_ids": rule_ids,
                "signature_payload": scval.to_bytes(authorization_payload_hash(preimage)),
            }
        )
        signature = scval.to_bytes(key.sign(sha256(to_sign.to_xdr_bytes())))
        # scval.to_map cannot take a list as a key, so this map is built by hand.
        signers = xdr.SCMap([xdr.SCMapEntry(ed25519_signer(verifier, key), signature)])
        return scval.to_struct(
            {
                "context_rule_ids": rule_ids,
                "signers": xdr.SCVal(xdr.SCValType.SCV_MAP, map=signers),
            }
        )

    return sign


def prepare_signed(
    server: SorobanServer,
    transaction: TransactionEnvelope,
    signer: AuthorizationSigner,
    network_passphrase: str,
) -> TransactionEnvelope:
    """Add the account's signature, then simulate again.

    The first simulation only says what has to be signed. It does not run the account's
    checks, so only the second one can refuse the payment or tell its real fee.
    """
    first = server.simulate_transaction(transaction)
    if first.error:
        raise PrepareTransactionException("The first simulation failed.", first)
    transaction.transaction.operations[0].auth = [
        authorize_entry(
            entry, signer, first.latest_ledger + SIGNATURE_LIFETIME_LEDGERS, network_passphrase
        )
        for entry in first.results[0].auth
    ]
    return server.prepare_transaction(transaction)
