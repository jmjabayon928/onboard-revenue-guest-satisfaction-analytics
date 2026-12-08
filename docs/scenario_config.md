# Scenario configuration

Version 1.0. The JSON schema is normative for types and limits. `validate_scenario` validates before filling defaults, returns a fresh mapping, and rejects unknown keys, invalid values, non-finite numbers and cross-field conflicts with `ScenarioValidationError` (a `ValueError`). Normalization does not consume RNG. Configurations are JSON; generators must use canonical sorted-key UTF-8 JSON for config hashing.

Scale controls size; scenario controls mechanisms. Fixture is paired with fixture scale; small and full may be controlled or realistic. `null_effect` suppresses treatment effects (same assignment, costs and analysis path); `unprofitable_promotion` defaults E4 execution cost to 100,000 cents if omitted and uses a positive execution cost or adverse margins, and must pass a negative full-scope incremental margin test. Explicit variant behavior takes precedence over standard E4/E5 effect settings; generator validation must check that behavior. Defaults: fixture 2025-06-28–2025-07-06 cutoff 2025-08-05, small 2025-07-01–2025-09-30 cutoff 2025-10-30, full 2023-01-01–2025-12-31 cutoff 2026-01-30. Cutoff is inclusive UTC calendar day for arrival/posting inclusion; service period uses ship-local dates. Default fleet: Dawn 2,800/3,200; full also Horizon 1,600/1,850 lower berths/physical capacity. Alaska defaults on only for full and is restricted to Horizon in May–September. Caribbean seven nights and Bahamas four nights remain available. No overlapping sailings. Boundary sailings and necessary out-of-period records must be retained. E9 is evaluable only for eligible Horizon sailings after onset; absence on small Dawn is not evidence of recovery. Use full controlled configurations for E9 and a minimum sample gate. Q rates apply only when enabled; counts describe requested fixture cases, not achieved detections. Defects are preserved in raw evidence.

## Parameter reference

| Path | Purpose | Type | Unit | Default | Valid values |
|---|---|---|---|---|---|
| schema_version | Contract version | string | category | "1.0" | 1.0 |
| seed | Master RNG seed | integer | integer | 42 | 0–4294967295 |
| scale | Generation size | string | category | "small" | fixture, small, full |
| scenario | Outcome mechanism | string | category | "controlled" | fixture, controlled, realistic |
| variant | Controlled comparison variant | string | category | "standard" | standard, null_effect, unprofitable_promotion |
| reporting_start | Inclusive first service date | string | ISO calendar date | scale-dependent / required | date |
| reporting_end | Inclusive last service date | string | ISO calendar date | scale-dependent / required | date |
| cutoff | Inclusive ship service reporting cutoff; timestamp handling is documented | string | ISO calendar date | scale-dependent / required | date |
| ships | Fictional fleet specification; defaults depend on scale | array | ships | scale-dependent / required | 1–2 entries |
| ships[].id | Stable fictional vessel identifier | string | category | "dawn" | dawn, horizon |
| ships[].lower_berths | Available lower berths | integer | persons | 2800 | 1–10000 |
| ships[].max_capacity | Physical guest limit | integer | persons | 3200 | 1–12000 |
| itineraries.caribbean | Seven-night Caribbean itinerary | boolean | boolean | true | true/false |
| itineraries.bahamas | Four-night Bahamas itinerary | boolean | boolean | true | true/false |
| itineraries.alaska | Seven-night Alaska itinerary, Horizon only May–September; defaults true for full scale. | boolean | boolean | false | true/false |
| itineraries.occupancy_min | Minimum planned lower-berth occupancy | number | ratio | 0.95 | 0.01–2 |
| itineraries.occupancy_max | Maximum planned lower-berth occupancy | number | ratio | 1.1 | 0.01–2 |
| effects.E1.sea_port_yield_ratio | Sea versus port spa net service revenue per eligible PCD | number | ratio | 1.6 | 0–4 |
| effects.E2.precruise_booking_share | Share of excursion bookings purchased before embarkation | number | fraction | 0.7 | 0–1 |
| effects.E3.embark_package_share | Embarkation-day share of all package units | number | fraction | 0.65 | 0–1 |
| effects.E4.window_volume_multiplier | 16–18 treated volume relative to baseline | number | ratio | 1.35 | 0–4 |
| effects.E4.adjacent_volume_multiplier | 18–20 treated volume relative to baseline | number | ratio | 0.9 | 0–4 |
| effects.E4.window_baseline_units | Expected baseline receipts in 16–18 | number | receipts | 100 | 1–100000 |
| effects.E4.adjacent_baseline_units | Expected baseline receipts in 18–20 | number | receipts | 50 | 1–100000 |
| effects.E4.window_price_cents | Baseline net unit price in first window | integer | USD cents | 1000 | 1–1000000 |
| effects.E4.adjacent_price_cents | Baseline net unit price in adjacent window | integer | USD cents | 1000 | 1–1000000 |
| effects.E4.discount_rate | Incremental window discount applied to baseline net price | number | fraction | 0.05555555555555555 | 0–0.95 |
| effects.E4.variable_cost_cents | Variable cost per comparable unit | integer | USD cents | 400 | 0–1000000 |
| effects.E4.execution_cost_cents | Incremental cost at the declared evaluation-unit scale | integer | USD cents | 0 | 0–100000000 |
| effects.E5.discount_rate | Spa port-day discount | number | fraction | 0.2 | 0–0.95 |
| effects.E5.booking_multiplier | Comparable booking response before capacity constraint | number | ratio | 1.4 | 0–4 |
| effects.E6.last_sea_sales_multiplier | Last sea day propensity relative to comparator | number | ratio | 1.5 | 0–4 |
| effects.E6.debark_sales_multiplier | Debark morning propensity relative to comparator | number | ratio | 0.85 | 0–4 |
| effects.E7.top_tier_multiplier | Conditional top-tier propensity | number | ratio | 1.8 | 0–10 |
| effects.E7.suite_multiplier | Conditional suite propensity | number | ratio | 2.5 | 0–10 |
| effects.E7.family_per_capita_multiplier | Family per-capita propensity | number | ratio | 0.8 | 0–10 |
| effects.E7.family_photo_multiplier | Family Photo propensity | number | ratio | 1.4 | 0–10 |
| effects.E8.seasonal_propensity_multiplier | Summer or holiday propensity holding occupancy and mix fixed | number | ratio | 1.2 | 0–4 |
| effects.E9.start_date | Horizon dining disruption start | string | ISO calendar date | "2025-07-01" | date |
| effects.E9.capacity_multiplier | Available dining slots relative to planned slots | number | ratio | 0.8 | 0.01–1 |
| effects.E9.wait_minutes_per_utilization | Additional waiting sensitivity to utilization | number | minutes | 20 | 0–240 |
| effects.E9.conversion_wait_slope | Conversion penalty per minute of wait | number | probability/minute | 0.01 | 0–0.1 |
| effects.E9.csat_wait_slope | Expected CSAT decrement per minute of wait | number | points/minute | 0.04 | 0–0.2 |
| effects.E10.recommendation_spend_correlation | Controlled target population correlation, not individual NPS | number | Pearson r | 0.3 | -0.9–0.9 |
| effects.E11.issue_csat_decrement | Controlled conditional issue-associated CSAT difference | number | points | 1.2 | 0–4 |
| quality.Q1.enabled | Enable controlled injection or invalid fixture | boolean | boolean | true | true/false |
| quality.Q1.rate | Duplicate event injection rate | number | fraction | 0.005 | 0–1 |
| quality.Q2.enabled | Enable controlled injection or invalid fixture | boolean | boolean | true | true/false |
| quality.Q2.rate | Void rate among sales | number | fraction | 0.01 | 0–1 |
| quality.Q2.refund_rate | Refund rate among original sales | number | fraction | 0.005 | 0–1 |
| quality.Q3.enabled | Enable controlled injection or invalid fixture | boolean | boolean | true | true/false |
| quality.Q3.rate | Missing venue rate | number | fraction | 0.003 | 0–1 |
| quality.Q4.enabled | Enable controlled injection or invalid fixture | boolean | boolean | true | true/false |
| quality.Q4.rate | Late survey share | number | fraction | 0.1 | 0–1 |
| quality.Q4.max_late_days | Latest allowed late arrival after debarkation | integer | days | 30 | 1–30 |
| quality.Q5.enabled | Enable controlled injection or invalid fixture | boolean | boolean | true | true/false |
| quality.Q5.rate | Share of guests with tier changes | number | fraction | 0.05 | 0–1 |
| quality.Q6.enabled | Enable controlled injection or invalid fixture | boolean | boolean | true | true/false |
| quality.Q6.count | Number of cents-encoded venue-month batches | integer | cases | 1 | 0–100 |
| quality.Q7.enabled | Enable controlled injection or invalid fixture | boolean | boolean | true | true/false |
| quality.Q7.rate | Orphan reference rate | number | fraction | 0.001 | 0–1 |
| quality.Q8.enabled | Enable controlled injection or invalid fixture | boolean | boolean | true | true/false |
| quality.Q8.rate | Invalid date role rate | number | fraction | 0.001 | 0–1 |
| quality.Q9.enabled | Enable controlled injection or invalid fixture | boolean | boolean | true | true/false |
| quality.Q9.rate | Invalid score rate | number | fraction | 0.001 | 0–1 |
| quality.Q10.enabled | Enable controlled injection or invalid fixture | boolean | boolean | true | true/false |
| quality.Q10.rate | Impossible capacity rate | number | fraction | 0.001 | 0–1 |
| quality.Q11.enabled | Enable controlled injection or invalid fixture | boolean | boolean | false | true/false |
| quality.Q11.count | Deliberate allocation mismatch fixture count | integer | cases | 0 | 0–100 |
| quality.Q12.enabled | Enable controlled injection or invalid fixture | boolean | boolean | false | true/false |
| quality.Q12.count | Deliberate financial mismatch fixture count | integer | cases | 0 | 0–100 |
| quality.Q13.enabled | Enable controlled injection or invalid fixture | boolean | boolean | false | true/false |
| quality.Q13.count | Deliberate overlapping history fixture count | integer | cases | 0 | 0–100 |
| quality.Q14.enabled | Enable controlled injection or invalid fixture | boolean | boolean | false | true/false |
| quality.Q14.count | Deliberate incompatible batch fixture count | integer | cases | 0 | 0–100 |

Cross-field rules: ordered reporting dates, cutoff no earlier than end, one or two ships for fixture, one for small and two unique ships for full, physical maximum at least lower berths and sufficient for occupancy ceiling, ordered occupancy range, at least one itinerary and Horizon for Alaska, combined void/refund rate at most one. Use `config/scenarios/*.json` examples; `invalid/` contains deliberate failures. Private holdouts use this same public contract without implementation changes. No private parameters belong in the repository.

The unprofitable variant rejects configurations whose declared E4 full-scope expected margin is nonnegative after variable and execution costs. This is a design arithmetic check, not certification of realized generator or analytical results. All configuration values must be JSON-compatible with string keys.
