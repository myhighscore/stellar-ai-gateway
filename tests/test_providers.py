"""A-PROV: saved replies in each company's format. No network is used."""

import json

import httpx2
import pytest

from gateway.providers.anthropic_chat import AnthropicProvider
from gateway.providers.base import ProviderError, Usage
from gateway.providers.demo import DemoProvider
from gateway.providers.openai_chat import OpenAIProvider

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
        sent.update(json.loads(request.content))
        if isinstance(reply, Exception):
            raise reply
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


def test_demo_model():  # A-PROV-6
    provider = DemoProvider(delay_seconds=0)
    full = provider.complete("demo-model", MESSAGES, 512)
    assert full.text.startswith("[Simulated answer]") and full.finish_reason == "stop"
    assert full.usage.input_tokens == 3
    short = provider.complete("demo-model", MESSAGES, 5)
    assert (short.usage.output_tokens, short.finish_reason) == (5, "length")
