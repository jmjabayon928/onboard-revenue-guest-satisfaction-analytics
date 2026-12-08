"""Commercial event construction; no warehouse recognition implementation."""
from datetime import timedelta
from decimal import Decimal

from generator.modules.commercial.common import ZERO, amount, day, ident, instant, money, stamp


def sale(*, guest, sailing, product, venue, service_date, purchase_at, service_at,
         key, discount=0, quantity=1, outcome="delivered", price=None, variable_unit_cost=None):
    """Create a complete source sale with company-share, tax-exclusive unit price."""
    units = Decimal(str(quantity))
    unit_price = money(product["unit_price"] if price is None else price)
    unit_cost = money(product["unit_cost"] if variable_unit_cost is None else variable_unit_cost)
    model = product["commercial_model"]
    booking = None
    if model in ("commission", "concession"):
        # Foundation product price is the customer list price; company share is
        # normalized exactly once here. Source transaction price is company price.
        booking = money(units * unit_price)
        rate = Decimal(str(product["recognition_rate"]))
        unit_price = money(unit_price * rate)
    gross = money(units * unit_price)
    deduction = min(gross, money(gross * Decimal(str(discount))))
    net = gross - deduction
    if model == "net_gaming":
        # Product prices represent modeled positive settlements, never wagers.
        tax = ZERO
    else:
        tax = money(net * Decimal("0.05"))
    # A configured all-in variable unit cost already includes delivery cost.
    delivery_cost = ZERO if variable_unit_cost is not None else money(net * Decimal("0.025"))
    sale_line_id = ident("line", key)
    outcome_at = service_at if outcome != "prepaid" else purchase_at
    return {
        "event_id": ident("event", key, "sale"),
        "receipt_id": ident("receipt", key),
        "sale_line_id": sale_line_id,
        "original_sale_line_id": None,
        "guest_id": guest["guest_id"],
        "sailing_id": sailing["sailing_id"],
        "product_id": product["product_id"],
        "venue_id": venue["venue_id"],
        "purchase_at": stamp(purchase_at),
        "event_at": stamp(purchase_at),
        "service_date": day(service_date).isoformat(),
        "posting_date": purchase_at.date().isoformat(),
        "quantity": str(units),
        "unit_price": amount(unit_price),
        "discount_amount": amount(deduction),
        "tax_amount": amount(tax),
        "unit_cost": amount(unit_cost),
        "other_variable_cost": amount(delivery_cost),
        "booking_value": None if booking is None else amount(booking),
        "currency": "USD",
        "channel": "precruise" if purchase_at < instant(sailing["embark_at"]) else "onboard",
        "status": "completed",
        "event_type": "sale",
        "service_status": outcome,
        "money_unit": "dollars",
        "reason_code": "service_cancelled" if outcome in ("cancelled", "unfulfilled") else None,
        "refund_amount": "0.00",
        "net_adjustment": "0.00",
        "cogs_delta": "0.00",
        "service_status_at": stamp(outcome_at),
        "adjustment_authority_ref": None,
    }


def original_net(row):
    return money(Decimal(row["quantity"]) * Decimal(row["unit_price"])) - Decimal(
        row["discount_amount"]
    )


def original_cost(row):
    return money(Decimal(row["quantity"]) * Decimal(row["unit_cost"]))


def linked_event(original, event_type, when, sequence=1, *, refund=0, adjustment=0,
                 tax=0, cogs=0, variable=0, reason=None):
    """Monetary events have no sale units; caller governs cumulative limits."""
    if event_type not in ("void", "refund", "adjustment"):
        raise ValueError("Unsupported lifecycle event")
    row = dict(original)
    row.update(
        event_id=ident("event", original["sale_line_id"], event_type, sequence),
        receipt_id=None, sale_line_id=None, original_sale_line_id=original["sale_line_id"],
        purchase_at=None, quantity=None, unit_price=None, unit_cost=None,
        booking_value=None, service_status=None, service_status_at=None,
        event_at=stamp(when), posting_date=when.date().isoformat(),
        event_type=event_type, reason_code=reason or event_type,
        discount_amount="0.00", refund_amount=amount(refund),
        net_adjustment=amount(adjustment), tax_amount=amount(tax),
        cogs_delta=amount(cogs), other_variable_cost=amount(variable),
        adjustment_authority_ref=(
            ident("authority", original["sale_line_id"], sequence)
            if event_type == "adjustment" else None
        ),
    )
    return row


def gaming_loss(original, when, value):
    """A negative modeled settlement is a governed standalone adjustment."""
    row = linked_event(
        original, "adjustment", when, adjustment=-abs(money(value)),
        cogs=original_cost(original), reason="net_gaming_settlement",
    )
    row.update(original_sale_line_id=None, service_status="delivered")
    return row


def lifecycle(original, service_at, random, quality, *, allow_random=True):
    """Generate complete valid linked lifecycle; Q12 invalid cases injected separately."""
    rows = [original]
    net = original_net(original)
    tax = Decimal(original["tax_amount"])
    cost = original_cost(original)
    variable = Decimal(original["other_variable_cost"])
    if original["service_status"] in ("cancelled", "unfulfilled"):
        when = service_at
        if net > ZERO or tax > ZERO:
            rows.append(linked_event(original, "refund", when, refund=net, tax=-tax,
                                     cogs=-cost, variable=-variable, reason="never_delivered"))
        else:
            rows.append(linked_event(original, "void", when, reason="never_delivered"))
        return rows
    if original["service_status"] != "delivered" or not allow_random:
        return rows
    rules = quality["Q2"]
    draw = random.random()
    if rules["enabled"] and draw < rules["rate"]:
        rows.append(linked_event(original, "void", service_at + timedelta(minutes=5)))
    elif rules["enabled"] and draw < rules["rate"] + rules["refund_rate"] and net > ZERO:
        # Monetary cents selected directly; not proportional units.
        cents = int(net * 100)
        refund = Decimal(random.randint(1, cents)) / 100
        tax_reversal = min(tax, money(tax * refund / net))
        when = service_at + timedelta(days=random.choice([0, 1, 5, 20]))
        rows.append(linked_event(original, "refund", when, refund=refund,
                                 tax=-tax_reversal, reason="price_concession"))
    elif random.random() < .002:
        delta = money(min(net / 10, Decimal("2.00")))
        if delta:
            # Positive and negative earned-service billing corrections are
            # explicit adjustments, not disguised refunds.
            direction = random.choice([-1, 1])
            rows.append(linked_event(original, "adjustment", service_at + timedelta(days=1),
                                     adjustment=delta * direction, reason="billing_correction"))
    return rows
