"""Numerical estimands and cluster-aware observational uncertainty."""

from decimal import Decimal

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.formula.api as smf
from statsmodels.stats.sandwich_covariance import cov_cluster_2groups

DRAWS = 499
SEED = 4201


def ratio(numerator, denominator, *, change=False):
    """Exact decimal ratio; unsupported denominators remain null."""
    if pd.isna(numerator) or pd.isna(denominator):
        return None
    n, d = Decimal(str(numerator)), Decimal(str(denominator))
    if not n.is_finite() or not d.is_finite() or d <= 0:
        return None
    return n / d - int(change)


def metric(metric_id, unit, numerator=None, denominator=None, *, estimate=None,
           sample_size=None, lower=None, upper=None, method="descriptive",
           grain="fleet", scope="fixed observed scope", limitation="", status=None, **keys):
    """A long-form result; point estimates are not implicitly additive."""
    if estimate is not None and pd.isna(estimate):
        estimate = None
    return dict(**keys, metric_id=metric_id, unit=unit, numerator=numerator,
                denominator=denominator, point_estimate=estimate, ci_lower=lower,
                ci_upper=upper, sample_size=sample_size, method=method, grain=grain,
                filter_scope=scope, limitations=limitation,
                status=status or ("observed" if estimate is not None else "unsupported"))


def score_components(recommendation, csat):
    """Ignore missing scores; reject noninteger/out-of-range scores from the valid base."""
    rec = pd.to_numeric(pd.Series(recommendation), errors="coerce")
    sat = pd.to_numeric(pd.Series(csat), errors="coerce")
    rec = rec[rec.between(0, 10) & (rec % 1 == 0)]
    sat = sat[sat.between(1, 5) & (sat % 1 == 0)]
    signed = int(100 * ((rec >= 9).sum() - (rec <= 6).sum()))
    total = int(sat.sum())
    top = int((sat >= 4).sum())
    return [
        metric("nps", "points", signed, len(rec), estimate=ratio(signed, len(rec)),
               sample_size=len(rec)),
        metric("csat_avg", "points", total, len(sat), estimate=ratio(total, len(sat)),
               sample_size=len(sat)),
        metric("csat_top2_pct", "fraction", top, len(sat), estimate=ratio(top, len(sat)),
               sample_size=len(sat)),
    ]


def _bounds(draws):
    values = np.asarray(draws, dtype=float)
    values = values[np.isfinite(values)]
    if len(values) < DRAWS * 0.95:
        return None, None
    return tuple(float(v) for v in np.quantile(values, [0.025, 0.975]))


def _clusters(frame, cluster):
    return list(frame.groupby(cluster, sort=True, observed=True).indices.values())


def correlation(frame, *, rank=False):
    """Sailing-cluster percentile bootstrap; ranks recomputed in every Spearman draw."""
    data = frame[["recommendation_score", "net_revenue", "sailing_key"]].dropna().copy()
    data["recommendation_score"] = pd.to_numeric(data["recommendation_score"])
    data["net_revenue"] = pd.to_numeric(data["net_revenue"])
    data = data[data.recommendation_score.between(0, 10)]
    x = data.recommendation_score.to_numpy(dtype=float)
    y = data.net_revenue.to_numpy(dtype=float)
    clusters = _clusters(data, "sailing_key")

    def estimate(a, b):
        if len(a) < 2 or np.ptp(a) == 0 or np.ptp(b) == 0:
            return np.nan
        if rank:
            a, b = stats.rankdata(a), stats.rankdata(b)
        return float(np.corrcoef(a, b)[0, 1])

    point = estimate(x, y)
    lo = hi = None
    supported = len(data) >= 400 and len(clusters) >= 12 and np.isfinite(point)
    if supported:
        rng = np.random.default_rng(SEED)
        draws = []
        for ids in rng.integers(0, len(clusters), (DRAWS, len(clusters))):
            rows = np.concatenate([clusters[i] for i in ids])
            draws.append(estimate(x[rows], y[rows]))
        lo, hi = _bounds(draws)
    return metric("recommendation_spend_spearman" if rank else "recommendation_spend_pearson",
                  "correlation", estimate=point if supported and lo is not None else None,
                  lower=lo, upper=hi, sample_size=len(data), sailing_clusters=len(clusters),
                  method="sailing-cluster percentile bootstrap, 499 draws",
                  grain="responding guest-sailing", scope="fleet canonical respondents",
                  limitation="Observational; repeated-guest sensitivity reported separately. "
                             "Minimum 400 respondents and 12 sailings.")


def grouped_difference(frame, *, outcome, group, treated, control, minimum=200):
    """Mean treated minus control with sailing-cluster resampling of sufficient totals."""
    data = frame[["sailing_key", outcome, group]].dropna().copy()
    data = data[data[group].isin([treated, control])]
    data[outcome] = pd.to_numeric(data[outcome])
    totals = []
    for _, block in data.groupby("sailing_key", sort=True):
        a, b = block.loc[block[group] == treated, outcome], block.loc[
            block[group] == control, outcome]
        totals.append([a.sum(), len(a), b.sum(), len(b)])
    if not totals:
        return None, None, None, 0, 0, 0
    values = np.asarray(totals, dtype=float)
    a, na, b, nb = values.sum(axis=0)
    if min(na, nb) < minimum or len(values) < 12:
        return None, None, None, int(na), int(nb), len(values)
    rng = np.random.default_rng(SEED)
    resamples = values[rng.integers(len(values), size=(DRAWS, len(values)))].sum(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        draws = resamples[:, 0] / resamples[:, 1] - resamples[:, 2] / resamples[:, 3]
    lo, hi = _bounds(draws)
    return (float(a / na - b / nb) if lo is not None else None, lo, hi,
            int(na), int(nb), len(values))


def spa_yield(frame):
    """Matched sea/port comparison using PCD-weighted common strata."""
    data = frame.copy()
    data = data[data.day_type.isin(["sea", "port"]) & (data.pcd > 0)].copy()
    data["date"] = pd.to_datetime(data.date_key)
    data["season"] = (data.date.dt.month - 1) // 3
    data["weekday"] = data.date.dt.dayofweek
    strata = ["ship_key", "itinerary_key", "season", "weekday"]
    data["net_revenue"] = pd.to_numeric(data.net_revenue)
    data["pcd"] = pd.to_numeric(data.pcd)
    data["stratum"] = data.groupby(strata, sort=True).ngroup()
    valid = data.groupby("stratum").day_type.nunique()
    data = data[data.stratum.isin(valid[valid == 2].index)]
    sea_days = int((data.day_type == "sea").sum())
    port_days = int((data.day_type == "port").sum())
    clusters = sorted(data.sailing_key.unique())
    index = {key: i for i, key in enumerate(clusters)}
    codes = {key: i for i, key in enumerate(sorted(data.stratum.unique()))}
    # Cluster x stratum x [sea revenue, sea PCD, port revenue, port PCD].
    values = np.zeros((len(clusters), len(codes), 4))
    for row in data.itertuples():
        i, j = index[row.sailing_key], codes[row.stratum]
        k = 0 if row.day_type == "sea" else 2
        values[i, j, k:k + 2] += [row.net_revenue, row.pcd]

    def yields(totals):
        ar, ap, br, bp = totals.T
        valid = (ap > 0) & (bp > 0)
        if not valid.any():
            return np.nan, np.nan
        weights = np.minimum(ap[valid], bp[valid])
        a = np.average(ar[valid] / ap[valid], weights=weights)
        b = np.average(br[valid] / bp[valid], weights=weights)
        return a, b

    def estimate(totals):
        a, b = yields(totals)
        return a / b - 1 if b > 0 else np.nan

    point = lo = hi = adjusted_sea = adjusted_port = None
    if len(clusters) >= 12 and min(sea_days, port_days) >= 24:
        totals = values.sum(axis=0)
        result = estimate(totals)
        rng = np.random.default_rng(SEED)
        draws = [estimate(values[rng.integers(len(values), size=len(values))].sum(axis=0))
                 for _ in range(DRAWS)]
        lo, hi = _bounds(draws)
        if np.isfinite(result) and lo is not None:
            point = float(result)
            adjusted_sea, adjusted_port = yields(totals)
    return metric("spa_matched_sea_port_yield_change", "fraction",
                  adjusted_sea, adjusted_port,
                  estimate=point, lower=lo, upper=hi, sample_size=len(data),
                  sailing_clusters=len(clusters), sea_days=sea_days, port_days=port_days,
                  grain="sailing × service day, common strata",
                  method="Matched ship/itinerary/quarter/weekday; minimum PCD weights; "
                         "sailing-cluster percentile bootstrap",
                  scope="Spa service day sea/port, eligible PCD, common support",
                  limitation="Observational; unmatched days excluded; "
                             "minimum 12 sailings and 24 days per type.")


def adjusted_association(frame, *, outcome, predictor, controls, minimum=400):
    """Linear conditional association with two-way guest/sailing clustered covariance."""
    fields = [outcome, predictor, "guest_key", "sailing_key", *controls]
    data = frame[fields].dropna().copy()
    data[outcome] = pd.to_numeric(data[outcome])
    data[predictor] = pd.to_numeric(data[predictor]).astype(float)
    ns, ng = data.sailing_key.nunique(), data.guest_key.nunique()
    result = dict(estimate=None, lower=None, upper=None, sample_size=len(data),
                  sailing_clusters=ns, guest_clusters=ng)
    if len(data) < minimum or min(ns, ng) < 12 or data[predictor].nunique() < 2:
        return result
    formula = f"{outcome} ~ {predictor}" + "".join(f" + C({c})" for c in controls)
    fit = smf.ols(formula, data=data).fit()
    if fit.model.rank < len(fit.params):
        # Redundant fixed effects are common when ship and itinerary are nested.
        # The coefficient itself must still be identified.
        design = fit.model.exog
        column = fit.model.exog_names.index(predictor)
        other = np.delete(design, column, axis=1)
        if np.linalg.matrix_rank(other) == fit.model.rank:
            return result
    groups = [pd.factorize(data[key])[0] for key in ("guest_key", "sailing_key")]
    cov = cov_cluster_2groups(fit, *groups)[0]
    index = fit.model.exog_names.index(predictor)
    variance = cov[index, index]
    if not np.isfinite(variance) or variance <= 0:
        return result
    point = float(fit.params[predictor])
    width = float(stats.t.ppf(0.975, min(ns, ng) - 1) * np.sqrt(variance))
    return result | dict(estimate=point, lower=point - width, upper=point + width)


def dining_did(frame, *, outcome, weight, minimum_per_cell=1, onset="2025-07-01",
               pretrend=False, two_way=False):
    """Weighted comparative change on shared itinerary support, clustered by sailing."""
    data = frame.dropna(subset=[outcome, weight, "date_key", "ship_id", "sailing_key",
                               "itinerary_key", "day_type"]).copy()
    data[outcome] = pd.to_numeric(data[outcome])
    data[weight] = pd.to_numeric(data[weight])
    data = data[(data[weight] > 0) & data.ship_id.isin(["horizon", "dawn"])]
    data["date"] = pd.to_datetime(data.date_key)
    data["horizon"] = (data.ship_id == "horizon").astype(int)
    data["post"] = (data.date >= pd.Timestamp(onset)).astype(int)
    data["season_month"] = data.date.dt.month
    data["month_index"] = data.date.dt.year * 12 + data.date.dt.month
    if pretrend:
        data = data[data.post == 0].copy()
        data["month_index"] -= data.month_index.min()
        cells = ["horizon"]
    else:
        cells = ["horizon", "post"]
    # Restrict to itineraries present in all required cells, not Alaska-only observations.
    support = data.groupby(["itinerary_key", *cells]).size().groupby(level=0).size()
    data = data[data.itinerary_key.isin(support[support == (2 if pretrend else 4)].index)]
    groups = data.groupby(cells)
    clusters = groups.sailing_key.nunique()
    sizes = groups[weight].sum()
    result = dict(estimate=None, lower=None, upper=None, sample_size=float(data[weight].sum()),
                  sailing_clusters=data.sailing_key.nunique())
    if (len(clusters) != (2 if pretrend else 4) or clusters.min() < 12
            or sizes.min() < minimum_per_cell):
        return result
    term = "horizon:month_index" if pretrend else "horizon:post"
    formula = (f"{outcome} ~ horizon * "
               + ("month_index" if pretrend else "post")
               + " + C(season_month) + C(day_type) + C(itinerary_key)")
    model = smf.wls(formula, data=data, weights=data[weight])
    if two_way:
        if data.guest_key.isna().any() or data.guest_key.nunique() < 12:
            return result
        fit = model.fit()
        codes = [pd.factorize(data[key])[0] for key in ("guest_key", "sailing_key")]
        covariance = cov_cluster_2groups(fit, *codes)[0]
        result["guest_clusters"] = data.guest_key.nunique()
    else:
        fit = model.fit(cov_type="cluster",
                        cov_kwds={"groups": data.sailing_key, "use_correction": True})
        covariance = np.asarray(fit.cov_params())
    index = fit.model.exog_names.index(term)
    design = fit.model.exog
    if np.linalg.matrix_rank(np.delete(design, index, axis=1)) == fit.model.rank:
        return result
    variance = covariance[index, index]
    point = float(fit.params[term])
    se = float(np.sqrt(variance)) if variance > 0 else np.nan
    if not np.isfinite(point) or not np.isfinite(se) or se <= 0:
        return result
    width = float(stats.t.ppf(0.975, int(clusters.min()) - 1) * se)
    return result | dict(estimate=point, lower=point - width, upper=point + width)
