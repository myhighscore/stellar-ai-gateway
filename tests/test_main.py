"""gateway/main.py: what the settings in .env decide."""

import dataclasses
import time

import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Keypair

from gateway.main import build_app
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
    gateway.store.add_rule_code("gw-code", wallet.public_key, int(time.time()) + 600)
    gateway.store.swap_rule_code_for_link("gw-code", wallet.public_key, ASSET, ACCOUNT, RULE_ID)
    assert gateway.ask(gateway.sign_in(wallet)).status_code == 200
    gateway.wait_for_state(wallet, "paid")
    assert [receiver for *_, receiver, _ in stellar.pulls] == [RECEIVER]
