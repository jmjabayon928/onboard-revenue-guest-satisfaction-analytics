from decimal import Decimal

import pandas as pd

from analysis.revenue_guest.profile import (
    budget_metrics,
    commercial_metrics,
    cross_sell,
    spend_distribution,
    yoy_metrics,
)


def test_budget_exact_cents_and_missing_version_support():
    frame = pd.DataFrame([
        dict(ship_key="s", sailing_key="v", month="2025-01", revenue_center_key="c",
             net_revenue=Decimal("1.25"), allocated_amount=Decimal("2.00"),
             expected_days=1, covered_days=1, invalid_days=0),
        dict(ship_key="s", sailing_key="v", month="2025-01", revenue_center_key="d",
             net_revenue=Decimal("3.75"), allocated_amount=Decimal("3.00"),
             expected_days=1, covered_days=1, invalid_days=0),
    ])
    fleet = budget_metrics(frame).query("grain == 'fleet'").iloc[0]
    assert fleet.numerator == Decimal("5.00")
    assert fleet.denominator == Decimal("5.00")
    assert fleet.point_estimate == Decimal("0")
    frame.loc[1, "covered_days"] = 0
    missing = budget_metrics(frame).query("grain == 'fleet'").iloc[0]
    assert pd.isna(missing.point_estimate)
    assert pd.isna(missing.denominator)


def test_commercial_denominators_do_not_exclude_nonpurchasers():
    revenue = pd.DataFrame([dict(events=2, gross_sales=Decimal("100.00"),
                                 discount_amount=Decimal("10.00"),
                                 refund_amount=Decimal("9.50"), net_adjustment=Decimal("0.00"),
                                 net_revenue=Decimal("80.50"), recognized_cogs=Decimal("30.00"),
                                 other_variable_cost=Decimal("5.50"), tax_collected=Decimal("4.50"),
                                 receipts=1, purchasers=1)])
    days = pd.DataFrame([dict(date_key="2025-01-02", pcd=3, apcd=2)])
    guests = pd.DataFrame({"guest_key": ["a", "b", "c"]})
    rows = commercial_metrics(revenue, days, guests, "fleet").set_index("metric_id")
    assert rows.loc["gross_profit", "point_estimate"] == Decimal("50.50")
    assert rows.loc["contribution_margin", "point_estimate"] == Decimal("45.00")
    assert rows.loc["atv", "point_estimate"] == Decimal("80.50")
    assert rows.loc["penetration", "point_estimate"] == Decimal(1) / 3
    assert rows.loc["revenue_per_pcd", "point_estimate"] == Decimal("80.50") / 3
    assert rows.loc["occupancy_pct", "point_estimate"] == Decimal("1.5")


def test_cross_sell_uses_all_eligible_guest_sailings():
    guests = pd.DataFrame(dict(ship_key=["s"] * 4, spa=[True, True, False, False],
                               dining=[True, False, True, False], retail=[False] * 4,
                               photo=[False] * 4, net_revenue=[-2, 0, 100, 101]))
    frame = cross_sell(guests)
    spa = frame[(frame.ship_key.isna()) & (frame.first_center == "spa")].iloc[0]
    assert spa.point_estimate == Decimal(".25")
    assert spa.first_only_guest_sailings == 1
    bands = spend_distribution(guests).set_index("spend_band")
    assert bands.loc["negative", "numerator"] == 1
    assert bands.loc["zero", "numerator"] == 1


def test_yoy_requires_complete_equivalent_calendar_months():
    frame = pd.DataFrame([
        dict(ship_key="s", date_key=date, net_revenue=Decimal(value))
        for date, value in [("2024-01-01", "20.00"), ("2024-01-31", "30.00"),
                            ("2025-01-01", "30.00"), ("2025-01-31", "30.00")]
    ])
    rows = yoy_metrics(frame, "2025-01-31")
    january = rows[(rows.ship_key == "s") & (rows.month == "2025-01")].iloc[0]
    assert january.point_estimate == Decimal(".2")
    partial = yoy_metrics(frame, "2025-01-30")
    assert partial[(partial.ship_key == "s") & (partial.month == "2025-01")].point_estimate.isna().all()
