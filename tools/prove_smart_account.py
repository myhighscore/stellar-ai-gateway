"""The Layer 2 forms of tools/prove.py: Stellar, not our software, stops the gateway.

They use the gateway's own key, skip every check in the gateway's code, and act on the
simulated customer's smart account.

--cap        sends a payment one unit above the daily budget, and shows that it fails
--recipient  sends an ordinary payment to the gateway's own address, and shows that it fails
--cancelled  tries an ordinary payment after the rule was removed, and shows the refusal
"""

import argparse
import copy
import json

from stellar_sdk import TransactionEnvelope, scval, xdr
from stellar_sdk.auth import authorize_entry
from stellar_sdk.contract import ContractClient
from stellar_sdk.exceptions import PrepareTransactionException
from stellar_sdk.soroban_rpc import GetTransactionStatus

from customer.smart_account import ACCOUNT_FILE
from gateway.patient_client import PatientClient
from gateway.payments.smart_account import budget_left, prepare_signed, smart_account_signer
from tools.prove import EXPLORER, ORDINARY_CHARGE_UNITS, Prover, refused_by_contract

# OpenZeppelin's error numbers.
RULE_NOT_FOUND = 3000
RULE_EXPIRED = 3002
OVER_BUDGET = 3221
WRONG_RECIPIENT = 3245


class SmartAccountProver(Prover):
    def __init__(self):
        super().__init__()
        if not ACCOUNT_FILE.exists():
            raise SystemExit("There is no smart account yet. Run: python3 demo.py --smart-account")
        saved = json.loads(ACCOUNT_FILE.read_text())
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
                "An ordinary payment is not allowed now, so there is no permission to test. "
                "Run: python3 demo.py --smart-account --keep-grant"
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

    def prove_cap(self) -> None:
        allowed = self.allowed_payment()
        left = budget_left(*self.read_limits())
        if self.read("balance", self.account) <= left:
            raise SystemExit("The account holds too little for this check to mean anything.")

        print(f"The budget left is {left} units. Sending a payment of {left + 1} units.")
        too_much = self.forced(allowed, left + 1, self.settings.receiver_address)
        self.send_and_expect(OVER_BUDGET, too_much)
        print(f"Reason: error {OVER_BUDGET} (spending limit exceeded)")

    def prove_recipient(self) -> None:
        allowed = self.allowed_payment()
        own_address = self.gateway.public_key
        print(f"Sending {ORDINARY_CHARGE_UNITS} units, which is within the budget, to the")
        print(f"gateway's own address {own_address}")
        to_itself = self.forced(allowed, ORDINARY_CHARGE_UNITS, own_address)
        self.send_and_expect(WRONG_RECIPIENT, to_itself)
        print(f"Reason: error {WRONG_RECIPIENT} (recipient not allowed)")
        print("So a thief with the gateway's key could not take the money.")

        self.allowed_payment()  # stops with a message if Stellar would refuse it
        print("The same payment to the receiving address is still allowed. It was not sent.")

    def send_and_expect(self, error: int, payment: TransactionEnvelope) -> None:
        """Send a payment that a policy must refuse with this error, without any effect."""
        limits, _ = self.read_limits()
        balance = self.read("balance", self.account)

        payment.sign(self.gateway)
        sent = self.server.send_transaction(payment)
        result = self.server.poll_transaction(sent.hash, 60)

        print(EXPLORER + sent.hash)
        if (
            result.status != GetTransactionStatus.FAILED
            or not refused_by_contract(result)
            or error not in contract_errors(result.diagnostic_events_xdr)
        ):
            raise SystemExit(f"PROBLEM: no policy refused this payment with error {error}.")
        limits_after, _ = self.read_limits()
        if (limits_after, self.read("balance", self.account)) != (limits, balance):
            raise SystemExit("PROBLEM: the budget or the balance changed.")
        print("The policy refused it. The spending history and the balance did not change.")

    def forced(self, allowed: TransactionEnvelope, units: int, to: str) -> TransactionEnvelope:
        """A payment that a simulation would refuse, made ready to send anyway.

        It borrows the resource settings of an allowed payment. Those name the one-time number
        (nonce) in that payment's approval, so the approval is reused too: for the new payment,
        and signed again.
        """
        payment = self.transfer(units, to)
        call = payment.transaction.operations[0].host_function.invoke_contract
        approval = copy.deepcopy(allowed.transaction.operations[0].auth[0])
        approval.root_invocation.function.contract_fn = call
        expiry = approval.credentials.address_v2.signature_expiration_ledger.uint32
        passphrase = self.settings.network_passphrase

        payment.transaction.operations[0].auth = [
            authorize_entry(approval, self.signer, expiry, passphrase)
        ]
        payment.transaction.soroban_data = allowed.transaction.soroban_data
        payment.transaction.fee = allowed.transaction.fee
        return payment

    def prove_cancelled(self) -> None:
        try:
            self.ordinary_payment()
        except PrepareTransactionException as error:
            reasons = contract_errors(error.simulate_transaction_response.events)
        else:
            raise SystemExit("PROBLEM: this payment would succeed, so access is not cancelled.")
        if not reasons & {RULE_NOT_FOUND, RULE_EXPIRED}:
            raise SystemExit(
                f"PROBLEM: refused with errors {sorted(reasons)}, which does not show that "
                "access is cancelled."
            )
        print(f"Stellar refuses an ordinary payment of {ORDINARY_CHARGE_UNITS} units.")
        print(
            f"Reason: error {min(reasons)} "
            f"({RULE_NOT_FOUND}: the rule was removed, {RULE_EXPIRED}: it has expired)"
        )


def contract_errors(diagnostic_events: list[str] | None) -> set[int]:
    """The error numbers of the contracts involved. The error message itself has none."""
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
    main()
