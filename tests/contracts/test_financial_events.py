"""Focused contract examples; not a production financial recognition engine."""
import json
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator, FormatChecker, ValidationError

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = json.loads(
    (ROOT / "ingestion/schemas/transactions.json").read_text(encoding="utf-8")
)
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
D = Decimal
CENT = D("0.01")


def sale(**overrides):
    row = dict(
        event_id="e1", receipt_id="r1", sale_line_id="l1",
        original_sale_line_id=None, guest_id="g1", sailing_id="s1",
        product_id="p1", venue_id="v1", purchase_at="2025-06-01T12:00:00Z",
        event_at="2025-06-01T12:00:00Z", service_date="2025-07-01",
        posting_date="2025-06-01", quantity="2", unit_price="30.00",
        discount_amount="3.00", tax_amount="5.70", unit_cost="8.00",
        other_variable_cost="2.00", booking_value=None, currency="USD",
        channel="onboard", status="completed", event_type="sale",
        service_status="delivered", money_unit="dollars", reason_code=None,
        source_system="pos", batch_id="b1", source_row_number=1,
        schema_version="1.0", refund_amount="0.00", net_adjustment="0.00",
        cogs_delta="0.00", service_status_at="2025-07-01T18:00:00Z",
        adjustment_authority_ref=None,
    )
    return row | overrides


def non_sale(event_type, **overrides):
    row = sale(
        event_id="e2", receipt_id=None, sale_line_id=None,
        original_sale_line_id="l1", purchase_at=None, quantity=None,
        unit_price=None, unit_cost=None, discount_amount="0.00",
        tax_amount="0.00", other_variable_cost="0.00",
        service_status=None, service_status_at=None, event_type=event_type,
        reason_code="documented_reason", event_at="2025-08-01T12:00:00Z",
        posting_date="2025-08-01", source_row_number=2,
    )
    return row | overrides


def extended(quantity, price):
    return (D(quantity) * D(price)).quantize(CENT, rounding=ROUND_HALF_UP)


@pytest.mark.parametrize(
    "row",
    [
        sale(),
        non_sale("void"),
        non_sale("refund", refund_amount="13.37", tax_amount="-1.34"),
        non_sale("refund", refund_amount="57.00", tax_amount="-5.70",
                 cogs_delta="-16.00", other_variable_cost="-2.00"),
        non_sale("refund", tax_amount="-0.01"),
        non_sale("adjustment", net_adjustment="2.03",
                 adjustment_authority_ref="approval-1"),
        non_sale("adjustment", net_adjustment="-1.07", cogs_delta="-0.50",
                 adjustment_authority_ref="approval-2"),
        non_sale("adjustment", original_sale_line_id=None,
                 service_status="delivered", net_adjustment="-3.01",
                 adjustment_authority_ref="gaming-settlement-1"),
        sale(service_status="prepaid", service_status_at="2025-06-01T12:00:00Z"),
        sale(service_status="cancelled", reason_code="cancelled_service",
             service_status_at="2025-06-30T12:00:00Z"),
        sale(quantity="1", unit_price="25.00", discount_amount="0.00",
             booking_value="100.00", tax_amount="0.00"),
        sale(quantity="1", unit_price="17.29", discount_amount="0.00",
             tax_amount="0.00"),
    ],
)
def test_structural_financial_examples(row):
    VALIDATOR.validate(row)


def test_arbitrary_refund_and_signed_adjustments_exact_cents():
    original = sale()
    refund = non_sale("refund", refund_amount="13.37", tax_amount="-1.34")
    up = non_sale("adjustment", net_adjustment="2.03", tax_amount="0.20",
                  adjustment_authority_ref="a1")
    down = non_sale("adjustment", net_adjustment="-1.07", tax_amount="-0.11",
                    cogs_delta="-0.50", adjustment_authority_ref="a2")
    for row in (original, refund, up, down):
        VALIDATOR.validate(row)
    gross = extended(original["quantity"], original["unit_price"])
    net_sale = gross - D(original["discount_amount"])
    net = net_sale - D(refund["refund_amount"]) + D(up["net_adjustment"])
    net += D(down["net_adjustment"])
    tax = sum(D(row["tax_amount"]) for row in (original, refund, up, down))
    cogs = extended(original["quantity"], original["unit_cost"])
    cogs += D(down["cogs_delta"])
    assert (gross, net_sale, net, tax, cogs) == (
        D("60.00"), D("57.00"), D("44.59"), D("4.45"), D("15.50")
    )
    assert net - cogs - D(original["other_variable_cost"]) == D("27.09")
    assert refund["quantity"] is refund["unit_price"] is None
    assert refund["service_date"] == original["service_date"]
    assert refund["posting_date"] > original["posting_date"]


def test_refundable_limits_and_rounding_fixture():
    original_net = extended("2", "30.00") - D("3.00")
    partial = D("13.37")
    remaining = original_net - partial
    assert remaining == D("43.63")
    assert partial + remaining == original_net
    assert partial + remaining + CENT > original_net
    assert extended("0.5", "0.05") == D("0.03")


def test_invalid_business_rows_remain_observable():
    rows = [
        non_sale("refund", refund_amount="-1.00"),
        non_sale("refund", original_sale_line_id=None, refund_amount="99.00"),
        non_sale("adjustment", net_adjustment="1.00"),
        non_sale("void", refund_amount="1.00"),
    ]
    for row in rows:
        VALIDATOR.validate(row)
    with pytest.raises(ValidationError):
        VALIDATOR.validate(non_sale("refund", refund_amount="1.001"))


def test_cents_encoding_keeps_signs_and_nulls():
    row = non_sale("refund", refund_amount="1337", tax_amount="-134",
                   cogs_delta="-50", money_unit="cents")
    VALIDATOR.validate(row)
    assert D(row["refund_amount"]) / 100 == D("13.37")
    assert D(row["tax_amount"]) / 100 == D("-1.34")
    assert D(row["cogs_delta"]) / 100 == D("-0.50")
    assert row["quantity"] is row["unit_price"] is None


def test_company_share_and_net_gaming_not_booking_value():
    company_sale = sale(quantity="1", unit_price="25.00",
                        discount_amount="0.00", booking_value="100.00")
    gaming = sale(quantity="1", unit_price="17.29", discount_amount="0.00")
    assert extended(company_sale["quantity"], company_sale["unit_price"]) == D("25.00")
    assert extended(gaming["quantity"], gaming["unit_price"]) == D("17.29")
    assert D(company_sale["booking_value"]) != D(company_sale["unit_price"])
