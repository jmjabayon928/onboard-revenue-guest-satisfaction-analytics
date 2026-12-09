"""Monthly service-date yield forecasting with historical event vintages."""
import numpy as np
import pandas as pd

MODELS = ("seasonal_naive", "naive")
HORIZON = 3
MIN_HISTORY = 24


def metrics(actual, predicted, scale):
    actual, predicted = np.asarray(actual, float), np.asarray(predicted, float)
    if not len(actual):
        return dict.fromkeys(("mae", "rmse", "wape", "mase", "bias", "mape"))
    error = predicted - actual
    mae = np.abs(error).mean()
    return {
        "mae": mae,
        "rmse": np.sqrt(np.mean(error ** 2)),
        "wape": np.abs(error).sum() / np.abs(actual).sum() if np.abs(actual).sum() else None,
        "mase": mae / scale if scale > 0 else None,
        "bias": error.mean(),
        "mape": np.mean(np.abs(error / actual)) if (actual > 0).all() else None,
    }


def vintage(events, index, origin, *, exact=False):
    """Filter release-recognized events by availability month; not an as-of snapshot."""
    known = events[events.available_month <= origin]
    totals = known.groupby("month").net_revenue.sum().reindex(index, fill_value=0)
    return totals if exact else totals.astype(float)


def predict(train, horizon, model):
    if len(train) < MIN_HISTORY or not np.isfinite(train).all():
        raise ValueError("Insufficient contiguous yield history")
    if model == "seasonal_naive":
        return np.asarray(train.iloc[-12:-12 + horizon], float)
    if model == "naive":
        return np.repeat(float(train.iloc[-1]), horizon)
    raise ValueError("Unknown model")


def scenario_pcd(history, months):
    """Last observed same-calendar-month PCD; never consume realized future PCD."""
    return history.reindex(months - 12).to_numpy(float)


def forecast_ship(days, events):
    """Return history, backtest, metrics and outlook for one ship.

    Last three complete months are reserved for a single fixed-origin holdout.
    Revenue outcomes are scored as of release; training uses only event/posting
    vintages available at each origin. Models are not tuned on holdout outcomes.
    """
    days = days.copy()
    events = events.copy()
    days["month"] = pd.PeriodIndex(days.month, freq="M")
    events["month"] = pd.PeriodIndex(events.month, freq="M")
    events["available_month"] = pd.PeriodIndex(events.available_month, freq="M")
    days = days.sort_values("month").set_index("month")
    if days.index.has_duplicates:
        raise ValueError("Duplicate ship month")
    if days.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.DataFrame()
    index = pd.period_range(days.index.min(), days.index.max(), freq="M")
    days = days.reindex(index)
    days["pcd"] = pd.to_numeric(days.pcd)
    days["apcd"] = pd.to_numeric(days.apcd)
    actual = vintage(events, index, events.available_month.max(), exact=True)
    history = days.assign(net_revenue=actual, revenue_per_pcd=actual.astype(float) / days.pcd.replace(0, np.nan),
                          occupancy=days.pcd / days.apcd.replace(0, np.nan))
    history.index.name = "month"
    history = history.reset_index()
    history["month"] = history.month.astype(str)
    if len(index) < MIN_HISTORY + HORIZON or not days.pcd.gt(0).all():
        return history, pd.DataFrame(), pd.DataFrame(), pd.DataFrame(
            [{"status": "insufficient_complete_months_or_pcd", "training_months": len(index)}]
        )
    holdout_origin = len(index) - HORIZON - 1
    rows = []
    for pos in range(MIN_HISTORY - 1, holdout_origin + 1):
        origin = index[pos]
        target = index[pos + 1:pos + 1 + HORIZON]
        # No validation target may overlap the reserved holdout.
        if pos != holdout_origin and target[-1] > index[holdout_origin]:
            continue
        train_index = index[:pos + 1]
        train_revenue = vintage(events, train_index, origin)
        pcd = days.pcd.iloc[:pos + 1]
        train = train_revenue / pcd
        expected = scenario_pcd(pcd, target)
        scale = np.abs(train_revenue.diff(12)).dropna().mean()
        for model in MODELS:
            yields = predict(train, len(target), model)
            for h, month in enumerate(target):
                estimate = yields[h] * expected[h]
                rows.append(dict(
                    model=model, origin=str(origin), month=str(month), horizon=h + 1,
                    split="holdout" if pos == holdout_origin else "validation",
                    vintage_status="retrospective_recognition_not_certified_as_of",
                    status="retrospective_not_certified_as_of",
                    training_months=len(train), forecast_yield=yields[h],
                    expected_pcd=expected[h], actual_pcd=days.loc[month, "pcd"],
                    forecast_revenue=estimate, actual_revenue=actual.loc[month],
                    mase_scale=scale,
                    scaled_error=abs(estimate - float(actual.loc[month])) / scale if scale > 0 else None,
                ))
    backtest = pd.DataFrame(rows)
    summaries = []
    for (model, split), group in backtest.groupby(["model", "split"]):
        scores = metrics(group.actual_revenue, group.forecast_revenue, 0)
        scores["mase"] = (
            group.scaled_error.mean() if group.scaled_error.notna().all() else None
        )
        summaries.append(dict(model=model, split=split, n=len(group),
                              status="retrospective_not_certified_as_of", **scores))

    # Seasonal-naive is prespecified, not chosen after observing holdout performance.
    # Calibrate on pre-holdout rolling predictions only, using outcomes available at
    # the holdout origin (not subsequent revisions or the holdout observations).
    train = vintage(events, index, index[-1]) / days.pcd
    future = pd.period_range(index[-1] + 1, periods=HORIZON, freq="M")
    expected = scenario_pcd(days.pcd, future)
    yields = predict(train, HORIZON, "seasonal_naive")
    calibration = vintage(events, index, index[holdout_origin])
    outlook = []
    for h, month in enumerate(future, 1):
        estimate = yields[h - 1] * expected[h - 1]
        subset = backtest[
            backtest.split.eq("validation") & backtest.model.eq("seasonal_naive")
            & backtest.horizon.eq(h)
        ]
        errors = [
            abs(r.forecast_revenue - calibration.loc[pd.Period(r.month, freq="M")])
            for r in subset.itertuples()
        ]
        width = float(np.quantile(errors, 0.95, method="higher")) if len(errors) >= 5 else None
        outlook.append(dict(
            month=str(month), origin=str(index[-1]), horizon=h, model="seasonal_naive",
            forecast_yield=yields[h - 1], expected_pcd=expected[h - 1],
            forecast_revenue=estimate, lower=estimate - width if width is not None else None,
            upper=estimate + width if width is not None else None,
            uncertainty="empirical_95pct_absolute_error_band_not_calibrated_coverage",
            vintage_status="retrospective_recognition_not_certified_as_of",
            calibration_n=len(errors), training_months=len(index),
            pcd_method="prior_year_actual_same_month_scenario",
            status="scenario" if width is not None else "scenario_interval_insufficient",
        ))
    return history, backtest, pd.DataFrame(summaries), pd.DataFrame(outlook)
