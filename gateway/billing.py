"""Token prices, arithmetic, and the state of each charge.

A record moves answered -> submitted -> paid, or to unpaid, from where it is tried again.
"failed" means the model gave no answer, so nothing is owed.
"""

import json
import logging
import secrets
import time
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from pathlib import Path

from gateway.errors import GatewayError
from gateway.payments.base import (
    ChargeResult,
    PaymentMethod,
    PaymentRefused,
    PaymentUnavailable,
)
from gateway.providers.base import Completion, Usage
from gateway.rates import Rate, RateSource
from gateway.store import BillingRecord, Store

log = logging.getLogger("gateway")

UNITS = 10_000_000  # units in 1.0 of any of our assets
TOKENS_PER_PRICE = 1_000_000  # prices are dollars per million tokens

# Room for the formatting tokens a provider adds around each message and around the prompt.
HIDDEN_TOKENS_PER_MESSAGE = 16
HIDDEN_TOKENS_PER_REQUEST = 64


@dataclass(frozen=True)
class ModelPrice:
    provider: str
    input: Decimal
    cached_input: Decimal
    output: Decimal


@dataclass(frozen=True)
class PriceTable:
    version: str
    xlm_usd_fixed: Decimal
    models: dict[str, ModelPrice]


def load_prices(path: Path) -> PriceTable:
    table = json.loads(path.read_text(encoding="utf-8"))
    models = {
        name: ModelPrice(
            provider=entry["provider"],
            input=Decimal(entry["input"]),
            cached_input=Decimal(entry["cached_input"]),
            output=Decimal(entry["output"]),
        )
        for name, entry in table["models"].items()
    }
    return PriceTable(table["version"], Decimal(table["xlm_usd_fixed"]), models)


def format_units(units: int) -> str:
    """Write units as a decimal amount: 4719 becomes "0.0004719"."""
    return f"{Decimal(units) / UNITS:.7f}"


def ai_cost_units(price: ModelPrice, usage: Usage, rate: Rate) -> int:
    uncached = usage.input_tokens - usage.cached_input_tokens
    dollars = (
        uncached * price.input
        + usage.cached_input_tokens * price.cached_input
        + usage.output_tokens * price.output
    ) / TOKENS_PER_PRICE
    return _round(dollars / rate.asset_usd * UNITS, ROUND_CEILING)


def fee_units(stroops: int, rate: Rate) -> int:
    """Convert a network fee to the asset. XLM also has 7 decimals, so no scaling."""
    return _round(stroops * rate.xlm_usd / rate.asset_usd, ROUND_CEILING)


def fee_credit_units(charged_stroops: int, actual_stroops: int, rate: Rate) -> int:
    """What we owe back when the real fee was lower than the one charged. Never negative."""
    difference = max(charged_stroops - actual_stroops, 0)
    return _round(difference * rate.xlm_usd / rate.asset_usd, ROUND_FLOOR)


def max_input_tokens(messages: list[dict]) -> int:
    """An upper limit, because one token always covers at least one byte of text."""
    text_bytes = sum(len(message["content"].encode("utf-8")) for message in messages)
    return text_bytes + HIDDEN_TOKENS_PER_MESSAGE * len(messages) + HIDDEN_TOKENS_PER_REQUEST


def _round(value: Decimal, rounding: str) -> int:
    return int(value.to_integral_value(rounding))


class Billing:
    def __init__(
        self,
        prices: PriceTable,
        rates: RateSource,
        payment: PaymentMethod,
        store: Store,
        asset: str,
    ):
        self.prices = prices
        self.asset = asset
        self._rates = rates
        self._payment = payment
        self._store = store

    def require_cover(
        self, user: str, model: str, messages: list[dict], max_output_tokens: int
    ) -> str:
        """Refuse unless balance and cap cover the highest possible cost. Returns the payer."""
        rate = self._rates.get(self.asset)
        most_tokens = Usage(max_input_tokens(messages), 0, max_output_tokens)
        highest_fee = fee_units(self._payment.max_fee_stroops(), rate)
        worst_case = ai_cost_units(self.prices.models[model], most_tokens, rate) + highest_fee
        permission = self._payment.status(user, self.asset)
        could_cost = (
            f"this request could cost up to {format_units(worst_case)} {self.asset}, "
            f"of which {format_units(highest_fee)} is the network fee"
        )
        if permission.cap_remaining == 0:  # missing, expired, cancelled or used up
            raise GatewayError(
                402,
                "insufficient_permission",
                f"Your remaining cap is {format_units(0)} and {could_cost}. "
                "Allow a budget, and ask again.",
            )
        if permission.cap_remaining < worst_case:
            raise GatewayError(
                402,
                "insufficient_permission",
                f"Your remaining cap is {format_units(permission.cap_remaining)} and "
                f"{could_cost}. Grant a higher cap. A shorter answer lowers only the rest.",
            )
        if permission.balance < worst_case:
            payer = f"{permission.payer[:4]}...{permission.payer[-4:]}"
            raise GatewayError(
                402,
                "insufficient_balance",
                f"Your account {payer} holds {format_units(permission.balance)} and {could_cost}. "
                f"Add {self.asset} to this account. A shorter answer lowers only the rest.",
            )
        return permission.payer

    def record_answer(
        self, user: str, payer: str, model: str, messages: list[dict], completion: Completion
    ) -> BillingRecord:
        """Save what is owed. This must happen before the answer is returned."""
        usage = completion.usage
        if usage.input_tokens > max_input_tokens(messages):
            log.warning("model=%s used more input tokens than our upper limit", model)
        rate = self._rates.get(self.asset)
        cost = ai_cost_units(self.prices.models[model], usage, rate)
        return self._add_record(
            user, payer, model, usage, state="answered", ai_cost_units=cost, total_units=cost
        )

    def record_failure(self, user: str, payer: str, model: str) -> None:
        self._add_record(user, payer, model, Usage(0, 0, 0), state="failed", error="provider_error")

    def _add_record(
        self, user: str, payer: str, model: str, usage: Usage, **amounts
    ) -> BillingRecord:
        record = BillingRecord(
            id="req_" + secrets.token_hex(12),
            created_at=int(time.time()),
            address=user,
            payer=payer,
            model=model,
            simulated=self.prices.models[model].provider == "demo",
            input_tokens=usage.input_tokens,
            cached_input_tokens=usage.cached_input_tokens,
            output_tokens=usage.output_tokens,
            price_version=self.prices.version,
            asset=self.asset,
            **amounts,
        )
        self._store.add_record(record)
        return record

    def settle(self, record_id: str) -> BillingRecord:
        """Take one record as far as it can go now. Safe to call again after a crash.

        The caller must hold the wallet's lock.
        """
        record = self._store.record(record_id)
        if record.state == "submitted":
            # An earlier payment may have gone through. Never pay again until we know.
            result = self._payment.resolve(record.tx_hash, record.tx_valid_until)
            record = self._save_result(record, result)
        if record.state in ("answered", "unpaid"):
            record = self._charge(record)
        return record

    def collect_debts(self, user: str, wait_seconds: int) -> None:
        """Settle what this wallet still owes, or refuse the new request."""
        for owed in self._store.open_records(user):
            deadline = time.monotonic() + wait_seconds
            record = self.settle(owed.id)
            while record.state == "submitted" and time.monotonic() < deadline:
                time.sleep(1)
                record = self.settle(owed.id)

            if record.state == "submitted":
                raise payment_pending()
            if record.state == "unpaid" and record.error == "stellar_unavailable":
                raise PaymentUnavailable
            if record.state == "unpaid":
                raise self._still_unpaid(record)

    def _still_unpaid(self, record: BillingRecord) -> GatewayError:
        """Say what is owed and what helps. Each try sets the fee anew, so we name its limit."""
        highest_fee = fee_units(self._payment.max_fee_stroops(), self._rates.get(record.asset))
        owed = (
            f"{format_units(record.ai_cost_units)} {record.asset} "
            f"plus a network fee of up to {format_units(highest_fee)}"
        )
        if record.error == "expired":  # it never entered a ledger, which is not the user's fault
            message = (
                f"The payment for an earlier answer did not get through on Stellar: {owed}. "
                "Repeat your request."
            )
        else:
            message = (
                f"An earlier answer is still unpaid: {owed}. Make sure your account holds enough, "
                "grant permission again, and repeat your request."
            )
        return GatewayError(402, "unpaid_balance", f"{message} It will be collected first.")

    def _charge(self, record: BillingRecord) -> BillingRecord:
        rate = self._rates.get(record.asset)
        try:
            estimate = self._payment.estimate_fee(
                record.address, record.ai_cost_units, record.asset
            )
        except PaymentRefused as refusal:
            return self._save_unpaid(record, refusal.code)
        except PaymentUnavailable:
            return self._save_unpaid(record, "stellar_unavailable")

        charged_fee = min(estimate, self._payment.max_fee_stroops())
        gross_fee = fee_units(charged_fee, rate)
        credit = min(self._store.fee_credit(record.address, record.asset), gross_fee)
        total = record.ai_cost_units + gross_fee - credit
        self._store.update_record(
            record.id,
            asset_usd=str(rate.asset_usd),
            xlm_usd=str(rate.xlm_usd),
            rate_time=rate.published_at,
            fee_estimate_stroops=estimate,
            fee_credit_units=credit,
            fee_units=gross_fee - credit,
            total_units=total,
        )

        def save_before_sending(tx_hash: str, valid_until: int) -> None:
            self._store.update_record(
                record.id, state="submitted", tx_hash=tx_hash, tx_valid_until=valid_until
            )

        result = self._payment.charge(
            record.address, total, record.asset, on_signed=save_before_sending
        )
        return self._save_result(self._store.record(record.id), result)

    def _save_result(self, record: BillingRecord, result: ChargeResult) -> BillingRecord:
        if result.status == "failed":
            return self._save_unpaid(record, result.error, result.tx_hash)
        if result.status == "paid":
            rate = Rate(Decimal(record.asset_usd), Decimal(record.xlm_usd), record.rate_time)
            charged_fee = min(record.fee_estimate_stroops, self._payment.max_fee_stroops())
            new_credit = fee_credit_units(charged_fee, result.fee_stroops, rate)
            self._store.mark_paid(record, result.fee_stroops, new_credit)
        record = self._store.record(record.id)
        log.info("request=%s state=%s tx=%s", record.id, record.state, record.tx_hash)
        return record

    def _save_unpaid(
        self, record: BillingRecord, error: str | None, tx_hash: str | None = None
    ) -> BillingRecord:
        self._store.update_record(record.id, state="unpaid", error=error, tx_hash=tx_hash)
        log.info("request=%s state=unpaid reason=%s", record.id, error)
        return self._store.record(record.id)


def payment_pending() -> GatewayError:
    return GatewayError(
        429,
        "previous_charge_pending",
        # Also said to a wallet that never paid, while its first answer is still being written.
        "An earlier request of this wallet is still being answered or paid. "
        "Wait a few seconds and try again.",
        headers={"Retry-After": "5"},
    )
