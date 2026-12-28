"""tools/testnet.py, which every start of demo.py runs. It does only what is still missing."""

import dataclasses
from types import SimpleNamespace

import pytest
from stellar_sdk import Account, Keypair

import tools.testnet
from tests.fake_rpc import CONTRACTS


@pytest.fixture
def settings(monkeypatch, tmp_path):
    """.env after the first start. All accounts exist, and the keys are in a folder of their own."""
    monkeypatch.setattr(tools.testnet, "RECEIVER_FILE", tmp_path / "receiver.json")
    monkeypatch.setattr(tools.testnet, "CUSTOMER_FILE", tmp_path / "demo_customer.json")
    server = SimpleNamespace(
        load_account=lambda address: Account(address, 1),
        get_contract_data=lambda contract, key: "deployed",
    )
    monkeypatch.setattr(tools.testnet, "SorobanServer", lambda *args: server)
    for name in ("require_testnet", "require_right_clock", "fill_env_file"):
        monkeypatch.setattr(tools.testnet, name, lambda *args: None)
    receiver = tools.testnet.load_or_create_key(tools.testnet.RECEIVER_FILE)
    return dataclasses.replace(
        CONTRACTS,
        gateway_secret=Keypair.random().secret,
        demo_issuer_secret=Keypair.random().secret,
        receiver_address=receiver.public_key,
    )


@pytest.mark.parametrize(("units", "payments"), [(0, 1), (1, 0), (50_000_000, 0)])
def test_the_customer_gets_test_money_only_if_there_is_none(monkeypatch, settings, units, payments):
    sent = []
    monkeypatch.setattr(tools.testnet, "load_settings", lambda: settings)
    monkeypatch.setattr(tools.testnet, "units_held", lambda server, holder, asset: units)
    monkeypatch.setattr(tools.testnet, "submit", lambda *args: sent.append(args))
    tools.testnet.main()
    assert len(sent) == payments


def test_a_receiving_address_without_its_key_is_refused(monkeypatch, settings):
    """Nobody could spend what is paid there."""
    another = dataclasses.replace(settings, receiver_address=Keypair.random().public_key)
    monkeypatch.setattr(tools.testnet, "load_settings", lambda: another)
    monkeypatch.setattr(tools.testnet, "fund_with_xlm", lambda *args: pytest.fail("went on"))
    with pytest.raises(SystemExit, match="RECEIVER_ADDRESS in .env does not match"):
        tools.testnet.main()


@pytest.mark.parametrize(("demo_mode", "dollar"), [(True, "DUSD"), (False, "USDC")])
def test_the_receiving_account_can_hold_what_is_paid_to_it(
    monkeypatch, settings, demo_mode, dollar
):
    """Without a trustline every payment in EURC would be refused, after the answer."""
    settings = dataclasses.replace(settings, demo_mode=demo_mode)
    can_hold = set()
    monkeypatch.setattr(tools.testnet, "load_settings", lambda: settings)
    monkeypatch.setattr(tools.testnet, "units_held", lambda *args: 1)
    monkeypatch.setattr(
        tools.testnet,
        "add_trustline",
        lambda server, settings, holder, asset: can_hold.add((holder.public_key, asset.code)),
    )
    tools.testnet.main()
    receiver = settings.receiver_address
    assert {(receiver, dollar), (receiver, "EURC")} <= can_hold
