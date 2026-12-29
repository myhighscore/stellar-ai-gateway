"""Token prices, arithmetic, and the state of each charge.

A record moves answered -> submitted -> paid, or to unpaid, from where it is tried again.
"failed" means the model gave no answer, so nothing is owed.

With ANSWERS_PER_PAYMENT above 1, the answers of a wallet in one asset wait as "answered" and
then take these steps together, in one payment. The functions with "group" in their name do that.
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
from gateway.rates import DOLLARS, PriceUnavailable, Rate, RateSource
from gateway.store import BillingRecord, Store

log = logging.getLogger("gateway")

UNITS = 10_000_000  # units in 1.0 of any of our assets
TOKENS_PER_PRICE = 1_000_000  # prices are dollars per million tokens

# Room for the formatting tokens a provider adds around each message and around the prompt.
HIDDEN_TOKENS_PER_MESSAGE = 16
HIDDEN_TOKENS_PER_REQUEST = 64

# The highest cost in EURC or XLM is 5% higher, because the price can move before the charge.
PRICE_MOVEMENT = Decimal("1.05")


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


@dataclass(frozen=True)
class Cover:
    """What was agreed when a request was accepted: who pays, in which asset, at which price."""

    payer: str
    asset: str
    rate: Rate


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
    ):
        self.prices = prices
        self._rates = rates
        self._payment = payment
        self._store = store

    def require_cover(
        self,
        user: str,
        asset: str,
        model: str,
        messages: list[dict],
        max_output_tokens: int,
        waiting: int = 0,
    ) -> Cover:
        """Refuse unless balance and cap cover the highest possible cost.

        And with it the units of the answers that wait for a payment, which will take them too.
        """
        rate = self._rates.get(asset)
        most_tokens = Usage(max_input_tokens(messages), 0, max_output_tokens)
        highest_fee = fee_units(self._payment.max_fee_stroops(), rate)
        worst_case = ai_cost_units(self.prices.models[model], most_tokens, rate) + highest_fee
        if asset not in DOLLARS:
            worst_case = _round(worst_case * PRICE_MOVEMENT, ROUND_CEILING)
        permission = self._payment.status(user, asset)
        could_cost = (
            f"this request could cost up to {format_units(worst_case)} {asset}, "
            f"of which {format_units(highest_fee)} is the network fee"
        )
        if asset not in DOLLARS:
            could_cost += ", with 5% added in case the price moves"
        if permission.cap_remaining == 0:  # missing, expired, cancelled or used up
            raise GatewayError(
                402,
                "insufficient_permission",
                f"Your remaining cap is {format_units(0)} and {could_cost}. "
                "Allow a budget, and ask again.",
            )
        if permission.cap_remaining < worst_case + waiting:
            raise GatewayError(
                402,
                "insufficient_permission",
                f"Your remaining cap is {format_units(permission.cap_remaining)} and "
                f"{could_cost}. Grant a higher cap. A shorter answer lowers only the rest.",
            )
        if permission.balance < worst_case + waiting:
            payer = f"{permission.payer[:4]}...{permission.payer[-4:]}"
            raise GatewayError(
                402,
                "insufficient_balance",
                f"Your account {payer} holds {format_units(permission.balance)} and {could_cost}. "
                f"{_how_to_add(asset)} A shorter answer lowers only the rest.",
            )
        return Cover(permission.payer, asset, rate)

    def record_answer(
        self, user: str, cover: Cover, model: str, messages: list[dict], completion: Completion
    ) -> BillingRecord:
        """Save what is owed, and at which price. This must happen before the answer is returned."""
        usage = completion.usage
        if usage.input_tokens > max_input_tokens(messages):
            log.warning("model=%s used more input tokens than our upper limit", model)
        cost = ai_cost_units(self.prices.models[model], usage, cover.rate)
        return self._add_record(
            user,
            cover,
            model,
            usage,
            state="answered",
            ai_cost_units=cost,
            total_units=cost,
            **_rate_columns(cover.rate),
        )

    def record_failure(self, user: str, cover: Cover, model: str) -> None:
        self._add_record(user, cover, model, Usage(0, 0, 0), state="failed", error="provider_error")

    def _add_record(
        self, user: str, cover: Cover, model: str, usage: Usage, **amounts
    ) -> BillingRecord:
        record = BillingRecord(
            id="req_" + secrets.token_hex(12),
            created_at=int(time.time()),
            address=user,
            payer=cover.payer,
            model=model,
            simulated=self.prices.models[model].provider == "demo",
            input_tokens=usage.input_tokens,
            cached_input_tokens=usage.cached_input_tokens,
            output_tokens=usage.output_tokens,
            price_version=self.prices.version,
            asset=cover.asset,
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
        highest_fee = fee_units(self._payment.max_fee_stroops(), self._rate_for(record))
        owed = (
            f"{format_units(record.ai_cost_units)} {record.asset} "
            f"plus a network fee of up to {format_units(highest_fee)} {record.asset}"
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

    def _rate_for(self, record: BillingRecord) -> Rate:
        """The price now, or the one saved with the answer if the one now may not be used."""
        if record.asset in DOLLARS:
            return self._rates.get(record.asset)  # fixed, and an answer of Layer 1 has none saved
        saved = _saved_rate(record)
        # EURC and XLM are priced again from the tokens. A new price table must not change that.
        if record.price_version != self.prices.version:
            return saved
        try:
            now = self._rates.get(record.asset)
        except PriceUnavailable:
            return saved
        # The user was told the highest cost with 5% added for a price that moves. No more is
        # taken: a price that is further away, or simply wrong, is not used.
        moved = (
            _moved_too_far(now.asset_usd, saved.asset_usd),
            _moved_too_far(now.xlm_usd, saved.xlm_usd),
        )
        return saved if any(moved) else now

    def _ai_cost_now(self, record: BillingRecord, rate: Rate) -> int:
        """What the answer costs at this rate. In dollars, and at the saved rate, that is known."""
        if record.asset in DOLLARS or rate == _saved_rate(record):
            return record.ai_cost_units
        usage = Usage(record.input_tokens, record.cached_input_tokens, record.output_tokens)
        return ai_cost_units(self.prices.models[record.model], usage, rate)

    def _charge(self, record: BillingRecord) -> BillingRecord:
        rate = self._rate_for(record)
        ai_cost = self._ai_cost_now(record, rate)
        try:
            estimate = self._payment.estimate_fee(record.address, ai_cost, record.asset)
        except PaymentRefused as refusal:
            return self._save_unpaid(record, refusal.code)
        except PaymentUnavailable:
            return self._save_unpaid(record, "stellar_unavailable")

        charged_fee = min(estimate, self._payment.max_fee_stroops())
        gross_fee = fee_units(charged_fee, rate)
        credit = min(self._store.fee_credit(record.address, record.asset), gross_fee)
        total = ai_cost + gross_fee - credit
        self._store.update_record(
            record.id,
            **_rate_columns(rate),
            ai_cost_units=ai_cost,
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
            charged_fee = min(record.fee_estimate_stroops, self._payment.max_fee_stroops())
            new_credit = fee_credit_units(charged_fee, result.fee_stroops, _saved_rate(record))
            # A payment for several answers has its fee on the newest one. The others have no
            # estimate, and come here only if ANSWERS_PER_PAYMENT went back to 1 while it was sent.
            real_fee = result.fee_stroops if record.fee_estimate_stroops else 0
            self._store.mark_paid(record, real_fee, new_credit)
        record = self._store.record(record.id)
        log.info("request=%s state=%s tx=%s", record.id, record.state, record.tx_hash)
        return record

    def _save_unpaid(
        self, record: BillingRecord, error: str | None, tx_hash: str | None = None
    ) -> BillingRecord:
        self._store.update_record(record.id, state="unpaid", error=error, tx_hash=tx_hash)
        log.info("request=%s state=unpaid reason=%s", record.id, error)
        return self._store.record(record.id)

    # Several answers in one payment

    def waiting_units(self, user: str, asset: str) -> int:
        """The most that this wallet's answers which wait in this asset can cost without the fee.

        Outside dollars the payment prices each answer again and rounds each one up, so 5% is added
        to each one here and each is rounded up, not their sum.
        """
        waiting = [each for each in self._open_group(user, asset) if each.state == "answered"]
        if asset in DOLLARS:
            return sum(each.ai_cost_units for each in waiting)
        return sum(_round(each.ai_cost_units * PRICE_MOVEMENT, ROUND_CEILING) for each in waiting)

    def waiting_answers(self, user: str, asset: str) -> int:
        return sum(each.state == "answered" for each in self._open_group(user, asset))

    def open_assets(self, user: str) -> list[str]:
        return sorted({each.asset for each in self._store.open_records(user)})

    def require_cover_with_waiting(
        self,
        user: str,
        asset: str,
        model: str,
        messages: list[dict],
        max_output_tokens: int,
        wait_seconds: int,
    ) -> Cover:
        """Cap and balance must cover what waits and this request. If not, what waits is paid first.

        The network fee is counted once, because one payment takes all of it.
        """
        waiting = self.waiting_units(user, asset)
        try:
            return self.require_cover(user, asset, model, messages, max_output_tokens, waiting)
        except GatewayError:
            if waiting == 0:
                raise
        self.pay_group(user, asset, wait_seconds)
        return self.require_cover(user, asset, model, messages, max_output_tokens)

    def collect_group_debts(self, user: str, wait_seconds: int) -> None:
        """Settle the payments of this wallet that were sent or that failed, or refuse the request.

        Answers that only wait are left alone, unless they are in the asset of such a payment.
        """
        owing = [each.asset for each in self._store.open_records(user) if each.state != "answered"]
        for asset in sorted(set(owing)):
            self.pay_group(user, asset, wait_seconds)

    def pay_group(self, user: str, asset: str, wait_seconds: int) -> None:
        """Pay this wallet's open answers in one asset with one payment, or say why that failed."""
        deadline = time.monotonic() + wait_seconds
        group = self.settle_group(user, asset)
        while group and group[-1].state == "submitted" and time.monotonic() < deadline:
            time.sleep(1)
            group = self.settle_group(user, asset)

        if not group:
            return
        if group[-1].state == "submitted":
            raise payment_pending()
        if group[-1].error == "stellar_unavailable":
            raise PaymentUnavailable
        raise self._group_still_unpaid(group)

    def settle_group(self, user: str, asset: str) -> list[BillingRecord]:
        """Take this wallet's open answers in one asset as far as they can go now, together.

        Returns those that are still open. Safe to call again after a crash. The caller must hold
        the wallet's lock.
        """
        group = self._open_group(user, asset)
        sent = [each for each in group if each.state == "submitted"]
        if sent:
            # They share one hash: while a payment is sent, the wallet gets no answer and no other
            # payment. It may have gone through. Never pay again until we know.
            result = self._payment.resolve(sent[-1].tx_hash, sent[-1].tx_valid_until)
            self._save_group_result(sent, result)
            group = self._open_group(user, asset)
        if group and all(each.state in ("answered", "unpaid") for each in group):
            self._charge_group(group)
            group = self._open_group(user, asset)
        return group

    def _open_group(self, user: str, asset: str) -> list[BillingRecord]:
        """Oldest first."""
        return [each for each in self._store.open_records(user) if each.asset == asset]

    def _charge_group(self, group: list[BillingRecord]) -> None:
        """As _charge(), for several answers: the sum of their AI costs and one network fee."""
        newest = group[-1]
        rates = [self._rate_for(each) for each in group]
        costs = [self._ai_cost_now(each, rate) for each, rate in zip(group, rates, strict=True)]
        ids = [each.id for each in group]
        try:
            estimate = self._payment.estimate_fee(newest.address, sum(costs), newest.asset)
        except PaymentRefused as refusal:
            return self._save_group_unpaid(ids, refusal.code)
        except PaymentUnavailable:
            return self._save_group_unpaid(ids, "stellar_unavailable")

        charged_fee = min(estimate, self._payment.max_fee_stroops())
        gross_fee = fee_units(charged_fee, rates[-1])
        credit = min(self._store.fee_credit(newest.address, newest.asset), gross_fee)
        # Each answer keeps its own AI cost. The fee and the credit are written on the newest one
        # only, so that the totals of the group add up to the payment.
        for each, rate, cost in zip(group, rates, costs, strict=True):
            self._store.update_record(
                each.id,
                **_rate_columns(rate),
                ai_cost_units=cost,
                fee_estimate_stroops=0,
                fee_credit_units=0,
                fee_units=0,
                total_units=cost,
            )
        self._store.update_record(
            newest.id,
            fee_estimate_stroops=estimate,
            fee_credit_units=credit,
            fee_units=gross_fee - credit,
            total_units=costs[-1] + gross_fee - credit,
        )

        def save_before_sending(tx_hash: str, valid_until: int) -> None:
            self._store.mark_group_submitted(ids, tx_hash, valid_until)

        total = sum(costs) + gross_fee - credit
        result = self._payment.charge(
            newest.address, total, newest.asset, on_signed=save_before_sending
        )
        self._save_group_result([self._store.record(id) for id in ids], result)

    def _save_group_result(self, group: list[BillingRecord], result: ChargeResult) -> None:
        newest = group[-1]
        if result.status == "failed":
            return self._save_group_unpaid(
                [each.id for each in group], result.error, result.tx_hash
            )
        if result.status == "paid":
            charged_fee = min(newest.fee_estimate_stroops, self._payment.max_fee_stroops())
            new_credit = fee_credit_units(charged_fee, result.fee_stroops, _saved_rate(newest))
            self._store.mark_group_paid(group, result.fee_stroops, new_credit)
        newest = self._store.record(newest.id)
        log.info("answers=%d state=%s tx=%s", len(group), newest.state, newest.tx_hash)

    def _save_group_unpaid(
        self, ids: list[str], error: str | None, tx_hash: str | None = None
    ) -> None:
        self._store.mark_group_unpaid(ids, error, tx_hash)
        log.info("answers=%d state=unpaid reason=%s", len(ids), error)

    def _group_still_unpaid(self, group: list[BillingRecord]) -> GatewayError:
        """As _still_unpaid(), with the number of answers and the sum of their AI costs."""
        newest = group[-1]
        if len(group) == 1:
            return self._still_unpaid(newest)
        highest_fee = fee_units(self._payment.max_fee_stroops(), self._rate_for(newest))
        owed = (
            f"{format_units(sum(each.ai_cost_units for each in group))} {newest.asset} "
            f"plus a network fee of up to {format_units(highest_fee)} {newest.asset}"
        )
        if newest.error == "expired":  # it never entered a ledger, which is not the user's fault
            message = (
                f"The payment for {len(group)} earlier answers did not get through on Stellar: "
                f"{owed}. Repeat your request."
            )
        else:
            message = (
                f"{len(group)} earlier answers wait to be paid: {owed}. Make sure your account "
                "holds enough, grant permission again, and repeat your request."
            )
        return GatewayError(402, "unpaid_balance", f"{message} They will be collected first.")


def _how_to_add(asset: str) -> str:
    """Stellar takes a cap for EURC from an account that cannot hold EURC, so name that step."""
    if asset in DOLLARS or asset == "XLM":
        return f"Add {asset} to this account."
    return f"Add {asset} to this account, which first needs a trustline for {asset} if it has none."


def _rate_columns(rate: Rate) -> dict:
    return {
        "asset_usd": str(rate.asset_usd),
        "xlm_usd": str(rate.xlm_usd),
        "rate_time": rate.published_at,
    }


def _saved_rate(record: BillingRecord) -> Rate:
    return Rate(Decimal(record.asset_usd), Decimal(record.xlm_usd), record.rate_time)


def _moved_too_far(now: Decimal, saved: Decimal) -> bool:
    """Whether the higher of the two prices is more than 5% above the lower one."""
    return max(now, saved) > PRICE_MOVEMENT * min(now, saved)


def payment_pending() -> GatewayError:
    return GatewayError(
        429,
        "previous_charge_pending",
        # Also said to a wallet that never paid, while its first answer is still being written.
        "An earlier request of this wallet is still being answered or paid. "
        "Wait a few seconds and try again.",
        headers={"Retry-After": "5"},
    )
