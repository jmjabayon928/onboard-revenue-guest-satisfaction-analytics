# Dimensional warehouse and commercial analytics marts

## Release boundary

The dbt warehouse consumes the 22 typed `stg_*` relations and the active
manifest cutoff (`var('cutoff')`). Staging owns exact duplicate removal,
corroborated venue mapping and monetary normalization, and quarantine evidence.
No warehouse transformation reads generator truth or quality injection metadata.
The load/build orchestrator owns release gates and BI grants. Run the whole
combined build on the local test target before making marts available to the
read-only BI role. A failed build is not a publication. No new infrastructure,
database credentials, grants or generator changes are required by these models.

## Conformed dimensions

All 19 contracted dimensions are implemented as `marts.dim_<name>`.
Keys are deterministic MD5 of a JSON array of natural identity components
(or ISO calendar date / two-digit local hour). Date-effective catalogue
versions include their effective-from date; loyalty versions include the
UTC effective instant formatted at microsecond precision. JSON array
encoding avoids delimiter collisions. Primary-key and FK tests cover
every contracted dimension and fact.

| Dimension | Grain and lineage |
|---|---|
| date | Dense calendar covering sailing, service, purchase, posting, survey and budget dates |
| hour | 24 ship-local hours |
| ship | Stable ship identity and physical/lower-berth capacity |
| sailing | Stable sailing, ship, itinerary and embark/debark date and UTC instant roles |
| itinerary | Stable itinerary and region/nights |
| itinerary_day | Sailing × operational date, day type and ordinal |
| guest | Stable guest identity |
| guest_version | Guest × effective UTC tier event, half-open interval, one current |
| venue | Source venue × effective version, ship and revenue center |
| revenue_center | Nine contracted centers |
| product | Source product × effective version and revenue center |
| campaign | Campaign identity |
| promotion | Promotion identity and campaign |
| channel | Union of booking, purchase, campaign and exposure channels |
| cabin_category | Four contracted cabin categories |
| party_type | Four contracted party types |
| budget_version | Version label, version type and issue date |
| issue_type | Observed nonnull issue category |
| loyalty_tier | Five stable tier codes |

The budget generator reuses approved-v1 and forecast-v2 labels with different
monthly issue dates. A version-instance key includes the issue date to preserve
all original immutable version metadata without arbitrary minimum/latest date
selection. For multi-month variance, select exactly one version **label/type**
and an as-of-valid issue scope; do not require one surrogate across months.
This is a documented implementation interpretation of the version grain for
Guiding Agent review, not a change to the source budget key or allocation grain.

Contracted dimensions retain their exact declared fields. Optional presentation
labels and catalogue price/model evidence are separate lookup views
`mart_venue_labels`, `mart_product_labels` and `mart_promotion_labels`.
Merge the labels into their dimensions in Power Query (one-to-one by key);
do not introduce an alternate active relationship path.

## Nine published facts

| Fact | Grain | Inputs and scope |
|---|---|---|
| fct_transaction_line | event_id | Valid recognized completed sale, refund or adjustment as of cutoff; original service period |
| fct_sailing_day | sailing_key × date_key | Staged itinerary days through cutoff; independent guest-day count and lower-berth APCD; debark zero |
| fct_guest_cruise_day | guest_key × sailing_key × date_key | Eligible staged guest booking × eligible itinerary day, half-open eligibility; no transactions |
| fct_guest_sailing | guest_key × sailing_key | All staged guest bookings, eligibility, preaggregated recognized spend, positive purchase and canonical response flags |
| fct_survey_response | response_id | Earliest valid response by received_at then response_id; eligible cohort and cutoff; issue counts from canonical venue rows |
| fct_venue_rating | response_id × venue_key | Valid canonical-response venue ratings, unique effective ship venue and rated service date |
| fct_budget_allocated | sailing_key × date_key × revenue_center_key × budget_version_key | Immutable monthly plans allocated over planned guest-day weights in exact cents |
| fct_campaign_exposure | instance_id × guest_key × sailing_key | All eligible assigned members of completed evaluation windows, deduplicated reach/engagement/redemption and valid positive purchase conversion |
| fct_promotion_evaluation | instance_id × component_id × evaluation_unit_id | Treated assignment units and disjoint components with supported observed controls, cost allocated once |

There are exactly nine fact models. The intermediate layer also retains
financial lifecycle/posting, canonical survey decisions, monthly source plans,
operational evidence, promotion membership and all observed assignment units.
The financial reconciliation control intentionally depends on the published
transaction fact: it is a verification control, not an upstream transformation.

## Relationships and BI scope

Use direct single-direction dimension-to-fact relationships; role-play
service/purchase/posting/received dates, embark cohort, booking versus purchase
channel and event versus embark guest version. No fact-to-fact relationships.
The four common embarkation segment keys are copied from the one guest-sailing
mapping, including stable embark loyalty from the version effective at the
explicit embark_at UTC instant. Do not activate a second path through the
guest-version snowflake. Do not infer current loyalty for historical records.

`mart_bi_pcd_aggregate` groups only eligible detailed PCD by operational date,
sailing, ship, embarkation tier, cabin, party and booking channel. Includes
nonspenders. Import this aggregate, not the detailed guest-day fact. No
segment APCD, debark PCD or hour denominator; occupancy above lower berths is
valid only within max physical capacity. Cross-month sailings contribute to
each actual operational date. Budget variance is valid only by ship, sailing,
revenue center and operational dates with one selected version label/type.
No guest, venue, product, campaign or hour budget denominator. Survey
denominator is eligible whole-sailing cohort; received date applies only to
release cutoff. Unsupported scope returns blank in subsequent BI measures.

`mart_sailing_day_context` retains the ship-local offset, day role, schedule and
planned/actual passenger counts for observed date-role and occupancy analysis.

`mart_venue_operations` exposes observed capacity, waits, fulfilled and lost
reservations, at source operation identity; not a fact. No target-based revenue
or satisfaction is introduced. `mart_financial_posting_daily`,
`mart_budget_reconciliation`, `mart_warehouse_quality` and the promotion
comparison support views are read-only supporting controls. The quality view
has ship keys for ship-scoped evidence; NULL ship means fleet-only control,
which must be suppressed under restricted Ship Manager roles. The source
ingestion control supplies its own quality evidence. Do not interpret an
absent per-ship exception row as a release status.

## Commercial analysis

All assigned eligible members, including zero-conversion and unexposed
members, survive in campaign exposure. Conversion uses valid positive completed
purchase in the declared venue and window; assignment and eligibility precede
exposure. Later linked refunds restate the original service window. Receipt
counts use sale flags only. The happy-hour outcome declaration provides three
disjoint components: primary venue window, same venue adjacent window, Photo
adjacent window(s) at the same ship. Port spa and retail timing use the declared
venue/window. No model reads configured generator effect sizes.

`mart_promotion_assignment_observations` retains every observed assignment
unit and arm, with zero outcomes, exposure population, comparable strata and
window attribution completeness. Randomized guest comparisons use controls
within the same instance; sailing comparisons use untreated sailing units
within observed ship, itinerary, season, day type, local hour and weekday
strata. Counterfactual revenue/margin is the observed control mean at the
declared assignment unit, rounded to cents per treatment unit. At least two
control units (or two control sailings for sailing-level comparisons) and
positive eligible support are required for descriptive point components.
This is not statistical certification; Phase 4 must enforce the approved
independent cluster/sample minima, balance, placebo, and clustered uncertainty.
Nonrandomized methods are unsupported rather than falsely labeled causal.
Only the source-declared direct instance cost allocation is supported; other
campaign-level cost allocation rules require explicit authority and block
publication rather than silently allocate or discard costs.
Unknown service hours on relevant venue-days invalidate the comparison scope.
`mart_promotion_comparison_status` identifies unsupported treatment instances, control-only and empty instances,
and actual posted costs even without comparison support. Omit all components for an unsupported instance, never encode missing
counterfactual as zero. BI must return blank when the selected scope includes
unsupported treatment or no-eligible instances rather than silently evaluating a subset. Execution cost
is allocated once, equally over treated window units with deterministic
residual cents; adjacent and affected-venue cost is zero. Contribution margin
uses actual net revenue less recognized COGS and other variable costs, then
incremental execution cost once in promotion evaluation only.

### Phase 4.2 supporting analytical relations

The read-only publication allowlist contains exactly 41 analytical relations:
19 dimensions, 9 facts, and 13 supporting marts (including the PCD aggregate).
The following two additions are supporting evidence, not new contracted facts
or new schema grants.

| Supporting mart | Grain | Invariants and scope |
|---|---|---|
| `mart_financial_recognition_vintage` | ship_key × service month (`month`) × recorded availability month (`available_month`) | Signed exact-cent USD recognition changes from authoritative lifecycle/posting records. Accumulate only through an origin; an original delivered sale activates after recorded event, posting, service and outcome availability; linked refunds/adjustments inherit original service attribution. A subsequent void reverses recognition at its own availability, never retrospectively at an earlier origin. Final sum ties exactly to recognized transaction revenue by ship/month. Reconstructed availability is not an archive of unrecorded source revisions. |
| `mart_promotion_measurement` | instance_id × evaluation_unit_id × component_id | Assignment identity, arms, comparable strata and full eligible denominator retained, including zero paid outcomes. Paid sale lines, distinct receipts, units, service revenue, promotion-linked discount and capacity evidence are reported without deducting execution cost again. Missing attribution or incomplete placebo coverage suppresses measurement amounts, not the denominator. |

The E4 placebo uses the same venue, local 12:00–14:00 on the declared day.
E5 selects the most recent eligible untreated earlier sea day for each
assigned guest, using the recorded operational-day UTC offset. Both periods
must end no later than the member's recorded assignment instant (half-open
intervals); a null assignment or unproven prior day is unsupported.
Any overlapping known treatment window or displacement component at the
venue, including a sailing-wide restriction, disqualifies the period.
Assignment-unit placebo evidence is complete only if every member satisfies
both temporal and untreated checks; the two explicit completeness flags
retain these diagnostics. Known zero activity is not missing evidence.
The dedicated reconciliation tests check unit grain, denominators, null
semantics, timing and final-vintage financial totals. Statistical thresholds
and clustered uncertainty are enforced in the analytical layer.

The eight report page exposures and statistical analysis exposure describe
planned dependencies; they do not claim notebook or BI delivery. Product,
venue and promotion labels and fleet-only controls require the same RLS scope
rules as the relevant dimensional/report context.
