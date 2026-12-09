# Marketing effectiveness and revenue forecast

Synthetic data; fictional company. The two notebooks use the shared
analysis.common read-only context and certified marts. No source generator
parameters or truth tables are used.

## Marketing

Funnel grain is ship / promotion / campaign / campaign channel / arm.
Eligible guest-instance-sailing opportunities include unexposed members and
nonconverters; unique guests are not additive. Rates are ratios (not percent
points). Conversion among reached has its own exposed denominator. Treatment
and control are not combined. No causal claim is made from funnel differences.

Evaluation grain is ship / promotion / campaign / component type. Full-scope
rows repeat the components at a separate reporting level; select either
full_scope or component rows, never both. Point amounts reconcile exactly in
USD cents to the certified treated-unit fact; negative adjacent and affected
venue contrasts are losses. Discounts, recognized COGS and variable costs are
already in observed/counterfactual margin. Posted execution cost is checked
against allocated cost and subtracted exactly once. ROI is incremental margin
after cost / execution cost, null for zero cost. Unsupported treatment instances
invalidate the whole selected scope; control-only instances are retained in the
inventory. Do not aggregate supported ship rows into a fleet estimate when
another relevant ship is unsupported.

The randomized strata reproduce warehouse matching, including instance scope
for guest randomization. A conservative ship-scope sailing cluster is used
for dependence, including repeated venue-time opportunities. Minimum eight
sailings per arm, at least two observations per arm in each contributing stratum;
these are analytical support choices, not warehouse rules. Cluster influence
scores center each arm within stratum and weight shared controls by the ratio
of treated to control observations. Scores are summed before squaring to
preserve covariance across components. t intervals use cluster degrees of
freedom; point estimates retain the warehouse's cent rounding. They are
approximate, not design-based exact intervals. Repeated guest dependence across
sailings, overlapping campaigns and interference remain limitations.
Eligible-size SMD is a limited balance diagnostic, not full confounding
assessment. Pre-period placebo and overlap diagnostics still require
implementation and native review. Nonrandomized comparisons remain unsupported.

## Forecast

Ship-month service-date net revenue is independently aggregated from recognized
events. Training vintages use the later of posting and event date; actual
release-restated outcomes are scoring targets only. The currently published
fact is not a complete historical snapshot archive: later source corrections
or void removal can still cause retrospective revisions. This limitation must
be assessed before describing the backtest as fully point-in-time. PCD/APCD are
independently aggregated, with first/last incomplete fleet months excluded.
No zero-PCD or missing month is imputed. Short datasets export an unsupported
status instead of inventing history. Fixed seasonal-naive and naive comparators
use rolling origins beginning at 24 months, ending before a three-month
reserved holdout. Model choice is prespecified seasonal-naive. PCD scenario is
prior-year actual same-month PCD known at the origin, not a planned sailing.
MAE/RMSE/bias USD, WAPE/MAPE ratios, MASE relative to origin-specific seasonal
revenue scale. Bands are empirical 95th-percentile absolute validation errors
with at least five observations at the same horizon, calibrated before
holdout; coverage is not guaranteed. No summing ship bounds. Only ship/month
filter scope is supported for the outlook.

## Outputs

Common writer provides run/build provenance and local output path.
Promotion: promotion_campaign_funnel, promotion_evaluation (window,
adjacent, affected venue, full scope and ROI), promotion_diagnostics,
promotion_instance_support. Forecast: forecast_history, forecast_backtesting,
forecast_errors, forecast_next_quarter. Unsupported estimates are blank,
not zero. Forecast estimates are statistical floats; financial promotion
points are Decimal cents. No generated result is committed.

## Native execution

From the integrated repository root, configure the three shared environment
variables using the accepted warehouse receipt as documented by Agent 4.1.
Use the existing pinned environment, no regeneration or warehouse rebuild.

    uv run --frozen ruff check analysis/marketing_forecast tests/analysis/marketing_forecast
    uv run --frozen python -m pytest tests/analysis/marketing_forecast -q
    uv run --frozen jupyter lab

Open notebooks 02 and 04, restart their kernels and run all cells individually.
Inspect support statuses, reconciliation and forecast diagnostics before
interpreting findings. A small warehouse cannot certify 24-month forecasting.
