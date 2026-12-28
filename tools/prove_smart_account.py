"""The Layer 2 forms of tools/prove.py: Stellar, not our software, stops the gateway.

They use the gateway's own key, skip every check in the gateway's code, and act on the
simulated customer's smart account.

--cap        sends a payment one unit above the daily budget, and shows that it fails
--recipient  sends an ordinary payment to the gateway's own address, and shows that it fails
--cancelled  simulates an ordinary payment after the rule was removed, and shows the refusal
"""

import argparse
import json

from stellar_sdk import TransactionEnvelope, scval
from stellar_sdk.auth import authorize_entry
from stellar_sdk.contract import ContractClient
from stellar_sdk.exceptions import PrepareTransactionException

from customer.smart_account import ACCOUNT_FILE
from gateway.patient_client import PatientClient
from gateway.payments.smart_account import budget_left, prepare_signed, smart_account_signer
from gateway.plain_errors import plain_errors
from tools.prove import ORDINARY_CHARGE_UNITS, Prover

# OpenZeppelin's error numbers.
RULE_NOT_FOUND = 3000
RULE_DOES_NOT_APPLY = 3002
OVER_BUDGET = 3221
WRONG_RECIPIENT = 3245


class SmartAccountProver(Prover):
    def __init__(self):
        super().__init__()
        try:  # not exists(): Python 3.14 answers False for a file of another user
            saved = json.loads(ACCOUNT_FILE.read_text())
        except FileNotFoundError:
            raise SystemExit(
                "There is no smart account yet. Run: python3 demo.py --smart-account"
            ) from None
        self.account, self.rule_id = saved["account"], saved["rule_id"]
        self.signer = smart_account_signer(
            self.account, self.rule_id, self.gateway, self.settings.ed25519_verifier
        )

    def transfer(self, units: int, to: str) -> TransactionEnvelope:
        return self.build(
            "transfer",
            scval.to_address(self.account),
            scval.to_address(to),
            scval.to_int128(units),
        )

    def ordinary_payment(self) -> TransactionEnvelope:
        """Sign and simulate it, but send nothing. Raises an error if Stellar would refuse it."""
        payment = self.transfer(ORDINARY_CHARGE_UNITS, self.settings.receiver_address)
        return prepare_signed(self.server, payment, self.signer, self.settings.network_passphrase)

    def allowed_payment(self) -> TransactionEnvelope:
        try:
            return self.ordinary_payment()
        except PrepareTransactionException as error:
            raise SystemExit(
                "In a simulation, Stellar refuses an ordinary payment, so this check would prove "
                "nothing now. First run: python3 demo.py --smart-account --keep-grant"
            ) from error

    def read_limits(self) -> tuple[dict, int]:
        """The policy's record of the budget and the payments so far, and the latest ledger."""
        policy = ContractClient(
            self.settings.spending_limit_policy,
            self.settings.rpc_url,
            self.settings.network_passphrase,
            PatientClient(),
        )
        args = [scval.to_uint32(self.rule_id), scval.to_address(self.account)]
        call = policy.invoke("get_spending_limit_data", args)
        return scval.to_native(call.result()), call.simulation.latest_ledger

    def limit_and_balance(self) -> tuple:
        """The budget with the payments so far, and the balance."""
        limits, _ = self.read_limits()
        return limits, self.read("balance", self.account)

    def prove_cap(self) -> None:
        self.wait_for_sent_payments()
        allowed = self.allowed_payment()
        left = budget_left(*self.read_limits())
        if self.read("balance", self.account) <= left:
            raise SystemExit("The account holds too little for this check to mean anything.")

        print(f"The budget left is {left} units. Sending a payment of {left + 1} units.")
        too_much = self.transfer(left + 1, self.settings.receiver_address)
        self.send_and_expect(OVER_BUDGET, self.forced(too_much, allowed))
        print(f"Reason: error {OVER_BUDGET} (spending limit exceeded)")

    def prove_recipient(self) -> None:
        self.wait_for_sent_payments()
        allowed = self.allowed_payment()
        own_address = self.gateway.public_key
        print(f"Sending {ORDINARY_CHARGE_UNITS} units, which is within the budget, to the")
        print(f"gateway's own address {own_address}")
        to_itself = self.transfer(ORDINARY_CHARGE_UNITS, own_address)
        self.send_and_expect(WRONG_RECIPIENT, self.forced(to_itself, allowed))
        print(f"Reason: error {WRONG_RECIPIENT} (recipient not allowed)")
        print("It was signed with the gateway's key, so a thief who has that key could not make")
        print("this payment either.")

        self.allowed_payment()  # stops with a message if Stellar would refuse it
        print("In a simulation, the same payment to the receiving address is still allowed.")

    def send_and_expect(self, error: int, payment: TransactionEnvelope) -> None:
        super().send_and_expect(error, payment)
        print("The policy refused it. The spending history and the balance did not change.")

    def forced(
        self, payment: TransactionEnvelope, allowed: TransactionEnvelope
    ) -> TransactionEnvelope:
        """The same as in Layer 1, but here the approval carries a signature, so sign it again.

        It keeps its one-time number (nonce), which the borrowed resource settings name.
        """
        operation = super().forced(payment, allowed).transaction.operations[0]
        expiry = operation.auth[0].credentials.address_v2.signature_expiration_ledger.uint32
        passphrase = self.settings.network_passphrase
        operation.auth = [authorize_entry(operation.auth[0], self.signer, expiry, passphrase)]
        return payment

    def prove_cancelled(self) -> None:
        self.simulate_and_expect(
            {
                RULE_NOT_FOUND: "the account has no such rule any more",
                RULE_DOES_NOT_APPLY: "the rule has expired, or is not for this token",
            }
        )


def main() -> None:
    parser = argparse.ArgumentParser()
    check = parser.add_mutually_exclusive_group(required=True)
    for name in ("cap", "recipient", "cancelled"):
        check.add_argument(f"--{name}", action="store_true")
    options = parser.parse_args()
    if options.cap:
        SmartAccountProver().prove_cap()
    elif options.recipient:
        SmartAccountProver().prove_recipient()
    else:
        SmartAccountProver().prove_cancelled()


if __name__ == "__main__":
    with plain_errors():
        main()
