"""What every AI provider adapter must offer."""

from dataclasses import dataclass
from typing import Literal, Protocol

TIMEOUT_SECONDS = 60


@dataclass(frozen=True)
class Usage:
    input_tokens: int  # includes cached ones
    cached_input_tokens: int
    output_tokens: int

    def __post_init__(self):
        # A company's reply can lack a count, or have null there. Then nothing can be billed.
        for count in (self.input_tokens, self.cached_input_tokens, self.output_tokens):
            if type(count) is not int:
                raise TypeError("a token count is not a whole number")


@dataclass(frozen=True)
class Completion:
    text: str
    finish_reason: Literal["stop", "length", "content_filter"]
    usage: Usage


class ProviderError(Exception):
    """The model call failed. The message is a short reason for our log, never provider text."""


class Provider(Protocol):
    def complete(self, model: str, messages: list[dict], max_output_tokens: int) -> Completion:
        """Call the model once. Raises ProviderError when there is no answer we can bill."""
        ...
