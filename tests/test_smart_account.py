"""Layer 2 only: signing, linking a smart account, and reading its daily budget."""

import dataclasses
import json
import time

import pytest
from stellar_sdk import Asset, Keypair, TransactionEnvelope, scval
from stellar_sdk.auth import authorize_entry

from gateway.main import public_config
from gateway.payments.linking import Linking
from gateway.payments.smart_account import (
    SmartAccountPayment,
    ed25519_signer,
    smart_account_signer,
)
from gateway.settings import ROOT
from gateway.store import Store
from tests.conftest import ASSET
from tests.fake_rpc import (
    ACCOUNT,
    CONTRACTS,
    GATEWAY_KEY,
    LATEST_LEDGER,
    PASSPHRASE,
    RECEIVER,
    RULE_ID,
    TOKEN,
    SmartAccountRpc,
    addresses,
    contract_address,
)

SETTINGS = dataclasses.replace(
    CONTRACTS, gateway_secret=GATEWAY_KEY.secret, receiver_address=RECEIVER
)


@pytest.fixture
def rpc():
    return SmartAccountRpc()


def start_layer_2(gateway, rpc):
    """Start the test gateway again, now paying from smart accounts."""
    store = Store(gateway.db_path)
    gateway.payment = SmartAccountPayment(
        rpc,
        PASSPHRASE,
        GATEWAY_KEY,
        RECEIVER,
        {ASSET: TOKEN},
        store,
        SETTINGS.ed25519_verifier,
        SETTINGS.spending_limit_policy,
    )
    gateway.linking = Linking(gateway.payment, store, SETTINGS, ASSET, TOKEN)
    gateway.start()


@pytest.fixture
def layer2(gateway, rpc):
    start_layer_2(gateway, rpc)
    return gateway


@pytest.fixture
def token(layer2, wallet):
    return layer2.sign_in(wallet)


def post(gateway, token, path, body=None):
    headers = {"Authorization": f"Bearer {token}"}
    return gateway.http.post(f"/v1/permission/{path}", json=body, headers=headers)


def name_rule(gateway, rpc, token) -> None:
    """Do what the user does: get a code and use it as the rule's name."""
    rpc.rule["name"] = scval.to_string(post(gateway, token, "code").json()["rule_name"])


def link(gateway, token):
    return post(gateway, token, "link", {"account": ACCOUNT, "rule_id": RULE_ID})


def refusal(reply) -> str:
    assert reply.status_code == 400, reply.text
    return reply.json()["error"]["message"]


def test_our_signature_equals_the_kits():  # A-L2-1
    """tests/fixtures/kit_signature.mjs says how the sample was made."""
    sample = json.loads((ROOT / "tests" / "fixtures" / "kit_signature.json").read_text())
    key = Keypair.from_raw_ed25519_seed(bytes([1]) * 32)
    signer = smart_account_signer(sample["account"], sample["rule_id"], key, sample["verifier"])
    ours = authorize_entry(
        sample["unsigned_entry"], signer, sample["expiration_ledger"], PASSPHRASE
    )
    assert ours.to_xdr() == sample["signed_entry"]


def test_link_then_pay_from_the_smart_account(layer2, rpc, wallet, token):
    code = post(layer2, token, "code").json()
    assert len(code["rule_name"]) == 19 and code["rule_name"].startswith("gw-")
    rpc.rule["name"] = scval.to_string(code["rule_name"])
    assert link(layer2, token).json() == {"payer": ACCOUNT, "status": "linked"}

    shown = layer2.usage(token)
    assert (shown["payer"], shown["cap_remaining"]) == (ACCOUNT, "0.1000000")
    assert shown["expires_ledger"] == LATEST_LEDGER + 1000
    assert layer2.ask(token).status_code == 200
    assert layer2.wait_for_state(wallet, "paid").payer == ACCOUNT


def test_without_a_link_the_answer_is_402(layer2, wallet, token):  # FR-14f
    assert layer2.usage(token)["payer"] == wallet.public_key
    reply = layer2.ask(token)
    assert (reply.status_code, reply.json()["error"]["code"]) == (402, "insufficient_permission")
    assert layer2.provider.calls == 0


def test_a_wallet_that_owes_from_layer_1_and_has_no_account_gets_402(gateway, rpc, wallet):
    """Both layers use the same database, so a wallet can owe before it has an account."""
    token = gateway.sign_in(wallet)
    gateway.payment.fails_on_chain = True
    gateway.ask(token)
    gateway.wait_for_state(wallet, "unpaid")
    start_layer_2(gateway, rpc)
    reply = gateway.ask(token)
    assert (reply.status_code, reply.json()["error"]["code"]) == (402, "unpaid_balance")


def test_a_signature_ends_soon_after_its_transaction(layer2, rpc, wallet, token):
    """A transaction is valid for a minute, which is 12 ledgers. Two minutes are 24."""
    name_rule(layer2, rpc, token)
    link(layer2, token)
    layer2.ask(token)
    layer2.wait_for_state(wallet, "paid")
    payment = TransactionEnvelope.from_xdr(rpc.sent[0], PASSPHRASE).transaction.operations[0]
    last_ledger = payment.auth[0].credentials.address_v2.signature_expiration_ledger.uint32
    assert 12 < last_ledger - LATEST_LEDGER <= 24


def test_every_wrong_field_is_refused_by_name(layer2, rpc, token):  # A-L2-2
    name_rule(layer2, rpc, token)
    gateway_signer = ed25519_signer(SETTINGS.ed25519_verifier, GATEWAY_KEY)
    other_signer = ed25519_signer(SETTINGS.ed25519_verifier, Keypair.random())
    limit, recipient = SETTINGS.spending_limit_policy, SETTINGS.recipient_policy
    other_token = scval.to_address(contract_address("another token"))
    wrong = [
        ("signers", scval.to_vec([gateway_signer, other_signer])),
        ("signers", scval.to_vec([other_signer])),
        ("policies", addresses()),
        ("policies", addresses(limit)),
        ("policies", addresses(recipient)),
        ("policies", addresses(limit, recipient, contract_address("unknown policy"))),
        ("context_type", scval.to_enum("CallContract", other_token)),
        ("context_type", scval.to_enum("Default", None)),
        ("valid_until", scval.to_uint32(LATEST_LEDGER - 1)),
    ]
    for field, value in wrong:
        right = rpc.rule[field]
        rpc.rule[field] = value
        assert f"because of its {field}." in refusal(link(layer2, token))
        rpc.rule[field] = right

    for program in ("00" * 32, None):
        rpc.program_hash = program
        assert "because of its program hash." in refusal(link(layer2, token))
    rpc.program_hash = SETTINGS.account_wasm_hash

    rpc.removed = True
    assert "because of its rule_id." in refusal(link(layer2, token))
    rpc.removed = False
    # None of the refusals used up the code, and a rule without an expiry is allowed.
    rpc.rule["valid_until"] = scval.to_void()
    assert link(layer2, token).status_code == 200


def test_a_daily_budget_must_be_for_a_day(layer2, rpc, token):
    name_rule(layer2, rpc, token)
    for period in (24, 17_279, 17_281):  # 24 ledgers are two minutes
        rpc.period_ledgers = period
        assert "because of its budget period." in refusal(link(layer2, token))
    rpc.period_ledgers = 17_280
    assert link(layer2, token).status_code == 200


def test_a_rule_may_pay_only_our_receiving_address(layer2, rpc, token):  # FR-16b
    name_rule(layer2, rpc, token)
    thief = Keypair.random().public_key
    for recipients in (None, [], [thief], [GATEWAY_KEY.public_key], [RECEIVER, thief]):
        rpc.recipients = recipients
        assert "because of its recipients." in refusal(link(layer2, token))
    rpc.recipients = [RECEIVER]
    assert link(layer2, token).status_code == 200


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"account": Keypair.random().public_key, "rule_id": 1},
        {"account": ACCOUNT, "rule_id": True},
        {"account": ACCOUNT, "rule_id": -1},
        {"account": ACCOUNT, "rule_id": 2**32},
    ],
)
def test_malformed_link_requests_are_refused(layer2, token, body):
    refusal(post(layer2, token, "link", body))


def test_a_code_works_once_for_its_own_user_and_for_ten_minutes(
    layer2, rpc, wallet, token, monkeypatch
):  # A-L2-3, FR-14g
    name_rule(layer2, rpc, token)
    thief = layer2.sign_in(Keypair.random())
    assert "because of its name." in refusal(link(layer2, thief))
    assert link(layer2, token).status_code == 200
    assert "because of its name." in refusal(link(layer2, token))
    assert "because of its name." in refusal(link(layer2, thief))
    assert layer2.usage(token)["payer"] == ACCOUNT

    name_rule(layer2, rpc, token)
    later = time.time() + 601
    monkeypatch.setattr("gateway.store.time.time", lambda: later)
    assert "because of its name." in refusal(link(layer2, token))


def test_a_code_counts_only_for_the_wallet_that_asked_for_it(layer2, rpc, token):  # A-L2-3
    """Another wallet does not even learn what else is wrong with the rule."""
    name_rule(layer2, rpc, token)
    rpc.expire()
    assert "because of its valid_until." in refusal(link(layer2, token))
    stranger = layer2.sign_in(Keypair.random())
    assert "because of its name." in refusal(link(layer2, stranger))


def test_linking_again_replaces_the_earlier_link(layer2, rpc, wallet, token):
    for rule_id in (1, 2):
        name_rule(layer2, rpc, token)
        body = {"account": ACCOUNT, "rule_id": rule_id}
        assert post(layer2, token, "link", body).status_code == 200
    assert layer2.store.smart_account(wallet.public_key, ASSET)["rule_id"] == 2


def test_the_permission_endpoints_need_a_token(layer2):
    for path in ("code", "link"):
        assert post(layer2, "sgw_wrong", path, {}).status_code == 401


def test_only_payments_inside_the_period_count(layer2, rpc, token):  # A-L2-4
    name_rule(layer2, rpc, token)
    link(layer2, token)
    period_start = LATEST_LEDGER - 17_280
    rpc.spending_history = [
        (400_000, period_start - 1),
        (200_000, period_start),
        (30_000, period_start + 1),
        (1_000, LATEST_LEDGER),
    ]
    assert layer2.usage(token)["cap_remaining"] == "0.0969000"

    rpc.period_ledgers = 100  # its owner can change the rule after it was linked
    rpc.spending_history = [(400_000, LATEST_LEDGER - 100), (1_000, LATEST_LEDGER - 99)]
    assert layer2.usage(token)["cap_remaining"] == "0.0999000"


def test_a_removed_or_expired_rule_is_a_cap_of_zero(layer2, rpc, token):  # A-L2-5, A-PRE-5
    name_rule(layer2, rpc, token)
    link(layer2, token)
    rpc.rule["valid_until"] = scval.to_uint32(LATEST_LEDGER)
    assert layer2.usage(token)["cap_remaining"] == "0.1000000"

    rpc.rule["valid_until"] = scval.to_uint32(LATEST_LEDGER - 1)
    assert layer2.usage(token)["cap_remaining"] == "0.0000000"
    assert layer2.ask(token).status_code == 402

    rpc.removed = True  # the account answers with error 3000 and the policy with 3220
    assert layer2.usage(token)["cap_remaining"] == "0.0000000"
    assert layer2.ask(token).status_code == 402


def test_the_permission_endpoints_do_not_exist_in_layer_1(gateway, wallet):  # A-STR-3
    token = gateway.sign_in(wallet)
    for path in ("code", "link"):
        assert post(gateway, token, path, {}).status_code == 404


def test_config_names_the_layer_2_programs_only_in_layer_2():
    asset = Asset("DUSD", Keypair.random().public_key)
    names = {
        "account_wasm_hash",
        "webauthn_verifier",
        "ed25519_verifier",
        "spending_limit_policy",
        "recipient_policy",
    }
    assert not names & set(public_config(SETTINGS, asset, TOKEN))
    layer_2 = dataclasses.replace(SETTINGS, payment_method="smart_account")
    config = public_config(layer_2, asset, TOKEN)
    assert all(config[name] == getattr(SETTINGS, name) for name in names)
    assert GATEWAY_KEY.secret not in str(config)
