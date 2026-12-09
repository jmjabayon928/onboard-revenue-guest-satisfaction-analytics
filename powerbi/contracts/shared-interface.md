# Aurelia Seas — Phase 5 shared interface v1.0

**Status:** frozen implementation interface for Agents 5.1 and 5.2. Source implementation authorized; native Power BI certification and final release not authorized. Repository `jmjabayon928/onboard-revenue-guest-satisfaction-analytics`. Baseline `66e4363b028bc8aa7e82411c97e3b680d96c82b0`, tree `7bdd96146889f72726a0debe532b646b0900ed51`. Jeff alone merges and pushes main. No Actions, PRs, hosted testing, deployment, or other GitHub workflow features. Branches for 5.1 and 5.2 only. No accepted warehouse/generator/notebook business logic changes. Apply `docs/metrics.md`, `config/contracts/warehouse.json`, the approved PROJECT_PLAN_V2.1 and Master Planner acceptance. This file freezes BI interfaces, not new business definitions. Escalate concrete conflicts rather than silently redefine or invent metrics. Source acceptance is not native certification.

## 1. Input provenance and refresh

Current reference environment `release-full`: PostgreSQL localhost:55433, database `aurelia_release_full`, role `aurelia_bi`, published `marts` only. Warehouse checkout `C:\projects\cruise-analytics-phase3`, accepted build `342711e1-8287-45eb-862e-7dad9bd15be9`, run `ca1ad89d-d6be-4ec9-921f-03a6ca4ed6ca`, cutoff `2026-01-30`, manifest `65c226c7dad98211abc03242637fba9a6c63cbb3d2464827c43369bcc747b3e7`. Warehouse source commit `4f8c239c7128b3813ced647c9c164ff41acb1573`, tree `64131a93e66879ebbd9490c09d551f5b99f58ca3`; analytical commit `16005ab42c3539e89a254d584f877746db11cbd8`, tree equals integrated tree. Package `Aurelia-Phase4-Remediated-Analytical-Findings.zip`, SHA256 `2b766f8f3b97dfa2a5a77600d88946631f27e116596f1380dfc081caea6023a0`. These identities are verification inputs, not permanent model constants or hard-coded metric values. Owner verifies current accepted warehouse using its owning checkout, no bypass of existing guards; no rebuild. Future certified runs may change identities only through an explicit new receipt. A historical warehouse source commit with identical warehouse code need not equal the current main SHA.

Project: `powerbi/OnboardRevenue.pbip`; `powerbi/OnboardRevenue.SemanticModel/`; `powerbi/OnboardRevenue.Report/`. Import only. Model partitions use parameters `WarehouseServer`, `WarehouseDatabase`, `AnalyticalImportRoot` and validated import metadata. Desktop supplies credentials; never write credentials, connection passwords, local caches, raw data, or private configurations into Git. Owner executes native refresh against the verified local environment. Preserve PBIP/TMDL and a minimal empty report shell; Jeff personally creates all eight pages. Explicitly record Desktop build and actual compatibility/format constraints; no claim of native parsing without Desktop.

## 2. Warehouse-backed model tables

Names/columns exactly match `config/contracts/warehouse.json` and actual published SQL. Use explicit projections of required fields; do not create relationships using labels or guessing keys. Monetary inputs use fixed decimal with exact cents; counts use whole numbers; ratios/CI use double precision as appropriate. Hide technical keys, raw numeric fact fields used solely by measures, and diagnostics not intended for ad hoc slicing. Keep unknown/null distinct from zero. Validate one-row lookup joins before import. No `fct_guest_cruise_day` import; independent SQL tests may query it. Do not import raw/staging/intermediate/control. Do not import guest identity/version dimensions as unfiltered fleet-wide tables; keep the needed hidden keys in facts and obtain transaction-time tier with a validated many-to-one version lookup in the transaction projection. No guest-name or passenger profile report is needed.

Core facts: `fct_transaction_line`, `fct_sailing_day`, `mart_bi_pcd_aggregate`, `fct_guest_sailing`, `fct_survey_response`, `fct_venue_rating`, `fct_budget_allocated`, `fct_campaign_exposure`. Supporting tables: `mart_sailing_day_context`, `mart_venue_operations`, `mart_financial_posting_daily`, `mart_budget_reconciliation`, `mart_warehouse_quality`. `fct_promotion_evaluation`, `mart_promotion_measurement`, `mart_promotion_assignment_observations` and `mart_financial_recognition_vintage` remain SQL evidence sources; use accepted analytical exports for statistical estimates rather than importing an alternate unqualified evaluation fact. All source queries read-only and use published marts.

Conformed dimensions: `dim_ship`, `dim_itinerary`, `dim_sailing`, `dim_date`, `dim_hour`, `dim_loyalty_tier`, `dim_cabin_category`, `dim_party_type`, `dim_channel` (booking channel), `dim_venue`, `dim_product`, `dim_revenue_center`, `dim_campaign`, `dim_promotion`, `dim_budget_version`, `dim_issue_type`. Role copies: `dim_embark_date`, `dim_purchase_date`, `dim_posting_date`, `dim_received_date`, `dim_rated_service_date`, `dim_transaction_channel`, `dim_transaction_loyalty_tier`. Each role copy retains original key and column names from its source dimension. `dim_day_type[day_type]` has embark/sea/port/debark. `dim_arm[arm]` has control/treatment; validate actual permitted source values. Mark `dim_date` and date-role copies on contiguous `operational_date`; disable auto date/time. `dim_promotion`/`dim_campaign` remain independent dimensions to facts; no second path via promotion. Merge labels only by verified unique keys from `mart_venue_labels`, `mart_product_labels`, `mart_promotion_labels`; add `venue_name`, `product_name`, `offer_name`, `campaign_channel`, etc. from actual columns. For campaign labels derive unique campaign-key lookup; fail on inconsistent label, never select arbitrary row.

Derived BI-only columns (do not alter source schema): `guest_sailing_id` = unambiguous concatenation of guest_key and sailing_key in transaction, guest-sailing and survey facts (hidden); transaction `eligible_guest_sailing` via unique guest-sailing lookup and `precruise_purchase` using positive_completed_purchase AND purchase_at < dim_sailing.embark_at; `transaction_loyalty_tier_key` via transaction_guest_version_key lookup. Add `day_type` from unique (sailing_key,date_key) context to transactions (service_date_key), PCD, budget and venue operations; retain existing day_type where present. Add `revenue_center_key` on venue operations and venue ratings via unique effective venue_key; add `rated_service_date_key` from rated_service_date. Derivations are only keys/flags for filtering, not replacement financial logic. Validate coverage; no inner join that drops source rows. Optional labels do not change certified grains.

## 3. Frozen active relationship matrix

All relationships one-to-many, active, one-way from left dimension to right table. Use the key named below; all other paths absent. Direct ship_key is retained on ship-bearing facts for security and reconciliation, NOT a second active ship path. Role copies use their source key on the one side. No fact-to-fact relationships, many-to-many, bidirectional filters, or implicit auto-detected relationships.

| One side/key | Many side/key |
|---|---|
| dim_ship.ship_key | dim_sailing.ship_key |
| dim_itinerary.itinerary_key | dim_sailing.itinerary_key |
| dim_embark_date.date_key | dim_sailing.embark_date_key |
| dim_sailing.sailing_key | fct_transaction_line, fct_sailing_day, mart_bi_pcd_aggregate, fct_guest_sailing, fct_survey_response, fct_venue_rating, fct_budget_allocated, fct_campaign_exposure, mart_sailing_day_context, mart_venue_operations, mart_financial_posting_daily: sailing_key |
| dim_date.date_key | fct_transaction_line.service_date_key; fct_sailing_day, mart_bi_pcd_aggregate, fct_budget_allocated, mart_sailing_day_context, mart_venue_operations: date_key; mart_financial_posting_daily.service_date_key |
| dim_purchase_date.date_key | fct_transaction_line.purchase_date_key |
| dim_posting_date.date_key | fct_transaction_line.posting_date_key; mart_financial_posting_daily.posting_date_key |
| dim_received_date.date_key | fct_survey_response.received_date_key |
| dim_rated_service_date.date_key | fct_venue_rating.rated_service_date_key |
| dim_day_type.day_type | fct_transaction_line, fct_sailing_day, mart_bi_pcd_aggregate, fct_budget_allocated, mart_sailing_day_context, mart_venue_operations: day_type |
| dim_hour.hour_key | fct_transaction_line.hour_key |
| dim_venue.venue_key | fct_transaction_line, fct_venue_rating, mart_venue_operations: venue_key |
| dim_product.product_key | fct_transaction_line.product_key |
| dim_revenue_center.revenue_center_key | fct_transaction_line, fct_budget_allocated, fct_venue_rating, mart_venue_operations, mart_budget_reconciliation: revenue_center_key |
| dim_budget_version.budget_version_key | fct_budget_allocated, mart_budget_reconciliation: budget_version_key |
| dim_ship.ship_key | mart_budget_reconciliation.ship_key |
| dim_loyalty_tier.loyalty_tier_key | fct_transaction_line, mart_bi_pcd_aggregate, fct_guest_sailing, fct_survey_response, fct_venue_rating: embark_loyalty_tier_key |
| dim_cabin_category.cabin_category_key | same five tables: cabin_category_key |
| dim_party_type.party_type_key | same five tables: party_type_key |
| dim_channel.channel_key | fct_transaction_line.booking_channel_key; mart_bi_pcd_aggregate, fct_guest_sailing, fct_survey_response, fct_venue_rating: channel_key |
| dim_transaction_channel.channel_key | fct_transaction_line.channel_key |
| dim_transaction_loyalty_tier.loyalty_tier_key | fct_transaction_line.transaction_loyalty_tier_key |
| dim_issue_type.issue_type_key | fct_venue_rating.issue_type_key |
| dim_campaign.campaign_key | fct_campaign_exposure.campaign_key |
| dim_promotion.promotion_key | fct_campaign_exposure.promotion_key |
| dim_arm.arm | fct_campaign_exposure.arm |

`mart_warehouse_quality` and analytical imports are disconnected, with explicit RLS and scope-aware readouts. Do not link nullable fleet summary keys to dim_ship with a standard active relationship; otherwise fleet rows disappear or leak incorrectly. No date relationship from a daily slicer to whole-sailing cohort metrics or precomputed experiment estimates. Campaign eligibility window filtering is restricted to whole-sailing cohort and complete supported windows; no inferred transaction-date filters. If an assignment-window date slicer is needed, escalate exact source date-role semantics before adding it. `mart_sailing_day_context` supplies planned-day coverage and sailing-day attributes, not guest denominator measures. A date relationship to a version issue date is not a budget reporting-date relationship. Revenue-center and venue independent direct fact paths intentionally do not cross-filter dimension tables; use verified display labels and guard incompatible contexts, not ambiguity.

## 4. Metric identity and behavior

Home `_Measures`; exact names from docs/metrics.md below. All retained metrics must be implemented and tested or explicitly dependency-blocked (not silently omitted). SHOULD campaign funnel retained. Cross-sell retained as certified precomputed complementary-pair result, not an invented dynamic population. Add support measures with exact names in next paragraph. Descriptions, display folders, format strings, controlled blank reasons and accessibility labels. Money sum fixed decimal; ratios recompute numerator/denominator, never averages of rates. Distinct identities at requested scope. Valid no activity zero when supported; missing, unsupported, undefined or zero denominator as registry specifies => BLANK (not zero). Hidden fact-column filters cannot bypass guards. Detect unsupported dimension filtering at both visual and slicer context, including indirect filters, multi-selection, subtotals and drillthrough; do not use ISFILTERED alone on one visible label as universal protection. RLS is not a user-selected unsupported filter. No universal REMOVEFILTERS that silently makes invalid scopes appear supported.

Registry measures: `gross_sales`, `discount_amount`, `sales_after_discounts`, `refund_amount`, `net_revenue`, `tax_collected`, `cogs`, `gross_profit`, `contribution_margin`, `contribution_margin_pct`, `pcd`, `apcd`, `occupancy_pct`, `revenue_per_pcd`, `revenue_per_apcd`, `penetration`, `atv`, `spend_per_spender`, `revenue_vs_budget_pct`, `revenue_yoy_pct`, `campaign_reach`, `exposure_rate`, `engagement_rate`, `redemption_rate`, `conversion_rate`, `incremental_conversion`, `incremental_conversion_count`, `cross_sell_rate`, `precruise_purchase_rate`, `promotion_window_uplift_pct`, `cannibalisation`, `incremental_net_revenue`, `incremental_contribution_margin`, `campaign_roi`, `nps`, `csat_avg`, `csat_top2_pct`, `survey_response_rate`.

Support names: `net_adjustment`, `other_variable_cost`, `completed_receipts`, `eligible_guest_sailings`, `purchasing_guest_sailings`, `survey_responses`, `budget_amount`, `budget_variance_usd`, `campaign_eligible`, `campaign_engaged`, `campaign_redeemed`, `campaign_converted`, `venue_csat_avg`, `venue_rating_count`, `reservations_requested`, `reservations_fulfilled`, `lost_reservations`, `reservation_fulfillment_rate`, `available_capacity`, `planned_capacity`, `capacity_availability_rate`, `average_wait_minutes`, `posting_net_amount`, `forecast_revenue`, `forecast_lower`, `forecast_upper`, `analytical_point_estimate`, `analytical_lower`, `analytical_upper`, `analytical_status` (typed as applicable). For generic analytical readouts, use named source-specific measure variants if needed, with original metric_id and export name in descriptions; do not overload a single ambiguous measure. Agent 5.1 documents exact final support-measure inventory and any necessary additional UI helpers; Agent 5.2 tests all shared names, plus later accepted helpers. No renamed registry IDs.

- Financial measures use recognized event columns and original service date; distinguish net adjustment, positive refund magnitude, tax excluded, COGS signed, variable cost, commissions and net gaming. Receipt count distinct receipt_id with completed_sale_receipt. Penetration counts distinct eligible purchasing guest-sailings using positive_completed_purchase; denom eligible guest-sailings, not purchaser population. Use whole-sailing embark cohort for penetration and precruise rate; arbitrary service day blank. Venue/product filters may restrict purchaser numerator only where registry permits. Spend per spender uses aligned eligible purchasing guest-sailings, not transaction event counts. ATV includes net refunds in numerator and valid completed receipts only in denominator. Financial service-role metrics cannot silently switch to purchase/posting/received dates; separate explicitly labeled posting controls using mart_financial_posting_daily. Use independently reconciled registry definitions.
- PCD = integer sum of aggregate; denominator includes nonspenders. Venue/revenue center context may keep unchanged eligible denominator as authorized; product/hour/individual guest/transaction-tier/channel, arbitrary unsupported roles and debark-only yield are blank. APCD/occupancy disallow guest segment, venue/hour and unsupported context. Revenue per PCD recompute with compatible numerator; revenue per APCD same registry. Date-period slicers on `dim_date` align service and operational date. Whole-sailing cohort uses `dim_embark_date` or sailing selection, not arbitrary service-day. Include boundary/cross-month, weighted totals, zero denominator, zero-spend tests. YoY comparable equivalent calendar windows, no incomplete/zero prior baseline; single noncomparable sailing filter blank rather than unrelated prior sailing.
- Budget family selector uses `dim_budget_version[budget_version]` with exactly one valid named family and its consistent version_type (e.g. approved-v1 + approved), issue_date <= cutoff. Do not require one surrogate version key across months or add multiple families. Source approved coverage uses expected planned sailing-days x revenue centers from mart_sailing_day_context (eligible_cruise_day, non-debark, planned_guest_count>0), compare exact allocated keys and multiplicity for selected valid version, reject missing/duplicate/unexpected keys; retain service-day numerator including eligible recognized revenue outside planned-day coverage as in certified BUDGET query. Use same source semantics for revised family; never silently pick latest or coalesce missing budget to zero. Guard venue/product/segment/guest/hour/campaign and unsupported filters. All money exact cents, revenue vs budget % blank if zero/missing/invalid. Any need for a new helper projection requires documented key/grain, not warehouse mutation; coverage can be computed from imported context/allocated keys. SQL oracle derives independent expected calendar and allocation set.
- Campaign funnel counts unique eligible guest-instance-sailings, exposed, engaged/redeemed among exposed, converted among assigned, arms separated for conversion. Explicit denominators; no averaging rates or dedup across disjoint instances as guests. Scope ship, sailing, campaign/promotion, arm and complete eligible cohort. Segment/day/hour/venue filters unsupported unless explicitly certified. Marketing incremental metrics use certified analytical scope, not naive treatment-minus-control across incomparable strata. If retained incremental_conversion / incremental_conversion_count lack a certified matched counterfactual outcome in published evidence, preserve governed blank and report an explicit blocked metric dependency to Guiding Agent; do not invent a substitute or silently certify.
- Overall NPS/CSAT/top-two and response rate only canonical eligible response/guest-sailing whole-sailing cohort; same four segment keys. NPS aggregate promoters 9–10 minus detractors 0–6 / valid responses * 100, individual recommendation score never called NPS. Response rate counts distinct eligible responded / eligible; 0 with positive base/no responders. Survey measures blank under venue/product/center/issue/hour, transaction role, campaign, arbitrary service date, received/rated-service dates. Venue CSAT/count separately labeled from fct_venue_rating; no response denominator duplication. Operational rates weighted counts; mean wait as declared record-level mean, label and reconcile. E9 paid purchase conversion deterioration not established; distinguish fulfillment conversion.

## 5. Analytical import and scope contract

All 43 CSV/JSON pairs and 90 artifact hashes are verified as input evidence, not recomputed statistics. Keep original column names, row values, grain, method, unit, status, coverage, uncertainty, limitations, provenance. Agent 5.2 validates owner-supplied package and receipts, extracts JSON exact bytes into a new external local directory `C:\projects\aurelia-phase5-imports\<build_id>` with filenames `<export_name>.json` (no notebook or CSV copy required for refresh). Publish atomic `import_manifest.json` there with `schema_version: 1`, `status: validated`, `identity` equal to common export identity, `package_sha256`, `exports` mapping export name -> `{file,sha256,row_count,columns}`. Reject duplicate paths/names, traversal, stale/mixed identities, missing columns, invalid rows/nulls, hash/count mismatch, CSV/JSON parity failure and unaccepted build. Use new directory per build; no silent overwrite. Treat accepted package as evidence, do not hardcode reference numerical estimates. Verify all receipt artifact hashes including notebooks. Canonical import M reads the validated manifest and JSON `rows`, checks file schema/count/provenance and matches the owner-verified warehouse metadata; explicitly cast types (null remains null, decimal strings parse culture-invariant, money where truly exact cents; estimated values retain unrounded numeric precision). `AnalyticalImportRoot` external, no absolute per-user path embedded as production source logic. Agent 5.2 owns validation utility and schema contract; Agent 5.1 owns M and TMDL. Both use this interface. Native owner runner verifies active warehouse identity immediately before refresh; BI role cannot query control. No claim of refresh certification from static files alone.

All result tables use `a_` + original export name and are disconnected; source schema appendix below. Do not create unsupported row-level reaggregation or join a mixed-grain export into facts. Ship null means fleet-only (not unknown ship) for analytical rows; only authorized full-fleet director can access those rows. A ship-specific row must match selected ship and allowed RLS scope. Estimates select one exact compatible row by declared scope/grain/metric/outcome/component/estimand/other key columns; return blank if ambiguous or unsupported. Fleet estimate must be selected from certified fleet row, not sum ship estimates or confidence bounds. Explicit guards for page slicers and all unsupported dimensions, including date/segment/venue/sailing where not in declared filter_scope/valid_filter_scope. Use controlled visual-level selector/readout; hide raw estimates from default summarization. For fixed comparative case studies that span both ships (E9 DiD etc.), show fleet-only under full-fleet authority, suppress under restricted roles. For ship-grained additive forecast revenue, sum compatible ship/month point forecasts; forecast bands remain ship/month only, no fleet or quarterly CI by summing bounds. Q1 2026 historical scenario, not current outlook. Validate exact row identities and source values against package. Generic readouts should be explicit per-export table, not arbitrary cross-export totals. If any table lacks ship_key treat as fleet-only unless demonstrably static public definition; do not infer ship from labels.

E4: preserve `placebo_failure_requires_review`, eligible-size balance, supported 160 treatment/181 control design, clustered intervals and volume/revenue placebo. No definitive causal claim or unapproved placebo subtraction. E5: preserve all capacity/eligible-preperiod coverage, structural exclusion, missing/mismatch flags; contribution CI crosses zero, no conclusive positive profitability. Retail: 28 unsupported treatment instances; coverage disclosure, no fabricated estimates. E9: operational and budget evidence observational, distinguish post-onset -29.35% budget shortfall vs deterioration in attainment, no unsupported paid conversion mechanism. E10/E11 associations; recommendation score not individual NPS. Forecast historical, vintage limits and empirical bands not calibrated 95% prediction intervals. The numbers here are reference-run verification evidence, not hardcoded chart values. `n01_quality` unavailable means unavailable, never mark all Q1–Q14 as passed based on null counts. Use actual receipts, certified quality outputs and explicit unresolved statistical release status.

## 6. Security contract

Single dynamic role `Ship Manager`, disconnected hidden `security_ship_access` with `user_identity` and `ship_key`; case-normalized identities `director@aurelia.example` (both ships), `dawn.manager@aurelia.example` (Dawn only), `horizon.manager@aurelia.example` (Horizon only); `unknown@aurelia.example` unmapped. Derive real ship keys from verified dim_ship IDs (inspect exact source values), never hardcode surrogate guesses. `USERPRINCIPALNAME()` normalized exact match; no permissive fallback. Filter security mapping to current identity itself. RLS on dim_ship, propagate through dim_sailing and active paths; verify direct fact-level ship keys match. Direct row security on ship-bearing dimensions not covered by that path (dim_venue and dim_product enriched with ship_key); restrict ship-specific labels; genuinely global product entries may be visible only to an authorized mapped role if demonstrably shared, else suppress. Direct RLS on all analytical and disconnected ship-bearing/nullable scope tables, including quality; fleet rows require authorization for ALL actual fleet ships, not an arbitrary count or report filter; unknown sees no business rows. Verify every relevant dimension/fact/export, not just measure cards; raw table queries, totals, drillthrough and tooltips. Hide access map but do not rely on hiding for security. Static public definitions may remain visible; no fleet metrics under unknown identity. Never rely solely on measure filters or UI hiding for row security. Desktop View as role / Other user tests; no service security certification.

## 7. Independent verification and file ownership

Agent 5.1 exclusively: PBIP project, SemanticModel/TMDL and M, minimal report shell only, theme JSON under `powerbi/theme/`, model documentation `docs/powerbi_model.md`, narrowly needed local cache ignore rules. No report pages authored beyond necessary blank shell. Agent 5.2 exclusively: `powerbi/contracts/` (this common contract and machine-readable validation schemas), `powerbi/dax_queries/`, `tests/reconciliation/`, `scripts/phase5_*`, `docs/reconciliation.md`, `docs/powerbi_verification.md`. No TMDL or report-shell writes by 5.2; 5.1 does not change SQL oracle/verification tests. Do not modify existing accepted files except explicitly scoped .gitignore by 5.1 if needed. No common-file collisions. No generated local evidence committed except sanitized, approved small fixtures. Each agent creates branch from exact baseline, publishes source and concise final report addressed to Guiding Agent only. Routine interface questions resolved by contract; material metric/grain changes or unresolvable dependencies listed for Master Planner; continue other work. No agent merges main, no PRs or Actions. Jeff executes owner-native tests, Desktop refresh and report construction.

Reconcile all registry and retained support measures independently against read-only published marts (expected results derived from source semantics, not DAX). Exact cents/counts; ratio/estimate compare unrounded relative <=0.01% when meaningful, document absolute tolerance near zero before running. Context matrix: fleet, each ship, single/multi sailing, month/quarter/year, cross-month, center/venue/product, four embarkation segments, unsupported combinations, zero purchase/zero survey/zero denominator/missing version, weighted totals, prior-year comparable completeness, distinct identities, role date behavior, PCD aggregate vs detailed guest-days, RLS positive/negative and exact fleet-estimate scope. Preserve expected vs actual, context, metric_id, status, tolerances, SQL/query identity and source run. Test exact null vs zero and unsupported filter blanks; do not compare rounded visual values. Record benchmarks not performance SLA. Independent analytical expected values from original certified JSON and exact estimand row selection; do not regenerate bootstrap or use DAX as SQL oracle. SQL evidence for populations, capacity, support and financial controls separately. Provide local DAX Query View files and export comparison utility; no fabricated Desktop outputs. Keep tests deterministic; use bounded synthetic fixtures for validators plus actual owner-native verification. All eight pages must be built personally by Jeff. Do not certify Phase 5 until all Master Planner native gates pass. Final v1.0 release still blocked on independent-seed, controlled recovery, null-effect, unprofitable-promotion, Claude private holdout audit and later fresh reproducibility; deferred not waived.

## 8. Exact analytical import schema appendix

The following lists the original JSON column order from the accepted package, including common provenance columns. Each export is imported with its own original grain and `a_` table name. Expected row counts describe this accepted build only. Source JSON types below are observed, not a guarantee of every future valid value; explicit types must be documented using semantics (not guess from first row). Null always preserved. No statistical findings rederived from truth parameters.

### a_n01_inventory

Archive path: `01_data_profile/n01_inventory.json`. Reference rows: 42.

| Column | Observed non-null JSON types |
|---|---|
| `layer` | str |
| `relation` | str |
| `row_count` | float |
| `status` | str |
| `grain` | str |
| `filter_scope` | str |
| `ship_key` | All null in reference run |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_date_roles

Archive path: `01_data_profile/n01_date_roles.json`. Reference rows: 6.

| Column | Observed non-null JSON types |
|---|---|
| `date_role` | str |
| `first_date` | str |
| `last_date` | str |
| `observed_count` | int |
| `grain` | str |
| `filter_scope` | str |
| `ship_key` | All null in reference run |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_coverage

Archive path: `01_data_profile/n01_coverage.json`. Reference rows: 3.

| Column | Observed non-null JSON types |
|---|---|
| `first_service_date` | str |
| `last_service_date` | str |
| `sailing_count` | int |
| `ship_count` | int |
| `eligible_guest_sailings` | int |
| `guest_count` | int |
| `operational_day_rows` | int |
| `ship_key` | str |
| `ship_id` | str |
| `grain` | str |
| `filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_missingness

Archive path: `01_data_profile/n01_missingness.json`. Reference rows: 24.

| Column | Observed non-null JSON types |
|---|---|
| `relation` | str |
| `field` | str |
| `row_count` | int |
| `missing_count` | int |
| `missing_fraction` | str |
| `status` | str |
| `limitation` | str |
| `grain` | str |
| `filter_scope` | str |
| `ship_key` | All null in reference run |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_reconciliation

Archive path: `01_data_profile/n01_reconciliation.json`. Reference rows: 14.

| Column | Observed non-null JSON types |
|---|---|
| `control_id` | str |
| `observed` | int, str |
| `expected` | int, str |
| `difference` | int, str |
| `exception_count` | int |
| `status` | str |
| `grain` | str |
| `filter_scope` | str |
| `ship_key` | All null in reference run |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_quality

Archive path: `01_data_profile/n01_quality.json`. Reference rows: 18.

| Column | Observed non-null JSON types |
|---|---|
| `rule_id` | str |
| `source` | str |
| `ship_key` | str |
| `outcome` | str |
| `affected_count` | float |
| `evidence_scope` | str |
| `grain` | str |
| `filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_commercial

Archive path: `01_data_profile/n01_commercial.json`. Reference rows: 8,946.

| Column | Observed non-null JSON types |
|---|---|
| `scope_label` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | int, str |
| `denominator` | int, str |
| `point_estimate` | int, str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `ship_key` | str |
| `sailing_key` | str |
| `revenue_center_key` | str |
| `venue_key` | str |
| `product_key` | str |
| `day_type` | str |
| `hour_key` | str |
| `month` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_budget

Archive path: `01_data_profile/n01_budget.json`. Reference rows: 4,379.

| Column | Observed non-null JSON types |
|---|---|
| `covered_days` | int |
| `invalid_days` | int |
| `variance_usd` | str |
| `budget_version` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | str |
| `denominator` | str |
| `point_estimate` | str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `ship_key` | str |
| `sailing_key` | str |
| `revenue_center_key` | str |
| `month` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_yoy

Archive path: `01_data_profile/n01_yoy.json`. Reference rows: 114.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `month` | str |
| `prior_month` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | str |
| `denominator` | str |
| `point_estimate` | str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | All null in reference run |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_purchases

Archive path: `01_data_profile/n01_purchases.json`. Reference rows: 1,077.

| Column | Observed non-null JSON types |
|---|---|
| `metric_id` | str |
| `unit` | str |
| `numerator` | int |
| `denominator` | int |
| `point_estimate` | str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `ship_key` | str |
| `sailing_key` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_operations

Archive path: `01_data_profile/n01_operations.json`. Reference rows: 15,268.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `revenue_center_key` | str |
| `month` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | int, str |
| `denominator` | float |
| `point_estimate` | int, str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `venue_key` | str |
| `period` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_segments

Archive path: `01_data_profile/n01_segments.json`. Reference rows: 480.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `segment_type` | str |
| `segment_key` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | int, str |
| `denominator` | float |
| `point_estimate` | int, str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_segment_adjusted

Archive path: `01_data_profile/n01_segment_adjusted.json`. Reference rows: 12.

| Column | Observed non-null JSON types |
|---|---|
| `segment_type` | str |
| `segment_key` | str |
| `reference_segment_key` | str |
| `sailing_clusters` | int |
| `metric_id` | str |
| `unit` | str |
| `numerator` | All null in reference run |
| `denominator` | All null in reference run |
| `point_estimate` | float |
| `ci_lower` | float |
| `ci_upper` | float |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `ship_key` | All null in reference run |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_spend_distribution

Archive path: `01_data_profile/n01_spend_distribution.json`. Reference rows: 14.

| Column | Observed non-null JSON types |
|---|---|
| `spend_band` | str |
| `ship_key` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | int |
| `denominator` | int |
| `point_estimate` | str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_cross_sell

Archive path: `01_data_profile/n01_cross_sell.json`. Reference rows: 6.

| Column | Observed non-null JSON types |
|---|---|
| `first_center` | str |
| `second_center` | str |
| `first_only_guest_sailings` | int |
| `metric_id` | str |
| `unit` | str |
| `numerator` | int |
| `denominator` | int |
| `point_estimate` | str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `ship_key` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_spa

Archive path: `01_data_profile/n01_spa.json`. Reference rows: 8.

| Column | Observed non-null JSON types |
|---|---|
| `day_type` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | float, str |
| `denominator` | float, int, str |
| `point_estimate` | float, str |
| `ci_lower` | float |
| `ci_upper` | float |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `ship_key` | str |
| `sailing_clusters` | float |
| `sea_days` | float |
| `port_days` | float |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_dining_revenue

Archive path: `01_data_profile/n01_dining_revenue.json`. Reference rows: 160.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `month` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | str |
| `denominator` | float |
| `point_estimate` | str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `period` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_dining_budget

Archive path: `01_data_profile/n01_dining_budget.json`. Reference rows: 80.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `period` | str |
| `covered_days` | int |
| `invalid_days` | int |
| `revenue_center_key` | str |
| `revenue_center` | str |
| `budget_version` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | str |
| `denominator` | str |
| `point_estimate` | str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `month` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_dining_ratings

Archive path: `01_data_profile/n01_dining_ratings.json`. Reference rows: 308.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `month` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | int |
| `denominator` | int |
| `point_estimate` | str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `period` | str |
| `venue_key` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n01_dining_comparison

Archive path: `01_data_profile/n01_dining_comparison.json`. Reference rows: 20.

| Column | Observed non-null JSON types |
|---|---|
| `sailing_clusters` | int |
| `comparison` | str |
| `onset` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | All null in reference run |
| `denominator` | All null in reference run |
| `point_estimate` | float |
| `ci_lower` | float |
| `ci_upper` | float |
| `sample_size` | float |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `guest_clusters` | float |
| `treated_n` | float |
| `comparison_n` | float |
| `ship_key` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_promotion_campaign_funnel

Archive path: `02_promotion_uplift/promotion_campaign_funnel.json`. Reference rows: 12.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `promotion_key` | str |
| `campaign_key` | str |
| `campaign_channel` | str |
| `arm` | str |
| `eligible_assigned` | int |
| `unique_guests` | int |
| `assignment_units` | int |
| `independent_sailings` | int |
| `unique_reached_guests` | int |
| `exposed` | int |
| `exposed_rate` | float |
| `engaged` | int |
| `engaged_rate` | float |
| `redeemed` | int |
| `redeemed_rate` | float |
| `converted` | int |
| `converted_rate` | float |
| `conversion_among_reached` | float |
| `status` | str |
| `offer_name` | str |
| `grain` | str |
| `method` | str |
| `units` | str |
| `uncertainty` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_promotion_evaluation

Archive path: `02_promotion_uplift/promotion_evaluation.json`. Reference rows: 36.

| Column | Observed non-null JSON types |
|---|---|
| `scope_level` | str |
| `ship_key` | str |
| `promotion_key` | str |
| `campaign_key` | str |
| `component_type` | str |
| `status` | str |
| `treatment_sailings` | int |
| `control_sailings` | int |
| `independent_clusters` | int |
| `treatment_units` | int |
| `instance_count` | int |
| `treated_eligible_assignments` | int |
| `control_eligible_assignments` | int |
| `posted_scope_cost` | str |
| `observed_net_revenue` | str |
| `counterfactual_net_revenue` | str |
| `observed_margin` | str |
| `counterfactual_margin` | str |
| `execution_cost` | str |
| `incremental_revenue` | str |
| `incremental_margin` | str |
| `roi` | str |
| `revenue_uplift_rate` | str |
| `revenue_lower` | str |
| `revenue_upper` | str |
| `margin_lower` | str |
| `margin_upper` | str |
| `roi_lower` | str |
| `roi_upper` | str |
| `max_abs_eligible_size_smd` | float |
| `undefined_balance_strata` | float |
| `supported_treatment_instances` | int |
| `unsupported_treatment_instances` | int |
| `unsupported_no_control_evidence_instances` | int |
| `unsupported_insufficient_control_instances` | int |
| `unsupported_other_instances` | int |
| `no_eligible_instances` | int |
| `offer_name` | str |
| `causal_interpretation_status` | str |
| `grain` | str |
| `method` | str |
| `uncertainty` | str |
| `units` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_promotion_diagnostics

Archive path: `02_promotion_uplift/promotion_diagnostics.json`. Reference rows: 36.

| Column | Observed non-null JSON types |
|---|---|
| `scope_level` | str |
| `ship_key` | str |
| `promotion_key` | str |
| `campaign_key` | str |
| `component_type` | str |
| `status` | str |
| `treatment_sailings` | int |
| `control_sailings` | int |
| `minimum_cluster_sailings_per_arm` | int |
| `minimum_guest_assignments_per_arm` | int |
| `minimum_guest_sailings_per_arm` | int |
| `undefined_balance_strata` | float |
| `max_abs_eligible_size_smd` | float |
| `supported_treatment_instances` | int |
| `unsupported_treatment_instances` | int |
| `unsupported_no_control_evidence_instances` | int |
| `unsupported_insufficient_control_instances` | int |
| `unsupported_other_instances` | int |
| `no_eligible_instances` | int |
| `grain` | str |
| `method` | str |
| `units` | str |
| `uncertainty` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_promotion_instance_support

Archive path: `02_promotion_uplift/promotion_instance_support.json`. Reference rows: 2,024.

| Column | Observed non-null JSON types |
|---|---|
| `instance_id` | str |
| `promotion_key` | str |
| `campaign_key` | str |
| `ship_key` | str |
| `sailing_key` | str |
| `comparison_supported` | bool |
| `treatment_units` | int |
| `minimum_control_units` | int |
| `minimum_control_sailings` | int |
| `posted_execution_cost` | str |
| `comparison_status` | str |
| `support_failure_reason` | str |
| `grain` | str |
| `method` | str |
| `units` | str |
| `uncertainty` | str |
| `valid_filter_scope` | str |
| `status` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_promotion_measurement

Archive path: `02_promotion_uplift/promotion_measurement.json`. Reference rows: 48.

| Column | Observed non-null JSON types |
|---|---|
| `scope_level` | str |
| `ship_key` | str |
| `promotion_key` | str |
| `campaign_key` | str |
| `effect_code` | str |
| `component_type` | str |
| `outcome` | str |
| `estimand` | str |
| `denominator_basis` | str |
| `treatment_sailings` | int |
| `control_sailings` | int |
| `independent_sailings` | int |
| `treated_eligible_assignments` | int |
| `control_eligible_assignments` | int |
| `measurement_rows` | int |
| `covered_rows` | int |
| `treatment_paid_receipts` | float |
| `control_paid_receipts` | float |
| `capacity_status` | str |
| `discount_status` | str |
| `discounted_sales` | float |
| `off_rate_sales` | float |
| `status` | str |
| `observed` | str |
| `counterfactual` | str |
| `estimate` | str |
| `lower` | float |
| `upper` | float |
| `estimand_scope` | str |
| `supported_treatment_instances` | int |
| `unsupported_treatment_instances` | int |
| `unsupported_no_control_evidence_instances` | int |
| `unsupported_insufficient_control_instances` | int |
| `unsupported_other_instances` | int |
| `no_eligible_instances` | int |
| `adequate_capacity_instances` | float |
| `constrained_capacity_instances` | float |
| `missing_capacity_instances` | float |
| `full_placebo_rows` | float |
| `full_placebo_covered_rows` | float |
| `expected_placebo_rows` | float |
| `structurally_unavailable_rows` | float |
| `eligible_preperiod_rows` | float |
| `eligible_preperiod_covered_rows` | float |
| `unverified_preperiod_rows` | float |
| `unexpected_incomplete_rows` | float |
| `placebo_population_mismatch_instances` | float |
| `grain` | str |
| `method` | str |
| `units` | str |
| `uncertainty` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_promotion_placebo

Archive path: `02_promotion_uplift/promotion_placebo.json`. Reference rows: 18.

| Column | Observed non-null JSON types |
|---|---|
| `scope_level` | str |
| `ship_key` | str |
| `promotion_key` | str |
| `campaign_key` | str |
| `effect_code` | str |
| `component_type` | str |
| `outcome` | str |
| `estimand` | str |
| `denominator_basis` | str |
| `treatment_sailings` | int |
| `control_sailings` | int |
| `independent_sailings` | int |
| `treated_eligible_assignments` | int |
| `control_eligible_assignments` | int |
| `measurement_rows` | int |
| `covered_rows` | int |
| `treatment_paid_receipts` | float |
| `control_paid_receipts` | float |
| `capacity_status` | str |
| `discount_status` | str |
| `discounted_sales` | float |
| `off_rate_sales` | float |
| `status` | str |
| `observed` | str |
| `counterfactual` | str |
| `estimate` | str |
| `lower` | float |
| `upper` | float |
| `estimand_scope` | str |
| `supported_treatment_instances` | int |
| `unsupported_treatment_instances` | int |
| `unsupported_no_control_evidence_instances` | int |
| `unsupported_insufficient_control_instances` | int |
| `unsupported_other_instances` | int |
| `no_eligible_instances` | int |
| `adequate_capacity_instances` | float |
| `constrained_capacity_instances` | float |
| `missing_capacity_instances` | float |
| `full_placebo_rows` | float |
| `full_placebo_covered_rows` | float |
| `expected_placebo_rows` | float |
| `structurally_unavailable_rows` | float |
| `eligible_preperiod_rows` | float |
| `eligible_preperiod_covered_rows` | float |
| `unverified_preperiod_rows` | float |
| `unexpected_incomplete_rows` | float |
| `placebo_population_mismatch_instances` | float |
| `reference_null` | int |
| `diagnostic_status` | str |
| `grain` | str |
| `method` | str |
| `units` | str |
| `uncertainty` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_promotion_overlap

Archive path: `02_promotion_uplift/promotion_overlap.json`. Reference rows: 12.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `promotion_key` | str |
| `campaign_key` | str |
| `arm` | str |
| `eligible_assignments` | int |
| `overlapping_treatment_assignments` | int |
| `overlap_rate` | float |
| `status` | str |
| `grain` | str |
| `method` | str |
| `units` | str |
| `uncertainty` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_promotion_commercial_context

Archive path: `02_promotion_uplift/promotion_commercial_context.json`. Reference rows: 12.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `window_label` | str |
| `sailings_with_events` | int |
| `observed_sale_receipts` | int |
| `observed_sale_units` | str |
| `observed_net_revenue` | str |
| `status` | str |
| `grain` | str |
| `method` | str |
| `units` | str |
| `uncertainty` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_promotion_spa_capacity

Archive path: `02_promotion_uplift/promotion_spa_capacity.json`. Reference rows: 2.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `sailings` | int |
| `operation_records` | int |
| `available_capacity` | int |
| `planned_capacity` | int |
| `reservations_requested` | int |
| `reservations_fulfilled` | int |
| `lost_reservations` | int |
| `status` | str |
| `grain` | str |
| `method` | str |
| `units` | str |
| `uncertainty` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n03_satisfaction_metrics

Archive path: `03_satisfaction_vs_spend/n03_satisfaction_metrics.json`. Reference rows: 1,880.

| Column | Observed non-null JSON types |
|---|---|
| `metric_id` | str |
| `unit` | str |
| `numerator` | int |
| `denominator` | int |
| `point_estimate` | str |
| `ci_lower` | float |
| `ci_upper` | float |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `sailing_clusters` | int |
| `ship_key` | str |
| `sailing_key` | str |
| `embark_month` | str |
| `itinerary_key` | str |
| `embark_loyalty_tier_key` | str |
| `cabin_category_key` | str |
| `party_type_key` | str |
| `channel_key` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n03_response_diagnostics

Archive path: `03_satisfaction_vs_spend/n03_response_diagnostics.json`. Reference rows: 375.

| Column | Observed non-null JSON types |
|---|---|
| `metric_id` | str |
| `unit` | str |
| `numerator` | float, int, str |
| `denominator` | float |
| `point_estimate` | str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `ship_key` | str |
| `survey_maturity` | str |
| `survey_responded` | bool |
| `embark_loyalty_tier_key` | str |
| `cabin_category_key` | str |
| `party_type_key` | str |
| `channel_key` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n03_score_spend

Archive path: `03_satisfaction_vs_spend/n03_score_spend.json`. Reference rows: 168.

| Column | Observed non-null JSON types |
|---|---|
| `score_band` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | str |
| `denominator` | float |
| `point_estimate` | float, str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `ship_key` | str |
| `recommendation_score` | float |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n03_spending_associations

Archive path: `03_satisfaction_vs_spend/n03_spending_associations.json`. Reference rows: 14.

| Column | Observed non-null JSON types |
|---|---|
| `sailing_clusters` | int |
| `metric_id` | str |
| `unit` | str |
| `numerator` | All null in reference run |
| `denominator` | All null in reference run |
| `point_estimate` | float |
| `ci_lower` | float |
| `ci_upper` | float |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `sensitivity` | str |
| `ship_key` | str |
| `guest_clusters` | float |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n03_venue_experience

Archive path: `03_satisfaction_vs_spend/n03_venue_experience.json`. Reference rows: 400.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `venue_key` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | int |
| `denominator` | int |
| `point_estimate` | str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `issue_type_key` | str |
| `issue_category` | str |
| `severity` | str |
| `revenue_center_key` | str |
| `revenue_center` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n03_issue_associations

Archive path: `03_satisfaction_vs_spend/n03_issue_associations.json`. Reference rows: 10.

| Column | Observed non-null JSON types |
|---|---|
| `issue_n` | float |
| `no_issue_n` | float |
| `sailing_clusters` | float |
| `metric_id` | str |
| `unit` | str |
| `numerator` | float |
| `denominator` | float |
| `point_estimate` | float, str |
| `ci_lower` | float |
| `ci_upper` | float |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `any_issue` | bool |
| `ship_key` | str |
| `guest_clusters` | float |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n03_issue_severity

Archive path: `03_satisfaction_vs_spend/n03_issue_severity.json`. Reference rows: 14.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `max_severity` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | int |
| `denominator` | int |
| `point_estimate` | str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `issue_count_band` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n03_dining_ratings

Archive path: `03_satisfaction_vs_spend/n03_dining_ratings.json`. Reference rows: 308.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `month` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | int |
| `denominator` | int |
| `point_estimate` | str |
| `ci_lower` | All null in reference run |
| `ci_upper` | All null in reference run |
| `sample_size` | int |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `period` | str |
| `venue_key` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_n03_dining_comparison

Archive path: `03_satisfaction_vs_spend/n03_dining_comparison.json`. Reference rows: 5.

| Column | Observed non-null JSON types |
|---|---|
| `sailing_clusters` | int |
| `comparison` | str |
| `onset` | str |
| `metric_id` | str |
| `unit` | str |
| `numerator` | All null in reference run |
| `denominator` | All null in reference run |
| `point_estimate` | float |
| `ci_lower` | float |
| `ci_upper` | float |
| `sample_size` | float |
| `method` | str |
| `grain` | str |
| `filter_scope` | str |
| `limitations` | str |
| `status` | str |
| `guest_clusters` | float |
| `treated_n` | float |
| `comparison_n` | float |
| `ship_key` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_forecast_vintage_risk

Archive path: `04_forecast/forecast_vintage_risk.json`. Reference rows: 76.

| Column | Observed non-null JSON types |
|---|---|
| `ship_key` | str |
| `month` | str |
| `final_revenue` | str |
| `reconstructed_revenue` | str |
| `difference` | str |
| `status` | str |
| `uncertainty` | str |
| `month_start` | str |
| `grain` | str |
| `method` | str |
| `units` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_forecast_history

Archive path: `04_forecast/forecast_history.json`. Reference rows: 72.

| Column | Observed non-null JSON types |
|---|---|
| `month` | str |
| `ship_key` | str |
| `pcd` | int |
| `apcd` | int |
| `net_revenue` | str |
| `revenue_per_pcd` | float |
| `occupancy` | float |
| `status` | str |
| `uncertainty` | str |
| `month_start` | str |
| `grain` | str |
| `method` | str |
| `units` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_forecast_backtesting

Archive path: `04_forecast/forecast_backtesting.json`. Reference rows: 96.

| Column | Observed non-null JSON types |
|---|---|
| `model` | str |
| `origin` | str |
| `month` | str |
| `horizon` | int |
| `split` | str |
| `vintage_status` | str |
| `status` | str |
| `training_months` | int |
| `forecast_yield` | float |
| `expected_pcd` | float |
| `actual_pcd` | int |
| `forecast_revenue` | float |
| `actual_revenue` | str |
| `mase_scale` | float |
| `scaled_error` | float |
| `ship_key` | str |
| `uncertainty` | str |
| `month_start` | str |
| `grain` | str |
| `method` | str |
| `units` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_forecast_errors

Archive path: `04_forecast/forecast_errors.json`. Reference rows: 8.

| Column | Observed non-null JSON types |
|---|---|
| `model` | str |
| `split` | str |
| `n` | int |
| `status` | str |
| `mae` | float |
| `rmse` | float |
| `wape` | float |
| `mase` | float |
| `bias` | float |
| `mape` | float |
| `actual_abs_sum` | str |
| `mase_valid_n` | int |
| `mape_valid_n` | int |
| `ship_key` | str |
| `uncertainty` | str |
| `grain` | str |
| `method` | str |
| `units` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

### a_forecast_next_quarter

Archive path: `04_forecast/forecast_next_quarter.json`. Reference rows: 6.

| Column | Observed non-null JSON types |
|---|---|
| `month` | str |
| `origin` | str |
| `horizon` | int |
| `model` | str |
| `forecast_yield` | float |
| `expected_pcd` | float |
| `forecast_revenue` | float |
| `lower` | float |
| `upper` | float |
| `uncertainty` | str |
| `vintage_status` | str |
| `calibration_n` | int |
| `training_months` | int |
| `pcd_method` | str |
| `status` | str |
| `ship_key` | str |
| `month_start` | str |
| `grain` | str |
| `method` | str |
| `units` | str |
| `valid_filter_scope` | str |
| `environment` | str |
| `run_id` | str |
| `build_id` | str |
| `cutoff` | str |
| `manifest_sha256` | str |
| `warehouse_git_commit` | str |
| `warehouse_git_tree` | str |
| `notebook_git_commit` | str |
| `notebook_git_tree` | str |
| `notebook_git_clean` | bool |

Reference verification: 43 export schemas, 36,611 rows, 90 artifact hashes matched.
