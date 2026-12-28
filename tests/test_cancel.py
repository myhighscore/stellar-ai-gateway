"""python3 demo.py --cancel, which goes directly to Stellar and works without the gateway."""

import json
from types import SimpleNamespace

import pytest
from stellar_sdk import Keypair, scval, xdr
from stellar_sdk.exceptions import ConnectionError as StellarNotReached
from stellar_sdk.soroban_rpc import GetTransactionStatus

import customer.simulated
import customer.smart_account
import tools.prove_smart_account
from gateway.plain_errors import plain_errors
from tests.fake_rpc import GATEWAY_KEY, LATEST_LEDGER, PASSPHRASE, TOKEN

TX_HASH = "ab" * 32
NOT_CANCELLED = "Not cancelled now. The gateway's permission may still be open. Try again.\n"


@pytest.fixture
def cancel(monkeypatch, tmp_path):
    """Run the command after an earlier demonstration, with this answer from Stellar."""
    key, config = tmp_path / "key.json", tmp_path / "config.json"
    key.write_text(json.dumps({"secret": Keypair.random().secret}))
    saved = {
        "rpc_url": "http://stellar",
        "network_passphrase": PASSPHRASE,
        "gateway_address": GATEWAY_KEY.public_key,
        "assets": [{"contract": TOKEN}],
    }
    config.write_text(json.dumps(saved))
    monkeypatch.setattr(customer.simulated, "KEY_FILE", key)
    monkeypatch.setattr(customer.simulated, "SAVED_CONFIG", config)
    monkeypatch.setattr("sys.argv", ["customer", "--cancel"])

    def cancel(status, returned):
        found = SimpleNamespace(status=status, result_meta_xdr=meta_xdr(returned))
        server = SimpleNamespace(
            get_latest_ledger=lambda: SimpleNamespace(sequence=LATEST_LEDGER),
            send_transaction=lambda transaction: None,
            poll_transaction=lambda tx_hash, times: found,
        )
        transaction = SimpleNamespace(hash_hex=lambda: TX_HASH)
        call = SimpleNamespace(
            server=server, built_transaction=transaction, sign=lambda force: None
        )
        contract = SimpleNamespace(invoke=lambda *args, **options: call)
        monkeypatch.setattr(customer.simulated, "SorobanServer", lambda *args: server)
        monkeypatch.setattr(customer.simulated, "ContractClient", lambda *args: contract)
        with plain_errors():
            customer.simulated.main()

    return cancel


def meta_xdr(returned: xdr.SCVal | None) -> str:
    """Stellar's record of what a call returned. Testnet has None there if the call failed."""
    nothing = xdr.LedgerEntryChanges([])
    call = xdr.SorobanTransactionMetaV2(xdr.SorobanTransactionMetaExt(0), returned)
    meta = xdr.TransactionMetaV4(xdr.ExtensionPoint(0), nothing, [], nothing, call, [], [])
    return xdr.TransactionMeta(4, v4=meta).to_xdr()


def test_a_cancel_that_worked_shows_its_transaction(cancel, capsys):
    cancel(GetTransactionStatus.SUCCESS, scval.to_void())
    said = capsys.readouterr().out
    assert said.startswith("Cancelled directly on Stellar") and TX_HASH in said


def test_a_cancel_that_failed_on_stellar_is_never_called_cancelled(cancel, capsys):
    with pytest.raises(SystemExit, match=f"the transaction failed: {TX_HASH}"):
        cancel(GetTransactionStatus.FAILED, None)
    assert capsys.readouterr().out == NOT_CANCELLED


def test_a_cancel_that_is_not_confirmed_says_so(cancel, capsys):
    with pytest.raises(SystemExit, match="is not on the ledger"):
        cancel(GetTransactionStatus.NOT_FOUND, None)
    said = "The cancel is not confirmed. The gateway's permission may still be open.\n"
    assert capsys.readouterr().out == said


def test_removing_a_rule_that_failed_says_that_it_may_still_be_open(monkeypatch, tmp_path, capsys):
    def refuse(account, rule_id):
        raise StellarNotReached("offline")

    saved = {"owner_secret": Keypair.random().secret, "config": {}, "account": "C", "rule_id": 1}
    (tmp_path / "saved.json").write_text(json.dumps(saved))
    monkeypatch.setattr(customer.smart_account, "ACCOUNT_FILE", tmp_path / "saved.json")
    monkeypatch.setattr(customer.smart_account, "load_wallet", lambda: None)
    monkeypatch.setattr(customer.smart_account.SmartAccount, "remove_rule", refuse)
    with pytest.raises(StellarNotReached):
        customer.smart_account.cancel()
    assert capsys.readouterr().out == NOT_CANCELLED


@pytest.mark.parametrize(
    ("program", "file", "options"),
    [
        (customer.simulated, "SAVED_CONFIG", ["--cancel"]),
        (customer.smart_account, "ACCOUNT_FILE", ["--cancel"]),
        (tools.prove_smart_account, "ACCOUNT_FILE", ["--cancelled"]),
    ],
)
def test_only_a_missing_file_means_that_nothing_is_open(
    monkeypatch, tmp_path, program, file, options
):
    def refuse():
        raise PermissionError(13, "Permission denied", "/project/data/saved.json")

    monkeypatch.setattr("tools.prove.Prover.__init__", lambda self: None)
    monkeypatch.setattr("sys.argv", ["program", *options])
    monkeypatch.setattr(program, file, tmp_path / "missing.json")
    with pytest.raises(SystemExit, match="There is no"), plain_errors():
        program.main()
    # A file of another user, as Python 3.14 shows it.
    monkeypatch.setattr(program, file, SimpleNamespace(exists=lambda: False, read_text=refuse))
    with pytest.raises(SystemExit, match="may not read or write /project/data"), plain_errors():
        program.main()
