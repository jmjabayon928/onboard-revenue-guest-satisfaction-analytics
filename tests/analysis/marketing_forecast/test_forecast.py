import numpy as np
import pandas as pd
import pytest

from analysis.marketing_forecast.forecast import forecast_ship, metrics, scenario_pcd, vintage


def fixture():
    months = pd.period_range("2023-01", periods=36, freq="M")
    days = pd.DataFrame({"month": months, "pcd": 100, "apcd": 110})
    events = pd.DataFrame({
        "month": months, "available_month": months,
        "net_revenue": np.tile(np.arange(1, 13) * 100, 3),
    })
    return days, events


def test_metrics():
    result = metrics([10, 20], [12, 16], 2)
    assert result["mae"] == 3
    assert result["rmse"] == pytest.approx(np.sqrt(10))
    assert result["wape"] == pytest.approx(0.2)
    assert result["mase"] == 1.5
    assert result["bias"] == -1
    assert metrics([0], [1], 0)["mape"] is None
    assert metrics([0], [1], 0)["wape"] is None


def test_late_events_excluded_at_origin():
    _, events = fixture()
    late = pd.DataFrame({
        "month": [pd.Period("2023-01", freq="M")],
        "available_month": [pd.Period("2025-12", freq="M")],
        "net_revenue": [-50],
    })
    events = pd.concat([events, late])
    index = pd.period_range("2023-01", periods=24, freq="M")
    assert vintage(events, index, index[-1]).iloc[0] == 100


def test_holdout_and_no_future_pcd():
    days, events = fixture()
    _, backtest, _, future = forecast_ship(days, events)
    validation = backtest[backtest.split.eq("validation")]
    holdout = backtest[backtest.split.eq("holdout")]
    assert validation.month.max() < holdout.month.min()
    assert validation.training_months.min() == 24
    assert holdout.origin.nunique() == 1
    assert len(holdout) == 6
    assert future.month.tolist() == ["2026-01", "2026-02", "2026-03"]
    assert future.expected_pcd.tolist() == [100, 100, 100]
    assert future.forecast_revenue.tolist() == [100, 200, 300]


def test_future_actuals_cannot_change_earlier_predictions():
    days, events = fixture()
    _, before, _, _ = forecast_ship(days, events)
    days.loc[35, "pcd"] = 500
    events.loc[35, "net_revenue"] = 50000
    _, after, _, _ = forecast_ship(days, events)
    assert before.forecast_revenue.tolist() == after.forecast_revenue.tolist()


def test_missing_pcd_and_short_history():
    days, events = fixture()
    days.loc[5, "pcd"] = 0
    _, _, _, outlook = forecast_ship(days, events)
    assert outlook.status.iloc[0] == "insufficient_complete_months_or_pcd"
    index = pd.period_range("2025-01", periods=2, freq="M")
    history = pd.Series([10, 20], index=index)
    assert np.isnan(scenario_pcd(history, index)).all()


def test_unsupported_month_grain_and_zero_pcd_no_infinity():
    days, events = fixture()
    days.loc[0, "pcd"] = 0
    history, backtest, errors, forecast = forecast_ship(days, events)
    assert pd.isna(history.revenue_per_pcd.iloc[0])
    assert backtest.empty and "forecast_revenue" in backtest
    assert errors.empty and "mae" in errors
    assert forecast.month.tolist() == ["2026-01", "2026-02", "2026-03"]
    assert forecast.forecast_revenue.isna().all()
    _, _, _, empty = forecast_ship(days.iloc[:0], events.iloc[:0])
    assert empty.status.iloc[0] == "no_complete_months"
    assert pd.isna(empty.month.iloc[0])


def test_exact_revenue_preserved_with_object_dtype():
    from decimal import Decimal

    days, events = fixture()
    events["net_revenue"] = events.net_revenue.map(lambda n: Decimal(int(n)) + Decimal("0.01"))
    history, backtest, _, _ = forecast_ship(days.astype(object), events.astype(object))
    assert history.net_revenue.iloc[0] == Decimal("100.01")
    assert isinstance(backtest.actual_revenue.iloc[0], Decimal)


def test_recognition_change_vintage_late_void_and_refund():
    from decimal import Decimal

    index = pd.period_range("2025-01", periods=3, freq="M")
    changes = pd.DataFrame({
        "month": [index[0], index[0], index[0], index[0]],
        "available_month": [index[0], index[1], index[1], index[2]],
        "net_revenue": list(map(Decimal, ["10.01", "-10.01", "20.05", "-3.02"])),
    })
    assert vintage(changes, index, index[0], exact=True).iloc[0] == Decimal("10.01")
    assert vintage(changes, index, index[1], exact=True).iloc[0] == Decimal("20.05")
    assert vintage(changes, index, index[2], exact=True).iloc[0] == Decimal("17.03")


def test_later_void_does_not_change_prior_origin_prediction():
    days, events = fixture()
    _, before, _, _ = forecast_ship(days, events)
    change = pd.DataFrame({"month": [days.month.iloc[12]],
                           "available_month": [days.month.iloc[-1]], "net_revenue": [-100]})
    _, after, _, _ = forecast_ship(days, pd.concat([events, change]))
    assert before.forecast_revenue.tolist() == after.forecast_revenue.tolist()
