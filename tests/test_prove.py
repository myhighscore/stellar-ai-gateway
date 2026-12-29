"""tools/prove.py: when a proof may start. What it sends is tried on testnet."""

import pytest

import tools.prove
import tools.prove_smart_account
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


@pytest.mark.parametrize(
    "prover", [tools.prove.Prover, tools.prove_smart_account.SmartAccountProver]
)
def test_the_proof_of_the_cap_waits_before_anything_else(monkeypatch, prover):
    """A payment on its way could change the cap, or take the place of the one that is sent."""
    steps = []

    def stop_at_the_first_look_at_stellar(self, *args):
        steps.append("looked at Stellar")
        raise SystemExit

    monkeypatch.setattr(prover, "wait_for_sent_payments", lambda self: steps.append("waited"))
    monkeypatch.setattr(prover, "limit_and_balance", stop_at_the_first_look_at_stellar)
    monkeypatch.setattr(prover, "allowed_payment", stop_at_the_first_look_at_stellar, raising=False)
    with pytest.raises(SystemExit):
        object.__new__(prover).prove_cap()  # without the accounts that demo.py makes
    assert steps == ["waited", "looked at Stellar"]


def test_a_proof_does_not_wait_for_answers_that_wait_and_says_how_many(
    gateway, wallet, token, monkeypatch, tmp_path, capsys
):
    """Nothing was sent for them. With several answers per payment they stay "answered"."""
    gateway.ask(token)
    gateway.wait_for_state(wallet, "paid")
    gateway.store.update_record(gateway.records(wallet)[0].id, state="answered")
    prover = object.__new__(tools.prove.Prover)  # without the accounts that demo.py makes
    monkeypatch.setattr(tools.prove, "DATA", tmp_path)
    monkeypatch.setattr("tools.prove.time.sleep", lambda seconds: pytest.fail("it waited"))
    prover.wait_for_sent_payments()
    assert "Answers that wait to be paid together and stay owed: 1." in capsys.readouterr().out
