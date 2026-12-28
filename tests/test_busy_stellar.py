"""What we do when Stellar's testnet services are busy or broken. No network, no real waits."""

import json
from types import SimpleNamespace

import httpx2
import openai
import pytest
import requests
from stellar_sdk import SorobanServer
from stellar_sdk.client.requests_client import RequestsClient
from stellar_sdk.client.response import Response
from stellar_sdk.exceptions import (
    BadResponseError,
    Ed25519SecretSeedInvalidError,
    SorobanRpcErrorResponse,
)

from gateway.patient_client import SERVER_BUSY, PatientClient
from gateway.plain_errors import plain_errors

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


@pytest.mark.parametrize("error", [KeyError("bug"), Ed25519SecretSeedInvalidError("S...")])
def test_our_own_mistakes_are_not_blamed_on_others(error):
    with pytest.raises(type(error)), plain_errors():
        raise error
