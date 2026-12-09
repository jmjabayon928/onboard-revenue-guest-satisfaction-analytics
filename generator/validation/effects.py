"""Executable observed-data validation of preregistered commercial generator effects.

Only this generator/audit entry point reads the public answer key. The
commercial simulator and future analytical routines do not consume it.
"""
import argparse
from collections import Counter
from datetime import date, timedelta
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
import statsmodels.api as sm
import statsmodels.formula.api as smf
import yaml

from generator.modules.commercial.effect_data import observed

KEY = Path(__file__).resolve().parents[1] / "config" / "answer_key.yaml"
IDS = tuple(f"E{i}" for i in range(1, 12))


def read_truth():
    return yaml.safe_load(KEY.read_text(encoding="utf-8"))


def ratio(a, b):
    return float(a / b) if b and math.isfinite(float(a / b)) else float("nan")


def _finite(value):
    if isinstance(value, dict):
        return {str(k): _finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, np.ndarray)):
        return [_finite(v) for v in value]
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(value) if math.isfinite(value) else None
    return value


def _generator(seed, label):
    digest = hashlib.sha256(f"{seed}:{label}".encode()).digest()
    return np.random.default_rng(int.from_bytes(digest[:8], "big"))


def _intervals(point, samples):
    result = {}
    for key, value in point.items():
        draws = [r[key] for r in samples if math.isfinite(r[key])]
        result[key] = (
            [float(x) for x in np.quantile(draws, [.025, .975])]
            if math.isfinite(value) and len(draws) >= .95 * len(samples) and len(draws) >= 2
            else None
        )
    return result


def cluster_bootstrap(rows, statistic, *, label, replicates=2000, seed=7301):
    """Bootstrap entire sailing clusters, never individual transactions."""
    values = np.asarray(rows, dtype=float)
    if not len(values):
        return {}, {}
    point = statistic(values.sum(axis=0))
    if len(values) < 2:
        return point, dict.fromkeys(point)
    random = _generator(seed, label)
    samples = [
        statistic(values[random.integers(0, len(values), len(values))].sum(axis=0))
        for _ in range(replicates)
    ]
    return point, _intervals(point, samples)


def arm_bootstrap(rows, statistic, *, label, replicates=2000, seed=7301):
    """Independent sailing arms; treatment assignment never derived from purchasers."""
    treatment = np.asarray([r["values"] for r in rows if r["arm"] == "treatment"], dtype=float)
    control = np.asarray([r["values"] for r in rows if r["arm"] == "control"], dtype=float)
    if not len(treatment) or not len(control):
        return {}, {}
    point = statistic(treatment.mean(axis=0), control.mean(axis=0))
    if min(len(treatment), len(control)) < 2:
        return point, dict.fromkeys(point)
    random = _generator(seed, label)
    samples = [
        statistic(
            treatment[random.integers(0, len(treatment), len(treatment))].mean(axis=0),
            control[random.integers(0, len(control), len(control))].mean(axis=0),
        )
        for _ in range(replicates)
    ]
    return point, _intervals(point, samples)


def _material(point, interval, threshold):
    return (
        point is not None and math.isfinite(point) and interval is not None
        and abs(point) > threshold and (interval[0] > 0 or interval[1] < 0)
    )


def _summary(point, intervals, enough, samples, diagnostics=None, failures=None):
    return {
        "estimates": _finite(point), "confidence_intervals_95": _finite(intervals),
        "minimum_sample_met": bool(enough), "samples": _finite(samples),
        "diagnostics": _finite(diagnostics or {}), "diagnostic_failures": failures or [],
    }


def _model(frame, formula, terms, *, offset=None, weights=None, poisson=False):
    """Cluster-robust adjusted estimates; unsupported/singular fits remain pending."""
    if frame.empty or frame["sailing"].nunique() < 2:
        return {}, {}
    try:
        if poisson:
            model = smf.glm(formula, data=frame, family=sm.families.Poisson(), offset=offset)
        elif weights is not None:
            model = smf.wls(formula, data=frame, weights=weights)
        else:
            model = smf.ols(formula, data=frame)
        if np.linalg.matrix_rank(model.exog) < model.exog.shape[1]:
            return {}, {}
        fit = model.fit(cov_type="cluster", cov_kwds={"groups": frame["sailing"]})
        ci = fit.conf_int()
        estimates, intervals = {}, {}
        for name, term in terms.items():
            if term not in fit.params:
                continue
            point = float(fit.params[term])
            bounds = [float(v) for v in ci.loc[term]]
            if poisson:
                point = math.exp(point)
                bounds = [math.exp(v) for v in bounds]
            if math.isfinite(point) and all(math.isfinite(x) for x in bounds):
                estimates[name] = point
                intervals[name] = bounds
        return estimates, intervals
    except (ValueError, ArithmeticError, np.linalg.LinAlgError):
        return {}, {}


def _e1(data, boot):
    rows = data["E1"]
    def estimate(a):
        return {"sea_port_yield_uplift": ratio(ratio(a[0], a[1]), ratio(a[2], a[3])) - 1}
    point, ci = cluster_bootstrap(rows, estimate, label="E1", **boot)
    sea = sum(r[4] for r in rows)
    port = sum(r[5] for r in rows)
    return _summary(point, ci, len(rows) >= 12 and min(sea, port) >= 24,
                    {"sailings": len(rows), "sea_days": sea, "port_days": port},
                    {"sea_eligible_pcd": sum(r[1] for r in rows),
                     "port_eligible_pcd": sum(r[3] for r in rows),
                     "comparison": "Within-sailing sea versus port; eligible nonbuyers retained"})


def _e2(data, boot):
    rows = data["E2"]
    def estimate(a):
        return {"precruise_booking_share": ratio(a[0], a[1]),
                "port_service_share": ratio(a[2], a[3])}
    point, ci = cluster_bootstrap(rows, estimate, label="E2", **boot)
    bookings = sum(r[1] for r in rows)
    sailings = sum(r[1] > 0 for r in rows)
    return _summary(point, ci, bookings >= 400 and sailings >= 8,
                    {"sailings": sailings, "bookings": bookings,
                     "delivered_service_events": sum(r[3] for r in rows)},
                    {"purchase_service_roles": "Purchase UTC before embark; service port day"})


def _e3(data, boot):
    rows = data["E3"]
    point, ci = cluster_bootstrap(
        rows, lambda a: {"embark_unit_share": ratio(a[0], a[1])}, label="E3", **boot
    )
    units = sum(r[1] for r in rows)
    sailings = sum(r[1] > 0 for r in rows)
    return _summary(point, ci, units >= 400 and sailings >= 8,
                    {"units_including_precruise": units, "sailings": sailings},
                    {"purchase_date_role": "Ship-local calendar date, all nonvoid package units"})


def _e4(data, boot, policy):
    rows = data["E4"]
    def estimate(t, c):
        total_t, total_c = sum(t[2:4]), sum(c[2:4])
        return {
            "window_volume_ratio": ratio(t[0], c[0]),
            "adjacent_volume_ratio": ratio(t[1], c[1]),
            "window_net_uplift": ratio(t[2], c[2]) - 1,
            "two_window_net_uplift": ratio(total_t, total_c) - 1,
            "full_scope_uplift": ratio(total_t + t[4], total_c + c[4]) - 1,
            "adjacent_cannibalisation_usd_per_cluster": (c[3] - t[3]) / 100,
            "other_venue_cannibalisation_usd_per_cluster": (c[4] - t[4]) / 100,
            "incremental_net_revenue_usd_per_cluster": (total_t + t[4] - total_c - c[4]) / 100,
            "incremental_margin_usd_per_cluster": (t[5] - c[5]) / 100,
            "placebo_uplift": ratio(t[6], c[6]) - 1,
        }
    point, ci = arm_bootstrap(rows, estimate, label="E4", **boot)
    arms = {arm: [r for r in rows if r["arm"] == arm] for arm in ("treatment", "control")}
    counts = {arm: [sum(r["values"][i] for r in v) for i in (0, 1)] for arm, v in arms.items()}
    enough = all(len(v) >= 24 and min(counts[arm]) >= 200 for arm, v in arms.items())
    failures = []
    blocks = data["E4_exact_blocks"]
    unsupported = [key[:-1] for key, count in blocks.items()
                   if key[-1] == "treatment" and count
                   and blocks.get(key[:-1] + ("control",), 0) < 2]
    if unsupported:
        failures.append("Exact happy-hour block lacks two randomized control sailings")
    if enough and ci.get("placebo_uplift") is None:
        failures.append("Required preceding untreated window placebo unavailable")
    if _material(point.get("placebo_uplift"), ci.get("placebo_uplift"),
                 policy["promotion_placebo_absolute_fraction"]):
        failures.append("Material pre-assignment placebo effect")
    return _summary(point, ci, enough,
                    {"clusters_by_arm": {k: len(v) for k, v in arms.items()},
                     "window_and_adjacent_receipts_by_arm": counts},
                    {"assignment": "Randomized sailing clusters within exact prospective comparison blocks",
                     "exact_block_balance": {"/".join(k): n for k, n in blocks.items()},
                     "unsupported_exact_blocks": ["/".join(k) for k in unsupported],
                     "balance": {"/".join(k): v for k, v in data["E4_balance"].items()},
                     "scope": "Bars 16–18, Bars 18–20, Photo 18–20; disjoint",
                     "overlap": "Retail timing separate revenue center/window; spa port separate",
                     "placebo": "Bars 12–14 before assignment; pretrend not required for randomization",
                     "execution_cost_cents": sum(r["values"][8] for r in rows)}, failures)


def _e5(data, boot, policy):
    rows = data["E5"]
    def estimate(a):
        t, c = a[:7], a[7:]
        return {
            "booking_ratio": ratio(ratio(t[1], t[0]), ratio(c[1], c[0])),
            "net_uplift": ratio(ratio(t[2], t[0]), ratio(c[2], c[0])) - 1,
            "full_scope_uplift": ratio(ratio(t[2], t[0]), ratio(c[2], c[0])) - 1,
            "placebo_uplift": ratio(ratio(t[3], t[4]), ratio(c[3], c[4])) - 1,
            "incremental_margin_usd_per_eligible": (
                ratio(t[5] - t[6], t[0]) - ratio(c[5] - c[6], c[0])
            ) / 100,
        }
    point, ci = cluster_bootstrap(rows, estimate, label="E5", **boot)
    t, c = sum(r[0] for r in rows), sum(r[7] for r in rows)
    enough = len(rows) >= 12 and min(t, c) >= 400
    cap = dict(data["E5_capacity"])
    failures = []
    if enough and ci.get("placebo_uplift") is None:
        failures.append("Prior untreated sea-day placebo unavailable")
    if _material(point.get("placebo_uplift"), ci.get("placebo_uplift"),
                 policy["promotion_placebo_absolute_fraction"]):
        failures.append("Material untreated sea-day placebo effect")
    if cap.get("capacity_limited_days", 0):
        failures.append("Spa comparison includes capacity-limited or undocumented port days")
    return _summary(point, ci, enough,
                    {"sailings": len(rows), "treatment_eligible": t, "control_eligible": c},
                    {"capacity": cap, "assignment": "Guest randomized; sailing dependence clusters",
                     "placebo": "Most recent untreated sea day, same assigned guests",
                     "itt": "All assigned eligible guest-instances; not only exposed/redeemed"},
                    failures)


def _e6(data, boot):
    rows = data["E6"]
    def estimate(t, c):
        return {
            "last_sea_sales_ratio": ratio(ratio(t[0], t[1]), ratio(c[0], c[1])),
            "debark_sales_ratio": ratio(ratio(t[2], t[3]), ratio(c[2], c[3])),
            "combined_incremental_revenue_usd_per_cluster": (t[0] + t[2] - c[0] - c[2]) / 100,
        }
    point, ci = arm_bootstrap(rows, estimate, label="E6", **boot)
    arms = Counter(r["arm"] for r in rows)
    return _summary(point, ci, len(rows) >= 24 and min(
        arms["treatment"], arms["control"]
    ) >= 2, {"sailings_with_both_windows": len(rows), "clusters_by_arm": dict(arms)},
                    {"scope": "Last sea day plus debark morning; no debark PCD"})


def _segments(data):
    frame = pd.DataFrame(data["E7"])
    if frame.empty:
        return _summary({}, {}, False, {}), _summary({}, {}, False, {})
    segment_counts = data["E7_segments"]
    clusters = frame["sailing"].nunique()
    enough7 = clusters >= 12 and all(
        segment_counts[name, arm] >= 400
        for name in ("top_tier", "suite", "family") for arm in (0, 1)
    )
    season_counts = frame.groupby("high_season")["sailing"].nunique().to_dict()
    enough8 = min(season_counts.get(0, 0), season_counts.get(1, 0)) >= 12
    rhs = "top_tier + suite + family + high_season + C(ship) + C(itinerary) + occupancy"
    if frame["price_index"].nunique() > 1:
        rhs += " + price_index"
    offset = np.log(frame["exposure"])
    point, ci = _model(
        frame, "purchases ~ " + rhs,
        {"top_tier_ratio": "top_tier", "suite_ratio": "suite", "family_ratio": "family",
         "season_ratio": "high_season"}, offset=offset, poisson=True,
    )
    photo, photo_ci = _model(
        frame, "photo ~ " + rhs, {"family_photo_ratio": "family"}, offset=offset, poisson=True
    )
    keys = ("top_tier_ratio", "suite_ratio", "family_ratio")
    p7 = {k: point[k] for k in keys if k in point} | photo
    c7 = {k: ci[k] for k in keys if k in ci} | photo_ci
    p8 = {"season_ratio": point["season_ratio"]} if "season_ratio" in point else {}
    c8 = {"season_ratio": ci["season_ratio"]} if "season_ratio" in ci else {}
    diagnostics = {
        "estimand": "Adjusted baseline positive purchase frequency per eligible ordinary guest-day",
        "method": "Poisson log-link with exposure offset and sailing-cluster robust covariance",
        "formula": rhs, "price_index_constant": frame["price_index"].nunique() == 1,
        "zero_purchase_strata_retained": int((frame["purchases"] == 0).sum()),
        "ordinary_guest_day_exposure": int(frame["exposure"].sum()),
        "realized_all_scope_spend_usd": float(frame["net_cents"].sum() / 100),
    }
    e7 = _summary(p7, c7, enough7,
                  {"sailings": clusters, "segment_counts": {
                      f"{k[0]}={k[1]}": v for k, v in segment_counts.items()
                  }}, diagnostics, ["Adjusted model unsupported or singular"] if enough7 and not p7 else [])
    e8 = _summary(p8, c8, enough8, {"sailings_by_season": season_counts}, diagnostics,
                  ["Adjusted model unsupported or singular"] if enough8 and not p8 else [])
    return e7, e8


def _e9(data, boot, policy, config):
    frame = pd.DataFrame(data["E9"])
    cells = {}
    if not frame.empty:
        for (ship, post), rows in frame.groupby(["ship", "post"]):
            cells[f"{ship}/{post}"] = {"sailings": rows["sailing"].nunique(), "ratings": len(rows)}
    enough = all(cells.get(f"{ship}/{post}", {}).get("sailings", 0) >= 12
                 for ship in ("horizon", "dawn") for post in (0, 1)) and all(
        cells.get(f"horizon/{post}", {}).get("ratings", 0) >= 200 for post in (0, 1)
    )
    point, ci, diagnostics, failures = {}, {}, {}, []
    if enough:
        grouped = frame.groupby(
            ["sailing", "ship", "date", "horizon", "post", "month", "day_type"],
            as_index=False,
        )["rating"].agg(["mean", "count"]).reset_index()
        grouped = grouped.rename(columns={"mean": "rating", "count": "weight"})
        point, ci = _model(
            grouped, "rating ~ horizon * post + C(month) + C(day_type)",
            {"dining_csat_did": "horizon:post"}, weights=grouped["weight"],
        )
        onset = date.fromisoformat(config["effects"]["E9"]["start_date"])
        placebo_onset = (onset - timedelta(days=183)).isoformat()
        pre = grouped[grouped["post"] == 0].copy()
        pre["placebo"] = (pre["date"] >= placebo_onset).astype(int)
        pre["month_index"] = pre["date"].map(lambda x: int(x[:4]) * 12 + int(x[5:7]))
        pre["month_index"] -= pre["month_index"].min()
        placebo, placebo_ci = _model(
            pre, "rating ~ horizon * placebo + C(month) + C(day_type)",
            {"placebo_did": "horizon:placebo"}, weights=pre["weight"],
        )
        trend, trend_ci = _model(
            pre, "rating ~ horizon * month_index + C(month) + C(day_type)",
            {"pretrend": "horizon:month_index"}, weights=pre["weight"],
        )
        diagnostics.update(placebo=placebo, placebo_ci=placebo_ci,
                           pretrend=trend, pretrend_ci=trend_ci, placebo_onset=placebo_onset)
        if not placebo or not trend:
            failures.append("Required pre-onset placebo or pretrend unsupported")
        if _material(placebo.get("placebo_did"), placebo_ci.get("placebo_did"),
                     policy["dining_placebo_absolute_points"]):
            failures.append("Material pre-onset dining placebo")
        if _material(trend.get("pretrend"), trend_ci.get("pretrend"),
                     policy["dining_pretrend_absolute_points_per_month"]):
            failures.append("Material differential pretrend")
    bp, bc = cluster_bootstrap(
        data["E9_budget"], lambda a: {"revenue_budget_variance": ratio(a[0], a[1]) - 1},
        label="E9-budget", **boot,
    )
    point.update(bp)
    ci.update(bc)
    ops = pd.DataFrame(data["E9_operations"])
    mechanism = {}
    if not ops.empty:
        for (ship, post), rows in ops.groupby(["ship", "post"]):
            mechanism[f"{ship}/{post}"] = {
                "available_planned": ratio(rows["available"].sum(), rows["planned"].sum()),
                "mean_wait_minutes": float(rows["wait"].mean()),
                "fulfilled_requested": ratio(rows["fulfilled"].sum(), rows["requested"].sum()),
                "lost_requested": ratio(rows["lost"].sum(), rows["requested"].sum()),
            }
    before, after = mechanism.get("horizon/0"), mechanism.get("horizon/1")
    direction = bool(before and after and (
        after["available_planned"] < before["available_planned"]
        and after["mean_wait_minutes"] > before["mean_wait_minutes"]
        and after["fulfilled_requested"] < before["fulfilled_requested"]
        and after["lost_requested"] > before["lost_requested"]
    ))
    if enough and not direction and config["variant"] != "null_effect":
        failures.append("Operational deterioration mechanism not observed")
    if enough and len(data["E9_budget"]) < 12:
        failures.append("Insufficient independently allocated post-period budget clusters")
    diagnostics.update(
        operations=mechanism, mechanism_direction_observed=direction,
        budget_cents=sum(r[1] for r in data["E9_budget"]),
        post_dining_net_revenue_cents=sum(r[0] for r in data["E9_budget"]),
        method="Season/day-type adjusted dining CSAT DID; sailing-cluster covariance; "
               "independent planned-PCD exact-cent budget allocation",
    )
    return _summary(point, ci, enough, {"rating_cells": cells,
                    "budget_sailings": len(data["E9_budget"])}, diagnostics, failures)


def _satisfaction(data, boot):
    frame = pd.DataFrame(data["E10"])
    if frame.empty:
        return _summary({}, {}, False, {}), _summary({}, {}, False, {})
    clusters = frame["sailing"].nunique()
    rows10, rows11 = [], []
    for _, rows in frame.groupby("sailing"):
        x, y = rows["score"].to_numpy(), rows["spend"].to_numpy()
        rows10.append([len(x), x.sum(), y.sum(), x @ x, y @ y, x @ y])
        issues = rows[rows["issue"] == 1]["csat"]
        others = rows[rows["issue"] == 0]["csat"]
        rows11.append([issues.sum(), len(issues), others.sum(), len(others)])
    def pearson(a):
        n, sx, sy, xx, yy, xy = a
        numerator = n * xy - sx * sy
        denominator = math.sqrt(max(0, n * xx - sx * sx) * max(0, n * yy - sy * sy))
        return {"pearson": ratio(numerator, denominator)}
    p10, c10 = cluster_bootstrap(rows10, pearson, label="E10", **boot)
    p11, c11 = cluster_bootstrap(
        rows11, lambda a: {"issue_csat_difference": ratio(a[0], a[1]) - ratio(a[2], a[3])},
        label="E11", **boot,
    )
    n_issue, n_other = int(frame["issue"].sum()), int((frame["issue"] == 0).sum())
    d10 = {
        "response_coverage": dict(data["population"]),
        "coverage_by_cabin": {"/".join(k): v for k, v in data["E10_coverage"].items()},
        "score_distribution": frame["score"].value_counts().sort_index().to_dict(),
        "spend_median_usd": float(frame["spend"].median()),
        "spend_skew": float(frame["spend"].skew()),
        "interpretation": "Individual recommendation score; association, not NPS or causation",
    }
    d11 = {"severity_counts": dict(data["E11_severity"]),
           "multiple_issue_responses": int((frame["issue_count"] > 1).sum()),
           "response_coverage": dict(data["population"]),
           "interpretation": "Issue-associated difference, not causal"}
    enough10 = len(frame) >= 400 and clusters >= 12
    enough11 = min(n_issue, n_other) >= 200 and clusters >= 12
    if enough10:
        d10["spearman"] = float(stats.spearmanr(frame["score"], frame["spend"]).statistic)
        adj, adj_ci = _model(
            frame, "score ~ spend + C(tier) + C(cabin) + family + C(ship) + C(itinerary)",
            {"score_per_usd": "spend"},
        )
        d10.update(adjusted=adj, adjusted_ci=adj_ci)
    if enough11:
        adj, adj_ci = _model(
            frame, "csat ~ issue + C(tier) + C(cabin) + family + C(ship) + C(itinerary)",
            {"adjusted_issue_difference": "issue"},
        )
        d11.update(adjusted=adj, adjusted_ci=adj_ci)
    return (
        _summary(p10, c10, enough10, {"responses": len(frame), "sailings": clusters}, d10,
                 ["Adjusted sensitivity unsupported"] if enough10 and not d10.get("adjusted") else []),
        _summary(p11, c11, enough11, {"issue": n_issue, "no_issue": n_other,
                 "sailings": clusters}, d11,
                 ["Adjusted sensitivity unsupported"] if enough11 and not d11.get("adjusted") else []),
    )


def _classify(result, bounds, *, applicable=True, observed_only=False, extra=None):
    if not applicable:
        result["status"] = "not_applicable"
        return
    if not result["minimum_sample_met"]:
        result["status"] = "underpowered"
        return
    if observed_only:
        result["status"] = "observed_only"
        return
    failures = list(result["diagnostic_failures"])
    for metric, (lo, hi) in bounds.items():
        value = result["estimates"].get(metric)
        interval = result["confidence_intervals_95"].get(metric)
        if value is None or not lo <= value <= hi:
            failures.append(f"{metric}: outside preregistered [{lo}, {hi}] or undefined")
        if interval is None:
            failures.append(f"{metric}: uncertainty unavailable")
    if extra:
        failures.extend(extra)
    result["acceptance_bounds"] = bounds
    result["acceptance_failures"] = failures
    result["status"] = "failed" if failures else "passed"


def validate_effects(config, foundation, commercial, *, preregistered_bounds=None):
    """Validate one seed; never treat an absent effect or missing samples as passing.

    Private/alternate configurations must supply their independently frozen
    parameter-relative bounds. Public default bands are never silently retuned.
    """
    truth = read_truth()
    data = observed(config, foundation, commercial)
    boot = {"replicates": truth["bootstrap"]["replicates"], "seed": truth["bootstrap"]["seed"]}
    policy = truth["diagnostic_policy"]
    e7, e8 = _segments(data)
    e10, e11 = _satisfaction(data, boot)
    results = {
        "E1": _e1(data, boot), "E2": _e2(data, boot), "E3": _e3(data, boot),
        "E4": _e4(data, boot, policy), "E5": _e5(data, boot, policy),
        "E6": _e6(data, boot), "E7": e7, "E8": e8,
        "E9": _e9(data, boot, policy, config), "E10": e10, "E11": e11,
    }
    null = config["variant"] == "null_effect"
    controlled = config["scenario"] == "controlled"
    for effect, result in results.items():
        custom = dict(config["effects"][effect]) != truth["standard_effect_parameters"][effect]
        if effect == "E4" and config["variant"] == "unprofitable_promotion":
            a, b = dict(config["effects"][effect]), dict(truth["standard_effect_parameters"][effect])
            a.pop("execution_cost_cents", None)
            b.pop("execution_cost_cents", None)
            custom = a != b
        supplied = (preregistered_bounds or {}).get(effect)
        bounds = supplied or truth["bounds"][effect]
        only_observed = not controlled or (custom and supplied is None)
        extra = []
        if null:
            if effect in ("E4", "E5"):
                bounds = {"full_scope_uplift": truth["null_promotion"]["full_scope_uplift"]}
                interval = result["confidence_intervals_95"].get("full_scope_uplift")
                result["diagnostics"]["positive_ci_excludes_zero"] = bool(interval and interval[0] > 0)
            elif effect not in ("E2", "E3"):
                only_observed = True
        if effect == "E4" and config["variant"] == "unprofitable_promotion":
            margin = result["estimates"].get("incremental_margin_usd_per_cluster")
            if margin is None or margin >= 0:
                extra.append("Full-scope incremental margin must be negative after cost")
            if result["confidence_intervals_95"].get("incremental_margin_usd_per_cluster") is None:
                extra.append("Incremental margin uncertainty unavailable")
        applicable = not (
            effect == "E9" and (
                not any(s["id"] == "horizon" for s in config["ships"])
                or config["reporting_end"] < config["effects"]["E9"]["start_date"]
            )
        )
        _classify(result, bounds, applicable=applicable, observed_only=only_observed, extra=extra)
    evidence = getattr(commercial, "quality_evidence", {})
    return {
        "seed": config["seed"], "scale": config["scale"], "scenario": config["scenario"],
        "variant": config["variant"], "effects": results,
        "quality_audit": {
            "known_defect_reconstruction_only": True,
            "invalid_financial_fixture_cases": evidence.get("Q12", {}).get("achieved", 0),
        },
        "status": "passed" if all(r["status"] == "passed" for r in results.values())
                  and not evidence.get("Q12", {}).get("achieved", 0) else "not_certified",
    }


def summarize_runs(runs):
    """Independent-seed gate, including the approved null-effect joint condition."""
    truth = read_truth()
    seeds = [r["seed"] for r in runs]
    seed_complete = sorted(seeds) == sorted(truth["seed_set"])
    comparable_runs = len({(r["scale"], r["scenario"], r["variant"]) for r in runs}) == 1
    null = bool(runs) and all(r["variant"] == "null_effect" for r in runs)
    if null:
        required = ("E2", "E3", "E4", "E5")
        positives = {
            e: sum(r["effects"][e]["diagnostics"].get("positive_ci_excludes_zero", False)
                   for r in runs) for e in ("E4", "E5")
        }
        positive_ok = all(
            v <= truth["null_promotion"]["maximum_positive_exclusions_across_three_seeds"]
            for v in positives.values()
        )
    else:
        required, positives, positive_ok = IDS, {}, True
    passed = seed_complete and comparable_runs and positive_ok and all(
        all(r["effects"][e]["status"] == "passed" for e in required)
        and not r["quality_audit"]["invalid_financial_fixture_cases"] for r in runs
    )
    return {"seed_set_complete": seed_complete, "comparable_runs": comparable_runs,
            "required_effects": list(required),
            "null_positive_exclusions": positives, "status": "passed" if passed else "not_certified",
            "runs": runs}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--seed", type=int, action="append", help="Repeat for individual seed runs")
    parser.add_argument("--bounds", type=Path, help="Independent, preregistered alternate bounds JSON")
    args = parser.parse_args(argv)
    from generator.modules.commercial import generate_commercial
    from generator.modules.foundation import generate_foundation
    from generator.validation.scenario import validate_scenario

    raw = json.loads(args.scenario.read_text(encoding="utf-8"))
    bounds = json.loads(args.bounds.read_text(encoding="utf-8")) if args.bounds else None
    runs = []
    for seed in args.seed or read_truth()["seed_set"]:
        config = validate_scenario({**raw, "seed": seed})
        foundation = generate_foundation(config)
        commercial = generate_commercial(config, foundation)
        try:
            runs.append(validate_effects(config, foundation, commercial, preregistered_bounds=bounds))
        finally:
            commercial.close()
    result = summarize_runs(runs)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8"
    )
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
