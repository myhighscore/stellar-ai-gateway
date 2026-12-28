import base64
import time
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from stellar_sdk import Keypair

from gateway.auth import Auth
from gateway.billing import Billing, load_prices
from gateway.chat import ChatService
from gateway.main import create_app
from gateway.payments.fake import FakePayment
from gateway.providers.base import Completion, Usage
from gateway.rates import FixedRates
from gateway.settings import ROOT
from gateway.store import Store

ASSET = "DUSD"
ASSETS = [ASSET, "EURC", "XLM"]


class FakeProvider:
    """Answers at once with 500 tokens in and 300 out, and counts its calls."""

    def __init__(self):
        self.calls = 0
        self.error: Exception | None = None
        self.before_answer = lambda: None

    def complete(self, model, messages, max_output_tokens):
        self.calls += 1
        self.before_answer()
        if self.error:
            raise self.error
        return Completion("Hello", "stop", Usage(500, 0, 300))


class Gateway:
    """A whole gateway with an in-memory payment and a fake provider."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.payment = FakePayment()
        self.provider = FakeProvider()
        self.rates = FixedRates(Decimal("0.118"))
        self.linking = None  # only the Layer 2 tests set this
        self.start()

    def start(self):
        """Build everything again on the same database, as a restart does."""
        self.store = Store(self.db_path)
        prices = load_prices(ROOT / "config" / "prices.json")
        self.billing = Billing(prices, self.rates, self.payment, self.store)
        self.chat = ChatService(self.billing, self.store, {"demo": self.provider})
        app = create_app(
            auth=Auth(self.store),
            chat=self.chat,
            payment=self.payment,
            store=self.store,
            assets=ASSETS,
            public_config={"payment_method": "allowance"},
            linking=self.linking,
        )
        self.http = TestClient(app, raise_server_exceptions=False)

    def sign_in(self, key: Keypair) -> str:
        challenge = self.http.post("/auth/challenge", json={"address": key.public_key}).json()
        signature = base64.b64encode(key.sign_message(challenge["message"])).decode()
        body = {"challenge_id": challenge["challenge_id"], "signature": signature}
        return self.http.post("/auth/token", json=body).json()["token"]

    def ask(self, token: str, content: str = "Hello", asset: str | None = None, **fields):
        body = {"model": "demo-model", "messages": [{"role": "user", "content": content}]}
        headers = {"Authorization": f"Bearer {token}"}
        if asset:
            headers["X-Payment-Asset"] = asset
        return self.http.post("/v1/chat/completions", json=body | fields, headers=headers)

    def usage(self, token: str, asset: str | None = None) -> dict:
        headers = {"Authorization": f"Bearer {token}"}
        params = {"asset": asset} if asset else None
        return self.http.get("/v1/usage", params=params, headers=headers).json()

    def records(self, key: Keypair):
        return self.store.recent_records(key.public_key)

    def wait_for_state(self, key: Keypair, state: str):
        """The charge runs in the background, so give it a moment."""
        for _ in range(200):
            newest = self.records(key)[0]
            if newest.state == state:
                return newest
            time.sleep(0.01)
        raise AssertionError(f"expected {state}, but it is {newest.state}")


@pytest.fixture
def gateway(tmp_path, monkeypatch):
    # Real waits are 15 seconds. The tests only need to see that a wait ends.
    monkeypatch.setattr("gateway.chat.WAIT_FOR_LAST_CHARGE_SECONDS", 0.2)
    return Gateway(tmp_path / "gateway.db")


@pytest.fixture
def wallet():
    return Keypair.random()


@pytest.fixture
def token(gateway, wallet):
    return gateway.sign_in(wallet)
