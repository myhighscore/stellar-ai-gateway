"""Connect a signed-in wallet to its smart account (Layer 2).

The gateway gives the user a single-use code. Only the owner of a smart account can add a rule
to it, so a rule named with that code proves that this user controls the account.
"""

import secrets
import time
from collections.abc import Callable

from fastapi import APIRouter, Depends
from stellar_sdk import Address, Keypair, StrKey

from gateway.auth import iso_time
from gateway.errors import GatewayError, invalid_request
from gateway.payments.smart_account import SmartAccountPayment, is_expired
from gateway.settings import Settings
from gateway.store import Store

CODE_LIFETIME_SECONDS = 10 * 60
LARGEST_RULE_ID = 2**32 - 1
ONE_DAY_IN_LEDGERS = 17_280  # one ledger takes about five seconds


class Linking:
    def __init__(
        self,
        payment: SmartAccountPayment,
        store: Store,
        settings: Settings,
        asset: str,
        token_contract: str,
    ):
        self._payment = payment
        self._store = store
        self._asset = asset
        self._program_hash = settings.account_wasm_hash
        self._context = ["CallContract", Address(token_contract)]
        gateway_key = Keypair.from_secret(settings.gateway_secret).raw_public_key()
        self._signers = [["External", Address(settings.ed25519_verifier), gateway_key]]
        self._policies = sorted([settings.spending_limit_policy, settings.recipient_policy])
        self._recipient_policy = settings.recipient_policy
        self._recipients = [Address(settings.receiver_address)]

    def router(self, signed_in_wallet: Callable, json_body: Callable) -> APIRouter:
        router = APIRouter()

        @router.post("/v1/permission/code")
        def code(user: str = Depends(signed_in_wallet)) -> dict:
            return self.create_code(user)

        @router.post("/v1/permission/link")
        def link(user: str = Depends(signed_in_wallet), body: dict = Depends(json_body)) -> dict:
            return self.link(user, body.get("account"), body.get("rule_id"))

        return router

    def create_code(self, user: str) -> dict:
        code = "gw-" + secrets.token_hex(8)
        expires_at = int(time.time()) + CODE_LIFETIME_SECONDS
        self._store.add_rule_code(code, user, expires_at)
        return {"rule_name": code, "expires_at": iso_time(expires_at)}

    def link(self, user: str, account: object, rule_id: object) -> dict:
        if not isinstance(account, str) or not StrKey.is_valid_contract(account):
            raise invalid_request("account must be a smart account address starting with C.")
        # type() rather than isinstance(), because True counts as an int in Python.
        if type(rule_id) is not int or not 0 <= rule_id <= LARGEST_RULE_ID:
            raise invalid_request("rule_id must be the number of a rule on that account.")

        code = self._check_rule(user, account, rule_id)
        if not self._store.swap_rule_code_for_link(code, user, self._asset, account, rule_id):
            raise _wrong_name()
        return {"payer": account, "status": "linked"}

    def _check_rule(self, user: str, account: str, rule_id: int) -> str:
        """Refuse unless every field is what we expect. Returns the code in the rule's name."""
        # First of all, because another program could answer anything to the questions below.
        if self._payment.program_hash(account) != self._program_hash:
            raise _wrong("program hash", "The account must run the program named in /config.")
        rule, latest_ledger = self._payment.read_rule(account, rule_id)
        if rule is None:
            raise _wrong("rule_id", "This account has no rule with that number.")
        if rule["context_type"] != self._context:
            raise _wrong("context_type", f"The rule must be for the {self._asset} contract only.")
        if not self._store.is_open_rule_code(rule["name"], user):
            raise _wrong_name()
        if rule["signers"] != self._signers:
            raise _wrong("signers", "The gateway's key must be the only signer of the rule.")
        if sorted(policy.address for policy in rule["policies"]) != self._policies:
            raise _wrong("policies", "The rule must have exactly the policies in /config.")
        limits, _ = self._payment.read_limits(account, rule_id)
        if limits is None or limits["period_ledgers"] != ONE_DAY_IN_LEDGERS:
            raise _wrong("budget period", "It must be 17280 ledgers, which is about 24 hours.")
        recipients = self._payment.read_recipients(self._recipient_policy, account, rule_id)
        if recipients != self._recipients:
            raise _wrong("recipients", "The rule must pay only the receiver_address in /config.")
        if is_expired(rule, latest_ledger):
            raise _wrong("valid_until", "The rule has expired.")
        return rule["name"]


def _wrong(field: str, reason: str) -> GatewayError:
    return invalid_request(
        f"This account cannot be linked because of its {field}. {reason} "
        "Correct it, or add a new rule, and try again."
    )


def _wrong_name() -> GatewayError:
    return _wrong("name", "The rule's name must be a code you received here and have not used.")
