"""Show that Stellar, not our software, stops the gateway.

These checks use the gateway's own key and skip every check in the gateway's code. They act on
the simulated customer's wallet.

--cap        sends a payment one unit above the cap, and shows that it fails on the network
--cancelled  simulates an ordinary payment after a cancel, and shows that it would fail
"""

import argparse
import copy
import json
import time

from stellar_sdk import Keypair, SorobanServer, TransactionEnvelope, scval, xdr
from stellar_sdk.exceptions import PrepareTransactionException
from stellar_sdk.soroban_rpc import GetTransactionStatus

from gateway.main import payment_asset, require_testnet
from gateway.patient_client import PatientClient
from gateway.plain_errors import no_answer, plain_errors
from gateway.sending import send
from gateway.settings import DATA, load_settings
from gateway.store import BillingRecord, Store
from tools.testnet import CUSTOMER_FILE, new_transaction

EXPLORER = "https://stellar.expert/explorer/testnet/tx/"
ORDINARY_CHARGE_UNITS = 5_000  # 0.0005, about the price of one answer

# https://developers.stellar.org/docs/tokens/stellar-asset-contract#contract-errors
NOT_ENOUGH_ALLOWANCE = 9


class Prover:
    def __init__(self):
        self.settings = load_settings()
        self.server = SorobanServer(self.settings.rpc_url, PatientClient())
        require_testnet(self.settings, self.server)
        self.gateway = Keypair.from_secret(self.settings.gateway_secret)
        self.customer = json.loads(CUSTOMER_FILE.read_text())["address"]
        asset = payment_asset(self.settings)  # the dollar: the permission in XLM is not tried
        self.dollar = asset.code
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

    def limit_and_balance(self) -> tuple:
        """The cap and the balance. A payment that Stellar refuses must not change them."""
        cap = self.read("allowance", self.customer, self.gateway.public_key)
        return cap, self.read("balance", self.customer)

    def wait_for_sent_payments(self) -> None:
        """Wait for the payments that a gateway sent just before it was stopped.

        Such a payment can change the cap in the middle of a proof. It can also take the sequence
        number of the payment that we send, and then ours never enters a ledger.
        """
        store = Store(DATA / "gateway.db")
        open_records = [
            record
            for address in store.addresses_with_open_records()
            for record in store.open_records(address)
        ]
        waiting = sum(record.state == "answered" for record in open_records)
        if waiting:
            # Nothing was sent for them, so there is nothing to wait for and the cap is unchanged.
            print(f"Answers that wait to be paid together and stay owed: {waiting}. Not sent yet.")
        sent = [record for record in open_records if record.state == "submitted"]
        while any(self.is_on_its_way(record) for record in sent):
            print("Waiting for the payment of an earlier answer, which is still on its way.")
            time.sleep(5)

    def is_on_its_way(self, record: BillingRecord) -> bool:
        """Not on the ledger yet, and by the ledger's clock it can still get there."""
        found = self.server.get_transaction(record.tx_hash)
        in_time = found.latest_ledger_close_time <= record.tx_valid_until
        return found.status == GetTransactionStatus.NOT_FOUND and in_time

    def prove_cap(self) -> None:
        self.wait_for_sent_payments()
        cap, balance = self.limit_and_balance()
        if cap == 0:
            raise SystemExit("There is no open permission. Run: python3 demo.py --keep-grant")
        if balance <= cap:
            raise SystemExit("The customer holds too little for this check to mean anything.")

        allowed = self.server.prepare_transaction(self.pull(cap))
        print(f"The cap in {self.dollar} is {cap} units. Sending a payment of {cap + 1} units.")
        self.send_and_expect(NOT_ENOUGH_ALLOWANCE, self.forced(self.pull(cap + 1), allowed))
        print("The token contract refused it. The cap and the balance did not change.")
        print(f"Reason: error {NOT_ENOUGH_ALLOWANCE} (not enough allowance)")

    def forced(
        self, payment: TransactionEnvelope, allowed: TransactionEnvelope
    ) -> TransactionEnvelope:
        """Make a payment that a simulation would refuse ready to send anyway.

        It borrows the resource settings and the approval of an allowed payment. The approval
        must name the payment we send. Otherwise Stellar stops at the approval, before any
        contract looks at the amount, and the failure says nothing about the limit.
        """
        operation = payment.transaction.operations[0]
        approval = copy.deepcopy(allowed.transaction.operations[0].auth[0])
        approval.root_invocation.function.contract_fn = operation.host_function.invoke_contract
        operation.auth = [approval]
        payment.transaction.soroban_data = allowed.transaction.soroban_data
        payment.transaction.fee = allowed.transaction.fee
        return payment

    def send_and_expect(self, error: int, payment: TransactionEnvelope) -> None:
        """Send a payment that must fail with this contract error, and without any effect.

        The error is read from what Stellar recorded for this very transaction. A payment can
        also fail for reasons that prove nothing, such as a wrong approval.
        """
        before = self.limit_and_balance()
        payment.sign(self.gateway)  # as the sender, who pays the network fee
        result = send(self.server, payment)
        if result is None:
            raise no_answer("Stellar testnet", "after a minute this payment is not on the ledger")

        print(EXPLORER + payment.hash_hex())
        errors = contract_errors(result.diagnostic_events_xdr)
        if result.status != GetTransactionStatus.FAILED or error not in errors:
            raise SystemExit(
                f"PROBLEM: this payment should have failed with contract error {error}. "
                f"Stellar recorded {result.status.value} and contract errors {sorted(errors)}."
            )
        if self.limit_and_balance() != before:
            raise SystemExit("PROBLEM: the limit or the balance changed.")

    def prove_cancelled(self) -> None:
        cap, _ = self.limit_and_balance()
        if cap > 0:
            raise SystemExit(f"PROBLEM: the cap is still {cap} units, so access is not cancelled.")
        print("The cap is 0.")
        self.simulate_and_expect({NOT_ENOUGH_ALLOWANCE: "not enough allowance"})

    def ordinary_payment(self) -> TransactionEnvelope:
        """Simulate it, but send nothing. Raises an error if Stellar would refuse it."""
        return self.server.prepare_transaction(self.pull(ORDINARY_CHARGE_UNITS))

    def simulate_and_expect(self, meanings: dict[int, str]) -> None:
        """Simulate an ordinary payment, which must be refused with one of these errors."""
        try:
            self.ordinary_payment()
        except PrepareTransactionException as refusal:
            errors = contract_errors(refusal.simulate_transaction_response.events)
        else:
            raise SystemExit("PROBLEM: this payment would succeed, so access is not cancelled.")
        if not errors & meanings.keys():
            raise SystemExit(
                f"PROBLEM: refused with errors {sorted(errors)}, which does not show that "
                "access is cancelled."
            )
        print(f"In a simulation, Stellar refuses a payment of {ORDINARY_CHARGE_UNITS} units.")
        for error in errors & meanings.keys():
            print(f"Reason: error {error} ({meanings[error]}). Nothing was sent.")


def contract_errors(diagnostic_events: list[str] | None) -> set[int]:
    """The error numbers of the contracts involved, from Stellar's record of one transaction."""
    return {
        topic.error.contract_code.uint32
        for event in diagnostic_events or []
        for topic in xdr.DiagnosticEvent.from_xdr(event).event.body.v0.topics
        if topic.type == xdr.SCValType.SCV_ERROR
        and topic.error.type == xdr.SCErrorType.SCE_CONTRACT
    }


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
