from decimal import Decimal

import pandas as pd
import pytest

from analysis.marketing_forecast.promotion import evaluate_promotions, ratio


def fixture(window=20, adjacent=-5, cost=10):
    observations, facts, status = [], [], []
    for i in range(48):
        arm = "treatment" if i < 24 else "control"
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
                evaluation_unit_id=f"s{i}",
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
    (20, -5, 10, 120), (0, 0, 0, 0), (20, -15, 10, -120),
])
def test_full_scope(window, adjacent, cost, expected):
    result, _ = evaluate_promotions(*fixture(window, adjacent, cost))
    full = result[result.component_type.eq("full_scope")].iloc[0]
    assert full.incremental_margin == Decimal(expected)
    assert full.execution_cost == Decimal(cost * 24)
    assert full.incremental_revenue == Decimal((window + adjacent) * 24)
    assert full.margin_lower == full.margin_upper == Decimal(expected)
    assert full.independent_clusters == 48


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


def test_cluster_uncertainty_and_repeated_component_covariance():
    observations, facts, status = fixture()
    mask = observations.sailing_key.eq("s0") & observations.component_type.eq("window")
    observations.loc[mask, "observed_net_revenue"] += 12
    observations.loc[mask, "observed_margin"] += 12
    mask = facts.instance_id.eq("i0") & facts.component_type.eq("window")
    facts.loc[mask, "observed_net_revenue"] += 12
    facts.loc[mask, "observed_margin"] += 12
    result, _ = evaluate_promotions(observations, facts, status)
    full = result[result.component_type.eq("full_scope")].iloc[0]
    assert full.margin_lower < full.incremental_margin < full.margin_upper


def test_underpowered_and_fleet_scope():
    observations, facts, status = fixture()
    status.loc[0, "comparison_supported"] = False
    result, _ = evaluate_promotions(observations, facts, status)
    assert result.incremental_revenue.isna().all()
    assert set(result.scope_level) == {"ship", "fleet"}


def test_unmatched_controls_do_not_inflate_independent_support():
    observations, facts, status = fixture()
    observations.loc[observations.sailing_key.eq("s47"), "weekday"] = 5
    result, _ = evaluate_promotions(observations, facts, status)
    assert result.incremental_revenue.isna().all()
    assert result.control_sailings.max() == 23


def test_unsupported_component_invalidates_full_scope():
    observations, facts, status = fixture()
    mask = observations.sailing_key.eq("s47") & observations.component_type.eq("adjacent")
    observations.loc[mask, "weekday"] = 5
    result, _ = evaluate_promotions(observations, facts, status)
    assert result.loc[result.component_type.eq("full_scope"), "incremental_revenue"].isna().all()
    assert result.loc[result.component_type.eq("window"), "incremental_revenue"].notna().all()


def test_empty_scope_has_export_schema():
    observations, facts, status = fixture()
    evaluation, diagnostics = evaluate_promotions(observations.iloc[:0], facts.iloc[:0],
                                                status.iloc[:0])
    assert evaluation.empty and "incremental_revenue" in evaluation
    assert diagnostics.empty and "status" in diagnostics


def test_guest_support_uses_stable_guest_identity_not_repeated_assignments():
    from analysis.marketing_forecast.promotion import _support

    rows = []
    for sailing in range(12):
        for arm in ("treatment", "control"):
            for i in range(34):
                rows.append(dict(
                    ship_key="ship", promotion_key="p", campaign_key="c", arm=arm,
                    sailing_key=f"s{sailing}", instance_id=f"i{sailing}",
                    evaluation_unit_id=f"{arm}-{sailing}-{i}", guest_key=f"{arm}-{i}",
                    itinerary_id="itinerary", season_group="season", day_type="port",
                    weekday=1, local_start_hour=12, component_id="window",
                    assignment_unit="guest", assignment_method="randomized",
                    eligible_guests=1, window_attribution_complete=True,
                ))
    data = pd.DataFrame(rows)
    assert not _support(data)[0]
    data["guest_key"] = data.evaluation_unit_id
    assert _support(data)[0]


def test_funnel_eligible_denominator_and_unique_reach():
    from analysis.marketing_forecast.promotion import campaign_funnel

    rows = []
    for instance, guest, exposed, converted in (("i1", "a", True, True),
                                                ("i2", "a", True, False),
                                                ("i2", "b", False, False)):
        rows.append(dict(ship_key="s", promotion_key="p", campaign_key="c", campaign_channel="app",
                         arm="treatment", instance_id=instance, guest_key=guest, sailing_key="v",
                         assignment_unit_id=guest, exposed=exposed, engaged=exposed,
                         redeemed=converted, converted=converted))
    result = campaign_funnel(pd.DataFrame(rows).astype(object)).iloc[0]
    assert result.eligible_assigned == 3
    assert result.exposed == 2 and result.unique_reached_guests == 1
    assert result.converted_rate == pytest.approx(1 / 3)
    assert result.conversion_among_reached == 0.5


def test_placebo_incomplete_coverage_is_null():
    from analysis.marketing_forecast.promotion import placebo_diagnostics

    observations, _, _ = fixture()
    placebo = pd.DataFrame(columns=["instance_id", "evaluation_unit_id", "prior_eligible_guests",
                                   "prior_revenue"])
    result = placebo_diagnostics(observations, placebo)
    assert result.estimate.isna().all()
    assert result.status.eq("prior_period_unavailable").all()
