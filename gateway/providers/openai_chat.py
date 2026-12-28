import openai
from openai.types.chat import ChatCompletion

from gateway.providers.base import TIMEOUT_SECONDS, Completion, ProviderError, Usage

ADDRESS = "https://api.openai.com/v1"  # otherwise the library takes one from the shell
FINISH_REASONS = {"length": "length", "content_filter": "content_filter"}


class OpenAIProvider:
    def __init__(self, api_key: str):
        # No automatic retries: a repeated call could cost us twice for one answer.
        self._client = openai.OpenAI(
            api_key=api_key, base_url=ADDRESS, timeout=TIMEOUT_SECONDS, max_retries=0
        )

    def complete(self, model: str, messages: list[dict], max_output_tokens: int) -> Completion:
        try:
            reply = self._client.chat.completions.create(
                model=model,
                messages=messages,
                max_completion_tokens=max_output_tokens,
                reasoning_effort="none",  # hidden reasoning would be billed to the user
            )
        except (openai.OpenAIError, ValueError) as error:  # ValueError: JSON that is broken
            raise ProviderError(type(error).__name__) from error

        if not isinstance(reply, ChatCompletion):  # such as the text of a web page
            raise ProviderError("the reply is not an answer in JSON")
        if reply.usage is None or not reply.choices:
            raise ProviderError("no usage or no choices in the reply")
        try:
            return _completion(reply)
        except (AttributeError, TypeError) as error:  # JSON with holes, such as "usage": {}
            raise ProviderError("a part of the answer is missing in the reply") from error


def _completion(reply: ChatCompletion) -> Completion:
    choice = reply.choices[0]
    details = reply.usage.prompt_tokens_details
    return Completion(
        text=choice.message.content or choice.message.refusal or "",
        finish_reason=FINISH_REASONS.get(choice.finish_reason, "stop"),
        usage=Usage(
            input_tokens=reply.usage.prompt_tokens,  # already includes cached tokens
            cached_input_tokens=(details.cached_tokens or 0) if details else 0,
            output_tokens=reply.usage.completion_tokens,
        ),
    )
