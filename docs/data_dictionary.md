# Data dictionary and warehouse contracts

Synthetic data only. Contract version 1.0. `config/contracts/sources.json`, `ingestion/schemas/` and `config/contracts/warehouse.json` are normative. Structural validation checks header, encoding, required fields and types before loading; business values, orphan references and duplicate event identities are evaluated after raw capture. CSV nulls must be encoded consistently as empty fields and parsed into null only for nullable fields; invalid batches remain immutable evidence. JSON row schemas operate on decoded typed rows. Decimal text maps to PostgreSQL numeric; UTC timestamps require an offset; ship-local operational date is derived from the dated offset, not from UTC truncation. Manifest must enumerate each entity exactly once, with relative safe paths, file hashes, schema version, counts and batch ID; loader verifies before load. Source keys are not raw uniqueness constraints; batch and source row ordinal preserve all rows. Stable IDs must not derive from row order alone. Foreign keys are business checks, not raw constraints. A temporal reference resolves one mapping as of its declared role; composite guest-sailing keys must be consistent across sources.

## Source entities

| Entity | Business grain | Invariants |
|---|---|---|
| ships | ship_id | lower_berths>0; max_capacity>=lower_berths |
| itineraries | itinerary_id | Caribbean=7; Bahamas=4; Alaska=7 |
| sailings | sailing_id | No overlapping sailings per ship; embark before debark; occupancy physical limit; Alaska Horizon May–September |
| itinerary_days | sailing_id × operational_date | Exactly one day row including debark; port required on port days; debark not eligible |
| guests | guest_id | Stable synthetic identity; no names or personal identifiers |
| guest_loyalty_history | loyalty_event_id | All tier changes retained; unique effective instant per guest; no ambiguous overlaps |
| guest_sailings | guest_id × sailing_id | Eligibility interval half-open inside sailing; no PCD for cancelled/no-show |
| venues | venue_id × effective_from | Venue ID stable; nonoverlapping mapping validity |
| products | product_id × effective_from | Valid mapping at service date; rates 0–1; net gaming not wager turnover |
| venue_operational_events | operation_event_id | No negative capacity; fulfilled <= available and requested; independent operational mechanism |
| transactions | event_id | Sale-only units/price; explicit monetary refund and signed adjustment/cost fields; original-sale limits, service outcome timestamp, exact cents and raw lifecycle evidence |
| campaigns | campaign_id | Stable campaign ID |
| promotions | promotion_id | Discount 0–1; offer distinct from execution |
| promotion_instances | instance_id | Eligibility before assignment/exposure; disjoint components in evaluation scope; ship and sailing consistent |
| promotion_eligibility | instance_id × guest_id × sailing_id | Pre-exposure eligible base; FK (guest_id,sailing_id) to guest_sailings |
| experiment_assignments | instance_id × assignment_unit_id | One assignment per independent unit before exposure; eligibility units match |
| campaign_exposures | exposure_event_id | Eligibility and time validation; aggregate distinct guest-instances |
| promotion_redemptions | redemption_id | Validated completed sale; deduplicate guest-instance flags |
| campaign_costs | cost_id | Allocate once; no double count between contribution margin and evaluation |
| surveys | response_id | Recommendation 0–10; CSAT 1–5; canonical earliest valid received response then response_id; cutoff |
| venue_ratings | response_id × venue_id | CSAT 1–5; multiple venue issues across response; only canonical response in mart |
| budget | month × ship_id × revenue_center × budget_version | First day of calendar month; immutable source version; independent planned PCD driver; nonnegative amount |

Field names, logical types, nullability, business accepted values, units and relationship targets are enumerated in the source registry. Rates are fractions unless labeled otherwise. IDs and row ordinals are provenance, never reporting measures. Source schema versions must match the manifest; reject incompatible drift atomically before load. No implicit acceptance of new fields.

## Published facts (exactly nine)

| Fact | Grain | Invariant |
|---|---|---|
| fct_transaction_line | event_id | One recognized valid financial line event, no void rows; service-date restatement through cutoff, posting view separately; exact raw reconciliation |
| fct_sailing_day | sailing_key × date_key | Every itinerary day including debark with zero PCD/APCD; counts independent of transactions |
| fct_guest_cruise_day | guest_key × sailing_key × date_key | Eligibility through night before debark; include zero spend; one row per guest/sailing/day |
| fct_guest_sailing | guest_key × sailing_key | One guest sailing; no daily spend use; includes eligible zero-spend guests |
| fct_survey_response | response_id | Canonical valid eligible guest-sailing response at cutoff; same embark segment keys as denominator; 0–10 and 1–5 |
| fct_venue_rating | response_id × venue_key | Canonical response and inherited embark segment keys; 1–5 score; compatible sailing/venue |
| fct_budget_allocated | sailing_key × date_key × revenue_center_key × budget_version_key | Daily grain only; exact cents per month/ship/revenue center/version; no realized driver; unmatched/duplicate keys fail |
| fct_campaign_exposure | instance_id × guest_key × sailing_key | All eligible guests including untreated; distinct flags; pre-exposure assignment; ITT |
| fct_promotion_evaluation | instance_id × component_id × evaluation_unit_id | Disjoint units/windows; cost counted once; no sum of CI bounds |

## Conformed dimensions (19)

- date: date_key, operational_date, calendar_month, calendar_year.
- hour: hour_key, local_hour.
- ship: ship_key, ship_id, lower_berths, max_capacity.
- sailing: sailing_key, sailing_id, ship_key, itinerary_key, embark_date_key, debark_date_key, embark_at, debark_at.
- itinerary: itinerary_key, itinerary_id, region, nights.
- itinerary_day: itinerary_day_key, sailing_key, date_key, day_type, day_number.
- guest: guest_key, guest_id, age_band, country_code.
- guest_version: guest_version_key, guest_key, loyalty_tier, effective_from, effective_to, is_current, loyalty_tier_key.
- venue: venue_key, venue_id, ship_key, revenue_center_key, effective_from, effective_to.
- revenue_center: revenue_center_key, revenue_center.
- product: product_key, product_id, revenue_center_key, effective_from, effective_to.
- campaign: campaign_key, campaign_id.
- promotion: promotion_key, promotion_id, campaign_key.
- channel: channel_key, channel.
- cabin_category: cabin_category_key, cabin_category.
- party_type: party_type_key, party_type.
- budget_version: budget_version_key, budget_version, version_type, issue_date.
- issue_type: issue_type_key, issue_category.
- loyalty_tier: loyalty_tier_key, loyalty_tier.

The loyalty_tier dimension contains stable tier keys; guest_version.loyalty_tier_key links every full SCD2 historical version to its tier. The embarkation-time version is resolved at sailing.embark_at, then its tier key is copied to guest-sailing, guest-day, transaction, survey, venue-rating and the BI PCD aggregate. The aggregate uses the stable tier key, never a guest-specific version key or current tier. Use direct conformed dimension-to-fact filters; do not activate a second path through guest_version in BI. Channel in eligible populations, survey, venue ratings and the PCD aggregate is the booking channel role, not transaction channel.

## Publication rules

**money:** PostgreSQL numeric(18,2), USD; no float; exact cent tie-out.

**budget:** Largest remainder on integer cents weighted by nonnegative planned PCD; floor exact rational shares, distribute remaining cents by descending fractional remainder then sailing_key/date_key ascending; fail positive budget without eligible allocation driver; never use actual revenue or PCD.

**unsupported_budget_filters:** venue, product, guest, guest_version, loyalty_tier, cabin_category, party_type, channel, hour, campaign, promotion, issue_type, unsupported drilldown

**scd2:** Half-open UTC intervals [effective_from,effective_to), NULL end only current row; exactly one current row per guest, no overlaps; as-of transaction event and embarkation instant separately; default segmentation embarkation tier.

**relationships:** Dimension to fact many-to-one FK; role-playing dates; no fact-to-fact joins in BI, except governed upstream aggregation. Derived ship keys agree with sailing. Temporal mappings must be unique. Forecast notebook outputs and quality controls are not facts.

**compatibility:** Grain/key/type/nullability/semantics changes require new reviewed version. Additive optional descriptive fields only after explicit compatibility review.

**pcd:** Guest-day eligibility includes zero spend; no debark PCD; APCD lower berths per eligible sailing-day; no segment APCD; unsupported hour/debark-only yield blank.

Supporting views: monthly budget source control, PCD aggregate, venue operations, financial posting. Forecasts are notebook outputs. Quality results are control tables. None is an additional fact. All date/ship/sailing/segment filters must preserve the eligible denominator; venue filters must not shrink the population to purchasers. Role-playing date relationships must remain single-direction and unambiguous. A valid positive completed purchase defines purchaser even when a later refund reduces recognized revenue. Receipt counts are distinct, not summed across scopes. Monetary source amounts are USD; commission/concession use recognized net share and casino net gaming, not booking/wager value.

## Additional field conventions

Transaction fact retains `sale_line_id`, original sale reference, purchase timestamp, quantity, booking value, commercial model, positive completed purchase flag, ship and embarkation segmentation. Refund attribution inherits original service attributes. Local hour denotes onboard purchase hour, not a fabricated pre-cruise service hour; unknown/pre-cruise hour is null. Segment booking channel is distinct from transaction channel. The loyalty-tier dimension supplies the embarkation tier key in the PCD aggregate (not the unique guest-version key). Survey issue counts/flags are derived at canonical response grain. Manifest includes scale, variant and file format. Source sale-line references resolve only the unique original sale event. Dimension field types and role relationships appear in the machine-readable warehouse contract.

Explicit UTC sailing embark/debark instants anchor temporal joins. `embark_at` is the loyalty snapshot instant (not local midnight). Venue rating uses `rated_service_date` to resolve the effective venue mapping; for multiple visits the last rated visit date is used, preserving response × venue grain.

## Survey cohort relationships

**supported_dimensions:** ship, sailing, itinerary, sailing embarkation cohort period, cabin_category, loyalty_tier, party_type, booking channel

**segment_keys:** cabin_category_key → cabin_category, embark_loyalty_tier_key → loyalty_tier, party_type_key → party_type, channel_key → channel

**cohort:** Select whole sailings by embarkation cohort date, including partial/cross-month sailings as one cohort. Release as-of cutoff applies to canonical response eligibility and denominator snapshot; receipt date is diagnostic only, not an active response-rate period filter.

**relationships:** Each of the four conformed segment dimensions filters both eligible guest-sailing and canonical response directly, single-direction dimension→fact, and venue ratings directly where applicable. Use a role-playing booking channel dimension instance for this role; do not simultaneously activate snowflake loyalty_tier→guest_version→facts or other alternate filter paths. Upstream unique guest-sailing/canonical-response joins establish keys; no fact-to-fact BI relationship. Existing guest-version relation remains available only in a separately governed role without ambiguous filter propagation.

**response_rate:** Distinct eligible guest-sailings with canonical response / all eligible guest-sailings in identical cohort and segment scope; may compute numerator as sum of eligible survey_responded flags. Zero if eligible denominator positive and no responses, blank if denominator zero. Count no response more than once even if it has multiple venue ratings.

**overall_unsupported:** venue, product, revenue_center, issue_type, hour, transaction-time loyalty, transaction channel, campaign, promotion, arbitrary operational service day, survey receipt date filter other than governed as-of cutoff, venue rating service date

**venue_rating_scope:** Venue-specific CSAT/issues use response×venue and same embarkation segment filters; venue and issue filters apply only to explicitly venue-rated measures. No venue-specific survey response rate, overall NPS or overall CSAT inferred from venue rows; blank under unsupported filter contexts. No extra facts.

## Financial event representation

The normative `entities.transactions.financial_event_policy` in `config/contracts/sources.json` specifies every event's required/null/zero/sign fields and recognition/posting projections. The row schema requires the column keys even when values are null. Business-invalid signs/combinations are captured for Q evidence rather than structurally rejected. See `docs/metrics.md` for monetary semantics. Source `refund_amount` is a tax-exclusive nonnegative monetary magnitude, `net_adjustment` is signed, `cogs_delta` is signed non-sale COGS, `tax_amount` and `other_variable_cost` are signed event totals, `adjustment_authority_ref` is mandatory on adjustment, and `service_status_at` is a sale-only outcome timestamp. Source non-sale quantity, unit price and unit cost are null. Linked non-sale service_status is null and resolved from the original sale at cutoff; only standalone adjustment declares a delivered service status known at its event timestamp. Original-linked rows carry original attribution but separate event/posting dates; standalone governed adjustments have no original receipt or purchase timestamp. The warehouse transaction fact retains only recognized valid financial events, uses direct recognized components and sale-only quantity/price. Posting and raw controls preserve prepayment, never-delivered cancellation and void evidence. No change to metric definitions, fact inventory or financial grain.
