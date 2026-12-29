"""gateway/main.py: what the settings in .env decide."""

import dataclasses
import time

import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Keypair

from gateway.main import build_app, main, public_config
from tests.conftest import ASSET
from tests.fake_rpc import (
    ACCOUNT,
    CONTRACTS,
    GATEWAY_KEY,
    RECEIVER,
    RULE_ID,
    FakeRpc,
    SmartAccountRpc,
)

# Circle's test dollar, see ARCHITECTURE.md 6.1.
USDC_CONTRACT = "CBIELTK6YBZJU5UP2WWQEUCYKLPU6AUNZ2BQ4WWFEIE3USCIHMXQDAMA"


@pytest.fixture
def settings():
    """The defaults, and what demo.py adds to them."""
    return dataclasses.replace(
        CONTRACTS,
        gateway_secret=GATEWAY_KEY.secret,
        demo_issuer_secret=Keypair.random().secret,
        receiver_address=RECEIVER,
    )


@pytest.mark.parametrize(
    ("method", "stand_in"), [("allowance", FakeRpc), ("smart_account", SmartAccountRpc)]
)
def test_answers_are_paid_to_the_receiving_address(
    gateway, settings, tmp_path, wallet, method, stand_in
):
    """Not to the gateway's own address, whose key a thief would find on this computer."""
    stellar = stand_in()
    settings = dataclasses.replace(settings, payment_method=method)
    gateway.http = TestClient(build_app(settings, stellar, tmp_path))
    # The link to a smart account, which Layer 1 does not look at.
    gateway.store.add_rule_code("gw-code", wallet.public_key, int(time.time()) + 600)
    gateway.store.swap_rule_code_for_link("gw-code", wallet.public_key, ASSET, ACCOUNT, RULE_ID)
    assert gateway.ask(gateway.sign_in(wallet)).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    assert [receiver for *_, receiver, _ in stellar.pulls] == [RECEIVER]


def test_without_demo_mode_answers_are_paid_in_circles_usdc(settings, tmp_path):
    settings = dataclasses.replace(settings, demo_mode=False)
    app = build_app(settings, FakeRpc(), tmp_path)
    [asset] = TestClient(app).get("/config").json()["assets"]
    assert (asset["code"], asset["contract"]) == ("USDC", USDC_CONTRACT)


# Without an address, an endpoint that exists answers 400.
@pytest.mark.parametrize(("demo_mode", "status"), [(True, 400), (False, 404)])
def test_only_demo_mode_gives_test_money_away(settings, tmp_path, demo_mode, status):
    settings = dataclasses.replace(settings, demo_mode=demo_mode)
    app = build_app(settings, FakeRpc(), tmp_path)
    assert TestClient(app).post("/demo/fund", json={}).status_code == status


def test_the_gateway_listens_only_where_the_settings_say(settings, tmp_path, monkeypatch):
    """HOST decides whether other computers can reach it. With the default they cannot."""
    for name in ("lock_folder", "require_testnet", "require_right_clock", "build_app"):
        monkeypatch.setattr(f"gateway.main.{name}", lambda *args: None)
    settings = dataclasses.replace(settings, host="127.0.0.5", port=8005)
    monkeypatch.setattr("gateway.main.load_settings", lambda: settings)
    monkeypatch.setattr("gateway.main.DATA", tmp_path)
    monkeypatch.setattr("sys.argv", ["gateway"])
    monkeypatch.setattr("os.umask", lambda mask: None)  # a real change stays for all later tests
    listening = []
    monkeypatch.setattr(
        "uvicorn.run", lambda app, host, port, **options: listening.append((host, port))
    )
    main()
    assert listening == [("127.0.0.5", 8005)]


def test_an_option_sets_the_answers_per_payment_for_one_run(settings, tmp_path, monkeypatch):
    """demo.py --shared-payment starts the gateway so, and .env stays as it is."""
    built = []
    for name in ("lock_folder", "require_testnet", "require_right_clock"):
        monkeypatch.setattr(f"gateway.main.{name}", lambda *args: None)
    monkeypatch.setattr("gateway.main.build_app", lambda settings, *rest: built.append(settings))
    monkeypatch.setattr("gateway.main.load_settings", lambda: settings)
    monkeypatch.setattr("sys.argv", ["gateway", "--answers-per-payment", "5"])
    monkeypatch.setattr("os.umask", lambda mask: None)  # a real change stays for all later tests
    monkeypatch.setattr("uvicorn.run", lambda app, **options: None)
    main()
    assert (settings.answers_per_payment, built[0].answers_per_payment) == (1, 5)
    assert public_config(built[0], [])["answers_per_payment"] == 5
