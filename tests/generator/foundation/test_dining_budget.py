"""Independent, pre-outcome specialty dining budget assumptions."""

from decimal import Decimal, ROUND_HALF_UP

from generator.context import named_rng
from generator.modules.foundation import budgets, catalog
from generator.validation.scenario import validate_scenario


def test_normal_dining_plan_uses_capacity_utilization_paid_mix_and_price():
    config = validate_scenario({"scale": "fixture"})
    sailings = [{"sailing_id": "s1", "ship_id": "horizon", "planned_guest_count": 1000}]
    days = [
        {"sailing_id": "s1", "operational_date": "2025-07-01", "eligible_cruise_day": True},
        {"sailing_id": "s1", "operational_date": "2025-07-02", "eligible_cruise_day": True},
        {"sailing_id": "s1", "operational_date": "2025-07-03", "eligible_cruise_day": False},
    ]
    _, products = catalog([{"ship_id": "horizon", "name": "Aurelia Horizon"}], "2025-01-01")
    price = Decimal(next(row["unit_price"] for row in products
                         if row["revenue_center"] == "Specialty Dining"))
    assert price == Decimal("45.00")
    # For uniform demand in [0.82, 1.08], capped at 1.0 in normal service,
    # expected fulfilled utilization = mean demand minus expected excess demand.
    utilization = Decimal("0.95") - Decimal("0.08") ** 2 / Decimal("0.52")
    assert utilization.quantize(Decimal("0.01")) == Decimal("0.94")
    expected_rate = Decimal("0.18") * Decimal("0.94") * Decimal("0.52") * price
    assert expected_rate == Decimal("3.95928")
    rng = named_rng(config["seed"], "budget-plan", "2025-07-01", "horizon", "Specialty Dining")
    approved = (2000 * expected_rate * Decimal(str(rng.uniform(0.97, 1.03)))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    forecast = (approved * Decimal(str(rng.uniform(0.94, 1.06)))).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    rows = list(budgets(config, sailings, days))
    dining = {row["version_type"]: Decimal(row["approved_amount"]) for row in rows
              if row["revenue_center"] == "Specialty Dining"}
    assert dining == {"approved": approved, "revised_forecast": forecast}
    assert len(rows) == 18

    # Changing actual occupancy, disruption severity/onset or treatment variant
    # cannot change an independently issued budget for the same planned PCD.
    changed = validate_scenario({"scale": "fixture", "effects": {"E9": {
        "start_date": "2025-01-01", "capacity_multiplier": 0.35,
        "wait_minutes_per_utilization": 90, "conversion_wait_slope": 0.05,
    }}})
    assert list(budgets(changed, [{**sailings[0], "actual_guest_count": 400}], days)) == rows
    assert list(budgets(config, [{**sailings[0], "actual_guest_count": 1000}], days)) == rows
