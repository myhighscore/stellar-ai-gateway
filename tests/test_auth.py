"""A-AUTH: one signature, one token."""

import base64
import sqlite3
import threading
import time

import pytest
from stellar_sdk import Keypair


def challenge_for(gateway, key):
    return gateway.http.post("/auth/challenge", json={"address": key.public_key}).json()


def redeem(gateway, challenge, signature: bytes):
    body = {
        "challenge_id": challenge["challenge_id"],
        "signature": base64.b64encode(signature).decode(),
    }
    return gateway.http.post("/auth/token", json=body)


def test_a_correct_signature_gives_a_token_once(gateway, wallet):  # A-AUTH-1, A-AUTH-2
    challenge = challenge_for(gateway, wallet)
    assert wallet.public_key in challenge["message"] and "testnet" in challenge["message"]
    signature = wallet.sign_message(challenge["message"])
    assert redeem(gateway, challenge, signature).json()["token"].startswith("sgw_")
    assert redeem(gateway, challenge, signature).status_code == 401


def test_the_same_signature_twice_at_the_same_moment(gateway, wallet):  # A-AUTH-2
    challenge = challenge_for(gateway, wallet)
    signature = wallet.sign_message(challenge["message"])
    codes = []
    threads = [
        threading.Thread(
            target=lambda: codes.append(redeem(gateway, challenge, signature).status_code)
        )
        for _ in range(5)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(codes) == [200, 401, 401, 401, 401]


def test_an_old_challenge(gateway, wallet, monkeypatch):  # A-AUTH-3
    challenge = challenge_for(gateway, wallet)
    now = time.time()
    monkeypatch.setattr("gateway.store.time.time", lambda: now + 301)
    signature = wallet.sign_message(challenge["message"])
    assert redeem(gateway, challenge, signature).status_code == 401


def test_another_wallet_or_another_message(gateway, wallet):  # A-AUTH-4
    challenge = challenge_for(gateway, wallet)
    by_other = Keypair.random().sign_message(challenge["message"])
    changed = wallet.sign_message(challenge["message"] + " ")
    assert redeem(gateway, challenge, by_other).status_code == 401
    assert redeem(gateway, challenge, changed).status_code == 401


def test_an_old_token(gateway, token, monkeypatch):  # A-AUTH-5
    now = time.time()
    monkeypatch.setattr("gateway.store.time.time", lambda: now + 7 * 24 * 3600 + 1)
    assert gateway.ask(token).status_code == 401


def test_only_a_hash_of_the_token_is_stored(gateway, token):  # A-AUTH-6
    stored = str(sqlite3.connect(gateway.db_path).execute("SELECT * FROM tokens").fetchall())
    assert token not in stored and token.removeprefix("sgw_") not in stored


def test_a_token_survives_a_restart(gateway, token):
    gateway.start()
    assert gateway.ask(token).status_code == 200


@pytest.mark.parametrize("address", [None, 5, "", "G123", "S" * 56, ["G"]])
def test_malformed_addresses(gateway, address):  # A-AUTH-7
    assert gateway.http.post("/auth/challenge", json={"address": address}).status_code == 400


@pytest.mark.parametrize("signature", [None, 5, "not base64!", "é"])
def test_malformed_signatures(gateway, wallet, signature):  # A-AUTH-7
    challenge = challenge_for(gateway, wallet)
    body = {"challenge_id": challenge["challenge_id"], "signature": signature}
    assert gateway.http.post("/auth/token", json=body).status_code == 400


def test_a_signature_of_the_wrong_length(gateway, wallet):  # A-AUTH-7
    assert redeem(gateway, challenge_for(gateway, wallet), b"short").status_code in (400, 401)
