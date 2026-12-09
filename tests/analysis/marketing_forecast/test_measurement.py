from decimal import Decimal

import pandas as pd
import pytest

from analysis.marketing_forecast.measurement import evaluate_measurements


def fixture(effect="E4"):
    rows, inventory = [], []
    for i in range(48):
        treatment = i < 24
        arm = "treatment" if treatment else "control"
        key = dict(ship_key="ship", promotion_key="p", campaign_key="c", instance_id=f"i{i}")
        inventory.append(dict(**key, comparison_supported=treatment,
                              comparison_status="supported" if treatment else "control_only"))
        components = ("window", "adjacent", "placebo") if effect == "E4" else ("window", "placebo")
        for component in components:
            count = (12 if treatment else 10) if component == "window" else (
                (8 if treatment else 10) if component == "adjacent" else 10)
            if effect == "E5" and treatment:
                count *= 2
            rows.append(dict(
                **key, effect_code=effect, evaluation_unit_id=f"u{i}", guest_key=None,
                arm=arm, assignment_method="randomized", assignment_unit="sailing",
                sailing_key=f"s{i}", itinerary_id="itinerary", season_group="ordinary",
                day_type="port", weekday=1, local_start_hour=16,
                component_id=component, component_type=component, eligible_guests=200 if (
                    effect == "E5" and treatment) else 100,
                measurement_complete=True, design_window_valid=True, paid_receipts=count,
                paid_purchases=count, paid_units=count, paid_bookings=count,
                net_revenue=Decimal(count * 10), capacity_adequate=True,
                discounted_sales=count if treatment else 0, off_rate_sales=0,
                declared_discount_rate=Decimal("0.20"),
            ))
    return pd.DataFrame(rows), pd.DataFrame(inventory)


def pick(result, component, outcome, estimand="ratio"):
    return result[(result.scope_level == "ship") & (result.component_type == component)
                  & (result.outcome == outcome) & (result.estimand == estimand)].iloc[0]


def test_e4_two_windows_and_receipts():
    data, inventory = fixture()
    result = evaluate_measurements(data, inventory)
    assert pick(result, "window", "paid_units").estimate == Decimal("1.2")
    # 8 * 24 = 192 receipts, which must fail the approved minimum.
    assert pick(result, "adjacent", "paid_units").status == "insufficient_paid_receipts"
    assert pd.isna(pick(result, "two_window", "net_revenue", "incremental_total").estimate)
    data.loc[data.component_type.eq("adjacent"), "paid_receipts"] = 10
    result = evaluate_measurements(data, inventory)
    assert pick(result, "adjacent", "paid_units").estimate == Decimal("0.8")
    combined = pick(result, "two_window", "net_revenue", "incremental_total")
    assert combined.estimate == Decimal("0.00")
    assert combined.lower == pytest.approx(0)
    assert combined.upper == pytest.approx(0)


def test_e5_denominator_and_placebo_coverage():
    data, inventory = fixture("E5")
    result = evaluate_measurements(data, inventory)
    booking = pick(result, "window", "paid_bookings")
    assert booking.estimate == Decimal("1.2")  # 24/200 vs 10/100
    assert booking.treated_eligible_assignments == 4800
    assert booking.control_eligible_assignments == 2400
    assert pick(result, "placebo", "paid_bookings").estimate == Decimal(1)
    mask = data.instance_id.eq("i47") & data.component_type.eq("placebo")
    data.loc[mask, "measurement_complete"] = False
    data.loc[mask, "paid_bookings"] = None
    assert pick(evaluate_measurements(data, inventory), "placebo", "paid_bookings").status == (
        "measurement_incomplete")


def test_missing_capacity_discount_and_zero_outcomes():
    data, inventory = fixture("E5")
    data["capacity_adequate"] = data.capacity_adequate.astype(object)
    data.loc[data.instance_id.eq("i0"), "capacity_adequate"] = None
    assert pick(evaluate_measurements(data, inventory), "window", "paid_bookings").status == (
        "capacity_not_demonstrated")
    data["capacity_adequate"] = True
    data.loc[data.arm.eq("treatment"), "off_rate_sales"] = 1
    assert pick(evaluate_measurements(data, inventory), "window", "paid_bookings").status == (
        "discount_not_demonstrated")
    data["off_rate_sales"] = 0
    data.loc[data.arm.eq("treatment"), "paid_bookings"] = 0
    row = pick(evaluate_measurements(data, inventory), "window", "paid_bookings")
    assert row.estimate == 0 and row.treated_eligible_assignments == 4800
    data["paid_bookings"] = 0
    row = pick(evaluate_measurements(data, inventory), "window", "paid_bookings")
    assert row.status == "zero_or_negative_counterfactual" and pd.isna(row.estimate)
