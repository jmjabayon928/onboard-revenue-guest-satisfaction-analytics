# Marketing effectiveness and revenue forecast

Synthetic data; fictional company. The two notebooks use the shared
analysis.common read-only context and certified marts. No source generator
parameters or truth tables are used.

## Marketing

Funnel grain is ship / promotion / campaign / campaign channel / arm.
Eligible guest-instance-sailing opportunities include unexposed members and
nonconverters; unique guests and unique reached guests are not additive. Rates are ratios (not percent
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
for dependence, including repeated venue-time opportunities. Minimum 24 independent sailings per arm for cluster assignment; guest assignment
requires at least 400 distinct stable guests and 12 sailings per arm. These are
conservative applications of the approved E4/E5 independent-cluster minima.
At least two controls per contributing stratum are required. Weighted fixed-
stratum influence scores use a pooled component-specific contrast and weight
shared controls by treated/control counts. Only controls in contributing treated strata count toward support; each component must independently meet support before a full-scope estimate is reported. Scores are summed at sailing before
2,000 fixed-seed (7301) cluster-score bootstrap resamples. For guest designs, a separate stable-guest cluster distribution is added without subtracting intersection variance, a conservative two-way approximation. Bounds are approximate;
point estimates retain warehouse cent rounding. Fleet and ship scope are
computed separately; fleet rows must never be summed with ship rows. Other cross-sailing dependence, overlapping campaigns and interference remain limitations.
Eligible-size SMD is a limited balance diagnostic, not full confounding
assessment. Prior eligible-day all-venue spend is a negative-control outcome
only when the day ended before assignment and coverage is complete; exact
venue-time placebo and preregistered E4 receipt/E5 booking minimum checks remain
blocked by the published assignment view's field coverage. Overlap counts
assigned opportunities with concurrent other treatment windows; they flag
interference but do not identify interaction effects. Independent observed
bar, spa, retail and capacity context is not an assignment-based estimate.
Nonrandomized comparisons remain unsupported. Failed or unavailable placebo
requires a qualified interpretation; evaluation exports flag any detected nonzero
placebo for the promotion/campaign and keep the exact-window causal gate pending.
No controlled effect-recovery gate is claimed.

## Forecast

Ship-month service-date net revenue is independently aggregated from recognized
events. Training vintages use the later of posting and event date; actual
release-restated outcomes are scoring targets only. The currently published
fact is not a complete historical snapshot archive: later source corrections
or void removal can still cause retrospective revisions. The vintage-risk output identifies release posting differences. A governed
historical recognition snapshot or sufficient outcome/void event authority is
required before accepting the strict point-in-time gate; current backtest
results are explicitly retrospective. PCD/APCD are
independently aggregated, with first/last incomplete fleet months excluded.
No zero-PCD or missing month is imputed. Short datasets export three blank
monthly estimates when an origin is available, or a no-complete-month status
without a fabricated month. Historical revenue and actual scoring targets
preserve exact database decimals; model estimates are floating-point statistics. Fixed seasonal-naive and naive comparators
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
promotion_instance_support, promotion_placebo, promotion_overlap,
promotion_commercial_context, promotion_spa_capacity. Forecast: forecast_history,
forecast_backtesting, forecast_errors, forecast_next_quarter, forecast_vintage_risk. Monthly exports also
carry an ISO month-start field; future dates may not exist in the historic date
dimension, so BI must use a governed month axis. Unsupported estimates are blank,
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
