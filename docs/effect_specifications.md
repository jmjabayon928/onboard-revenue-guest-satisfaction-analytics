# Controlled effects and statistical methodology

Preregistered design, not executed findings. Seeds: 42, 104729, 130363. Apply each seed independently on controlled scale large enough for the minimum population. Full controlled required for E9/E8 and any effect without enough clusters in small. Do not select seeds or relax tolerances after outcomes. Audit private configurations are separately governed.

Intervals represent design calibration bands, not confidence intervals: shares ±5 points at n≥400, E1 plan band, ratio effects allow sampling and operational variability, E9 ±0.35 CSAT and ±6 points revenue for emergent mechanisms, correlation ±0.10 and issue gap ±0.30. Verify achieved sample and report CIs separately; underpowered mandatory checks are pending, not passing.

## E1

Population: Spa, eligible guest-days on sea or port days; aggregate sailing/day. Design: Within ship/itinerary and comparable season/day-of-week; matched sea/port days, no conditioning on purchasers. Estimand: Ratio of net service revenue per eligible PCD, sea/port minus 1. Target: 0.60. Tolerance: 0.50–0.70. Minimum: 12 independent sailings, ≥24 sea and ≥24 port days. Uncertainty: Sailing-cluster bootstrap; report 95% CI. Diagnostics: Eligibility/zero-spend, open hours, mix and day coverage. Acceptance: Ratio in range per qualifying controlled seed; positive estimate; disclose CI and underpowering. Generator validation mandatory; analytical rediscovery mandatory.

## E2

Population: All excursion bookings and delivered service events; booking/service line. Design: Classify purchases by timestamp before embarkation; verify service against itinerary port days. Estimand: Pre-cruise booking share; port-day service fraction. Target: 0.70; port-day fraction 1. Tolerance: 0.65–0.75; port-day fraction exactly 1. Minimum: ≥400 bookings across ≥8 sailings. Uncertainty: Sailing-cluster bootstrap for share; exact invariant for dates. Diagnostics: Separate purchase, posting and service dates; no conflation. Acceptance: Share in range and every excursion service on port day. Generator validation mandatory; analytical rediscovery not a mandatory rediscovery gate.

## E3

Population: All beverage-package units for eligible sailing cohort, including pre-cruise. Design: Classify purchase ship-local date relative to embarkation. Estimand: Embarkation-day units / all units. Target: 0.65. Tolerance: 0.60–0.70. Minimum: ≥400 units across ≥8 sailings. Uncertainty: Sailing-cluster bootstrap. Diagnostics: Purchase timestamp/date role, quantity denominator, zero-spend not denominator here. Acceptance: Share in range; retain pre-cruise units in denominator. Generator validation mandatory; analytical rediscovery not a mandatory rediscovery gate.

## E4

Population: Comparable bar venue-time clusters; all valid service sales 16–18 and 18–20 local time. Design: Preassigned cluster treatment/control or matched untreated windows with DID; same itinerary, season, weekday and venue type. Estimand: Volume ratios by window and full two-window net revenue increment / counterfactual. Target: 1.35; 0.90; +0.15. Tolerance: 1.25–1.45; 0.82–0.98; +0.08–0.22. Minimum: ≥24 independent treatment and ≥24 control clusters; ≥200 baseline receipts per arm per window. Uncertainty: Cluster bootstrap at assignment/dependence unit, 95% CI. Diagnostics: Balance, pre-trend if DID, preperiod placebo, overlap and spillover; disjoint windows; discounts/costs once. Acceptance: All estimates in ranges in standard controlled scenario; report adjacent displacement and full-scope incremental margin. Generator validation mandatory; analytical rediscovery mandatory.

## E5

Population: Spa port-day eligible guest/sailing or venue-time units, adequate available slots. Design: Prespecified assignment, ITT; comparable untreated port days, match service mix and capacity. Estimand: Booking ratio and net service revenue ratio minus 1. Target: 1.40; +0.12. Tolerance: 1.25–1.55; +0.05–0.19. Minimum: ≥24 clusters per arm for cluster design or ≥400 assigned guests per arm over ≥12 sailings. Uncertainty: Clustered 95% CI at assignment/dependence unit. Diagnostics: Capacity constraints, service mix, discount exactly 20%, preperiod placebo, pre-trend if DID. Acceptance: Both targets in range; adequate capacity documented; no conditioning on redeemers. Generator validation mandatory; analytical rediscovery mandatory.

## E6

Population: Retail service sales last sea day and debark morning, sailing/day. Design: Matched day type, local hours, ship/itinerary and season. Estimand: Sales ratios vs comparable baseline, both windows. Target: 1.50; 0.85. Tolerance: 1.35–1.65; 0.75–0.95. Minimum: ≥24 sailings with both applicable windows. Uncertainty: Sailing-cluster bootstrap. Diagnostics: Separate service windows including debark; report combined net revenue, no debark PCD. Acceptance: Both ratios within range. Generator validation mandatory; analytical rediscovery not a mandatory rediscovery gate.

## E7

Population: Eligible guest-sailings including zero spend. Design: Prespecified adjusted propensity model with loyalty, cabin, family, itinerary, season and ship; interactions documented. Estimand: Conditional top-tier, suite, family per-capita and family Photo propensity ratios, holding other factors fixed. Target: 1.8; 2.5; 0.8; 1.4. Tolerance: 1.5–2.1; 2.1–2.9; 0.65–0.95; 1.1–1.7. Minimum: ≥400 guest-sailings in each focal segment, ≥12 sailings. Uncertainty: Sailing-cluster bootstrap/model robust covariance. Diagnostics: Support/overlap, adjusted effects not raw ratios, sparse strata. Acceptance: Ratios within bounds; family per capita lower and Photo higher; no causal claim. Generator validation mandatory; analytical rediscovery not a mandatory rediscovery gate.

## E8

Population: Eligible guest-days/guest-sailings across seasons. Design: Compare prespecified summer/holiday and ordinary periods with ship/itinerary/price/occupancy controls. Estimand: Adjusted spending propensity ratio. Target: 1.20. Tolerance: 1.10–1.30. Minimum: ≥12 sailings in each season group. Uncertainty: Sailing-cluster bootstrap. Diagnostics: Occupancy separate from PCD yield, price/mix adjustment, date coverage. Acceptance: Adjusted ratio within range. Generator validation mandatory; analytical rediscovery not a mandatory rediscovery gate.

## E9

Population: Horizon specialty dining venue-days July 2025 onward; comparator preperiod and unaffected comparable venues/ship. Design: Operational capacity reduction; reservations lost via capacity/wait conversion; CSAT responds to waits; controlled DID with season/day-type adjustment; independent approved budget. Estimand: Mean CSAT change and realized net revenue / allocated independent budget minus 1; mechanism diagnostics. Target: −1 point; −18%. Tolerance: −1.35 to −0.65; −0.24 to −0.12. Minimum: ≥12 pre and ≥12 post Horizon sailings; ≥200 valid dining ratings per period; ≥12 comparator sailings per period. Uncertainty: Sailing-cluster bootstrap/DID with 95% CI. Diagnostics: Available vs planned slots, waits, requests, fulfilled/lost reservations, conversion; pre-trend and pre-onset placebo; budget independent; survey coverage. Acceptance: Both design targets in ranges plus mechanism direction evidence; do not force either realized target; missing Horizon not a pass. Generator validation mandatory; analytical rediscovery mandatory.

## E10

Population: Canonical responding guest-sailings, individual 0–10 recommendation score and total spend. Design: Observational Pearson and Spearman; adjusted sensitivity with loyalty/cabin/ship/itinerary/coverage. Estimand: Pearson correlation. Target: 0.30. Tolerance: 0.20–0.40. Minimum: ≥400 valid responding guest-sailings over ≥12 sailings. Uncertainty: Sailing-cluster bootstrap 95% CI. Diagnostics: Score distribution, spend skew, nonresponse, adjusted sensitivity, individual score not NPS. Acceptance: Positive correlation within controlled range; association only. Generator validation mandatory; analytical rediscovery mandatory.

## E11

Population: Canonical responding guest-sailings, any issue across linked venues vs no issue. Design: Compare overall CSAT, adjust for prespecified composition/coverage; severity and multi-issue sensitivity. Estimand: Mean CSAT issue minus no issue. Target: −1.20. Tolerance: −1.50 to −0.90. Minimum: ≥200 issue and ≥200 no-issue responses over ≥12 sailings. Uncertainty: Sailing-cluster bootstrap 95% CI. Diagnostics: Issue aggregation at response level; severity, selection and nonresponse; avoid duplicate responses. Acceptance: Negative difference in range; association only. Generator validation mandatory; analytical rediscovery mandatory.

## E4 calibration

Baseline = 100 × $10 + 50 × $10 = $1,500. Treatment = 135 × $10 × (1 − 1/18) + 45 × $10 = $1,725; uplift $225 / $1,500 = 15%. The 18–20 loss is $50. First-window uplift is $275, not the full increment. Actual per-sale cents rounding is expected to create small differences. No realized output is claimed. At $4 per unit variable cost, expected incremental contribution before execution cost is $225 − (180 − 150) × $4 = $105; a $1,000 execution cost in the example makes this negative. All actual scenarios use the same evaluation path.

## General inference protocol

Eligibility and assignment are determined before exposure and outcomes. Guest campaigns may randomize by guest; venue-wide offers assign entire sailing or venue-time clusters. Estimate intention-to-treat across all eligible assigned units, never redeemers versus nonredeemers. Match using ship, itinerary, day type, local hour and weekday, plus pre-exposure covariates. For nonrandom designs use difference-in-differences with documented comparator, balance, pre-trend and a prespecified placebo in the immediately preceding comparable untreated period. Report pre-trend estimate and uncertainty, placebo effect and uncertainty, overlap and excluded clusters; a material pretrend or placebo effect invalidates causal interpretation rather than disappearing from output. Minimum independent cluster counts apply after exclusions; use clustered bootstrap with whole dependence clusters, 2,000 replicates and fixed separate inference seed 7301; if independent clusters are insufficient report underpowered, not precise. For overlapping campaigns record joint exposure and prespecified interaction/exclusion strata, account for spillover into adjacent times and other venues, do not count the same window/component twice across a single evaluation. Full-scope net revenue and margin use net counterfactuals, discounts included and costs once. Aggregate disjoint components before inference; never sum CIs. Null treatment effects: across the three independent standard-design seeds require all full-scope revenue estimates within ±8% of baseline and no systematic positive 95% CI exclusion of zero (at most one of three). Unprofitable variant: negative incremental margin after cost, with uncertainty reported; do not equate window uplift with profitability. Sample-size conditions must be met. Synthetic comparisons do not establish real commercial effects.

Survey analysis retains response coverage and nonresponse by segment and sailing; use canonical responses only, compare responding/nonresponding composition, report sensitivity/limitations; score/spend and issue/CSAT are associations. Forecast: monthly service revenue/PCD, seasonal-naive baseline and simple comparator, initial 24 months training, rolling origin without future information, final three months untouched until evaluation. Use planned PCD available at forecast origin, next-quarter prediction intervals; MAE, RMSE, WAPE, MASE, bias, MAPE only with valid positive denominators. Never train on holdout outcomes; disclose no improvement. Forecast remains notebook output, not an extra warehouse fact.

## Truth boundary

Public controlled targets and tolerances above are design contracts; Phase 2 records truth parameters and preregistered estimands in generator/config/answer_key.yaml. Only the audit harness compares measurements to truth; ordinary notebooks and marts must not read the answer key. Generator reads scenario parameters, not forced realized outputs. Private holdouts are supplied separately by the auditor; never commit or infer them. All E1–E11 generator gates and mandatory analytical rediscovery are later execution gates.

Public acceptance bands apply to standard controlled default settings. For alternate private holdout settings the auditor specifies expected values and tolerance widths independently before generation; no retrospective adjustments and no disclosure to routine analytical code.
