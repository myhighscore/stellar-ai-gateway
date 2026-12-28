"""Show that Stellar, not our software, stops the gateway.

These checks use the gateway's own key and skip every check in the gateway's code. They act on
the simulated customer's wallet.

--cap        sends a payment one unit above the cap, and shows that it fails on the network
--cancelled  tries an ordinary payment after a cancel, and shows that Stellar refuses it
"""

import argparse
import json

from stellar_sdk import Keypair, SorobanServer, scval, xdr
from stellar_sdk.exceptions import PrepareTransactionException
from stellar_sdk.soroban_rpc import GetTransactionResponse, GetTransactionStatus

from gateway.main import payment_asset
from gateway.patient_client import PatientClient
from gateway.plain_errors import no_answer, plain_errors
from gateway.settings import load_settings
from tools.testnet import CUSTOMER_FILE, new_transaction

EXPLORER = "https://stellar.expert/explorer/testnet/tx/"
ORDINARY_CHARGE_UNITS = 5_000  # 0.0005, about the price of one answer


class Prover:
    def __init__(self):
        self.settings = load_settings()
        self.server = SorobanServer(self.settings.rpc_url, PatientClient())
        self.gateway = Keypair.from_secret(self.settings.gateway_secret)
        self.customer = json.loads(CUSTOMER_FILE.read_text())["address"]
        asset = payment_asset(self.settings)
        self.contract = asset.contract_id(self.settings.network_passphrase)

    def build(self, function: str, *args: xdr.SCVal):
        return (
            new_transaction(self.server, self.settings, self.gateway)
            .append_invoke_contract_function_op(self.contract, function, list(args))
            .build()
        )

    def pull(self, units: int):
        return self.build(
            "transfer_from",
            scval.to_address(self.gateway.public_key),
            scval.to_address(self.customer),
            scval.to_address(self.settings.receiver_address),
            scval.to_int128(units),
        )

    def read(self, function: str, *addresses: str) -> int:
        call = self.build(function, *[scval.to_address(address) for address in addresses])
        return scval.from_int128(self.server.simulate_transaction(call).results[0].xdr)

    def prove_cap(self) -> None:
        cap = self.read("allowance", self.customer, self.gateway.public_key)
        balance = self.read("balance", self.customer)
        if cap == 0:
            raise SystemExit("There is no open permission. Run: python3 demo.py --keep-grant")
        if balance <= cap:
            raise SystemExit("The customer holds too little for this check to mean anything.")

        # A simulation would refuse this payment before it reached the network. So take the
        # resource settings of an allowed payment and use them for the one above the cap.
        allowed = self.server.prepare_transaction(self.pull(cap))
        too_much = self.pull(cap + 1)
        too_much.transaction.soroban_data = allowed.transaction.soroban_data
        too_much.transaction.fee = allowed.transaction.fee
        too_much.transaction.operations[0].auth = allowed.transaction.operations[0].auth
        too_much.sign(self.gateway)
        sent = self.server.send_transaction(too_much)
        result = self.server.poll_transaction(sent.hash, 60)

        print(f"The cap is {cap} units. Sent a payment of {cap + 1} units.")
        print(EXPLORER + sent.hash)
        if not refused_by_contract(result):
            raise SystemExit("PROBLEM: the token contract did not refuse this payment.")
        cap_after = self.read("allowance", self.customer, self.gateway.public_key)
        balance_after = self.read("balance", self.customer)
        if (cap_after, balance_after) != (cap, balance):
            raise SystemExit("PROBLEM: the cap or the balance changed.")
        print("The token contract refused it. The cap and the balance did not change.")
        print(f"Reason: {self.refusal_reason(cap + 1)} (9 means: not enough allowance)")

    def prove_cancelled(self) -> None:
        reason = self.refusal_reason(ORDINARY_CHARGE_UNITS)
        if reason is None:
            raise SystemExit("PROBLEM: this payment would succeed, so access is not cancelled.")
        print(f"Stellar refuses an ordinary payment of {ORDINARY_CHARGE_UNITS} units.")
        print(f"Reason: {reason} (9 means: not enough allowance)")

    def refusal_reason(self, units: int) -> str | None:
        """Simulate a payment. Returns Stellar's reason for refusing it, or None."""
        try:
            self.server.prepare_transaction(self.pull(units))
        except PrepareTransactionException as error:
            return error.simulate_transaction_response.error.splitlines()[0]
        return None


def refused_by_contract(result: GetTransactionResponse) -> bool:
    """True when the contract itself said no, not when the payment ran out of resources."""
    if result.status == GetTransactionStatus.NOT_FOUND:
        raise no_answer("Stellar testnet", "after a minute this payment is not on the ledger")
    if result.status == GetTransactionStatus.SUCCESS:
        return False
    outcome = xdr.TransactionResult.from_xdr(result.result_xdr).result.results[0]
    code = outcome.tr.invoke_host_function_result.code
    return code == xdr.InvokeHostFunctionResultCode.INVOKE_HOST_FUNCTION_TRAPPED


def main() -> None:
    parser = argparse.ArgumentParser()
    check = parser.add_mutually_exclusive_group(required=True)
    check.add_argument("--cap", action="store_true")
    check.add_argument("--cancelled", action="store_true")
    if parser.parse_args().cap:
        Prover().prove_cap()
    else:
        Prover().prove_cancelled()


if __name__ == "__main__":
    with plain_errors():
        main()
