from decimal import Decimal

import pandas as pd
import pytest

from analysis.revenue_guest.satisfaction import (
    prepare_cohort,
    satisfaction_metrics,
    score_spending,
    severity_sensitivity,
)


def cohort_fixture():
    rows = []
    for i in range(4):
        rows.append(dict(guest_key=f"g{i}", sailing_key="s", ship_key="h",
                         embark_date_key="2025-01-01", debark_date_key="2025-01-08",
                         embark_loyalty_tier_key="l", cabin_category_key="c",
                         party_type_key="p", channel_key="b", itinerary_key="r",
                         net_revenue=Decimal(str(i * 10)), purchaser=i > 0,
                         survey_responded=i < 3, response_id=f"r{i}" if i < 3 else None,
                         recommendation_score=[0, 7, 10, None][i],
                         overall_csat=[2, 4, 5, None][i], any_issue=i == 0 if i < 3 else None,
                         issue_count=[2, 0, 0, None][i],
                         received_at="2025-01-10T10:00:00Z" if i < 3 else None))
    return pd.DataFrame(rows)


def test_response_rate_uses_eligible_nonresponders_and_correct_nps():
    cohort = prepare_cohort(cohort_fixture(), "2025-02-10")
    scores = satisfaction_metrics(cohort).query("grain == 'fleet'").set_index("metric_id")
    assert scores.loc["survey_response_rate", "point_estimate"] == Decimal(".75")
    assert scores.loc["nps", "point_estimate"] == 0
    assert scores.loc["csat_top2_pct", "point_estimate"] == Decimal(2) / 3
    assert scores.loc["nps", "ci_lower"] is None or pd.isna(scores.loc["nps", "ci_lower"])
    assert cohort.received_lag_days.iloc[0] == 2


def test_canonical_population_rejects_duplicates_and_inconsistent_flag():
    raw = cohort_fixture()
    with pytest.raises(ValueError):
        prepare_cohort(pd.concat([raw, raw.iloc[:1]]), "2025-02-10")
    raw.loc[3, "survey_responded"] = True
    with pytest.raises(ValueError):
        prepare_cohort(raw, "2025-02-10")


def test_score_spend_and_multiple_issues_do_not_duplicate_responders():
    cohort = prepare_cohort(cohort_fixture(), "2025-02-10")
    bands = score_spending(cohort)
    band = bands[(bands.grain == "score_band") & (bands.score_band == "9–10")
                 & (bands.metric_id == "mean_guest_spend")].iloc[0]
    assert band.point_estimate == Decimal("20")
    assert band.sample_size == 1
    ratings = pd.DataFrame(dict(response_id=["r0", "r0"], issue_type_key=["x", "y"],
                                severity=["low", "high"]))
    severity = severity_sensitivity(cohort, ratings)
    high = severity[severity.max_severity == "high"].iloc[0]
    assert high.denominator == 1
    assert high.point_estimate == 2
