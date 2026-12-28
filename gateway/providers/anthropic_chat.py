import anthropic
from anthropic.types import Message

from gateway.providers.base import TIMEOUT_SECONDS, Completion, ProviderError, Usage

ADDRESS = "https://api.anthropic.com"  # otherwise the library takes one from the shell
FINISH_REASONS = {"max_tokens": "length", "refusal": "content_filter"}


class AnthropicProvider:
    def __init__(self, api_key: str):
        # No automatic retries: a repeated call could cost us twice for one answer.
        self._client = anthropic.Anthropic(
            api_key=api_key, base_url=ADDRESS, timeout=TIMEOUT_SECONDS, max_retries=0
        )

    def complete(self, model: str, messages: list[dict], max_output_tokens: int) -> Completion:
        # Anthropic takes system text as a separate field, not as a message.
        system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
        conversation = [m for m in messages if m["role"] != "system"]
        try:
            reply = self._client.messages.create(
                model=model,
                system=system or anthropic.omit,
                messages=conversation,
                max_tokens=max_output_tokens,
                thinking={"type": "disabled"},  # hidden thinking would be billed to the user
            )
        except (anthropic.AnthropicError, ValueError) as error:  # ValueError: JSON that is broken
            raise ProviderError(type(error).__name__) from error

        if not isinstance(reply, Message):  # such as the text of a web page
            raise ProviderError("the reply is not an answer in JSON")
        if reply.usage is None:
            raise ProviderError("no usage in the reply")
        try:
            return _completion(reply)
        except (AttributeError, TypeError) as error:  # JSON with holes, such as "content": null
            raise ProviderError("a part of the answer is missing in the reply") from error


def _completion(reply: Message) -> Completion:
    cached = reply.usage.cache_read_input_tokens or 0
    written = reply.usage.cache_creation_input_tokens or 0
    return Completion(
        text="".join(block.text for block in reply.content if block.type == "text"),
        finish_reason=FINISH_REASONS.get(reply.stop_reason, "stop"),
        usage=Usage(
            input_tokens=reply.usage.input_tokens + cached + written,
            cached_input_tokens=cached,
            output_tokens=reply.usage.output_tokens,
        ),
    )
