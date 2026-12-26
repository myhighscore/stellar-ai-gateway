"""Turn one wallet signature into a gateway token."""

import base64
import binascii
import hashlib
import secrets
import time
from datetime import UTC, datetime

from stellar_sdk import Keypair
from stellar_sdk.exceptions import BadSignatureError, Ed25519PublicKeyInvalidError

from gateway.errors import GatewayError, invalid_request
from gateway.store import Store

CHALLENGE_LIFETIME_SECONDS = 5 * 60
TOKEN_LIFETIME_SECONDS = 7 * 24 * 60 * 60


def iso_time(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Auth:
    def __init__(self, store: Store):
        self._store = store

    def create_challenge(self, address: object) -> dict:
        _wallet(address)
        challenge_id = "c_" + secrets.token_hex(16)
        expires_at = int(time.time()) + CHALLENGE_LIFETIME_SECONDS
        message = (
            "Sign in to the AI gateway\n"
            f"Address: {address}\n"
            "Network: testnet\n"
            f"Nonce: {secrets.token_hex(16)}\n"
            f"Expires: {iso_time(expires_at)}"
        )
        self._store.add_challenge(challenge_id, address, message, expires_at)
        return {
            "challenge_id": challenge_id,
            "message": message,
            "expires_at": iso_time(expires_at),
        }

    def create_token(self, challenge_id: object, signature: object) -> dict:
        if not isinstance(challenge_id, str) or not isinstance(signature, str):
            raise invalid_request("Send challenge_id and signature, both as text.")
        try:
            signature_bytes = base64.b64decode(signature, validate=True)
        except (binascii.Error, ValueError):
            raise invalid_request("The signature must be base64 text from your wallet.")

        used_or_expired = GatewayError(
            401,
            "invalid_token",
            "This sign-in message has expired or was already used. Ask for a new one.",
        )
        challenge = self._store.open_challenge(challenge_id)
        if challenge is None:
            raise used_or_expired

        address = challenge["address"]
        try:
            # SEP-53, the signing format that Stellar wallets use for messages.
            _wallet(address).verify_message(challenge["message"], signature_bytes)
        except BadSignatureError:
            raise GatewayError(
                401,
                "invalid_token",
                "The signature does not match this wallet and message. "
                "Sign the exact message with the wallet you named.",
            )

        token = "sgw_" + secrets.token_urlsafe(32)
        expires_at = int(time.time()) + TOKEN_LIFETIME_SECONDS
        if not self._store.swap_challenge_for_token(
            challenge_id, _hash_token(token), address, expires_at
        ):
            raise used_or_expired
        return {"token": token, "address": address, "expires_at": iso_time(expires_at)}

    def address_for(self, authorization: str | None) -> str:
        """Return the wallet behind an "Authorization: Bearer sgw_..." header."""
        scheme, _, token = (authorization or "").partition(" ")
        address = None
        if scheme.lower() == "bearer":
            address = self._store.address_for_token(_hash_token(token.strip()))
        if address is None:
            raise GatewayError(
                401,
                "invalid_token",
                "The gateway token is missing, wrong or expired. "
                "Sign in with your wallet to get a new one.",
            )
        return address


def _wallet(address: object) -> Keypair:
    try:
        return Keypair.from_public_key(address)
    except (Ed25519PublicKeyInvalidError, TypeError, ValueError, AttributeError):
        raise invalid_request("The address must be a Stellar account address starting with G.")
