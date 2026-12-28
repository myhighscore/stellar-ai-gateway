"""Run one chat request in order: check, call the model, save, answer, charge."""

import logging
import threading
import time
from dataclasses import dataclass

from gateway.billing import Billing, Cover, payment_pending
from gateway.errors import GatewayError, invalid_request
from gateway.payments.base import PaymentUnavailable
from gateway.providers.base import Provider, ProviderError
from gateway.store import Store

log = logging.getLogger("gateway")

MAX_MESSAGES = 50
MAX_OUTPUT_TOKENS = 1024
DEFAULT_OUTPUT_TOKENS = 512
WAIT_FOR_LAST_CHARGE_SECONDS = 15
# Requests of one wallet that may wait at the same time. Each keeps a thread busy, and all
# wallets share 40 of those.
MAX_WAITING = 3
RECOVERY_SECONDS = 120  # longer than any payment we sent can stay valid

ALLOWED_FIELDS = {"model", "messages", "max_completion_tokens", "max_tokens", "stream"}
ROLES = ("system", "user", "assistant")


@dataclass(frozen=True)
class ChatRequest:
    model: str
    messages: list[dict]
    max_output_tokens: int


class ChatService:
    def __init__(self, billing: Billing, store: Store, providers: dict[str, Provider]):
        self._billing = billing
        self._store = store
        self._providers = providers
        self._wallet_locks: dict[str, threading.Lock] = {}
        self._waiting_places: dict[str, threading.Semaphore] = {}

    def models(self) -> list[dict]:
        """The models that can be used now: those whose provider has a key."""
        return [
            {
                "id": name,
                "object": "model",
                "owned_by": "demo (simulated)" if price.provider == "demo" else price.provider,
                "input_usd_per_million": str(price.input),
                "output_usd_per_million": str(price.output),
            }
            for name, price in self._billing.prices.models.items()
            if price.provider in self._providers
        ]

    def complete(self, user: str, body: dict, asset: str) -> dict:
        """Answer one request. It is paid in this asset, which main.py has checked."""
        request = self._parse(body)
        # One request per wallet at a time, held until its payment is finished. This is why
        # a wallet can never owe for more than one answer.
        lock = self._wait_for_turn(user)
        charge_has_lock = False
        try:
            self._billing.collect_debts(user, WAIT_FOR_LAST_CHARGE_SECONDS)
            cover = self._billing.require_cover(
                user, asset, request.model, request.messages, request.max_output_tokens
            )
            completion = self._call_model(user, cover, request)
            record = self._billing.record_answer(
                user, cover, request.model, request.messages, completion
            )
            # The payment runs in its own thread, so the user does not wait for Stellar and
            # it happens even if their app disconnects. If we crash, recover() finishes it.
            threading.Thread(target=self._charge, args=(record.id, lock), daemon=True).start()
            charge_has_lock = True
        finally:
            if not charge_has_lock:
                lock.release()

        usage = completion.usage
        log.info(
            "request=%s model=%s input=%d output=%d state=answered",
            record.id,
            request.model,
            usage.input_tokens,
            usage.output_tokens,
        )
        return {
            "id": record.id,
            "object": "chat.completion",
            "created": record.created_at,
            "model": request.model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": completion.text},
                    "finish_reason": completion.finish_reason,
                }
            ],
            "usage": {
                "prompt_tokens": usage.input_tokens,
                "completion_tokens": usage.output_tokens,
                "total_tokens": usage.input_tokens + usage.output_tokens,
            },
        }

    def recover(self) -> None:
        """After a restart, finish the payments that the last run left open."""
        for user in self._store.addresses_with_open_records():
            with self._wallet_lock(user):
                try:
                    self._billing.collect_debts(user, RECOVERY_SECONDS)
                except (GatewayError, PaymentUnavailable):
                    pass  # still owed; the wallet's next request tries again
                except Exception:
                    log.exception("could not recover the payments of one wallet")

    def _call_model(self, user: str, cover: Cover, request: ChatRequest):
        provider = self._providers[self._billing.prices.models[request.model].provider]
        started = time.monotonic()
        try:
            return provider.complete(request.model, request.messages, request.max_output_tokens)
        except ProviderError as error:
            log.warning(
                "model=%s failed after %ds: %s",
                request.model,
                time.monotonic() - started,
                error,
            )
            self._billing.record_failure(user, cover, request.model)
            raise GatewayError(
                502,
                "provider_error",
                "The AI provider did not return a usable answer. You were not charged. "
                "Try again, or choose another model.",
            )

    def _charge(self, record_id: str, lock: threading.Lock) -> None:
        try:
            self._billing.settle(record_id)
        except Exception:
            log.exception("request=%s could not be charged now", record_id)
        finally:
            lock.release()

    def _wait_for_turn(self, user: str) -> threading.Lock:
        """Take this wallet's lock, or refuse if that takes too long or too many wait already."""
        lock = self._wallet_lock(user)
        place = self._waiting_places.setdefault(user, threading.Semaphore(MAX_WAITING))
        if not place.acquire(blocking=False):
            raise payment_pending()
        try:
            if not lock.acquire(timeout=WAIT_FOR_LAST_CHARGE_SECONDS):
                raise payment_pending()
        finally:
            place.release()
        return lock

    def _wallet_lock(self, user: str) -> threading.Lock:
        return self._wallet_locks.setdefault(user, threading.Lock())

    def _parse(self, body: dict) -> ChatRequest:
        for name in body:
            if name not in ALLOWED_FIELDS:
                raise _unsupported(name, "Remove it and try again.")
        if body.get("stream") not in (None, False):
            raise _unsupported("stream", "Answers arrive in one piece. Set it to false.")

        available = [model["id"] for model in self.models()]
        if body.get("model") not in available:
            raise GatewayError(
                400,
                "model_not_found",
                f"This model is not available. Choose one of: {', '.join(available)}.",
            )

        messages = body.get("messages")
        if not isinstance(messages, list) or not 1 <= len(messages) <= MAX_MESSAGES:
            raise invalid_request(f"messages must be a list of 1 to {MAX_MESSAGES} items.")
        for message in messages:
            if (
                not isinstance(message, dict)
                or set(message) != {"role", "content"}
                or message["role"] not in ROLES
                or not isinstance(message["content"], str)
            ):
                raise invalid_request(
                    "Each message needs exactly a role (system, user or assistant) "
                    "and a content that is text."
                )
        if messages[-1]["role"] != "user":
            raise invalid_request("The last message must have the role user.")

        return ChatRequest(body["model"], messages, _output_limit(body))


def _output_limit(body: dict) -> int:
    given = [
        body[name] for name in ("max_completion_tokens", "max_tokens") if body.get(name) is not None
    ]
    limit = given[0] if given else DEFAULT_OUTPUT_TOKENS
    # type() rather than isinstance(), because True counts as an int in Python.
    if type(limit) is not int or not 1 <= limit <= MAX_OUTPUT_TOKENS or len(given) > 1:
        raise invalid_request(
            "Set either max_completion_tokens or max_tokens, "
            f"to a whole number from 1 to {MAX_OUTPUT_TOKENS}."
        )
    return limit


def _unsupported(name: str, next_step: str) -> GatewayError:
    return GatewayError(
        400, "unsupported_parameter", f"The field {name!r} is not supported. {next_step}"
    )
