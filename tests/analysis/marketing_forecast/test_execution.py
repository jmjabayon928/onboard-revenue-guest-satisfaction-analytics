from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from analysis.marketing_forecast import queries
from analysis.marketing_forecast.execution import evaluate_campaigns, funnel_from_counts
from analysis.marketing_forecast.measurement import evaluate_measurements
from analysis.marketing_forecast.performance import BOOTSTRAP_CELLS, bootstrap_draws
from analysis.marketing_forecast.promotion import MONEY, campaign_funnel, evaluate_promotions
from test_measurement import fixture as measurement_fixture
from test_promotion import fixture as promotion_fixture


def test_funnel_sql_counts_preserve_opportunities_and_zero_denominator():
    exposure = pd.DataFrame([
        dict(ship_key="s", promotion_key="p", campaign_key="c", campaign_channel="app",
             arm=arm, instance_id=instance, guest_key=guest, sailing_key="v",
             assignment_unit_id=guest, exposed=exposed, engaged=exposed,
             redeemed=converted, converted=converted)
        for arm, instance, guest, exposed, converted in (
            ("treatment", "i1", "a", True, True), ("treatment", "i2", "a", True, False),
            ("treatment", "i2", "b", False, False), ("control", "i1", "c", False, False),
        )
    ])
    raw = campaign_funnel(exposure)
    counts = raw.drop(columns=[c for c in raw if c.endswith("_rate") or
                               c in ("conversion_among_reached", "status")])
    counts = counts.assign(distinct_opportunities=counts.eligible_assigned,
                           converted_reached=counts.converted)
    pd.testing.assert_frame_equal(funnel_from_counts(counts), raw, check_dtype=False)
    counts.loc[0, "distinct_opportunities"] -= 1
    with pytest.raises(ValueError, match="Duplicate"):
        funnel_from_counts(counts)


@pytest.mark.parametrize("missing_ship", [False, True])
def test_partitioned_execution_matches_full_population_and_aggregated_facts(missing_ship):
    obs, fact, inventory = promotion_fixture()
    measurement, _ = measurement_fixture()
    measurement["promotion_key"] = inventory.promotion_key.iloc[0]
    measurement["campaign_key"] = inventory.campaign_key.iloc[0]
    measurement.loc[measurement.component_type.eq("adjacent"), "paid_receipts"] = 10
    # A second component row at one instance verifies original unit-row count
    # and exact cent totals after SQL-style preaggregation.
    extra = fact.iloc[[0]].copy()
    extra["execution_cost"] = 0
    extra["observed_net_revenue"] = Decimal("1.23")
    extra["counterfactual_net_revenue"] = Decimal("0.12")
    fact = pd.concat([fact, extra], ignore_index=True)
    all_frames = [[], [], [], []]
    for ship, campaign in (("a", "c1"), ("b", "c1"), ("a", "c2")):
        for parts, original in zip(all_frames, (obs, fact, inventory, measurement), strict=True):
            if original is measurement and (campaign == "c2" or (missing_ship and ship == "b")):
                continue
            frame = original.copy()
            frame["ship_key"] = ship
            frame["campaign_key"] = campaign
            for key in ("instance_id", "sailing_key", "evaluation_unit_id"):
                if key in frame:
                    frame[key] = ship + campaign + frame[key]
            parts.append(frame)
    obs, fact, inventory, measurement = [pd.concat(p, ignore_index=True) for p in all_frames]
    expected = (*evaluate_promotions(obs, fact, inventory), evaluate_measurements(measurement, inventory))
    calls = []

    def reader(sql, params):
        ids = params[0]
        selected = inventory[inventory.instance_id.isin(ids)]
        assert selected.campaign_key.nunique() == 1
        calls.append(sql)
        if sql == queries.COMPONENTS_SCOPE:
            data = fact[fact.instance_id.isin(ids)]
            grouped = data.groupby(["instance_id", "component_type"])
            return grouped[list(MONEY)].sum().assign(treatment_unit_count=grouped.size()).reset_index()
        assert selected.ship_key.nunique() == 1
        if sql == queries.OBSERVATIONS_SCOPE:
            assert params[0] == params[1]
            data = obs
        else:
            assert sql == queries.MEASUREMENT_SCOPE
            data = measurement
        return data[data.instance_id.isin(ids)].copy().astype(object)

    actual = evaluate_campaigns(inventory, reader)
    assert calls.count(queries.OBSERVATIONS_SCOPE) == 3
    assert calls.count(queries.MEASUREMENT_SCOPE) == 3
    assert calls.count(queries.COMPONENTS_SCOPE) == 2
    for a, b in zip(actual, expected, strict=True):
        pd.testing.assert_frame_equal(a, b, check_dtype=False, rtol=1e-10, atol=1e-10)


def test_uncompressed_bootstrap_has_bounded_draw_batches(monkeypatch):
    values = np.arange(50_000, dtype=float)
    original_rng = np.random.default_rng
    calls = []

    class CheckedRng:
        def __init__(self, seed):
            self.rng = original_rng(seed)

        def choice(self, values, size, replace):
            calls.append(size)
            assert np.prod(size) <= BOOTSTRAP_CELLS
            return self.rng.choice(values, size, replace=replace)

    expected = original_rng(7301).choice(values - values.mean(), (25, len(values))).sum(axis=1)
    monkeypatch.setattr(np.random, "default_rng", CheckedRng)
    actual = bootstrap_draws((values,), replicates=25, seed=7301)
    assert len(calls) == 2
    np.testing.assert_array_equal(actual, expected)


def test_large_population_retains_all_rows_and_only_cluster_scores():
    from analysis.marketing_forecast.performance import compact, linearized_contrast, match
    from analysis.marketing_forecast.promotion import STRATA, money

    guests_per_arm, sailings = 5_000, 24
    n = guests_per_arm * 2 * sailings
    guest = np.tile(np.arange(guests_per_arm * 2), sailings)
    sailing = np.repeat(np.arange(sailings), guests_per_arm * 2)
    treatment = guest < guests_per_arm
    frame = pd.DataFrame(dict(
        ship_key=np.where(sailing < 12, "a", "b"), promotion_key="p", campaign_key="c",
        instance_id=sailing, evaluation_unit_id=guest, sailing_key=sailing, guest_key=guest,
        arm=np.where(treatment, "treatment", "control"), assignment_method="randomized",
        assignment_unit="guest", itinerary_id="itin", season_group="normal", day_type="sea",
        weekday=1, local_start_hour=16, component_id="window", eligible_guests=1,
        window_attribution_complete=True, paid_bookings=np.where(treatment, 12, 10),
    )).astype(object)
    raw_bytes = frame.memory_usage(deep=True).sum()
    matched = match(compact(frame), STRATA)
    assert len(matched) == n
    assert matched.memory_usage(deep=True).sum() < raw_bytes / 2

    def bounds(scores, center):
        assert len(scores[0]) == sailings
        assert len(scores[1]) == 2 * guests_per_arm
        np.testing.assert_allclose(scores[0], 0, atol=1e-10)
        np.testing.assert_allclose(scores[1], 0, atol=1e-10)
        return center, center

    result = linearized_contrast(matched, STRATA, "paid_bookings", per_guest=True,
                                 as_ratio=True, money=money, bounds=bounds)
    assert result["observed"] == Decimal(12 * guests_per_arm * sailings)
    assert result["counterfactual"] == Decimal(10 * guests_per_arm * sailings)
    assert result["estimate"] == Decimal("1.2")
