"""A fake model, so the project runs without any provider key. It calls no AI."""

import time

from gateway.providers.base import Completion, Usage

ANSWER = (
    "[Simulated answer] This text is fixed and no AI model was called. "
    "The payment for it is a real transaction on Stellar testnet: "
    "the gateway counts the words as tokens, works out the cost, "
    "and pulls exactly that amount from the allowance you approved."
)


class DemoProvider:
    def __init__(self, delay_seconds: int):
        self._delay_seconds = delay_seconds

    def complete(self, model: str, messages: list[dict], max_output_tokens: int) -> Completion:
        time.sleep(self._delay_seconds)
        words = ANSWER.split()
        given = words[:max_output_tokens]
        return Completion(
            text=" ".join(given),
            finish_reason="stop" if len(given) == len(words) else "length",
            usage=Usage(
                input_tokens=sum(len(m["content"].split()) for m in messages),
                cached_input_tokens=0,
                output_tokens=len(given),
            ),
        )
