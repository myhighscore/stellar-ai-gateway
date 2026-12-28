"""Set up our own testnet accounts. Safe to run again: it skips what is already done.

Creates the gateway account, the DUSD issuer, the receiving account and the simulated
customer, and deploys Stellar's built-in token contract for DUSD.
"""

import json
import os
import tempfile
import time
from pathlib import Path

import requests
from stellar_sdk import (
    Asset,
    Keypair,
    SorobanServer,
    TransactionBuilder,
    TransactionEnvelope,
    xdr,
)
from stellar_sdk.exceptions import AccountNotFoundException
from stellar_sdk.soroban_rpc import GetTransactionStatus

from gateway.main import EURC, require_right_clock, require_testnet
from gateway.patient_client import PatientClient
from gateway.payments.allowance import INCLUSION_FEE_STROOPS
from gateway.plain_errors import no_answer, plain_errors
from gateway.sending import send
from gateway.settings import (
    DATA,
    ENV_FILE,
    Settings,
    env_file_lines,
    load_settings,
    lock_folder,
    read_env_file,
)

RECEIVER_FILE = DATA / "receiver.json"
CUSTOMER_FILE = DATA / "demo_customer.json"
CUSTOMER_FUNDS = "5"
FRIENDBOT_TRIES = 4
FRIENDBOT_WAIT_SECONDS = 5


def main() -> None:
    settings = load_settings()
    server = SorobanServer(settings.rpc_url, PatientClient())
    require_testnet(settings, server)
    require_right_clock(server)

    receiver = load_or_create_key(RECEIVER_FILE)
    customer = load_or_create_key(CUSTOMER_FILE)
    fill_env_file(
        {
            "GATEWAY_SECRET": Keypair.random().secret,
            "DEMO_ISSUER_SECRET": Keypair.random().secret,
            "RECEIVER_ADDRESS": receiver.public_key,
        }
    )
    settings = load_settings()
    if settings.receiver_address != receiver.public_key:
        raise SystemExit(
            "RECEIVER_ADDRESS in .env does not match data/receiver.json. To be paid at the address "
            "in that file, delete the value of RECEIVER_ADDRESS in .env and run the same command "
            "again. To keep the address in .env, put back its own data/receiver.json."
        )
    gateway = Keypair.from_secret(settings.gateway_secret)
    issuer = Keypair.from_secret(settings.demo_issuer_secret)

    fund_with_xlm(server, settings, gateway.public_key, "gateway account")
    fund_with_xlm(server, settings, receiver.public_key, "receiving account")
    add_trustline(server, settings, receiver, EURC)  # XLM needs none
    if not settings.demo_mode:
        add_trustline(server, settings, receiver, Asset("USDC", settings.usdc_issuer))
        return

    dusd = Asset("DUSD", issuer.public_key)
    fund_with_xlm(server, settings, issuer.public_key, "DUSD issuer")
    fund_with_xlm(server, settings, customer.public_key, "simulated customer")
    add_trustline(server, settings, receiver, dusd)
    add_trustline(server, settings, customer, dusd)
    # Ask Stellar, because an earlier start may have been interrupted just before this payment.
    if not units_held(server, customer, dusd):
        payment = new_transaction(server, settings, issuer).append_payment_op(
            customer.public_key, dusd, CUSTOMER_FUNDS
        )
        submit(server, payment.build(), issuer)
        print(f"  Gave the simulated customer {CUSTOMER_FUNDS} DUSD")
    deploy_token_contract(server, settings, issuer, dusd)


def load_or_create_key(path: Path) -> Keypair:
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        key = Keypair.random()
        text = json.dumps({"address": key.public_key, "secret": key.secret}, indent=2)
        write_private_file(path, text)
    return Keypair.from_secret(json.loads(path.read_text())["secret"])


def fill_env_file(values: dict[str, str]) -> None:
    """Write each value to .env, unless .env already has one for that name."""
    current = read_env_file()
    lines = env_file_lines()
    for name, value in values.items():
        if current.get(name):
            continue
        lines = [line for line in lines if line.partition("=")[0].strip() != name]
        lines.append(f"{name}={value}")
    write_private_file(ENV_FILE, "\n".join(lines) + "\n")


def write_private_file(path: Path, text: str) -> None:
    """Write a file for this user only, whole or not at all, because we can be stopped any time."""
    # mkstemp closes the file to other users before anything is in it.
    number, unfinished = tempfile.mkstemp(prefix=path.name + ".", dir=path.parent)
    with open(number, "w", encoding="utf-8") as file:
        file.write(text)
    os.replace(unfinished, path)


def fund_with_xlm(server: SorobanServer, settings: Settings, address: str, label: str) -> None:
    """Have Friendbot, Stellar's own testnet service, create the account and put XLM in it."""
    if account_exists(server, address):
        return
    for attempt in range(1, FRIENDBOT_TRIES + 1):
        try:
            reply = requests.get(settings.friendbot_url, params={"addr": address}, timeout=60)
            reply.raise_for_status()
            break
        except requests.RequestException as error:
            # Look before asking again: a request that timed out may have worked after all.
            time.sleep(FRIENDBOT_WAIT_SECONDS)
            if account_exists(server, address):
                break
            if attempt == FRIENDBOT_TRIES:
                raise no_answer("Friendbot, which creates testnet accounts,", error) from error
            print(f"  Friendbot has not created the {label} yet. Asking again")
    print(f"  Created the {label} {address}")


def account_exists(server: SorobanServer, address: str) -> bool:
    try:
        server.load_account(address)
    except AccountNotFoundException:
        return False
    return True


def units_held(server: SorobanServer, holder: Keypair, asset: Asset) -> int | None:
    """How much of an asset an account has. None if it cannot hold it yet."""
    trustline = xdr.LedgerKey(
        xdr.LedgerEntryType.TRUSTLINE,
        trust_line=xdr.LedgerKeyTrustLine(
            holder.xdr_account_id(), asset.to_trust_line_asset_xdr_object()
        ),
    )
    entries = server.get_ledger_entries([trustline]).entries
    if not entries:
        return None
    return xdr.LedgerEntryData.from_xdr(entries[0].xdr).trust_line.balance.int64


def add_trustline(server: SorobanServer, settings: Settings, holder: Keypair, asset: Asset) -> None:
    """Let an account hold an asset, if it cannot yet."""
    if units_held(server, holder, asset) is not None:
        return
    change = new_transaction(server, settings, holder).append_change_trust_op(asset)
    submit(server, change.build(), holder)
    print(f"  {holder.public_key[:6]}... can now hold {asset.code}")


def deploy_token_contract(
    server: SorobanServer, settings: Settings, payer: Keypair, asset: Asset
) -> None:
    """Every Stellar asset has one built-in token contract. It only has to be switched on."""
    contract = asset.contract_id(settings.network_passphrase)
    instance = xdr.SCVal(xdr.SCValType.SCV_LEDGER_KEY_CONTRACT_INSTANCE)
    if server.get_contract_data(contract, instance) is not None:
        return
    deploy = new_transaction(
        server, settings, payer
    ).append_create_stellar_asset_contract_from_asset_op(asset)
    submit(server, server.prepare_transaction(deploy.build()), payer)
    print(f"  Deployed the {asset.code} token contract {contract}")


def new_transaction(
    server: SorobanServer, settings: Settings, source: Keypair
) -> TransactionBuilder:
    account = server.load_account(source.public_key)
    return TransactionBuilder(
        account, settings.network_passphrase, base_fee=INCLUSION_FEE_STROOPS
    ).set_timeout(60)


def submit(server: SorobanServer, transaction: TransactionEnvelope, signer: Keypair) -> None:
    """Sign, send and wait until it is on the ledger, or stop with a clear message."""
    transaction.sign(signer)
    found = send(server, transaction)
    if found is None:
        raise SystemExit(
            "Stellar testnet is busy: after a minute this transaction is still not on the ledger: "
            f"{transaction.hash_hex()}\nRun the same command again. It goes on where it stopped."
        )
    if found.status != GetTransactionStatus.SUCCESS:
        raise SystemExit(f"This testnet transaction did not succeed: {transaction.hash_hex()}")


if __name__ == "__main__":
    with plain_errors():
        # Not in main(), which the tests call while a gateway may be running here.
        lock_folder(DATA)
        main()
