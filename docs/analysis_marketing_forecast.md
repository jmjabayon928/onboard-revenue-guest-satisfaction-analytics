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
assessment. The bounded measurement mart adds E4 paid sale lines, distinct
receipts and units in the two prescribed half-open local windows, and the
untreated same-venue noon placebo; E5 adds positive paid delivered booking
sale lines, eligible denominator, capacity and discount evidence, and the
most recent prior eligible untreated sea-day same-venue Spa placebo per
assigned guest. Unknown service time invalidates hourly attribution, and a
missing untreated sea-day invalidates that member's placebo coverage.
Both placebo periods must finish no later than each member's recorded assignment
instant and avoid known treatment windows and displacement components. The
mart records explicit preassignment and untreated completeness flags; a failed
or unproven condition suppresses the entire unit's placebo amounts.
For E4, both arms must have 200 observed receipts in each window and the
matched control baseline scaled to treated units must also have 200.
E5 standardizes control outcomes to treated eligible guest counts within
stratum. Capacity evidence requires full window coverage and positive
available capacity with no unfulfilled requests. Discount verification
requires the declared 20% rate and positive paid promotion-redemption sale lines at that
rate; undiscounted eligible purchases remain in ITT. The linearized
whole-cluster bootstrap is approximate; the two-window net-revenue
contrast rounds control means to cents per treated unit before summing.
It excludes affected-venue displacement (retained separately in the
existing full-scope evaluation). No execution cost is deducted again.
A nonzero placebo flags causal interpretation; missing support remains blank.
Controlled effect-recovery gates require native execution.

### Coverage remediation

The full-population treatment support gate is unchanged. Instance-support
exports now distinguish recorded missing control evidence, recorded control
minima below two, and other unresolved failures. Published minima are not
component-level reasons (SQL MIN ignores NULL); exact failed component
classification still requires the owner's aggregate comparison diagnostic.
Ship/fleet support counts repeat across components and outcomes; never sum them.

E5 capacity counts use distinct matched instances and distinguish adequate,
constrained and missing evidence, including mixed failures. No constrained
assignments are removed from the treatment window. Unused booking capacity
does not demonstrate absence of unmet demand.

E5 placebo has two explicit estimand_scope values. full_assignment_population
is a coverage diagnostic, not an estimate; eligible_preperiod_population
is a restricted preperiod contrast. The read-only compact instance query
independently checks complete prior itinerary dates, the port-day promotion
date, an earlier eligible sea day and its end before the earliest recorded
assignment. Only proven absence of an earlier sea day is a structural
exclusion. Unknown/ineligible itinerary, missing assignment or unverified
timing remains in the required population and blocks inference. Existing
warehouse member eligibility, same active venue and untreated/preassignment
completeness flags are still mandatory; they are not exclusion criteria.
The published mart does not expose exact per-member candidate-day or venue
identity for failed rows, so unverified cases are conservatively rejected.
The complete original eligible treatment-window denominator is unchanged.
The preperiod query returns one row per instance, not a new guest population.
A narrow unit identity audit detects missing window/placebo partners.

Measurement and placebo exports include estimand_scope in their unique grain.
Use explicit scope_level and estimand_scope filters; do not sum the coverage
diagnostic and restricted contrast or combine ship and fleet results.
Full placebo coverage counts repeat on the eligible contrast and its outcomes.
The nine export names are unchanged. The original E4/E5 confirmatory targets,
financial arithmetic, receipt gates and 2,000 seeded cluster draws are unchanged.

Full-scale measurement builds match recognized timed events to the small
component inventory before the indexed (instance, guest) membership lookup.
Whole-day Spa attribution remains a separate exact service-date path.
Population summaries and matched event contributions are unioned and grouped
by the complete instance/unit/component identity rather than joined as two
large aggregates. This preserves distinct receipts across all unit members
and keeps incomplete unit amounts null. The explicit timed-event
materialization boundary limits the impact of underestimated member
cardinalities on financial matching; no global planner or memory setting is
changed. Verify the resulting full-scale runtime and plan on the owned
native warehouse; source-level equivalence is not performance certification.

## Full-scale Notebook 02 processing

The funnel is aggregated at its published reporting grain in one read-only
SQL query, retaining exact distinct opportunity, unit and guest counts and a
duplicate-opportunity rejection check. Certified financial point components
are summed in SQL at instance/component-type grain after the original
unit-cent rounding and execution-cost allocation; the original component row
count is retained. Observations and E4/E5 measurements are read with only the
required columns, by ship and promotion/campaign instance inventory.
Categorical identities and nullable integer/boolean evidence are compacted
immediately; repeated low-cardinality monetary and fractional quantity values
are dictionary-encoded as exact decimals, never converted to approximate
floats for point calculations.
Only one promotion/campaign's compact population is retained at a time;
ordinary evaluation frames are released before measurement retrieval.
Fleet scopes combine stable guest identities across ships, not ship intervals.

Matching uses integer codes for the unchanged full stratum identity and is
performed once per promotion/campaign population before scope slicing.
Stratum summaries and residual vectors replace retained stratum DataFrames and
per-row score tuples. Exact point totals preserve the original stratum-specific
denominators and cent-rounding rule. Sailing and repeated-guest scores are
summed before resampling, with full-scope covariance and the separate guest
term retained. Receipt-baseline eligibility requires only its exact point
counterfactual, not an unused bootstrap. Component gates are reused across
outcomes. The 2,000-replicate seed-7301 bootstrap limits draw batches to roughly
one million cells (or one complete cluster draw if larger). For large
populations with many exactly equal centered cluster scores, an exact
multinomial over score multiplicities has the same empirical whole-cluster
sampling law; the particular fixed-seed draws can differ from the old
individual-score implementation. Small samples retain the original draw
algorithm. No cluster or observation is dropped. Floating residual and interval
arithmetic may differ at machine precision. This is a source optimization, not
a measured native full-scale runtime or peak-memory guarantee.
The random draw tile is limited to 1,000,000 cells even if a single
replicate exceeds that width. Oversized individual draws are consumed in
seeded stream order; only floating-point summation order can change. The
E4 two-window gate reuses the individual window receipt-support checks
without additional bootstrap execution.

## Forecast

Ship-month service-date net revenue is reconstructed from compact monthly
recognition changes. A completed delivered original activates at the latest
of event, posting, service date and recorded outcome date. Linked refunds and
adjustments activate no earlier than the original and their own event/posting
date. A completed void cancels a prior activation on its availability date;
a void known before recognition contributes no recognized amount. Independent
standalone delivered adjustments retain the existing posting authority.
The final available vintage must reconcile exactly by ship and service month
to the accepted transaction fact; the notebook fails on a nonzero difference.
This is a recorded-event reconstruction, not an archived historical snapshot.
Unrecorded historical source revisions cannot be reconstructed. PCD/APCD are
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
promotion_instance_support, promotion_measurement, promotion_placebo, promotion_overlap,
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

## Bounded supporting-mart certification

The two marts are explicitly allowlisted for the read-only BI role; there are
no additional fact tables or grants on private schemas. Both notebooks require
an accepted build containing these marts. Run the focused dbt unit and data
tests on the authorized disposable target using the existing local build
procedure, then obtain a new accepted warehouse receipt. No existing build
receipt establishes that these two new objects have been certified.

Focused dbt fixtures: `vintage_late_void_prepaid_refund_and_posting` and
`measurement_boundaries_zero_population_and_spa_placebo`. Singular data tests
`financial_recognition_vintage_reconciliation` and
`promotion_measurement_reconciliation` verify the published grains against
existing facts/observations. No native dbt execution is claimed.
