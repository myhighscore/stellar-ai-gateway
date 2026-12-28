"""A-PROV: saved replies in each company's format. No network is used."""

import dataclasses
import json
from pathlib import Path

import anthropic
import httpx2
import openai
import pytest

from gateway.main import build_providers
from gateway.providers.anthropic_chat import AnthropicProvider
from gateway.providers.base import ProviderError, Usage
from gateway.providers.demo import DemoProvider
from gateway.providers.openai_chat import OpenAIProvider
from gateway.settings import load_settings

MESSAGES = [
    {"role": "system", "content": "Be brief."},
    {"role": "user", "content": "Hello"},
]
OPENAI_REPLY = {
    "id": "chatcmpl-1",
    "object": "chat.completion",
    "created": 1,
    "model": "gpt-6-luna",
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "Hi"},
            "finish_reason": "stop",
        }
    ],
    "usage": {
        "prompt_tokens": 1000,
        "completion_tokens": 20,
        "total_tokens": 1020,
        "prompt_tokens_details": {"cached_tokens": 400},
    },
}
ANTHROPIC_REPLY = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": "claude-haiku-5-5",
    "content": [{"type": "text", "text": "Hi"}],
    "stop_reason": "end_turn",
    "stop_sequence": None,
    "usage": {
        "input_tokens": 100,
        "cache_read_input_tokens": 400,
        "cache_creation_input_tokens": 50,
        "output_tokens": 20,
    },
}


def connect(provider, reply, status=200):
    """Answer the provider library from memory and keep the request it sent."""
    sent = {}

    def answer(request):
        sent.update(json.loads(request.content), request=request)
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, httpx2.Response):
            return reply
        return httpx2.Response(status, json=reply)

    transport = httpx2.MockTransport(answer)
    provider._client = provider._client.with_options(http_client=httpx2.Client(transport=transport))
    return sent


def test_openai():  # A-PROV-1, A-PROV-7
    provider = OpenAIProvider("test")
    sent = connect(provider, OPENAI_REPLY)
    completion = provider.complete("gpt-6-luna", MESSAGES, 64)
    assert completion.usage == Usage(1000, 400, 20)
    assert (completion.text, completion.finish_reason) == ("Hi", "stop")
    assert sent["reasoning_effort"] == "none"
    assert sent["max_completion_tokens"] == 64


def test_anthropic():  # A-PROV-2, A-PROV-7
    provider = AnthropicProvider("test")
    sent = connect(provider, ANTHROPIC_REPLY)
    completion = provider.complete("claude-haiku-5-5", MESSAGES, 64)
    assert completion.usage == Usage(550, 400, 20)
    assert sent["thinking"] == {"type": "disabled"}
    assert sent["max_tokens"] == 64
    assert sent["system"] == "Be brief."
    assert sent["messages"] == [{"role": "user", "content": "Hello"}]


@pytest.mark.parametrize(
    ("theirs", "ours"),
    [("end_turn", "stop"), ("max_tokens", "length"), ("refusal", "content_filter")],
)
def test_anthropic_finish_reasons(theirs, ours):  # A-PROV-3
    provider = AnthropicProvider("test")
    connect(provider, ANTHROPIC_REPLY | {"stop_reason": theirs})
    assert provider.complete("claude-haiku-5-5", MESSAGES, 64).finish_reason == ours


@pytest.mark.parametrize(
    ("make", "reply"), [(OpenAIProvider, OPENAI_REPLY), (AnthropicProvider, ANTHROPIC_REPLY)]
)
def test_no_token_counts(make, reply):  # A-PROV-4
    provider = make("test")
    connect(provider, {name: value for name, value in reply.items() if name != "usage"})
    with pytest.raises(ProviderError):
        provider.complete("model", MESSAGES, 64)


@pytest.mark.parametrize("make", [OpenAIProvider, AnthropicProvider])
def test_errors_and_timeouts(make):  # A-PROV-5
    provider = make("test")
    assert provider._client.timeout == 60 and provider._client.max_retries == 0
    connect(provider, {"error": {"message": "private detail"}}, status=500)
    with pytest.raises(ProviderError) as failure:
        provider.complete("model", MESSAGES, 64)
    assert "private detail" not in str(failure.value)
    connect(provider, httpx2.ReadTimeout("too slow"))
    with pytest.raises(ProviderError):
        provider.complete("model", MESSAGES, 64)


@pytest.mark.parametrize("make", [OpenAIProvider, AnthropicProvider])
@pytest.mark.parametrize(
    ("kind", "body"),
    [("text/html", "<html>"), ("application/json", "<html>"), ("application/json", "[1]")],
)
def test_a_web_page_in_place_of_an_answer(gateway, wallet, make, kind, body):  # EXTRA-27
    """Like every other fault of a company: 502, a failed record, and no charge."""
    gateway.provider = make("test")
    connect(gateway.provider, httpx2.Response(200, text=body, headers={"content-type": kind}))
    gateway.start()
    reply = gateway.ask(gateway.sign_in(wallet))
    assert (reply.status_code, reply.json()["error"]["code"]) == (502, "provider_error")
    assert [record.state for record in gateway.records(wallet)] == ["failed"]
    assert gateway.payment.payments == {}


@pytest.mark.parametrize(
    ("make", "reply"),
    [
        (OpenAIProvider, OPENAI_REPLY | {"usage": {}}),
        (OpenAIProvider, OPENAI_REPLY | {"usage": OPENAI_REPLY["usage"] | {"prompt_tokens": None}}),
        (OpenAIProvider, OPENAI_REPLY | {"choices": [{}]}),
        (AnthropicProvider, ANTHROPIC_REPLY | {"usage": {}}),
        (AnthropicProvider, ANTHROPIC_REPLY | {"content": None}),
    ],
)
def test_json_with_holes_in_place_of_an_answer(gateway, wallet, make, reply):  # EXTRA-27b
    """Also 502, a failed record, and no charge: without every part there is nothing to bill."""
    gateway.provider = make("test")
    connect(gateway.provider, reply)
    gateway.start()
    answer = gateway.ask(gateway.sign_in(wallet))
    assert (answer.status_code, answer.json()["error"]["code"]) == (502, "provider_error")
    assert [record.state for record in gateway.records(wallet)] == ["failed"]
    assert gateway.payment.payments == {}


COMPANIES = [
    (OpenAIProvider, "OPENAI", "https://api.openai.com/v1", OPENAI_REPLY),
    (AnthropicProvider, "ANTHROPIC", "https://api.anthropic.com", ANTHROPIC_REPLY),
]


@pytest.mark.parametrize(("make", "company", "address", "reply"), COMPANIES)
def test_the_shell_does_not_change_the_address(monkeypatch, make, company, address, reply):
    monkeypatch.setenv(f"{company}_BASE_URL", "http://elsewhere.example/")
    assert str(make("ours")._client.base_url).rstrip("/") == address


@pytest.mark.parametrize(("make", "company", "address", "reply"), COMPANIES)
def test_the_shell_adds_nothing_to_a_request(monkeypatch, make, company, address, reply):
    """.env is the only source of settings."""
    monkeypatch.setenv(f"{company}_CUSTOM_HEADERS", "Authorization: Bearer theirs\nX-Other: theirs")
    monkeypatch.setenv("OPENAI_ORG_ID", "theirs")
    monkeypatch.setenv("OPENAI_PROJECT_ID", "theirs")
    settings = dataclasses.replace(
        load_settings(Path("no such file")), openai_api_key="ours", anthropic_api_key="ours"
    )
    provider = build_providers(settings)[company.lower()]
    sent = connect(provider, reply)
    provider.complete("model", MESSAGES, 64)
    assert str(sent["request"].url).startswith(f"{address}/")
    assert sent["request"].headers["Authorization"] == "Bearer ours"
    assert "theirs" not in str(sent["request"].headers.raw)


@pytest.mark.parametrize(("make", "company", "address", "reply"), COMPANIES)
def test_the_shell_cannot_put_questions_in_the_log(
    monkeypatch, caplog, make, company, address, reply
):
    monkeypatch.setenv(f"{company}_LOG", "debug")
    openai._setup_logging()  # what each library does when it is imported
    anthropic._setup_logging()
    settings = dataclasses.replace(
        load_settings(Path("no such file")), openai_api_key="ours", anthropic_api_key="ours"
    )
    provider = build_providers(settings)[company.lower()]
    connect(provider, reply)
    provider.complete("model", MESSAGES, 64)
    assert caplog.text == ""


def test_demo_model():  # A-PROV-6
    provider = DemoProvider(delay_seconds=0)
    full = provider.complete("demo-model", MESSAGES, 512)
    assert full.text.startswith("[Simulated answer]") and full.finish_reason == "stop"
    assert full.usage.input_tokens == 3
    short = provider.complete("demo-model", MESSAGES, 5)
    assert (short.usage.output_tokens, short.finish_reason) == (5, "length")
