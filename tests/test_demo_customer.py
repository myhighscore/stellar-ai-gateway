"""The simulated customer's demonstration against the test gateway. Stellar is a stand-in."""

import json
import time
from decimal import Decimal
from types import SimpleNamespace

import openai
import pytest
from stellar_sdk import Keypair, scval
from stellar_sdk.soroban_rpc import GetTransactionStatus

import customer.simulated
from gateway.rates import OracleRates
from tests.fake_rpc import GATEWAY_KEY, LATEST_LEDGER, NOW, PASSPHRASE, TOKEN, FakeFeeds
from tests.test_assets import ONE_XLM, PUBLISHED, XLM_CONTRACT, make_stale
from tests.test_cancel import TX_HASH, meta_xdr

ADDRESS = "http://localhost:8000"
DOLLAR = {"code": "DUSD", "contract": TOKEN}
XLM = {"code": "XLM", "contract": XLM_CONTRACT}
FEED = "the price feed on Stellar"


class Demo:
    """Everything that the customer reaches: the test gateway, and a Stellar that agrees."""

    def __init__(self, gateway, monkeypatch, tmp_path):
        self.gateway = gateway
        self.feeds = FakeFeeds()  # XLM at 0.1158 dollars, published 200 seconds ago
        self.approvals = []  # (contract, units), in the order in which Stellar got them
        self.config = {
            "rpc_url": "http://stellar",
            "network_passphrase": PASSPHRASE,
            "gateway_address": GATEWAY_KEY.public_key,
            "assets": [DOLLAR, XLM],
        }
        monkeypatch.setattr(time, "time", lambda: NOW)
        gateway.rates = OracleRates(self.feeds, self.feeds, PASSPHRASE, 900, Decimal("0.118"))
        gateway.start()

        key = tmp_path / "key.json"
        key.write_text(json.dumps({"secret": Keypair.random().secret}))
        self.saved_config = tmp_path / "config.json"
        found = SimpleNamespace(
            status=GetTransactionStatus.SUCCESS, result_meta_xdr=meta_xdr(scval.to_void())
        )
        self.server = SimpleNamespace(
            get_latest_ledger=lambda: SimpleNamespace(sequence=LATEST_LEDGER),
            send_transaction=lambda transaction: None,
            poll_transaction=lambda tx_hash, times: found,
        )
        wait = time.sleep
        monkeypatch.setattr(customer.simulated, "KEY_FILE", key)
        monkeypatch.setattr(customer.simulated, "SAVED_CONFIG", self.saved_config)
        monkeypatch.setattr(customer.simulated, "SorobanServer", lambda *args: self.server)
        monkeypatch.setattr(customer.simulated, "ContractClient", self.token_contract)
        monkeypatch.setattr(customer.simulated, "requests", self)
        monkeypatch.setattr(customer.simulated, "openai_client", self.openai_client)
        monkeypatch.setattr(customer.simulated.time, "sleep", lambda seconds: wait(0.01))

    def token_contract(self, contract, *rest):
        def invoke(function, arguments, **options):
            units = scval.from_int128(arguments[2])
            self.approvals.append((contract, units))
            self.gateway.payment.cap = units  # the stand-in has one cap for every asset
            transaction = SimpleNamespace(hash_hex=lambda: TX_HASH)
            return SimpleNamespace(
                server=self.server, built_transaction=transaction, sign=lambda force: None
            )

        return SimpleNamespace(invoke=invoke)

    def get(self, url, headers=None, timeout=None):
        if url == f"{ADDRESS}/config":
            return SimpleNamespace(json=lambda: self.config)
        return self.gateway.http.get(url, headers=headers)

    def post(self, url, json, headers, timeout):
        return self.gateway.http.post(url, json=json, headers=headers)

    def openai_client(self, address, token):
        return openai.OpenAI(
            base_url=f"{address}/v1", api_key=token, max_retries=0, http_client=self.gateway.http
        )

    def paid_assets(self):
        records = self.gateway.store.recent_records(self.customer_address())
        return [record.asset for record in reversed(records) if record.state == "paid"]

    def customer_address(self):
        return customer.simulated.Customer(self.config).key.public_key


@pytest.fixture
def demo(gateway, monkeypatch, tmp_path):
    return Demo(gateway, monkeypatch, tmp_path)


def test_the_demonstration_pays_one_answer_in_xlm(demo, capsys):
    customer.simulated.run_demo(ADDRESS, keep_grant=False)
    said = capsys.readouterr().out
    assert demo.approvals == [
        (TOKEN, 1_000_000),
        (XLM_CONTRACT, ONE_XLM // 2),
        (TOKEN, 0),
        (XLM_CONTRACT, 0),
    ]
    assert demo.paid_assets() == ["DUSD", "DUSD", "XLM"]
    assert "5. Allowed the gateway to take up to 0.50 XLM for seven days" in said
    # The amounts of A-L3-1, less the credit that the two answers before it left.
    assert "   AI cost 0.0017272 + network fee 0.00" in said and " XLM\n" in said
    assert f"Price used: 1 XLM = 0.1158 dollars, which {FEED} published at {PUBLISHED}" in said
    assert "7. Cancelled both permissions, for DUSD and for XLM" in said
    assert "8. Asked again and was refused: Your remaining cap is 0.0000000" in said


def test_without_a_price_at_the_start_the_xlm_step_is_left_out(demo, capsys):
    demo.config["assets"] = [DOLLAR]  # what /config lists when the feeds gave no price
    customer.simulated.run_demo(ADDRESS, keep_grant=False)
    said = capsys.readouterr().out
    left_out = (
        "5. Left out the payment in XLM (steps 5 and 6): the gateway offers no payment in XLM"
    )
    assert left_out + " now.\n" in said  # it cannot know why
    assert "7. Cancelled the permission for DUSD directly on Stellar, and any for XLM" in said
    assert "both permissions" not in said
    # An earlier run may have left a permission in XLM open, so both are closed all the same.
    assert demo.approvals == [(TOKEN, 1_000_000), (TOKEN, 0), (XLM_CONTRACT, 0)]
    assert demo.paid_assets() == ["DUSD", "DUSD"]
    assert "8. Asked again and was refused" in said


def test_a_price_that_is_too_old_does_not_end_the_demonstration(demo, capsys):
    make_stale(demo.feeds)  # after the start: /config still lists XLM, and the gateway says 503
    customer.simulated.run_demo(ADDRESS, keep_grant=False)
    said = capsys.readouterr().out
    assert "6. Asked to pay in XLM and was refused: There is no recent price for this asset" in said
    assert demo.paid_assets() == ["DUSD", "DUSD"]
    assert demo.approvals[-2:] == [(TOKEN, 0), (XLM_CONTRACT, 0)]
    assert "8. Asked again and was refused" in said


def test_keep_grant_keeps_both_permissions(demo, capsys):
    customer.simulated.run_demo(ADDRESS, keep_grant=True)
    assert demo.approvals == [(TOKEN, 1_000_000), (XLM_CONTRACT, ONE_XLM // 2)]
    assert "7. Kept the permissions open, as asked." in capsys.readouterr().out


def test_cancel_closes_both_permissions_without_the_gateway(demo, monkeypatch, capsys):
    demo.saved_config.write_text(json.dumps(demo.config | {"assets": [DOLLAR]}))
    monkeypatch.setattr(demo, "get", None)  # the gateway is switched off
    monkeypatch.setattr("sys.argv", ["customer", "--cancel"])
    customer.simulated.main()
    assert demo.approvals == [(TOKEN, 0), (XLM_CONTRACT, 0)]
    assert capsys.readouterr().out.count(TX_HASH) == 2


def test_a_price_is_cut_to_six_decimals_and_never_rounded_up():
    assert customer.simulated.short_price("0.11589999999999") == "0.115899"
    assert customer.simulated.short_price("0.1158") == "0.1158"
