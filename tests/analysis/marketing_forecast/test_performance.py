from decimal import Decimal, ROUND_HALF_UP

import numpy as np
import pandas as pd
import pytest

from analysis.marketing_forecast.performance import (
    bootstrap_draws, compact, concat_compact, linearized_contrast, match, promotion_scores,
)

STRATA = ["ship_key", "promotion_key", "campaign_key", "itinerary_id", "season_group",
          "day_type", "weekday", "local_start_hour", "assignment_unit", "component_id",
          "instance_scope"]


def money(value):
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def data():
    rows = []
    for ship in ("a", "b"):
        for sailing in range(12):
            for arm in ("treatment", "control"):
                for guest in range(3):
                    for component in ("window", "adjacent"):
                        value = Decimal(guest + sailing % 4 + (arm == "treatment"))
                        rows.append(dict(ship_key=ship, promotion_key="p", campaign_key="c",
                                         instance_id=f"{ship}-{sailing}",
                                         evaluation_unit_id=f"{arm}-{guest}",
                                         sailing_key=f"{ship}-{sailing}",
                                         guest_key=f"{arm}-{guest}", arm=arm,
                                         assignment_method="randomized", assignment_unit="guest",
                                         itinerary_id="itin", season_group="normal", day_type="sea",
                                         weekday=1, local_start_hour=16, component_id=component,
                                         component_type=component, eligible_guests=1 + guest,
                                         window_attribution_complete=True,
                                         net_revenue=value * Decimal("1.13"),
                                         paid_units=value * Decimal("0.123456789012345678")))
    return pd.DataFrame(rows)


def reference_match(frame):
    frame = frame.copy()
    frame["instance_scope"] = frame.instance_id.where(frame.assignment_unit.eq("guest"), "")
    a = frame[frame.arm.eq("treatment")]
    b = frame[frame.arm.eq("control") & frame.assignment_method.eq("randomized")
              & frame.window_attribution_complete.eq(True)]
    return pd.concat([a, b.merge(a[STRATA].drop_duplicates(), on=STRATA)], ignore_index=True)


def clustered(scores):
    frame = pd.DataFrame(scores, columns=["sailing", "guest", "score"])
    return tuple(frame.groupby(key).score.sum().to_numpy(float) for key in ("sailing", "guest"))


def reference_promotion(frame, outcome):
    strata = []
    for _, group in frame.groupby(STRATA, dropna=False):
        a = group[group.arm.eq("treatment")]
        b = group[group.arm.eq("control")]
        x, y = a[outcome].astype(float), b[outcome].astype(float)
        strata.append((a, b, x, y, x.mean() - y.mean()))
    pooled = {}
    for a, _, _, _, delta in strata:
        total, count = pooled.get(a.component_id.iloc[0], (0, 0))
        pooled[a.component_id.iloc[0]] = (total + len(a) * delta, count + len(a))
    scores = []
    for a, b, x, y, delta in strata:
        total, n = pooled[a.component_id.iloc[0]]
        offset = (delta - total / n) / 2
        for group, residual in ((a, x - x.mean() + offset),
                                (b, -len(a) / len(b) * (y - y.mean() - offset))):
            scores.extend(zip(group.sailing_key, group.guest_key, residual, strict=True))
    return clustered(scores)


def reference_measurement(frame, outcome, per_guest, as_ratio):
    totals = []
    for _, group in frame.groupby(STRATA, dropna=False):
        a = group[group.arm.eq("treatment")]
        b = group[group.arm.eq("control")]
        xa, xb = a[outcome], b[outcome]
        da = a.eligible_guests if per_guest else pd.Series(1, index=a.index)
        db = b.eligible_guests if per_guest else pd.Series(1, index=b.index)
        na, nb = int(da.sum()), int(db.sum())
        ta, tb = sum(xa, Decimal(0)), sum(xb, Decimal(0))
        counter = money(tb / nb) * na if outcome == "net_revenue" and not per_guest else tb * na / nb
        totals.append((a, b, xa, xb, da, db, na, nb, ta, tb, counter))
    observed = sum((x[8] for x in totals), Decimal(0))
    counter = sum((x[10] for x in totals), Decimal(0))
    estimate = observed / counter if as_ratio else observed - counter
    scores = []
    r = float(estimate) if as_ratio else 1.0
    scale = float(counter) if as_ratio else 1.0
    for a, b, xa, xb, da, db, na, nb, _, tb, _ in totals:
        rate = float(tb / nb)
        sa = xa.astype(float) - r * rate * da.astype(float)
        sb = -r * na / nb * (xb.astype(float) - rate * db.astype(float))
        if not as_ratio:
            sa -= float(estimate) / sum(x[6] for x in totals) * da.astype(float)
        for group, residual in ((a, sa), (b, sb)):
            scores.extend(zip(group.sailing_key, group.guest_key, residual / scale, strict=True))
    return observed, counter, estimate, clustered(scores)


def test_compact_matching_and_pooled_scores():
    frame = data()
    frame.loc[0, "window_attribution_complete"] = False
    frame.loc[frame.arm.eq("control").idxmax(), "window_attribution_complete"] = False
    old = reference_match(frame)
    new = match(concat_compact([compact(g.copy()) for _, g in frame.groupby("ship_key")]), STRATA)
    assert len(old) == len(new)
    assert set(zip(old.instance_id, old.evaluation_unit_id, old.component_id)) == set(
        zip(new.instance_id, new.evaluation_unit_id, new.component_id))
    assert promotion_scores(new, STRATA, "net_revenue")[1] == "insufficient_stratum_support"
    frame = data()
    old = reference_match(frame)
    new = match(compact(frame.copy()), STRATA)
    scores, reason, _ = promotion_scores(new, STRATA, "net_revenue")
    assert reason == "supported"
    for a, b in zip(scores, reference_promotion(old, "net_revenue"), strict=True):
        np.testing.assert_allclose(a, b, atol=1e-10, rtol=1e-12)


@pytest.mark.parametrize("outcome,per_guest,as_ratio", [
    ("net_revenue", False, False), ("net_revenue", True, True), ("paid_units", False, True),
])
def test_exact_point_and_cluster_equivalence(outcome, per_guest, as_ratio):
    frame = data()
    expected = reference_measurement(reference_match(frame), outcome, per_guest, as_ratio)
    captured = []

    def bounds(scores, center):
        captured.extend(scores)
        return center, center

    result = linearized_contrast(match(compact(frame.copy()), STRATA), STRATA, outcome,
                                 per_guest=per_guest, as_ratio=as_ratio, money=money, bounds=bounds)
    assert (result["observed"], result["counterfactual"], result["estimate"]) == expected[:3]
    for a, b in zip(captured, expected[3], strict=True):
        np.testing.assert_allclose(a, b, atol=1e-10, rtol=1e-12)


def test_seeded_small_bootstrap_and_repeated_cluster_scale():
    clusters = (np.arange(24, dtype=float), np.arange(400, dtype=float))
    rng = np.random.default_rng(7301)
    expected = np.zeros(2000)
    for values in clusters:
        centered = values - values.mean()
        for start in range(0, 2000, 100):
            expected[start:start + 100] += rng.choice(centered, (100, len(values))).sum(axis=1)
    np.testing.assert_array_equal(bootstrap_draws(clusters, replicates=2000, seed=7301), expected)
    # Large repeated-score population exercises the exact multinomial path.
    large = (np.repeat([-1.0, 0.0, 1.0], [100_000, 200_000, 100_000]),)
    actual = bootstrap_draws(large, replicates=2000, seed=7301)
    np.testing.assert_array_equal(actual, bootstrap_draws(large, replicates=2000, seed=7301))
    assert len(actual) == 2000
    assert actual.std() == pytest.approx(np.sqrt(200_000), rel=0.08)


def test_null_capacity_and_exact_decimal_survive_compaction():
    frame = compact(pd.DataFrame({"capacity_adequate": [None, True],
                                  "measurement_complete": [None, True],
                                  "paid_receipts": [None, 0],
                                  "paid_units": [None, Decimal("1.123456789012345679")]}))
    assert pd.isna(frame.capacity_adequate.iloc[0])
    assert not frame.measurement_complete.iloc[0]
    assert pd.isna(frame.paid_receipts.iloc[0])
    assert frame.paid_units.iloc[1] == Decimal("1.123456789012345679")


@pytest.mark.parametrize("values", [np.arange(1009, dtype=float),
                                   np.repeat(np.arange(100, dtype=float), 100)])
def test_single_replicate_never_exceeds_draw_cap(monkeypatch, values):
    from analysis.marketing_forecast import performance

    # Exercise both an oversized uncompressed population and a repeated-score
    # population whose distinct multiplicity width exceeds the budget.
    monkeypatch.setattr(performance, "BOOTSTRAP_CELLS", 31)
    original_rng = np.random.default_rng
    expected = original_rng(7301).choice(
        values - values.mean(), (17, len(values)), replace=True
    ).sum(axis=1)
    calls = []

    class CheckedRng:
        def __init__(self, seed):
            self.rng = original_rng(seed)

        def choice(self, values, size, replace):
            calls.append(size)
            assert np.prod(size) <= 31
            return self.rng.choice(values, size, replace=replace)

    monkeypatch.setattr(np.random, "default_rng", CheckedRng)
    actual = bootstrap_draws((values,), replicates=17, seed=7301)
    assert sum(np.prod(size) for size in calls) == 17 * len(values)
    np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-10)


def test_receipt_baseline_gate_does_not_resample_and_is_reused(monkeypatch):
    from analysis.marketing_forecast import measurement
    from test_measurement import fixture

    frame, inventory = fixture()
    frame.loc[frame.component_type.eq("adjacent"), "paid_receipts"] = 10
    original = measurement._contrast
    baseline_calls = []

    def tracked(part, outcome, **kwargs):
        if not kwargs.get("interval", True):
            baseline_calls.append((part.component_type.iloc[0], outcome))
        return original(part, outcome, **kwargs)

    monkeypatch.setattr(measurement, "_contrast", tracked)
    result = measurement.evaluate_measurements(frame, inventory)
    assert baseline_calls == [("window", "paid_receipts"), ("adjacent", "paid_receipts")] * 2
    assert result.loc[result.component_type.eq("two_window"), "status"].eq("supported").all()
    part = measurement._prepare(frame[frame.component_type.eq("window")])

    def forbidden(*args, **kwargs):
        raise AssertionError("receipt baseline must not execute bootstrap")

    monkeypatch.setattr(measurement, "_bounds", forbidden)
    assert measurement._gate(part, receipt_gate=True) == "supported"
