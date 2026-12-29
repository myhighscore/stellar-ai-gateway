"""What we do when Stellar's testnet services are busy or broken. No network, no real waits."""

import json
import traceback
from pathlib import Path
from types import SimpleNamespace

import httpx2
import openai
import pytest
import requests
from stellar_sdk import Keypair, SorobanServer
from stellar_sdk.client.requests_client import RequestsClient
from stellar_sdk.client.response import Response
from stellar_sdk.exceptions import (
    AccountNotFoundException,
    BadResponseError,
    Ed25519PublicKeyInvalidError,
    SorobanRpcErrorResponse,
)

from gateway.patient_client import SERVER_BUSY, PatientClient
from gateway.plain_errors import plain_errors
from gateway.settings import load_settings
from tools.testnet import FRIENDBOT_TRIES, fund_with_xlm

NETWORK = {"result": {"passphrase": "a test network", "protocolVersion": 30}}
BUSY = {"error": {"code": SERVER_BUSY, "message": "preflight queue full; retry later"}}
BROKEN = {"error": {"code": -32603, "message": "internal error"}}


@pytest.fixture
def waits(monkeypatch):
    """How long the code wanted to sleep, in seconds."""
    seconds = []
    monkeypatch.setattr("time.sleep", seconds.append)
    return seconds


@pytest.fixture
def stellar(monkeypatch, waits):
    """A server that gives its `replies` in turn, then the last one again and again."""
    stellar = SimpleNamespace(replies=[], calls=0)

    def post(client, url, data=None, json_data=None):
        reply = stellar.replies[min(stellar.calls, len(stellar.replies) - 1)]
        stellar.calls += 1
        if isinstance(reply, str):
            return Response(502, reply, {}, url)
        return Response(200, json.dumps({"jsonrpc": "2.0", "id": 1} | reply), {}, url)

    monkeypatch.setattr(RequestsClient, "post", post)
    stellar.get_network = SorobanServer("http://stellar", PatientClient()).get_network
    return stellar


def test_a_busy_server_is_asked_again(stellar):
    stellar.replies = [BUSY, BUSY, NETWORK]
    assert stellar.get_network().passphrase == "a test network"
    assert stellar.calls == 3


def test_a_server_that_stays_busy_ends_with_the_sdks_error(stellar, waits):
    stellar.replies = [BUSY]
    with pytest.raises(SorobanRpcErrorResponse, match="queue full"):
        stellar.get_network()
    assert stellar.calls == len(waits) + 1
    assert waits == sorted(waits) and 10 < sum(waits) <= 15


@pytest.mark.parametrize(
    ("reply", "error"),
    [(BROKEN, SorobanRpcErrorResponse), ("<html>Bad gateway</html>", BadResponseError)],
)
def test_nothing_else_is_repeated(stellar, reply, error):
    stellar.replies = [reply]
    with pytest.raises(error):
        stellar.get_network()
    assert stellar.calls == 1


@pytest.fixture
def friendbot(monkeypatch, waits):
    """Answers 503 to every request. Request number `works_at` creates the account anyway."""
    friendbot = SimpleNamespace(requests=0, works_at=None)

    def get(url, params, timeout):
        friendbot.requests += 1
        reply = requests.Response()
        reply.status_code = 503
        return reply

    def load_account(address):
        if friendbot.works_at is None or friendbot.requests < friendbot.works_at:
            raise AccountNotFoundException(address)

    monkeypatch.setattr("requests.get", get)
    settings = load_settings(Path("no such file"))
    server = SimpleNamespace(load_account=load_account)
    friendbot.create = lambda: fund_with_xlm(server, settings, "G123", "gateway account")
    return friendbot


def test_friendbot_is_asked_until_the_account_exists(friendbot, capsys):
    friendbot.works_at = 3
    friendbot.create()
    assert friendbot.requests == 3
    assert "Created the gateway account G123" in capsys.readouterr().out


def test_a_friendbot_that_never_works_is_named(friendbot, capsys):
    with pytest.raises(SystemExit, match="Friendbot.*run the same command again"):
        friendbot.create()
    assert friendbot.requests == FRIENDBOT_TRIES
    assert "Created" not in capsys.readouterr().out


REFUSAL = httpx2.Response(
    503,
    json={"error": {"message": "Stellar testnet cannot be reached."}},
    request=httpx2.Request("POST", "http://gateway"),
)


@pytest.mark.parametrize(
    ("error", "who", "reason"),
    [
        (SorobanRpcErrorResponse(SERVER_BUSY, "queue full"), "Stellar testnet", "queue full"),
        (requests.ConnectionError("refused"), "The gateway", "refused"),
        (
            openai.APIStatusError("503", response=REFUSAL, body=None),
            "The gateway",
            "Stellar testnet cannot be reached.",
        ),
    ],
)
def test_a_program_says_who_did_not_answer(error, who, reason):
    with pytest.raises(SystemExit) as end, plain_errors():
        raise error
    assert end.value.code == (
        f"{who} did not answer as expected. Wait a minute and run the same command again.\n"
        f"Reason: {reason}"
    )


@pytest.mark.parametrize("error", [KeyError("bug"), Ed25519PublicKeyInvalidError("G...")])
def test_our_own_mistakes_are_not_blamed_on_others(error):
    with pytest.raises(type(error)), plain_errors():
        raise error


def test_ctrl_c_ends_a_program_without_a_traceback():
    with pytest.raises(SystemExit) as end, plain_errors():
        raise KeyboardInterrupt
    assert end.value.code == 130


def test_a_mistyped_secret_key_is_never_shown():
    mistyped = Keypair.random().secret[:-1]
    refused = pytest.raises(SystemExit, match="secret key in .env is missing or not valid")
    with refused as end, plain_errors():
        Keypair.from_secret(mistyped)
    assert mistyped not in "".join(traceback.format_exception(end.value))
