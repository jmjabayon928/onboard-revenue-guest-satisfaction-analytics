from decimal import Decimal

import numpy as np
import pandas as pd
import pytest

from analysis.revenue_guest.statistics import (
    adjusted_association,
    correlation,
    dining_did,
    grouped_difference,
    ratio,
    score_components,
    spa_yield,
)


def test_ratio_preserves_money_and_rejects_unsupported_denominator():
    assert ratio(Decimal("4.50"), 3) == Decimal("1.50")
    assert ratio(Decimal("0.00"), 5) == 0
    assert ratio(90, 100, change=True) == Decimal("-0.1")
    assert ratio(1, 0) is None
    assert ratio(1, -1) is None
    assert ratio(None, 3) is None
    assert ratio(1, None) is None


def test_nps_valid_denominator_includes_passives():
    rows = score_components([0, 6, 7, 8, 9, 10, 10, None, 11, 6.5],
                            [1, 2, 3, 4, 5, None, 6, 4.5])
    nps, csat, top = rows
    assert nps["denominator"] == 7
    assert nps["numerator"] == 100
    assert nps["point_estimate"] == Decimal(100) / 7
    assert csat["point_estimate"] == 3
    assert top["point_estimate"] == Decimal("0.4")


def test_empty_and_extreme_score_samples():
    assert all(row["point_estimate"] is None for row in score_components([], []))
    assert score_components([9, 10], [5, 5])[0]["point_estimate"] == 100
    assert score_components([0, 6], [1, 1])[0]["point_estimate"] == -100


@pytest.mark.parametrize("rank", [False, True])
def test_cluster_correlation_and_unsupported_samples(rank):
    rng = np.random.default_rng(90)
    score = rng.integers(0, 11, 480)
    frame = pd.DataFrame({"recommendation_score": score,
                          "net_revenue": score * 2 + rng.normal(0, 2, 480),
                          "sailing_key": np.repeat(np.arange(12), 40)})
    result = correlation(frame, rank=rank)
    assert result["point_estimate"] > .8
    assert result["ci_lower"] <= result["point_estimate"] <= result["ci_upper"]
    assert correlation(frame.iloc[:100], rank=rank)["point_estimate"] is None
    frame["net_revenue"] = 1
    assert correlation(frame, rank=rank)["point_estimate"] is None


def test_group_difference_clusters_and_missingness():
    frame = pd.DataFrame([
        {"sailing_key": sailing, "issue": issue, "csat": 3 if issue else 4}
        for sailing in range(12) for issue in (True, False) for _ in range(20)
    ])
    value, low, high, a, b, count = grouped_difference(
        frame, outcome="csat", group="issue", treated=True, control=False)
    assert (value, low, high, a, b, count) == (-1, -1, -1, 240, 240, 12)
    assert grouped_difference(frame[frame.issue], outcome="csat", group="issue",
                              treated=True, control=False)[0] is None


def test_spa_matching_includes_zero_purchasing_days_and_rejects_underpowered():
    rows = []
    for sailing in range(12):
        for day in range(4):
            kind = "sea" if (day + sailing) % 2 else "port"
            date = pd.Timestamp("2024-01-01") + pd.Timedelta(days=7 * sailing + day)
            rows.append(dict(sailing_key=str(sailing), ship_key="ship", itinerary_key="route",
                             date_key=date.date().isoformat(), day_type=kind, pcd=100,
                             net_revenue=200 if kind == "sea" else 100))
    frame = pd.DataFrame(rows)
    result = spa_yield(frame)
    assert result["point_estimate"] == pytest.approx(1)
    assert result["numerator"] == pytest.approx(2)
    assert result["denominator"] == pytest.approx(1)
    assert result["ci_lower"] == pytest.approx(1)
    assert spa_yield(frame.iloc[:20])["point_estimate"] is None


def test_adjusted_association_uses_repeated_guest_and_sailing_clusters():
    rng = np.random.default_rng(17)
    n = 720
    x = rng.integers(0, 11, n)
    controls = rng.choice(["a", "b"], n)
    frame = pd.DataFrame(dict(guest_key=np.tile(np.arange(360), 2),
                              sailing_key=np.repeat(np.arange(24), 30),
                              x=x, group=controls,
                              y=2 * x + (controls == "b") * 5 + rng.normal(0, 1, n)))
    result = adjusted_association(frame, outcome="y", predictor="x", controls=["group"])
    assert result["guest_clusters"] == 360
    assert result["sailing_clusters"] == 24
    assert result["estimate"] == pytest.approx(2, abs=.15)
    assert result["lower"] < result["upper"]
    assert adjusted_association(frame.iloc[:20], outcome="y", predictor="x",
                                controls=["group"])["estimate"] is None


def test_dining_comparison_requires_both_ships_and_periods():
    rng = np.random.default_rng(32)
    rows = []
    for ship in ("dawn", "horizon"):
        for post in (0, 1):
            for sailing in range(12):
                date = pd.Timestamp(f"{2024 + post}-07-01") + pd.Timedelta(days=3 * sailing)
                rows.append(dict(ship_id=ship, sailing_key=f"{ship}-{post}-{sailing}",
                                 date_key=date.date().isoformat(), day_type="sea",
                                 itinerary_key="shared", ratings=25,
                                 score=4 - .5 * (ship == "horizon") * post
                                 + rng.normal(0, .03)))
    frame = pd.DataFrame(rows)
    result = dining_did(frame, outcome="score", weight="ratings", minimum_per_cell=200)
    assert result["estimate"] == pytest.approx(-.5, abs=.1)
    assert result["lower"] < result["upper"]
    assert dining_did(frame[frame.ship_id == "horizon"], outcome="score",
                      weight="ratings")["estimate"] is None
