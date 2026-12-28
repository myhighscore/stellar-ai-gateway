"""The simulated customer: a program with its own wallet that uses the gateway like anyone else.

It talks to the gateway only through its public API, and to Stellar directly. The gateway
never imports this file and never sees this wallet's key.
"""

import argparse
import base64
import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal

import openai
import requests
from stellar_sdk import Keypair, SorobanServer, scval
from stellar_sdk.contract import ContractClient
from stellar_sdk.contract.exceptions import TransactionStillPendingError
from stellar_sdk.exceptions import SdkError

from gateway.patient_client import PatientClient
from gateway.payments.allowance import INCLUSION_FEE_STROOPS
from gateway.plain_errors import no_answer, plain_errors
from gateway.sending import submit
from gateway.settings import ROOT, load_settings

KEY_FILE = ROOT / "data" / "demo_customer.json"
SAVED_CONFIG = ROOT / "data" / "demo_config.json"
EXPLORER = "https://stellar.expert/explorer/testnet/tx/"
GRANT_UNITS = 1_000_000  # 0.10
SEVEN_DAYS_IN_LEDGERS = 120_960  # one ledger takes about five seconds
QUESTIONS = ["How do I pay for this answer?", "Who can stop the payments?"]


class Customer:
    def __init__(self, config: dict):
        self.key = Keypair.from_secret(json.loads(KEY_FILE.read_text())["secret"])
        self._config = config
        client = PatientClient()
        self._server = SorobanServer(config["rpc_url"], client)
        self._token_contract = ContractClient(
            config["assets"][0]["contract"], config["rpc_url"], config["network_passphrase"], client
        )

    def approve(self, units: int, lifetime_ledgers: int) -> str:
        """Set how much the gateway may take, and until which ledger. 0 cancels."""
        live_until = self._server.get_latest_ledger().sequence + lifetime_ledgers
        call = self._token_contract.invoke(
            "approve",
            [
                scval.to_address(self.key.public_key),
                scval.to_address(self._config["gateway_address"]),
                scval.to_int128(units),
                scval.to_uint32(live_until),
            ],
            source=self.key.public_key,
            signer=self.key,
            base_fee=INCLUSION_FEE_STROOPS,
        )
        submit(call)
        return EXPLORER + call.built_transaction.hash_hex()

    def cancel(self) -> str:
        return self.approve(0, 0)


@contextmanager
def say_if_still_open() -> Iterator[None]:
    """Put this around a cancel. If it fails, say first what that means for the user's money."""
    try:
        yield
    except TransactionStillPendingError:  # it was sent, and can still enter a ledger
        print("The cancel is not confirmed. The gateway's permission may still be open.")
        raise
    except SdkError:  # it may have been closed before, which we cannot see without Stellar
        print("Not cancelled now. The gateway's permission may still be open. Try again.")
        raise


def sign_in(gateway: str, key: Keypair) -> str:
    challenge = post(f"{gateway}/auth/challenge", {"address": key.public_key})
    signature = base64.b64encode(key.sign_message(challenge["message"])).decode()
    answer = {"challenge_id": challenge["challenge_id"], "signature": signature}
    return post(f"{gateway}/auth/token", answer)["token"]


def post(url: str, body: dict, token: str | None = None) -> dict:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    # Longer than the minute that the gateway waits for the test money to arrive.
    reply = requests.post(url, json=body, headers=headers, timeout=90)
    reply.raise_for_status()
    return reply.json()


def wait_until_paid(gateway: str, token: str, request_id: str) -> dict:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        usage = requests.get(
            f"{gateway}/v1/usage", headers={"Authorization": f"Bearer {token}"}, timeout=60
        ).json()
        for record in usage.get("records", []):
            if record["id"] == request_id and record["state"] == "paid":
                return record
        time.sleep(1)
    raise no_answer(
        "Stellar testnet", f"no confirmation of the payment for {request_id} came within a minute"
    )


def run_demo(gateway: str, keep_grant: bool) -> None:
    config = requests.get(f"{gateway}/config", timeout=60).json()
    # Kept so that --cancel works while the gateway is switched off.
    SAVED_CONFIG.write_text(json.dumps(config, indent=2))
    customer = Customer(config)
    asset = config["assets"][0]["code"]
    print(f"\nSimulated customer {customer.key.public_key}")

    token = sign_in(gateway, customer.key)
    print("1. Signed in with the wallet and received a gateway token")

    link = customer.approve(GRANT_UNITS, SEVEN_DAYS_IN_LEDGERS)
    print(f"2. Allowed the gateway to take up to 0.10 {asset} for seven days\n   {link}")

    show_paid_answers(gateway, token, asset, first_step=3)

    if keep_grant:
        print("5. Kept the permission open, as asked. The customer's gateway token is:")
        print(f"   {token}")
        return

    link = customer.cancel()
    print(f"5. Cancelled the permission directly on Stellar\n   {link}")
    show_refusal(gateway, token, step=6)
    print("\nTo see a daily budget in the user's own smart account, stop the gateway with Ctrl+C.")
    print("Then run: python3 demo.py --smart-account")


def show_paid_answers(gateway: str, token: str, asset: str, first_step: int) -> None:
    client = openai_client(gateway, token)
    for number, question in enumerate(QUESTIONS, start=first_step):
        reply = ask(client, question)
        print(f"{number}. Asked: {question}")
        print(f"   {reply.choices[0].message.content[:60]}...")
        record = wait_until_paid(gateway, token, reply.id)
        print(
            f"   AI cost {record['ai_cost']} + network fee {record['network_fee']} "
            f"= {record['total']} {asset}"
        )
        if Decimal(record["fee_credit"]):
            print(
                "   Credit from an earlier payment, which cost less than estimated, "
                f"lowered this fee by {record['fee_credit']}"
            )
        print(f"   {record['explorer_url']}")


def show_refusal(gateway: str, token: str, step: int) -> None:
    try:
        ask(openai_client(gateway, token), "One more?")
    except openai.APIStatusError as error:
        if error.code != "insufficient_permission":
            raise
        print(f"{step}. Asked again and was refused: {error.body['message']}")
    else:
        raise SystemExit("The gateway answered after the permission was cancelled.")


def openai_client(gateway: str, token: str) -> openai.OpenAI:
    # Retries are off so that a refusal is shown as the gateway first gave it.
    return openai.OpenAI(base_url=f"{gateway}/v1", api_key=token, max_retries=0)


def ask(client: openai.OpenAI, question: str):
    return client.chat.completions.create(
        model="demo-model", messages=[{"role": "user", "content": question}]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cancel", action="store_true")
    parser.add_argument("--keep-grant", action="store_true")
    options = parser.parse_args()

    if options.cancel:
        try:  # not exists(): Python 3.14 answers False for a file of another user
            saved = SAVED_CONFIG.read_text()
        except FileNotFoundError:
            raise SystemExit("There is nothing to cancel yet. Run python3 demo.py first.") from None
        with say_if_still_open():
            link = Customer(json.loads(saved)).cancel()
        print(f"Cancelled directly on Stellar, without the gateway:\n{link}")
    else:
        run_demo(f"http://localhost:{load_settings().port}", options.keep_grant)


if __name__ == "__main__":
    with plain_errors():
        main()
