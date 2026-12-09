from decimal import Decimal

import pandas as pd
import pytest

from analysis.marketing_forecast.promotion import evaluate_promotions, ratio


def fixture(window=20, adjacent=-5, cost=10):
    observations, facts, status = [], [], []
    for i in range(16):
        arm = "treatment" if i < 8 else "control"
        key = dict(ship_key="ship", promotion_key="promotion", campaign_key="campaign")
        instance = f"i{i}"
        status.append(dict(
            **key, instance_id=instance, comparison_supported=arm == "treatment",
            comparison_status="supported" if arm == "treatment" else "control_only",
            posted_execution_cost=cost if arm == "treatment" else 0,
        ))
        for component, delta in (("window", window), ("adjacent", adjacent)):
            revenue = 100 + (delta if arm == "treatment" else 0)
            observations.append(dict(
                **key, instance_id=instance, sailing_key=f"s{i}", arm=arm,
                component_id=component, component_type=component, assignment_unit="sailing",
                itinerary_id="itinerary", season_group="season", day_type="port", weekday=1,
                local_start_hour=12, assignment_method="randomized", eligible_guests=100,
                window_attribution_complete=True, observed_net_revenue=revenue,
                observed_margin=revenue,
            ))
            if arm == "treatment":
                facts.append(dict(
                    **key, instance_id=instance, component_type=component,
                    observed_net_revenue=revenue, counterfactual_net_revenue=100,
                    observed_margin=revenue, counterfactual_margin=100,
                    execution_cost=cost if component == "window" else 0,
                ))
    return tuple(map(pd.DataFrame, (observations, facts, status)))


@pytest.mark.parametrize("window,adjacent,cost,expected", [
    (20, -5, 10, 40), (0, 0, 0, 0), (20, -15, 10, -40),
])
def test_full_scope(window, adjacent, cost, expected):
    result, _ = evaluate_promotions(*fixture(window, adjacent, cost))
    full = result[result.component_type.eq("full_scope")].iloc[0]
    assert full.incremental_margin == Decimal(expected)
    assert full.execution_cost == Decimal(cost * 8)
    assert full.incremental_revenue == Decimal((window + adjacent) * 8)
    assert full.margin_lower == full.margin_upper == Decimal(expected)
    assert full.independent_clusters == 16


def test_missing_scope_and_cost_reconciliation():
    observations, facts, status = fixture()
    status.loc[0, "comparison_supported"] = False
    result, _ = evaluate_promotions(observations, facts, status)
    assert result.status.eq("warehouse_scope_unsupported").all()
    status.loc[0, "comparison_supported"] = True
    facts.loc[0, "execution_cost"] = 0
    with pytest.raises(ValueError, match="cost"):
        evaluate_promotions(observations, facts, status)


def test_zero_denominator():
    assert ratio(1, 0) is None
    assert ratio(0, 1) == 0
