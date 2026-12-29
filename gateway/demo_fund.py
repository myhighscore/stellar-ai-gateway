"""Give out DUSD, our own test dollar. Loaded only when DEMO_MODE=true."""

import threading

from stellar_sdk import Keypair, StrKey, scval
from stellar_sdk.contract import ContractClient
from stellar_sdk.contract.exceptions import SimulationFailedError
from stellar_sdk.exceptions import SdkError

from gateway.errors import GatewayError, invalid_request
from gateway.patient_client import PatientClient
from gateway.sending import WAIT_SECONDS, submit
from gateway.settings import Settings

FUND_UNITS = 50_000_000  # 5 DUSD


class DemoFund:
    def __init__(self, settings: Settings, contract: str, inclusion_fee: int):
        self._issuer = Keypair.from_secret(settings.demo_issuer_secret)
        self._inclusion_fee = inclusion_fee
        self._client = ContractClient(
            contract, settings.rpc_url, settings.network_passphrase, PatientClient()
        )
        # Stellar numbers each account's transactions in order, so send one at a time.
        self._sending = threading.Lock()

    def send(self, address: object) -> str:
        """Send DUSD to a wallet or smart account and return the transaction hash."""
        if not isinstance(address, str) or not (
            StrKey.is_valid_ed25519_public_key(address) or StrKey.is_valid_contract(address)
        ):
            raise invalid_request("The address must start with G or C.")
        try:
            with self._sending:
                # Read inside the lock, so that two requests at once cannot both be funded.
                if self._held(address) >= FUND_UNITS:
                    raise GatewayError(
                        409,
                        "already_funded",
                        "This address already holds 5 DUSD or more, so no test money was sent. "
                        "It can get more when it holds less than 5 DUSD.",
                    )
                transfer = self._client.invoke(
                    "transfer",
                    [
                        scval.to_address(self._issuer.public_key),
                        scval.to_address(address),
                        scval.to_int128(FUND_UNITS),
                    ],
                    source=self._issuer.public_key,
                    signer=self._issuer,
                    base_fee=self._inclusion_fee,
                    # Not longer than we wait, so that it cannot arrive after we said it failed.
                    transaction_timeout=WAIT_SECONDS,
                )
                submit(transfer)
        except SdkError as error:
            if isinstance(error, SimulationFailedError) and "Error(Contract, #13)" in str(error):
                raise invalid_request(
                    "This wallet cannot hold DUSD yet. Add a trustline for it first."
                ) from error
            raise GatewayError(
                503,
                "stellar_unavailable",
                "The test money could not be sent, because Stellar testnet did not answer as "
                "expected. Try again in a minute.",
            ) from error
        return transfer.built_transaction.hash_hex()

    def _held(self, address: str) -> int:
        """The DUSD of an address. Asking the token is a simulation: it is free and sends nothing."""
        balance = self._client.invoke(
            "balance",
            [scval.to_address(address)],
            source=self._issuer.public_key,
            parse_result_xdr_fn=scval.from_int128,
        )
        return balance.result()
