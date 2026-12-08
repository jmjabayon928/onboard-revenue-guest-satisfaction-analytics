# Preregistered commercial generator effect validation

The public truth file is `generator/config/answer_key.yaml`, a JSON-compatible
YAML document containing the approved Phase 1 effect specifications, public
standard parameters, numeric recovery bands, independent seeds 42, 104729 and
130363, and the 2,000-replicate sailing-cluster bootstrap (inference seed 7301).
The simulator never reads the answer key. Only the generator/audit validation
entry point may compare observed statistics to truth. Future analytical notebooks,
warehouse models and BI measures must not read it.

Run from the repository root, after both Phase 2 workstreams are integrated:

```powershell
uv run python -m generator.validation.effects --scenario config/scenarios/full-controlled.json --output artifacts/effects-standard.json
```

Use a validated full-scale controlled scenario file (the example above is an
illustrative filename; create it locally with scale full, scenario controlled,
variant standard). The default command runs all three approved seeds.
Use separate controlled null-effect and unprofitable-promotion scenario files
with the same scale. An optional `--seed` supports focused diagnosis; an
incomplete seed set exits nonzero and is not certified. `--bounds` accepts
independently preregistered parameter-relative bounds for alternate configurations;
public standard bands are never silently retuned. No private auditor settings
belong in the repository.

## Observed populations and methods

- E1: net spa revenue per eligible guest-day, matched within sailing for sea/port
  days, including zero-spend guests. Sailing-cluster interval.
- E2: completed nonvoid positive excursion bookings, purchase timestamp before
  embarkation; delivered excursion service separately must occur on port days.
- E3: all completed nonvoid package units in completed sailing cohorts,
  including pre-cruise purchases; ship-local embarkation calendar date.
- E4: observed randomized sailing-arm comparison; valid receipt volumes, net
  two-window uplift, Photo displacement, full-scope net revenue and contribution
  margin less execution costs once. Independent arm-cluster resampling; preceding
  untreated Bars window placebo. No price or discount double deduction.
- E5: assigned eligible guest-instance ITT, port spa booking and net revenue
  rates, observed capacity, prior untreated sea-day placebo, and incremental
  margin after instance costs. Resample whole sailing dependence clusters.
- E6: last sea-day and debark-morning retail sales per eligible guest; randomized
  sailing comparison, both windows required; no debark PCD.
- E7/E8: observed positive baseline purchase frequency per eligible ordinary
  guest-day, excluding special happy-hour and retail timing days for all arms,
  and excluding capacity-limited dining. This operationalizes pre-outcome
  spending propensity rather than unconditional total spend ratios. Include
  zero-purchase eligible guests; adjusted Poisson log-link with exposure offset,
  ship, itinerary, season, occupancy, price index when variable, tier, suite and
  family effects, sailing-cluster robust covariance. Separate Photo model.
- E9: observed Horizon dining capacity, waits, request/fulfilment and lost
  reservation evidence, season/day-type adjusted CSAT difference-in-differences
  versus Dawn, pre-onset placebo and differential pretrend. Allocate approved
  independent monthly budgets in exact cents using planned PCD before selecting
  the completed post-onset service scope; compare observed net dining revenue.
- E10/E11: canonical as-of responses and whole guest-sailing spend; Pearson,
  Spearman, adjusted sensitivity, issue versus no-issue overall CSAT and severity.
  Sailing-cluster uncertainty; report nonresponse and coverage. Individual
  recommendation score is not NPS and neither association is causal.

Recovery bounds and sample minima remain those preregistered in Phase 1.
Diagnostic materiality is prospectively operationalized as a nonzero 95%
interval and absolute placebo revenue uplift above 10%, dining placebo above
0.25 CSAT point, or differential pretrend above 0.05 point/month. Missing
required diagnostics, uncertainty, sample size or comparator cannot pass.
Randomized comparisons use a core placebo rather than a DID pretrend test.
Controlled null promotion runs require full-scope uplift within ±8% and no
systematic positive interval exclusion across three seeds (at most one positive
exclusion per promotion). The unprofitable variant must have negative
full-scope incremental margin after execution cost; positive window uplift
alone is not success.

The result records measured estimates, intervals, actual samples, diagnostics,
acceptance failures and per-effect statuses: passed, failed, underpowered,
not_applicable or observed_only. A realistic run is observed-only; no claim of
recovered truth is made. A fixture cannot certify a full statistical gate.
Only all required independent controlled seed checks passing can certify the
corresponding generator gate. Observed results are never manufactured from
truth parameters. This is a generator-level audit, not the later independent
warehouse analytical rediscovery or release certification.
