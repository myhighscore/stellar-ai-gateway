"""A-BILL: prices 0.10 / 0.01 / 0.50 per million tokens, and XLM at 0.118 dollars."""

import ast
from decimal import Decimal

import pytest

from gateway.billing import (
    Cover,
    ModelPrice,
    ai_cost_units,
    fee_credit_units,
    fee_units,
    format_units,
    max_input_tokens,
)
from gateway.providers.base import Completion, Usage
from gateway.rates import Rate
from gateway.settings import ROOT
from tests.conftest import ASSET

PRICE = ModelPrice("demo", Decimal("0.10"), Decimal("0.01"), Decimal("0.50"))
RATE = Rate(asset_usd=Decimal(1), xlm_usd=Decimal("0.118"), published_at=None)
USAGE = Usage(500, 0, 300)


@pytest.mark.parametrize(
    ("usage", "expected"),
    [
        pytest.param(Usage(500, 0, 300), 2000, id="A-BILL-1 typical"),
        pytest.param(Usage(1, 0, 1), 6, id="A-BILL-2 tiny"),
        pytest.param(Usage(3, 3, 0), 1, id="A-BILL-3 rounds up from 0.3"),
        pytest.param(Usage(1000, 400, 0), 640, id="A-BILL-4 part cached"),
    ],
)
def test_ai_cost(usage, expected):
    assert ai_cost_units(PRICE, usage, RATE) == expected


def test_fee_is_converted_and_rounded_up():  # A-BILL-5, A-BILL-6
    assert fee_units(23_039, RATE) == 2_719
    assert ai_cost_units(PRICE, Usage(500, 0, 300), RATE) + fee_units(23_039, RATE) == 4_719


@pytest.mark.parametrize(
    ("asset_usd", "ai_cost", "fee"),
    [
        pytest.param("0.1158", 17_272, 23_039, id="A-L3-1 XLM"),  # 40,311 in total
        pytest.param("1.16", 1_725, 2_300, id="A-L3-2 EURC"),  # 4,025 in total
    ],
)
def test_costs_in_another_asset(asset_usd, ai_cost, fee):
    rate = Rate(Decimal(asset_usd), xlm_usd=Decimal("0.1158"), published_at=None)
    assert ai_cost_units(PRICE, Usage(500, 0, 300), rate) == ai_cost
    assert fee_units(23_039, rate) == fee


@pytest.mark.parametrize(
    ("charged", "actual", "expected"),
    [
        pytest.param(23_039, 21_000, 240, id="A-BILL-8 real fee was lower"),
        pytest.param(21_000, 23_039, 0, id="A-BILL-11 real fee was higher"),
        pytest.param(1_000_000, 2_500_000, 0, id="A-BILL-12 above the limit"),
    ],
)
def test_fee_credit(charged, actual, expected):
    assert fee_credit_units(charged, actual, RATE) == expected


def answer_with(gateway, wallet, usage=USAGE):
    """Bill one answer directly, without the HTTP layer."""
    user = wallet.public_key
    messages = [{"role": "user", "content": "x" * 500}]
    cover = Cover(user, ASSET, RATE)
    record = gateway.billing.record_answer(
        user, cover, "demo-model", messages, Completion("Hello", "stop", usage)
    )
    return gateway.billing.settle(record.id)


def test_fee_above_the_limit_is_absorbed(gateway, wallet):  # A-BILL-7, A-BILL-12
    gateway.payment.fee_estimate = 2_600_000
    gateway.payment.fee_actual = 2_500_000
    record = answer_with(gateway, wallet)
    assert record.fee_units == 118_000
    assert gateway.store.fee_credit(wallet.public_key, record.asset) == 0


def test_credit_lowers_the_next_fee(gateway, wallet):  # A-BILL-9
    first = answer_with(gateway, wallet)
    assert (first.fee_units, first.total_units) == (2_719, 4_719)
    gateway.payment.fee_actual = 23_039  # so the second payment earns no new credit
    second = answer_with(gateway, wallet)
    assert (second.fee_credit_units, second.fee_units, second.total_units) == (240, 2_479, 4_479)
    assert gateway.store.fee_credit(wallet.public_key, second.asset) == 0


def test_credit_larger_than_the_fee_is_carried_on(gateway, wallet):  # A-BILL-10
    gateway.payment.fee_estimate = 200_000  # 23,600 units
    gateway.payment.fee_actual = 0
    answer_with(gateway, wallet)
    gateway.payment.fee_estimate = 100_000  # 11,800 units
    gateway.payment.fee_actual = 100_000
    second = answer_with(gateway, wallet)
    assert (second.fee_credit_units, second.fee_units) == (11_800, 0)
    assert gateway.store.fee_credit(wallet.public_key, second.asset) == 11_800


def test_credit_is_given_once_when_a_payment_is_found_twice(gateway, wallet):
    paid = answer_with(gateway, wallet)
    assert gateway.store.fee_credit(wallet.public_key, paid.asset) == 240
    gateway.store.mark_paid(paid, paid.fee_actual_stroops, 240)
    assert gateway.store.fee_credit(wallet.public_key, paid.asset) == 240


def test_the_input_limit_counts_bytes_not_characters():  # A-PRE-7
    assert max_input_tokens([{"role": "user", "content": "مرحبا"}]) == 10 + 16 + 64
    assert max_input_tokens([{"role": "user", "content": "🙂"}]) == 4 + 16 + 64


def test_amounts_are_written_with_seven_decimals():
    assert format_units(4_719) == "0.0004719"
    assert format_units(50_000_000) == "5.0000000"


MONEY_CODE = (
    "billing.py",
    "rates.py",
    "store.py",
    "payments/allowance.py",
    "payments/smart_account.py",
)
# How this code names its Decimals. A division without one of them would give a float.
DECIMALS = ("Decimal(", "_usd", "price.")


@pytest.mark.parametrize("name", MONEY_CODE)
def test_money_code_uses_no_float(name):  # A-BILL-13
    source = (ROOT / "gateway" / name).read_text(encoding="utf-8")
    for node in ast.walk(ast.parse(source)):
        code = ast.unparse(node)
        if isinstance(node, ast.Constant):
            assert not isinstance(node.value, float), code
        if isinstance(node, ast.Name):
            assert node.id != "float", f"line {node.lineno}"
        if isinstance(node, ast.BinOp | ast.AugAssign) and isinstance(node.op, ast.Div):
            assert any(decimal in code for decimal in DECIMALS), code
