"""tools/prove.py: when a proof may start. What it sends is tried on testnet."""

import pytest

import tools.prove
from gateway.payments.fake import VALID_UNTIL
from tests.fake_rpc import FakeRpc


@pytest.mark.parametrize("end", ["on the ledger", "expired"])
def test_a_proof_waits_for_a_payment_that_is_on_its_way(
    gateway, wallet, token, monkeypatch, tmp_path, end
):
    gateway.payment.arrives = False
    gateway.ask(token)
    tx_hash = gateway.wait_for_state(wallet, "submitted").tx_hash
    prover = object.__new__(tools.prove.Prover)  # without the accounts that demo.py makes
    prover.server = rpc = FakeRpc()
    rpc.now = VALID_UNTIL
    waits = []

    def end_during_the_second_wait(seconds):
        waits.append(seconds)
        if len(waits) == 2 and end == "expired":
            rpc.now += 1
        elif len(waits) == 2:
            rpc.results[tx_hash] = True

    monkeypatch.setattr(tools.prove, "DATA", tmp_path)
    monkeypatch.setattr("tools.prove.time.sleep", end_during_the_second_wait)
    prover.wait_for_sent_payments()
    assert len(waits) == 2
