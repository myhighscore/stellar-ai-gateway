"""gateway/demo_fund.py: the test dollars that the demo gives out."""

import dataclasses
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from stellar_sdk import Keypair
from stellar_sdk.exceptions import ConnectionError as StellarConnectionError

from gateway.demo_fund import DemoFund
from gateway.errors import GatewayError
from tests.fake_rpc import ACCOUNT, CONTRACTS, TOKEN


@pytest.fixture
def fund():
    settings = dataclasses.replace(CONTRACTS, demo_issuer_secret=Keypair.random().secret)
    return DemoFund(settings, TOKEN, inclusion_fee=100)


def test_three_people_at_once_are_served_one_after_the_other(fund, monkeypatch):
    """All test money comes from one account, and Stellar numbers its transactions in order."""
    running = []
    most_at_once = 0

    def slow_submit(call):
        nonlocal most_at_once
        running.append(call)
        most_at_once = max(most_at_once, len(running))
        time.sleep(0.02)
        running.remove(call)

    monkeypatch.setattr("gateway.demo_fund.submit", slow_submit)
    call = SimpleNamespace(built_transaction=SimpleNamespace(hash_hex=lambda: "hash"))
    fund._client = SimpleNamespace(invoke=lambda *args, **options: call)
    with ThreadPoolExecutor(3) as people:
        assert list(people.map(fund.send, [ACCOUNT] * 3)) == ["hash"] * 3
    assert most_at_once == 1


def test_without_stellar_the_text_is_about_the_test_money(fund):
    def no_answer(*args, **options):
        raise StellarConnectionError("offline")

    fund._client = SimpleNamespace(invoke=no_answer)
    with pytest.raises(GatewayError, match="The test money could not be sent") as refusal:
        fund.send(ACCOUNT)
    assert (refusal.value.status, refusal.value.code) == (503, "stellar_unavailable")
