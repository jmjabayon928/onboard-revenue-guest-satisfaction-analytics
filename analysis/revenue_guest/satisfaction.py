"""Guest experience and spending; canonical response grain and selection diagnostics."""

import numpy as np
import pandas as pd

from analysis.revenue_guest.reporting import SEGMENTS, groups, middle, total
from analysis.revenue_guest.statistics import (
    DRAWS,
    SEED,
    adjusted_association,
    correlation,
    grouped_difference,
    metric,
    ratio,
    score_components,
)

CONTROLS = (*SEGMENTS, "ship_key", "itinerary_key", "embark_month")


def prepare_cohort(frame, cutoff):
    """Retain nonresponders and separate maturity from survey selection."""
    if frame.duplicated(["guest_key", "sailing_key"]).any():
        raise ValueError("Noncanonical guest-sailing grain")
    if not (frame.response_id.notna() == frame.survey_responded.astype(bool)).all():
        raise ValueError("Survey response flag does not reconcile")
    if frame[["guest_key", "sailing_key", "ship_key", "net_revenue"]].isna().any().any():
        raise ValueError("Missing required eligible cohort identity or spend")
    data = frame.copy()
    data["embark_month"] = data.embark_date_key.str[:7]
    data["recommendation_score"] = pd.to_numeric(data.recommendation_score, errors="coerce")
    data["overall_csat"] = pd.to_numeric(data.overall_csat, errors="coerce")
    data["maturity_days"] = (pd.Timestamp(cutoff) - pd.to_datetime(data.debark_date_key)).dt.days
    data["survey_maturity"] = np.select(
        [data.maturity_days < 0, data.maturity_days < 30],
        ["not_debarked", "0–29 days since debark"], default="30+ days since debark")
    data["received_lag_days"] = (
        pd.to_datetime(data.received_at, utc=True).dt.tz_localize(None).dt.normalize()
        - pd.to_datetime(data.debark_date_key)
    ).dt.days
    return data


def _score_interval(block, metric_id):
    """Cluster percentile intervals for descriptive canonical scores and response rate."""
    data = block.copy()
    rec, sat = data.recommendation_score, data.overall_csat
    rec_valid = rec.between(0, 10) & (rec % 1 == 0)
    sat_valid = sat.between(1, 5) & (sat % 1 == 0)
    if metric_id == "nps":
        data["n"] = 100 * ((rec >= 9).astype(int) - (rec <= 6).astype(int))
        data["d"] = rec_valid.astype(int)
        data.loc[~rec_valid, "n"] = 0
    elif metric_id == "csat_avg":
        data["n"] = sat.where(sat_valid, 0)
        data["d"] = sat_valid.astype(int)
    elif metric_id == "csat_top2_pct":
        data["n"] = (sat_valid & (sat >= 4)).astype(int)
        data["d"] = sat_valid.astype(int)
    else:
        data["n"], data["d"] = data.survey_responded.astype(int), 1
    values = data.groupby("sailing_key")[["n", "d"]].sum().to_numpy(dtype=float)
    values = values[values[:, 1] > 0]
    if len(values) < 12:
        return None, None
    rng = np.random.default_rng(SEED)
    draws = values[rng.integers(len(values), size=(DRAWS, len(values)))].sum(axis=1)
    estimates = draws[:, 0] / draws[:, 1]
    return tuple(float(v) for v in np.quantile(estimates, [0.025, 0.975]))


def satisfaction_metrics(cohort):
    rows = []
    scopes = ((), ("ship_key",), ("ship_key", "sailing_key"), ("ship_key", "embark_month"),
              ("ship_key", "itinerary_key"), *(("ship_key", segment) for segment in SEGMENTS))
    for keys in scopes:
        for dimensions, block in groups(cohort, keys):
            respondents = int(block.survey_responded.sum())
            metrics = score_components(block.recommendation_score, block.overall_csat)
            metrics.append(metric("survey_response_rate", "fraction", respondents, len(block),
                                  estimate=ratio(respondents, len(block)), sample_size=len(block)))
            for row in metrics:
                row.update(dimensions)
                row["grain"] = " × ".join(keys) or "fleet"
                row["filter_scope"] = "whole-sailing eligible embarkation cohort as of cutoff"
                row["sailing_clusters"] = block.sailing_key.nunique()
                row["limitations"] = "Survey scores are respondent-only; response rate includes " \
                    "eligible guests not yet mature for survey collection."
                if len(keys) <= 1:
                    row["ci_lower"], row["ci_upper"] = _score_interval(block, row["metric_id"])
                    row["method"] = "Descriptive; sailing-cluster bootstrap where >=12 clusters"
                rows.append(row)
    result = pd.DataFrame(rows)
    for column in ("ship_key", "sailing_key", "embark_month", "itinerary_key", *SEGMENTS):
        if column not in result:
            result[column] = None
    return result


def response_diagnostics(cohort):
    rows = []
    scopes = ((), ("ship_key",), ("ship_key", "survey_maturity"),
              ("ship_key", "survey_responded"),
              *(("ship_key", segment, "survey_responded") for segment in SEGMENTS))
    for keys in scopes:
        for dimensions, block in groups(cohort, keys):
            n = len(block)
            revenue = total(block.net_revenue)
            responders = int(block.survey_responded.sum())
            purchaser = int(block.purchaser.sum())
            lag = block.received_lag_days.dropna()
            common = dict(**dimensions, sample_size=n, grain=" × ".join(keys) or "fleet",
                          scope="eligible guest-sailing, selected response subgroup if applicable")
            for name, unit, a, b, point in [
                ("survey_response_rate", "fraction", responders, n, ratio(responders, n)),
                ("mean_guest_spend", "USD/guest-sailing", revenue, n, ratio(revenue, n)),
                ("median_guest_spend", "USD/guest-sailing", None, None,
                 middle(block.net_revenue)),
                ("penetration", "fraction", purchaser, n, ratio(purchaser, n)),
                ("mean_received_lag_days", "days", total(lag), len(lag),
                 ratio(total(lag), len(lag))),
            ]:
                rows.append(metric(name, unit, a, b, estimate=point, **common))
    result = pd.DataFrame(rows)
    for column in ("ship_key", "survey_maturity", "survey_responded", *SEGMENTS):
        if column not in result:
            result[column] = None
    return result


def score_spending(cohort):
    data = cohort[cohort.recommendation_score.between(0, 10)
                  & (cohort.recommendation_score % 1 == 0)
                  & cohort.net_revenue.notna()].copy()
    data["score_band"] = np.select(
        [data.recommendation_score <= 6, data.recommendation_score <= 8],
        ["0–6", "7–8"], default="9–10")
    rows = []
    for grouping in ("score_band", "recommendation_score"):
        for scope in ((grouping,), ("ship_key", grouping)):
            for keys, block in groups(data, scope):
                n, amount = len(block), total(block.net_revenue)
                for name, value in (("mean_guest_spend", ratio(amount, n)),
                                    ("median_guest_spend", middle(block.net_revenue)),
                                    ("guest_spend_p25", float(np.quantile(
                                        block.net_revenue.astype(float), .25))),
                                    ("guest_spend_p75", float(np.quantile(
                                        block.net_revenue.astype(float), .75)))):
                    rows.append(metric(name, "USD/guest-sailing",
                                       amount if name == "mean_guest_spend" else None,
                                       n if name == "mean_guest_spend" else None,
                                       estimate=value, sample_size=n, **keys,
                                       grain=" × ".join(scope),
                                       scope="canonical valid recommendation respondents",
                                       limitation="Individual recommendation score is not NPS."))
    if not rows:
        rows.append(metric("mean_guest_spend", "USD/guest-sailing", sample_size=0,
                           score_band=None, recommendation_score=None,
                           grain="score_band", scope="valid paired scores and spending",
                           limitation="No valid paired observations."))
    return pd.DataFrame(rows)


def spending_associations(cohort):
    data = cohort[cohort.response_id.notna()].copy()
    rows = []
    for scope in ((), ("ship_key",)):
        for keys, block in groups(data, scope):
            unique = block.sort_values(["embark_date_key", "sailing_key"]).drop_duplicates(
                "guest_key", keep="first")
            for sample, subset in (("all_guest_sailings", block), ("first_per_guest", unique)):
                for rank in (False, True):
                    row = correlation(subset, rank=rank)
                    row.update(keys, sensitivity=sample)
                    rows.append(row)
    data["spend_asinh"] = np.arcsinh(data.net_revenue.astype(float))
    for outcome, unit, name in (
        ("net_revenue", "USD/score point", "adjusted_spend_per_recommendation_point"),
        ("spend_asinh", "asinh USD/score point", "adjusted_asinh_spend_per_score_point"),
    ):
        result = adjusted_association(data, outcome=outcome, predictor="recommendation_score",
                                      controls=CONTROLS)
        rows.append(metric(name, unit, **result, grain="responding guest-sailing",
                           method="OLS with two-way guest and sailing clustered covariance",
                           scope="canonical respondents, complete covariates",
                           limitation="Adjusts embarkation segments, ship, itinerary and "
                                      "embarkation month; observational and selection-limited. "
                                      "Asinh sensitivity retains zero and negative spending."))
    return pd.DataFrame(rows)


def issue_associations(cohort):
    respondents = cohort[cohort.response_id.notna()].copy()
    rows = []
    for scope in ((), ("ship_key",)):
        for keys, block in groups(respondents, scope):
            a, lo, hi, na, nb, clusters = grouped_difference(
                block, outcome="overall_csat", group="any_issue", treated=True, control=False)
            rows.append(metric("issue_csat_difference", "points", estimate=a, lower=lo, upper=hi,
                               sample_size=na + nb, issue_n=na, no_issue_n=nb,
                               sailing_clusters=clusters, **keys, grain="canonical response",
                               scope="respondents with versus without any observed issue",
                               method="Mean difference, sailing-cluster bootstrap",
                               limitation="200 valid scores per arm and 12 sailings; association."))
            for issue, group in groups(block, ("any_issue",)):
                valid = group.overall_csat.dropna()
                n = int(valid.sum())
                rows.append(metric("issue_group_overall_csat", "points", n, len(valid),
                                   estimate=ratio(n, len(valid)), sample_size=len(valid), **keys,
                                   **issue, grain="canonical response by issue flag",
                                   scope="respondents, one record per guest-sailing"))
    respondents["any_issue_numeric"] = respondents.any_issue.map(
        {True: 1.0, False: 0.0})
    result = adjusted_association(respondents, outcome="overall_csat",
                                  predictor="any_issue_numeric", controls=CONTROLS)
    valid = respondents.dropna(subset=["overall_csat", *CONTROLS, "any_issue_numeric"])
    if min((valid.any_issue_numeric == 0).sum(), (valid.any_issue_numeric == 1).sum()) < 200:
        result.update(estimate=None, lower=None, upper=None)
    rows.append(metric("adjusted_issue_csat_difference", "points", **result,
                       grain="canonical responding guest-sailing",
                       scope="complete covariates, any issue versus no issue",
                       method="OLS with two-way guest and sailing clustered covariance",
                       limitation="Controls embarkation segments, ship, itinerary and month; "
                                  "reporting/selection bias and reverse causation remain."))
    return pd.DataFrame(rows)


def venue_experience(ratings):
    data = ratings.copy()
    data["csat"] = pd.to_numeric(data.csat, errors="coerce")
    data = data[data.csat.between(1, 5)]
    rows = []
    for scope in (("ship_key", "venue_key"), ("ship_key", "revenue_center_key", "revenue_center")):
        for keys, block in groups(data, scope):
            n = len(block)
            score = int(block.csat.sum())
            top = int((block.csat >= 4).sum())
            issues = int(block.issue_type_key.notna().sum())
            for name, unit, numerator in (
                ("venue_csat_avg", "points", score), ("venue_csat_top2_pct", "fraction", top),
                ("venue_issue_rating_rate", "fraction", issues),
            ):
                rows.append(metric(name, unit, numerator, n, estimate=ratio(numerator, n),
                                   sample_size=n, **keys, grain=" × ".join(scope),
                                   scope="valid rated venue responses, not overall NPS"))
            affected = block[block.issue_type_key.notna()]
            for group_keys in (("issue_type_key", "issue_category"), ("severity",)):
                for attributes, issue in groups(affected, group_keys):
                    count = len(issue)
                    score = int(issue.csat.sum())
                    rows.append(metric("venue_issue_category_or_severity_rate", "fraction",
                                       count, n, estimate=ratio(count, n), sample_size=n,
                                       **keys, **attributes, grain="venue-rating issue subgroup",
                                       scope="all valid ratings in venue/center",
                                       limitation="Category/severity rows are separate analyses."))
                    rows.append(metric("issue_rating_csat_avg", "points", score, count,
                                       estimate=ratio(score, count), sample_size=count,
                                       **keys, **attributes, grain="venue-rating issue subgroup",
                                       scope="ratings in selected issue subgroup"))
    if not rows:
        rows.append(metric("venue_csat_avg", "points", sample_size=0,
                           ship_key=None, venue_key=None, grain="ship_key × venue_key",
                           scope="valid rated venue responses",
                           limitation="No valid venue ratings."))
    return pd.DataFrame(rows)


def severity_sensitivity(cohort, ratings):
    """Aggregate repeated venue issues to one maximum known severity per response."""
    order = {"low": 1, "medium": 2, "high": 3}
    affected = ratings[ratings.issue_type_key.notna()].copy()
    affected["severity_rank"] = affected.severity.map(order)
    ranks = affected.groupby("response_id").severity_rank.max()
    respondents = cohort[cohort.response_id.notna()].copy()
    respondents["max_severity"] = respondents.response_id.map(ranks).map(
        {1: "low", 2: "medium", 3: "high"}).fillna("unknown")
    respondents.loc[respondents.any_issue.eq(False), "max_severity"] = "none"
    respondents["issue_count_band"] = np.select(
        [respondents.issue_count == 0, respondents.issue_count == 1],
        ["none", "one"], default="multiple")
    rows = []
    for grouping in ("max_severity", "issue_count_band"):
        for keys, block in groups(respondents, ("ship_key", grouping)):
            valid = block.overall_csat.dropna()
            numerator = int(valid.sum())
            rows.append(metric("severity_or_issue_count_overall_csat", "points", numerator,
                               len(valid), estimate=ratio(numerator, len(valid)),
                               sample_size=len(valid), **keys, grain="canonical response",
                               scope="maximum known issue severity or number of issues",
                               limitation="Unknown severity retained; no venue-row duplication."))
    return pd.DataFrame(rows)
