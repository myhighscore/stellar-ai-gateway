"""Stand-ins for Stellar's RPC server, one for each payment class.

They accept the real transactions the classes build, read the contract call out of them, and
keep a balance and a cap.
"""

import time
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from stellar_sdk import Account, Address, Keypair, Network, SorobanServer, StrKey, scval, xdr
from stellar_sdk.exceptions import ConnectionError as StellarConnectionError
from stellar_sdk.exceptions import PrepareTransactionException
from stellar_sdk.soroban_rpc import GetTransactionStatus, SendTransactionStatus
from stellar_sdk.utils import sha256

from gateway.payments.smart_account import ed25519_signer
from gateway.settings import load_settings

RESOURCE_FEE = 13_039  # what the SDK adds to our offer after the simulation
FEE_CHARGED = 21_000
PASSPHRASE = Network.TESTNET_NETWORK_PASSPHRASE
LATEST_LEDGER = 6_500_000
NOW = 1_798_495_562  # the tests of prices stop the clock here


def contract_address(name: str) -> str:
    return StrKey.encode_contract(sha256(name.encode()))


TOKEN = contract_address("token")
ACCOUNT = contract_address("smart account")
RULE_ID = 1
GATEWAY_KEY = Keypair.random()
RECEIVER = Keypair.random().public_key
CONTRACTS = load_settings(Path("no such file"))  # the default addresses of the Layer 2 programs


class FakeRpc:
    """A Layer 1 user: a balance and an allowance."""

    refusal = "contract_error_9"

    def __init__(self):
        self.balance = 50_000_000
        self.allowance = 1_000_000
        self.read_error: str | None = None
        self.reachable = True
        self.reply_is_lost = False
        self.lost_sends = []  # what the next sends give, an answer or an error. None arrives
        self.fails_on_ledger = False  # although the simulation went well
        self.gateway_has_xlm = True
        self.account = {}  # what the user's account has apart from the balance
        self.now = int(time.time())
        self.oldest = self.now - 7 * 24 * 3600
        self.sent = []  # every transaction we were sent, also those that got lost
        self.results = {}  # hash -> succeeded?
        self.pulls = []  # arguments of each successful payment

    def expire(self):
        """The token contract counts an allowance that has expired as 0."""
        self.allowance = 0

    def simulate_transaction(self, envelope):
        self._require_reachable()
        function, _ = read_call(envelope)
        units = self.balance if function == "balance" else self.allowance
        result = SimpleNamespace(xdr=scval.to_int128(units).to_xdr())
        return SimpleNamespace(error=self.read_error, results=[result])

    def get_ledger_entries(self, keys):
        """The user's own account, which holds the balance in XLM."""
        self._require_reachable()
        if self.account is None:
            return SimpleNamespace(entries=[])
        entry = account_entry(keys[0].account.account_id, self.balance, **self.account)
        return SimpleNamespace(entries=[SimpleNamespace(xdr=entry.to_xdr())])

    def load_account(self, address):
        self._require_reachable()
        # Stellar numbers each account's transactions, and every one on a ledger counts.
        return Account(address, len(self.results))

    def prepare_transaction(self, envelope):
        self._require_reachable()
        _, args = read_call(envelope)
        if args[-1] > min(self.allowance, self.balance):
            error = "HostError: Error(Contract, #9)\n\nEvent log..."
            raise PrepareTransactionException("failed", SimpleNamespace(error=error))
        envelope.transaction.fee += RESOURCE_FEE
        return envelope

    def send_transaction(self, envelope):
        self.sent.append(envelope.to_xdr())
        if self.lost_sends:
            answer = self.lost_sends.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return SimpleNamespace(status=answer, error_result_xdr=None)
        if not self.gateway_has_xlm:  # nobody can pay the fee, so it never enters a ledger
            expired = self.now > envelope.transaction.preconditions.time_bounds.max_time
            refusal = refusal_xdr("txTOO_LATE" if expired else "txINSUFFICIENT_BALANCE")
            return SimpleNamespace(status=SendTransactionStatus.ERROR, error_result_xdr=refusal)
        _, args = read_call(envelope)
        succeeded = args[-1] <= min(self.allowance, self.balance) and not self.fails_on_ledger
        self.results[envelope.hash_hex()] = succeeded
        if succeeded:
            self.pulls.append(args)
            self.allowance -= args[-1]
            self.balance -= args[-1]
        if self.reply_is_lost:
            raise StellarConnectionError("lost after sending")
        return SimpleNamespace(status=SendTransactionStatus.PENDING, error_result_xdr=None)

    def get_transaction(self, transaction_hash):
        self._require_reachable()
        clock = {"latest_ledger_close_time": self.now, "oldest_ledger_close_time": self.oldest}
        if transaction_hash not in self.results:
            return SimpleNamespace(status=GetTransactionStatus.NOT_FOUND, **clock)
        succeeded = self.results[transaction_hash]
        status = GetTransactionStatus.SUCCESS if succeeded else GetTransactionStatus.FAILED
        return SimpleNamespace(status=status, result_xdr=result_xdr(succeeded), **clock)

    # The SDK's own code, which calls the function above.
    poll_transaction = SorobanServer.poll_transaction

    def _require_reachable(self):
        if not self.reachable:
            raise StellarConnectionError("offline")


class FakeFeeds:
    """Reflector's prices for XLM and EURC, and RedStone's for XLM."""

    def __init__(self):
        self.reachable = True
        self.base = "USD"
        self.decimals = 14
        self.reflector = {"XLM": ("0.1158", NOW - 200), "EURC": ("1.16", NOW - 200)}
        self.redstone = ("0.1158", NOW - 7200)  # None: its contract refuses to answer

    def simulate_transaction(self, envelope):
        if not self.reachable:
            raise StellarConnectionError("offline")
        function, args = read_call(envelope)
        error, answer = None, scval.to_void()
        if function == "base":
            answer = scval.to_enum("Other", scval.to_symbol(self.base))
        elif function == "decimals":
            answer = scval.to_uint32(self.decimals)
        elif function == "lastprice" and args[0][1] in self.reflector:
            usd, published_at = self.reflector[args[0][1]]
            answer = price_data(usd, self.decimals, timestamp=published_at)
        elif function == "read_price_data_for_feed" and self.redstone is None:
            error = "HostError: Error(Context, InvalidAction)"
        elif function == "read_price_data_for_feed":
            usd, signed_at = self.redstone
            answer = price_data(usd, 8, package_timestamp=signed_at * 1000)
        return SimpleNamespace(error=error, results=[SimpleNamespace(xdr=answer.to_xdr())])


class RpcWithFeeds(FakeRpc):
    """A Layer 1 user, and the two price feeds."""

    def __init__(self):
        super().__init__()
        self.allowance = 10_000_000  # an answer in XLM needs more than 0.1
        self.feeds = FakeFeeds()

    def simulate_transaction(self, envelope):
        function, _ = read_call(envelope)
        if function in ("balance", "allowance"):
            return super().simulate_transaction(envelope)
        return self.feeds.simulate_transaction(envelope)


def price_data(usd: str, decimals: int, **published_at: int):
    price = {"price": scval.to_int128(int(Decimal(usd) * 10**decimals))}
    return scval.to_struct(
        price | {name: scval.to_uint64(value) for name, value in published_at.items()}
    )


class SmartAccountRpc(FakeRpc):
    """A Layer 2 user: a smart account with one rule, whose budget is the allowance."""

    refusal = "refused_by_simulation"

    def __init__(self):
        super().__init__()
        self.period_ledgers = 17_280
        self.spending_history = []  # (units, ledger)
        self.recipients = [RECEIVER]  # None: the recipient policy does not know the rule
        self.removed = False
        self.program_hash = CONTRACTS.account_wasm_hash
        self.rule = {
            "context_type": scval.to_enum("CallContract", scval.to_address(TOKEN)),
            "id": scval.to_uint32(RULE_ID),
            "name": scval.to_string("gw-0123456789abcdef"),
            "policies": addresses(CONTRACTS.spending_limit_policy, CONTRACTS.recipient_policy),
            "signers": scval.to_vec([ed25519_signer(CONTRACTS.ed25519_verifier, GATEWAY_KEY)]),
            "valid_until": scval.to_uint32(LATEST_LEDGER + 1000),
        }

    def expire(self):
        """An expired rule can still be read, and its budget looks unused."""
        self.rule["valid_until"] = scval.to_uint32(LATEST_LEDGER - 1)

    def simulate_transaction(self, envelope):
        self._require_reachable()
        function, args = read_call(envelope)
        error, answer, auth = None, scval.to_void(), None
        if function == "balance":
            error, answer = self.read_error, scval.to_int128(self.balance)
        elif function == "get_context_rule":
            error = "HostError: Error(Contract, #3000)" if self.removed else None
            answer = scval.to_struct(self.rule)
        elif function == "get_spending_limit_data":
            error = "HostError: Error(Contract, #3220)" if self.removed else None
            answer = self._limits()
        elif function == "get_recipients":
            error = "HostError: Error(Contract, #3240)" if self.recipients is None else None
            answer = addresses(*self.recipients or [])
        elif args[-1] > self.balance:
            error = "HostError: Error(Contract, #10)"
        else:
            auth = [unsigned_entry(envelope)]
        result = SimpleNamespace(xdr=answer.to_xdr(), auth=auth)
        return SimpleNamespace(error=error, results=[result], latest_ledger=LATEST_LEDGER)

    def prepare_transaction(self, envelope):
        self._require_reachable()
        _, args = read_call(envelope)
        signature = envelope.transaction.operations[0].auth[0].credentials.address_v2.signature
        assert signature.type == xdr.SCValType.SCV_MAP, "simulated without the signature"
        if self.removed or args[-1] > self.allowance:
            error = "HostError: Error(Auth, InvalidAction)"
            raise PrepareTransactionException("failed", SimpleNamespace(error=error))
        envelope.transaction.fee += RESOURCE_FEE
        return envelope

    def get_contract_data(self, contract, key):
        if self.program_hash is None:
            return None
        executable = xdr.ContractExecutable(
            xdr.ContractExecutableType.CONTRACT_EXECUTABLE_WASM,
            wasm_hash=xdr.Hash(bytes.fromhex(self.program_hash)),
        )
        entry = xdr.ContractDataEntry(
            ext=xdr.ExtensionPoint(0),
            contract=Address(contract).to_xdr_sc_address(),
            key=key,
            durability=xdr.ContractDataDurability.PERSISTENT,
            val=xdr.SCVal(
                xdr.SCValType.SCV_CONTRACT_INSTANCE,
                instance=xdr.SCContractInstance(executable, storage=None),
            ),
        )
        data = xdr.LedgerEntryData(xdr.LedgerEntryType.CONTRACT_DATA, contract_data=entry)
        return SimpleNamespace(xdr=data.to_xdr())

    def _limits(self):
        history = [
            scval.to_struct(
                {"amount": scval.to_int128(units), "ledger_sequence": scval.to_uint32(ledger)}
            )
            for units, ledger in self.spending_history
        ]
        return scval.to_struct(
            {
                "cached_total_spent": scval.to_int128(0),
                "period_ledgers": scval.to_uint32(self.period_ledgers),
                "spending_history": scval.to_vec(history),
                "spending_limit": scval.to_int128(self.allowance),
            }
        )


def account_entry(
    account_id, balance, subentries=0, sponsoring=0, sponsored=0, in_offers=None
) -> xdr.LedgerEntryData:
    """An account on the ledger. in_offers=None: an old one, without the two later parts."""
    ext = xdr.AccountEntryExt(0)
    if in_offers is not None:
        second = xdr.AccountEntryExtensionV2(
            num_sponsored=xdr.Uint32(sponsored),
            num_sponsoring=xdr.Uint32(sponsoring),
            signer_sponsoring_i_ds=[],
            ext=xdr.AccountEntryExtensionV2Ext(0),
        )
        first = xdr.AccountEntryExtensionV1(
            liabilities=xdr.Liabilities(buying=xdr.Int64(77), selling=xdr.Int64(in_offers)),
            ext=xdr.AccountEntryExtensionV1Ext(2, v2=second),
        )
        ext = xdr.AccountEntryExt(1, v1=first)
    account = xdr.AccountEntry(
        account_id=account_id,
        balance=xdr.Int64(balance),
        seq_num=xdr.SequenceNumber(xdr.Int64(1)),
        num_sub_entries=xdr.Uint32(subentries),
        inflation_dest=None,
        flags=xdr.Uint32(0),
        home_domain=xdr.String32(b""),
        thresholds=xdr.Thresholds(b"\x01\x00\x00\x00"),
        signers=[],
        ext=ext,
    )
    return xdr.LedgerEntryData(xdr.LedgerEntryType.ACCOUNT, account=account)


def addresses(*each: str) -> xdr.SCVal:
    return scval.to_vec([scval.to_address(address) for address in each])


def unsigned_entry(envelope) -> str:
    """What a simulation asks the smart account to sign for this call."""
    call = envelope.transaction.operations[0].host_function.invoke_contract
    credentials = xdr.SorobanAddressCredentials(
        address=call.args[0].address,
        nonce=xdr.Int64(1),
        signature_expiration_ledger=xdr.Uint32(0),
        signature=scval.to_void(),
    )
    kind = xdr.SorobanAuthorizedFunctionType.SOROBAN_AUTHORIZED_FUNCTION_TYPE_CONTRACT_FN
    return xdr.SorobanAuthorizationEntry(
        credentials=xdr.SorobanCredentials(
            xdr.SorobanCredentialsType.SOROBAN_CREDENTIALS_ADDRESS_V2, address_v2=credentials
        ),
        root_invocation=xdr.SorobanAuthorizedInvocation(
            xdr.SorobanAuthorizedFunction(kind, contract_fn=call), sub_invocations=[]
        ),
    ).to_xdr()


def read_call(envelope):
    call = envelope.transaction.operations[0].host_function.invoke_contract
    args = [scval.to_native(arg) for arg in call.args]
    return call.function_name.sc_symbol.decode(), [
        arg.address if hasattr(arg, "address") else arg for arg in args
    ]


def refusal_xdr(code: str) -> str:
    """Stellar's reason for not accepting a transaction, which then never enters a ledger."""
    return xdr.TransactionResult(
        fee_charged=xdr.Int64(0),
        result=xdr.TransactionResultResult(xdr.TransactionResultCode[code]),
        ext=xdr.TransactionResultExt(0),
    ).to_xdr()


def result_xdr(succeeded: bool) -> str:
    """Stellar's record of a payment. A failed one looks like those of demo.py --prove-cap."""
    code, operations = xdr.TransactionResultCode.txSUCCESS, []
    if not succeeded:
        code = xdr.TransactionResultCode.txFAILED
        trapped = xdr.InvokeHostFunctionResult(
            xdr.InvokeHostFunctionResultCode.INVOKE_HOST_FUNCTION_TRAPPED
        )
        operation = xdr.OperationResultTr(
            xdr.OperationType.INVOKE_HOST_FUNCTION, invoke_host_function_result=trapped
        )
        operations = [xdr.OperationResult(xdr.OperationResultCode.opINNER, tr=operation)]
    return xdr.TransactionResult(
        fee_charged=xdr.Int64(FEE_CHARGED),
        result=xdr.TransactionResultResult(code, results=operations),
        ext=xdr.TransactionResultExt(0),
    ).to_xdr()
