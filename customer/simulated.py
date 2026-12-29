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
from stellar_sdk import Asset, Keypair, SorobanServer, scval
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
# 0.5 XLM. One answer needs a cap of about 0.11, nearly all of it for the highest possible fee.
XLM_GRANT_UNITS = 5_000_000
SEVEN_DAYS_IN_LEDGERS = 120_960  # one ledger takes about five seconds
QUESTIONS = ["How do I pay for this answer?", "Who can stop the payments?"]
# As many as the gateway of `demo.py --shared-payment` takes with one payment.
SHARED_QUESTIONS = [
    "What is a ledger?",
    "What is a trustline?",
    "What is a stroop?",
    "What is an allowance?",
    "Who pays the network fee?",
]
XLM_QUESTION = "Can I pay for this answer in XLM?"


class Customer:
    def __init__(self, config: dict):
        self.key = Keypair.from_secret(json.loads(KEY_FILE.read_text())["secret"])
        self._config = config
        self._client = PatientClient()
        self._server = SorobanServer(config["rpc_url"], self._client)
        self._dollar = self._token(config["assets"][0]["contract"])
        # XLM's contract has one address on a network, so a cancel needs no gateway to name it.
        self._xlm = self._token(Asset.native().contract_id(config["network_passphrase"]))

    def _token(self, contract: str) -> ContractClient:
        config = self._config
        return ContractClient(
            contract, config["rpc_url"], config["network_passphrase"], self._client
        )

    def approve(self, units: int, lifetime_ledgers: int, in_xlm: bool = False) -> str:
        """Set how much the gateway may take, and until which ledger. 0 cancels."""
        live_until = self._server.get_latest_ledger().sequence + lifetime_ledgers
        call = (self._xlm if in_xlm else self._dollar).invoke(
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

    def cancel(self) -> list[str]:
        """Close the permission in dollars and the one in XLM. Returns both links.

        Also when this run gave none in XLM: one of an earlier run can still be open.
        """
        return [self.approve(0, 0), self.approve(0, 0, in_xlm=True)]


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


def sign_in_and_allow(gateway: str) -> tuple[dict, Customer, str]:
    """Steps 1 and 2 of both demonstrations. Returns the gateway's config, the customer, its token."""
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
    return config, customer, token


def run_demo(gateway: str, keep_grant: bool) -> None:
    config, customer, token = sign_in_and_allow(gateway)
    asset = config["assets"][0]["code"]

    show_paid_answers(gateway, token, asset, first_step=3)
    allowed_xlm = show_answer_paid_in_xlm(gateway, token, customer, config)

    if keep_grant:
        kept = "permissions" if allowed_xlm else "permission"
        print(f"7. Kept the {kept} open, as asked. The customer's gateway token is:")
        print(f"   {token}")
        return

    links = customer.cancel()
    if allowed_xlm:
        print(f"7. Cancelled both permissions, for {asset} and for XLM, directly on Stellar")
    else:
        print(
            f"7. Cancelled the permission for {asset} directly on Stellar, "
            "and any for XLM that an earlier run left open"
        )
    for link in links:
        print(f"   {link}")
    show_refusal(gateway, token, step=8)
    print("\nTo see a daily budget in the user's own smart account, stop the gateway with Ctrl+C.")
    print("Then run: python3 demo.py --smart-account")


def run_shared_demo(gateway: str, keep_grant: bool) -> None:
    """One payment for five answers, and what happens to an answer that waits at a cancel."""
    config, customer, token = sign_in_and_allow(gateway)
    asset = config["assets"][0]["code"]

    payment = show_shared_payment(gateway, token, config, first_step=3)
    show_fee_of_single_payments(payment)

    reply = ask(openai_client(gateway, token), "One more?")
    waiting = record_of(gateway, token, reply.id)
    print("5. Asked a sixth question. Its answer waits for the next payment")
    print(f"   AI cost {waiting['ai_cost']} {asset}, not paid yet")

    if keep_grant:
        seconds = load_settings().pay_after_seconds
        print("6. Kept the permission open, as asked. The gateway pays the sixth answer when it")
        print(f"   has waited {seconds} seconds. The customer's gateway token is:")
        print(f"   {token}")
        return

    links = customer.cancel()
    print(
        f"6. Cancelled the permission for {asset} directly on Stellar, "
        "and any for XLM that an earlier run left open"
    )
    for link in links:
        print(f"   {link}")
    show_refusal(gateway, token, step=7, code="unpaid_balance")
    print(f"   The sixth answer stays owed: {waiting['ai_cost']} {asset} and a network fee.")
    print("   The gateway takes it before the next answer, once a permission is given again.")


def show_shared_payment(gateway: str, token: str, config: dict, first_step: int) -> dict:
    """Two steps: five answers that wait, and the one payment for them. Returns its record.

    That is the record of the newest answer, which carries the fee of the payment.
    """
    asset = config["assets"][0]["code"]
    count = len(SHARED_QUESTIONS)
    if config.get("answers_per_payment") != count:
        raise SystemExit(
            f"This demonstration needs a gateway that pays for {count} answers at once. "
            "Run: python3 demo.py --shared-payment"
        )
    client = openai_client(gateway, token)
    print(f"{first_step}. Asked {count} questions. The gateway pays for {count} answers at once")
    for number, question in enumerate(SHARED_QUESTIONS, start=1):
        reply = ask(client, question)
        record = record_of(gateway, token, reply.id)
        last = number == count
        print(f"   {question} AI cost {record['ai_cost']} {asset}, ", end="")
        print("the last one: the payment is made now" if last else "waits to be paid")

    paid = wait_until_paid(gateway, token, reply.id)
    together = [each for each in usage_of(gateway, token) if each["tx_hash"] == paid["tx_hash"]]
    ai_cost = sum(Decimal(each["ai_cost"]) for each in together)
    total = sum(Decimal(each["total"]) for each in together)
    print(f"{first_step + 1}. One payment took the money for {len(together)} answers")
    print(f"   {paid['explorer_url']}")
    print(
        f"   AI cost of {len(together)} answers {ai_cost} + one network fee "
        f"{paid['network_fee']} = {total} {asset}"
    )
    credit = Decimal(paid["fee_credit"])
    if credit:
        print(
            "   Credit from an earlier payment, which cost less than estimated, "
            f"lowered this fee by {paid['fee_credit']}"
        )
    each_fee = Decimal(paid["network_fee"]) / len(together)
    after_credit = ", after that credit" if credit else ""
    print(f"   Network fee for each answer{after_credit}: {each_fee:f} {asset}")
    return paid


def record_of(gateway: str, token: str, request_id: str) -> dict:
    """The record of an answer that has just arrived. Its AI cost is known, its fee is not."""
    return next(each for each in usage_of(gateway, token) if each["id"] == request_id)


def show_fee_of_single_payments(paid: dict) -> None:
    """Compare with a payment for each answer, and say what of that Stellar told us."""
    count = len(SHARED_QUESTIONS)
    charged = paid["fee_actual_stroops"]
    print(f"   Measured: Stellar charged {charged} stroops for this payment (1 XLM = 10,000,000).")
    print(
        "   Worked out, not measured: a payment for one answer is the same call with a smaller\n"
        f"   amount, so we take its fee to be the same. {count} such payments would then cost\n"
        f"   {count} x {charged} = {count * charged} stroops: {charged} for each answer, "
        f"against {Decimal(charged) / count:f} with this one payment."
    )


def usage_of(gateway: str, token: str) -> list[dict]:
    """This wallet's latest records, newest first."""
    headers = {"Authorization": f"Bearer {token}"}
    return requests.get(f"{gateway}/v1/usage", headers=headers, timeout=60).json()["records"]


def show_paid_answers(gateway: str, token: str, asset: str, first_step: int) -> None:
    client = openai_client(gateway, token)
    for number, question in enumerate(QUESTIONS, start=first_step):
        reply = ask(client, question)
        print(f"{number}. Asked: {question}")
        show_payment(gateway, token, reply, asset)


def show_payment(gateway: str, token: str, reply, asset: str) -> dict:
    """Print the answer and, once Stellar has it, what was paid for it. Returns the record."""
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
    return record


def show_answer_paid_in_xlm(gateway: str, token: str, customer: Customer, config: dict) -> bool:
    """Steps 5 and 6. A price that is missing or old must not end the demonstration.

    Returns whether a permission in XLM was given, which step 7 has to name.
    """
    if "XLM" not in [asset["code"] for asset in config["assets"]]:
        print(
            "5. Left out the payment in XLM (steps 5 and 6): "
            "the gateway offers no payment in XLM now."
        )
        return False
    link = customer.approve(XLM_GRANT_UNITS, SEVEN_DAYS_IN_LEDGERS, in_xlm=True)
    print(f"5. Allowed the gateway to take up to 0.50 XLM for seven days\n   {link}")
    try:
        reply = ask(openai_client(gateway, token), XLM_QUESTION, pay_in="XLM")
    except openai.APIStatusError as error:
        if error.code != "price_unavailable":
            raise
        print(f"6. Asked to pay in XLM and was refused: {error.body['message']}")
        return True
    print(f"6. Asked: {XLM_QUESTION}")
    record = show_payment(gateway, token, reply, "XLM")
    print(
        f"   Price used: 1 XLM = {short_price(record['asset_usd'])} dollars, "
        f"which the price feed on Stellar published at {record['rate_time']}"
    )
    return True


def short_price(price: str) -> str:
    """Cut a price to six decimals, never rounded, as the page does: the gateway sends fourteen."""
    whole, point, decimals = price.partition(".")
    return whole + point + decimals[:6]


def show_refusal(
    gateway: str, token: str, step: int, code: str = "insufficient_permission"
) -> None:
    try:
        ask(openai_client(gateway, token), "One more?")
    except openai.APIStatusError as error:
        if error.code != code:
            raise
        print(f"{step}. Asked again and was refused: {error.body['message']}")
    else:
        raise SystemExit("The gateway answered after the permission was cancelled.")


def openai_client(gateway: str, token: str) -> openai.OpenAI:
    # Retries are off so that a refusal is shown as the gateway first gave it.
    return openai.OpenAI(base_url=f"{gateway}/v1", api_key=token, max_retries=0)


def ask(client: openai.OpenAI, question: str, pay_in: str | None = None):
    """Ask one question. Without an asset to pay in, the gateway takes its dollar."""
    return client.chat.completions.create(
        model="demo-model",
        messages=[{"role": "user", "content": question}],
        extra_headers={"X-Payment-Asset": pay_in} if pay_in else None,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cancel", action="store_true")
    parser.add_argument("--keep-grant", action="store_true")
    parser.add_argument("--shared-payment", action="store_true")
    options = parser.parse_args()

    if options.cancel:
        try:  # not exists(): Python 3.14 answers False for a file of another user
            saved = SAVED_CONFIG.read_text()
        except FileNotFoundError:
            raise SystemExit("There is nothing to cancel yet. Run python3 demo.py first.") from None
        with say_if_still_open():
            links = Customer(json.loads(saved)).cancel()
        print("Cancelled directly on Stellar, without the gateway, in dollars and in XLM:")
        print("\n".join(links))
    else:
        demo = run_shared_demo if options.shared_payment else run_demo
        demo(f"http://localhost:{load_settings().port}", options.keep_grant)


if __name__ == "__main__":
    with plain_errors():
        main()
