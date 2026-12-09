# Aurelia Seas — Import semantic model

**Synthetic data — fictional company — for portfolio demonstration.** Source candidate only. Native acceptance withheld. Baseline 66e4363b028bc8aa7e82411c97e3b680d96c82b0; tree 7bdd96146889f72726a0debe532b646b0900ed51. Jeff personally builds all eight pages.

## Owner refresh and acceptance
Use Windows Power BI Desktop with PBIP/TMDL support, model compatibility 1600, PBISM 4.0 and the minimal PBIR-Legacy report shell. Record actual Desktop build and compatibility; no native parsing claimed. Before refreshing, Agent 5.2's owner-local validator must check the active warehouse identity, all receipt artifact hashes, CSV/JSON parity and external import_manifest.json. BI credentials cannot read control; the owner preflight attests the warehouse. M checks manifest and per-row identity, schema and count, but does not independently rehash files or attest active database identity. Set WarehouseServer (localhost:55433), WarehouseDatabase (aurelia_release_full), AnalyticalImportRoot to validated external build directory. Enter aurelia_bi credentials in Desktop only. Do not rebuild warehouse. Open powerbi/OnboardRevenue.pbip and refresh; record time, row counts, errors, Desktop build. If shell/parser fails, report native error and preserve model source. Use View > Themes > Browse for themes to load powerbi/theme/AureliaSeas.json. Create all eight report pages with accessible titles, non-color cues, alt text, tab order, drillthrough, and synthetic footer. No Service deployment.

## Tables and relationships
Import only published marts, external validated analytical JSON and small technical metadata. No detailed guest-cruise-day, raw/staging/intermediate/control. Read-only cardinality/coverage checks precede governed left joins; exact ship-key checks on sailing facts; no labels as relationship keys. Currency.Type and decimal for exact-cent source amounts; whole counts, double estimated values and heterogeneous-unit analytical numerators/denominators; null remains null. Verify date/time conversion natively. Role copies preserve source key/date; date tables have Time category and date key designation, auto date/time disabled. Facts hidden; raw numeric estimates hidden and never implicitly aggregated.

| Table | Grain / source |
|---|---|
| dim_ship | ship |
| dim_itinerary | itinerary |
| dim_sailing | sailing |
| dim_date | date |
| dim_hour | hour |
| dim_loyalty_tier | One row per loyalty tier |
| dim_cabin_category | cabin_category |
| dim_party_type | party_type |
| dim_channel | channel |
| dim_venue | Stable identity × effective version |
| dim_product | Stable identity × effective version |
| dim_revenue_center | revenue_center |
| dim_campaign | campaign |
| dim_promotion | promotion |
| dim_budget_version | budget_version |
| dim_issue_type | issue_type |
| dim_embark_date | date |
| dim_purchase_date | date |
| dim_posting_date | date |
| dim_received_date | date |
| dim_rated_service_date | date |
| dim_transaction_channel | channel |
| dim_transaction_loyalty_tier | One row per loyalty tier |
| dim_day_type | day_type |
| dim_arm | arm |
| fct_transaction_line | event_id |
| fct_sailing_day | sailing_key × date_key |
| mart_bi_pcd_aggregate | date_key,sailing_key,embark_loyalty_tier_key,cabin_category_key,party_type_key,channel_key |
| fct_guest_sailing | guest_key × sailing_key |
| fct_survey_response | response_id |
| fct_venue_rating | response_id × venue_key |
| fct_budget_allocated | sailing_key × date_key × revenue_center_key × budget_version_key |
| fct_campaign_exposure | instance_id × guest_key × sailing_key |
| mart_sailing_day_context | mart_sailing_day_context |
| mart_venue_operations | mart_venue_operations |
| mart_financial_posting_daily | mart_financial_posting_daily |
| mart_budget_reconciliation | mart_budget_reconciliation |
| mart_warehouse_quality | mart_warehouse_quality |
| security_ship_access | security_ship_access |
| _ImportMetadata | _ImportMetadata |
| a_n01_inventory | Accepted analytical export; original grain and scope |
| a_n01_date_roles | Accepted analytical export; original grain and scope |
| a_n01_coverage | Accepted analytical export; original grain and scope |
| a_n01_missingness | Accepted analytical export; original grain and scope |
| a_n01_reconciliation | Accepted analytical export; original grain and scope |
| a_n01_quality | Accepted analytical export; original grain and scope |
| a_n01_commercial | Accepted analytical export; original grain and scope |
| a_n01_budget | Accepted analytical export; original grain and scope |
| a_n01_yoy | Accepted analytical export; original grain and scope |
| a_n01_purchases | Accepted analytical export; original grain and scope |
| a_n01_operations | Accepted analytical export; original grain and scope |
| a_n01_segments | Accepted analytical export; original grain and scope |
| a_n01_segment_adjusted | Accepted analytical export; original grain and scope |
| a_n01_spend_distribution | Accepted analytical export; original grain and scope |
| a_n01_cross_sell | Accepted analytical export; original grain and scope |
| a_n01_spa | Accepted analytical export; original grain and scope |
| a_n01_dining_revenue | Accepted analytical export; original grain and scope |
| a_n01_dining_budget | Accepted analytical export; original grain and scope |
| a_n01_dining_ratings | Accepted analytical export; original grain and scope |
| a_n01_dining_comparison | Accepted analytical export; original grain and scope |
| a_promotion_campaign_funnel | Accepted analytical export; original grain and scope |
| a_promotion_evaluation | Accepted analytical export; original grain and scope |
| a_promotion_diagnostics | Accepted analytical export; original grain and scope |
| a_promotion_instance_support | Accepted analytical export; original grain and scope |
| a_promotion_measurement | Accepted analytical export; original grain and scope |
| a_promotion_placebo | Accepted analytical export; original grain and scope |
| a_promotion_overlap | Accepted analytical export; original grain and scope |
| a_promotion_commercial_context | Accepted analytical export; original grain and scope |
| a_promotion_spa_capacity | Accepted analytical export; original grain and scope |
| a_n03_satisfaction_metrics | Accepted analytical export; original grain and scope |
| a_n03_response_diagnostics | Accepted analytical export; original grain and scope |
| a_n03_score_spend | Accepted analytical export; original grain and scope |
| a_n03_spending_associations | Accepted analytical export; original grain and scope |
| a_n03_venue_experience | Accepted analytical export; original grain and scope |
| a_n03_issue_associations | Accepted analytical export; original grain and scope |
| a_n03_issue_severity | Accepted analytical export; original grain and scope |
| a_n03_dining_ratings | Accepted analytical export; original grain and scope |
| a_n03_dining_comparison | Accepted analytical export; original grain and scope |
| a_forecast_vintage_risk | Accepted analytical export; original grain and scope |
| a_forecast_history | Accepted analytical export; original grain and scope |
| a_forecast_backtesting | Accepted analytical export; original grain and scope |
| a_forecast_errors | Accepted analytical export; original grain and scope |
| a_forecast_next_quarter | Accepted analytical export; original grain and scope |
| _Measures | _Measures |

71 active many-to-one relationships, one-way dimension-to-many, no fact-to-fact or secondary ship path. All analytical results, quality, metadata and access remain disconnected.

| One side | Many side |
|---|---|
| dim_ship.ship_key | dim_sailing.ship_key |
| dim_ship.ship_key | mart_budget_reconciliation.ship_key |
| dim_itinerary.itinerary_key | dim_sailing.itinerary_key |
| dim_embark_date.date_key | dim_sailing.embark_date_key |
| dim_sailing.sailing_key | fct_transaction_line.sailing_key |
| dim_sailing.sailing_key | fct_sailing_day.sailing_key |
| dim_sailing.sailing_key | mart_bi_pcd_aggregate.sailing_key |
| dim_sailing.sailing_key | fct_guest_sailing.sailing_key |
| dim_sailing.sailing_key | fct_survey_response.sailing_key |
| dim_sailing.sailing_key | fct_venue_rating.sailing_key |
| dim_sailing.sailing_key | fct_budget_allocated.sailing_key |
| dim_sailing.sailing_key | fct_campaign_exposure.sailing_key |
| dim_sailing.sailing_key | mart_sailing_day_context.sailing_key |
| dim_sailing.sailing_key | mart_venue_operations.sailing_key |
| dim_sailing.sailing_key | mart_financial_posting_daily.sailing_key |
| dim_date.date_key | fct_transaction_line.service_date_key |
| dim_date.date_key | mart_financial_posting_daily.service_date_key |
| dim_date.date_key | fct_sailing_day.date_key |
| dim_date.date_key | mart_bi_pcd_aggregate.date_key |
| dim_date.date_key | fct_budget_allocated.date_key |
| dim_date.date_key | mart_sailing_day_context.date_key |
| dim_date.date_key | mart_venue_operations.date_key |
| dim_purchase_date.date_key | fct_transaction_line.purchase_date_key |
| dim_posting_date.date_key | fct_transaction_line.posting_date_key |
| dim_posting_date.date_key | mart_financial_posting_daily.posting_date_key |
| dim_received_date.date_key | fct_survey_response.received_date_key |
| dim_rated_service_date.date_key | fct_venue_rating.rated_service_date_key |
| dim_day_type.day_type | fct_transaction_line.day_type |
| dim_day_type.day_type | fct_sailing_day.day_type |
| dim_day_type.day_type | mart_bi_pcd_aggregate.day_type |
| dim_day_type.day_type | fct_budget_allocated.day_type |
| dim_day_type.day_type | mart_sailing_day_context.day_type |
| dim_day_type.day_type | mart_venue_operations.day_type |
| dim_hour.hour_key | fct_transaction_line.hour_key |
| dim_venue.venue_key | fct_transaction_line.venue_key |
| dim_venue.venue_key | fct_venue_rating.venue_key |
| dim_venue.venue_key | mart_venue_operations.venue_key |
| dim_product.product_key | fct_transaction_line.product_key |
| dim_revenue_center.revenue_center_key | fct_transaction_line.revenue_center_key |
| dim_revenue_center.revenue_center_key | fct_budget_allocated.revenue_center_key |
| dim_revenue_center.revenue_center_key | fct_venue_rating.revenue_center_key |
| dim_revenue_center.revenue_center_key | mart_venue_operations.revenue_center_key |
| dim_revenue_center.revenue_center_key | mart_budget_reconciliation.revenue_center_key |
| dim_budget_version.budget_version_key | fct_budget_allocated.budget_version_key |
| dim_budget_version.budget_version_key | mart_budget_reconciliation.budget_version_key |
| dim_loyalty_tier.loyalty_tier_key | fct_transaction_line.embark_loyalty_tier_key |
| dim_loyalty_tier.loyalty_tier_key | mart_bi_pcd_aggregate.embark_loyalty_tier_key |
| dim_loyalty_tier.loyalty_tier_key | fct_guest_sailing.embark_loyalty_tier_key |
| dim_loyalty_tier.loyalty_tier_key | fct_survey_response.embark_loyalty_tier_key |
| dim_loyalty_tier.loyalty_tier_key | fct_venue_rating.embark_loyalty_tier_key |
| dim_cabin_category.cabin_category_key | fct_transaction_line.cabin_category_key |
| dim_cabin_category.cabin_category_key | mart_bi_pcd_aggregate.cabin_category_key |
| dim_cabin_category.cabin_category_key | fct_guest_sailing.cabin_category_key |
| dim_cabin_category.cabin_category_key | fct_survey_response.cabin_category_key |
| dim_cabin_category.cabin_category_key | fct_venue_rating.cabin_category_key |
| dim_party_type.party_type_key | fct_transaction_line.party_type_key |
| dim_party_type.party_type_key | mart_bi_pcd_aggregate.party_type_key |
| dim_party_type.party_type_key | fct_guest_sailing.party_type_key |
| dim_party_type.party_type_key | fct_survey_response.party_type_key |
| dim_party_type.party_type_key | fct_venue_rating.party_type_key |
| dim_channel.channel_key | fct_transaction_line.booking_channel_key |
| dim_channel.channel_key | mart_bi_pcd_aggregate.channel_key |
| dim_channel.channel_key | fct_guest_sailing.channel_key |
| dim_channel.channel_key | fct_survey_response.channel_key |
| dim_channel.channel_key | fct_venue_rating.channel_key |
| dim_transaction_channel.channel_key | fct_transaction_line.channel_key |
| dim_transaction_loyalty_tier.loyalty_tier_key | fct_transaction_line.transaction_loyalty_tier_key |
| dim_issue_type.issue_type_key | fct_venue_rating.issue_type_key |
| dim_campaign.campaign_key | fct_campaign_exposure.campaign_key |
| dim_promotion.promotion_key | fct_campaign_exposure.promotion_key |
| dim_arm.arm | fct_campaign_exposure.arm |

## Measures and filter compatibility
Use _Measures explicit measures. Table-level direct-filter guards reject direct fact filters and unrelated disconnected export selections, including hidden fact columns. Frozen independent dimension paths mean unsupported dimension filters can be detected at whole-table level. Native reconciliation must confirm propagation/RLS semantics. Whole-sailing cohort uses dim_embark_date or sailing, not arbitrary service/received dates. Service financial measures use dim_date; posting control separate. Compatible venue/center filters do not shrink PCD or eligible denominator. APCD and occupancy exclude segment/venue/hour; debark-only yield blank. No silent division by zero. Budget requires a named family, one consistent type, cutoff-valid issue dates and exact planned sailing-day x center key coverage, rejects missing/duplicate/unexpected allocation. YoY uses contiguous complete equivalent calendar months, quarters/years of equal length, per-ship observed bounds and positive prior baseline; no direct sailing/embark/itinerary/day-type comparison. Campaign conversion requires one arm; distinct guest-instance-sailing, not guest count. Direct fact or incompatible dimension context blank; valid no activity zero where supported.

Registry: 38 names; shared supporting: 30 names; total 512 measures including hidden guards and analytical exact-row readouts.

| Registry measure | Display folder | Definition |
|---|---|---|
| gross_sales | Financial | Sum completed nonvoid sale quantity × tax-exclusive undiscounted unit price. Numerator: gross_sales; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for valid scope with no sales. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| discount_amount | Financial | Sum commercial discounts on valid completed nonvoid sales; no double deduction. Numerator: discount_amount; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for valid scope with no discounts. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| sales_after_discounts | Financial | Gross Sales − Discount Amount. Numerator: gross_sales - discount_amount; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for valid scope with no sales. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| refund_amount | Financial | Positive sum validated tax-exclusive refunds linked to original sale. Numerator: refund_amount; denominator: none. Grain: fct_transaction_line. Date role: original service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for no refunds. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| net_revenue | Financial | Sales After Discounts − Refund Amount ± governed net adjustments, subject to service recognition. Numerator: gross_sales - discount_amount - refund_amount + net_adjustment; denominator: none. Grain: fct_transaction_line. Date role: service (refund original service). Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for valid no-revenue population; negative permitted. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| tax_collected | Financial | Separate net tax, after valid reversals, excluded from revenue. Numerator: tax_collected; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for no tax. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| cogs | Financial | Recognized cost of delivered goods/services including economically valid reversals. Numerator: recognized_cogs; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for no recognized cost. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| gross_profit | Financial | Net Revenue − recognized COGS. Numerator: net_revenue - recognized_cogs; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for valid no revenue or cost. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| contribution_margin | Financial | Net Revenue − COGS − attributable variable delivery costs; campaign cost only in evaluation unless explicitly allocated once. Numerator: net_revenue - recognized_cogs - other_variable_cost; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for valid no revenue or cost. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| contribution_margin_pct | Financial | Contribution Margin / Net Revenue. Numerator: contribution_margin; denominator: net_revenue. Grain: fct_transaction_line. Date role: service. Unit: fraction. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Blank if revenue ≤ 0. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| pcd | Yield | Sum eligible guest cruise days including nonspenders. Numerator: sum(eligible_pcd); denominator: none. Grain: fct_guest_cruise_day. Date role: operational. Unit: guest-days. Filters: Ship, sailing, eligible operational date, embarkation segment; venue/revenue center only with unchanged eligible denominator; no hour, debark-only or product-purchaser restriction. Zero for eligible scope with no PCD. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| apcd | Yield | Sum available lower berths over eligible sailing days. Numerator: sum(apcd); denominator: none. Grain: fct_sailing_day. Date role: operational. Unit: berth-days. Filters: Ship, sailing, eligible date; no guest segment or venue/hour. Zero for no eligible days. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| occupancy_pct | Yield | PCD / APCD; may exceed 100%. Numerator: pcd; denominator: apcd. Grain: fct_sailing_day. Date role: operational. Unit: fraction. Filters: Ship, sailing, eligible date; no guest segment or venue/hour. Blank if APCD ≤ 0. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| revenue_per_pcd | Yield | Net Revenue / PCD in same supported scope. Numerator: net_revenue; denominator: pcd. Grain: fct_transaction_line + fct_guest_cruise_day. Date role: service/operational. Unit: USD/guest-day. Filters: Ship, sailing, eligible operational date, embarkation segment; venue/revenue center only with unchanged eligible denominator; no hour, debark-only or product-purchaser restriction. Blank if PCD ≤ 0. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| revenue_per_apcd | Yield | Net Revenue / APCD in same supported scope. Numerator: net_revenue; denominator: apcd. Grain: fct_transaction_line + fct_sailing_day. Date role: service/operational. Unit: USD/berth-day. Filters: Ship, sailing, eligible operational periods; no segment or hour. Blank if APCD ≤ 0. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| penetration | Guest cohort | Distinct guest-sailing purchasers of valid positive completed purchases / eligible guest-sailings; counted once per scope. Numerator: distinct purchaser guest-sailings; denominator: distinct eligible guest-sailings. Grain: fct_transaction_line + fct_guest_sailing. Date role: service/sailing cohort. Unit: fraction. Filters: Sailing cohort, venue/product purchaser numerator only; daily cohort unsupported without eligible day denominator. Blank if no eligible base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| atv | Financial | Net Revenue / distinct completed nonvoid sale receipts; refunds excluded from receipt count. Numerator: net_revenue; denominator: distinct completed nonvoid receipt_id. Grain: fct_transaction_line. Date role: service. Unit: USD/receipt. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Blank if no receipts. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| spend_per_spender | Guest cohort | Net Revenue / distinct purchasing guest-sailings in scope. Numerator: net_revenue; denominator: distinct purchasing guest-sailings. Grain: fct_transaction_line + fct_guest_sailing. Date role: service/sailing cohort. Unit: USD/guest-sailing. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Blank if no purchasers. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| revenue_vs_budget_pct | Budget | Net Revenue / selected valid budget − 1. Numerator: net_revenue; denominator: allocated_amount. Grain: fct_transaction_line + fct_budget_allocated. Date role: service/operational. Unit: fraction. Filters: Ship, sailing, revenue center, allocated operational period, exactly one selected version; blank for venue/product, guest/segment, hour, campaign or unsupported drilldown. Blank missing/zero budget or unsupported filter. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| revenue_yoy_pct | Budget | Complete contiguous equivalent calendar months, quarters or years with conservative per-ship observed coverage; noncomparable sailing blank. |
| campaign_reach | Campaign funnel | Distinct eligible assigned guest-instance-sailings; exposed. |
| exposure_rate | Campaign funnel | Exposed eligible guest-instances / eligible guest-instances. Numerator: campaign_reach; denominator: distinct eligible guest-instances. Grain: fct_campaign_exposure. Date role: eligibility/exposure window. Unit: fraction. Filters: Campaign/promotion instance, assigned arm, ship/sailing and compatible eligibility window; distinct guest-instances. Blank if no eligible base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: SHOULD. Version 1.0. |
| engagement_rate | Campaign funnel | Unique engaged exposed eligible guest-instances / exposed eligible guest-instances. Numerator: distinct engaged exposed eligible guest-instances; denominator: campaign_reach. Grain: fct_campaign_exposure. Date role: exposure/engagement window. Unit: fraction. Filters: Campaign/promotion instance, assigned arm, ship/sailing and compatible eligibility window; distinct guest-instances. Blank if no exposed base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: SHOULD. Version 1.0. |
| redemption_rate | Campaign funnel | Unique redeemed exposed eligible guest-instances / exposed eligible guest-instances. Numerator: distinct redeemed exposed eligible guest-instances; denominator: campaign_reach. Grain: fct_campaign_exposure. Date role: exposure/redemption window. Unit: fraction. Filters: Campaign/promotion instance, assigned arm, ship/sailing and compatible eligibility window; distinct guest-instances. Blank if no exposed base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: SHOULD. Version 1.0. |
| conversion_rate | Campaign funnel | Unique eligible assigned guests achieving prespecified outcome / eligible assigned guests; report arms separately. Numerator: distinct converted eligible assigned guest-instances; denominator: distinct eligible assigned guest-instances. Grain: fct_campaign_exposure. Date role: assignment/outcome window. Unit: fraction. Filters: Campaign/promotion instance, assigned arm, ship/sailing and compatible eligibility window; distinct guest-instances. Blank if no eligible assigned base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0. |
| incremental_conversion | Promotion evidence | DEPENDENCY BLOCKED: no certified matched counterfactual assigned guest-instance-sailing conversion fraction and aligned treatment denominator. No naive arm subtraction. |
| incremental_conversion_count | Promotion evidence | DEPENDENCY BLOCKED: no certified matched counterfactual assigned guest-instance-sailing conversion fraction and aligned treatment denominator. No naive arm subtraction. |
| cross_sell_rate | Analytical evidence | Declared complementary pair and eligible cohort; observed overlap, not lift. |
| precruise_purchase_rate | Guest cohort | Pre-cruise purchasing guest-sailings / eligible guest-sailings. Numerator: distinct pre-cruise purchasers; denominator: distinct eligible guest-sailings. Grain: fct_transaction_line + fct_guest_sailing. Date role: purchase before embarkation; sailing cohort. Unit: fraction. Filters: Ship, sailing cohort, declared product scope. Blank if no eligible base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0. |
| promotion_window_uplift_pct | Promotion evidence | (Observed window net revenue − estimated counterfactual window net revenue) / counterfactual window net revenue. Numerator: observed window net revenue - counterfactual window net revenue; denominator: counterfactual window net revenue. Grain: fct_promotion_evaluation. Date role: window. Unit: fraction. Filters: Instance and complete nonoverlapping evaluation scope; no unsupported subset or pooled confidence bounds. Blank if counterfactual ≤ 0 or insufficient evidence. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0. Source: promotion_evaluation window; inspect causal_interpretation_status and support. |
| cannibalisation | Promotion evidence | Signed disjoint adjacent/affected point components; structural not_applicable zero; never sum bounds. |
| incremental_net_revenue | Promotion evidence | Observed minus counterfactual net revenue across full evaluation scope; discounts included. Numerator: sum(observed_net_revenue - counterfactual_net_revenue); denominator: none. Grain: fct_promotion_evaluation. Date role: evaluation windows. Unit: USD. Filters: Instance and complete nonoverlapping evaluation scope; no unsupported subset or pooled confidence bounds. Blank if comparison unsupported. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0. Source: promotion_evaluation full_scope; inspect causal_interpretation_status and support. |
| incremental_contribution_margin | Promotion evidence | Observed minus counterfactual margin across full scope less incremental execution cost not already included. Numerator: sum(observed_margin - counterfactual_margin - execution_cost); denominator: none. Grain: fct_promotion_evaluation. Date role: evaluation windows. Unit: USD. Filters: Instance and complete nonoverlapping evaluation scope; no unsupported subset or pooled confidence bounds. Blank if comparison unsupported; may be negative. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0. Source: promotion_evaluation full_scope; inspect causal_interpretation_status and support. |
| campaign_roi | Promotion evidence | Incremental contribution margin after execution cost / incremental execution cost. Numerator: incremental_contribution_margin; denominator: sum(execution_cost). Grain: fct_promotion_evaluation. Date role: evaluation windows. Unit: fraction. Filters: Instance and complete nonoverlapping evaluation scope; no unsupported subset or pooled confidence bounds. Blank if execution cost ≤ 0. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0. Source: promotion_evaluation full_scope; inspect causal_interpretation_status and support. |
| nps | Guest experience | 100 × (promoters 9–10 − detractors 0–6) / valid recommendation responses. Numerator: 100 × (count promoters - count detractors); denominator: count valid responses. Grain: fct_survey_response. Date role: sailing/received cutoff. Unit: points (-100 to 100). Filters: Ship, sailing, itinerary, whole-sailing embarkation cohort period, cabin category, embarkation loyalty tier, party type, booking channel; common release as-of cutoff. Blank under venue, product, revenue center, issue type, hour, transaction-time tier/channel, campaign/promotion, arbitrary service day, receipt-date or rated-service-date filters (venue-rated measures are separately labeled). Blank no valid recommendation responses. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Guest Experience. Priority: retained. Version 1.0. |
| csat_avg | Guest experience | Mean valid overall 1–5 CSAT scores; venue CSAT separately labeled. Numerator: sum valid CSAT scores; denominator: count valid CSAT scores. Grain: fct_survey_response. Date role: sailing/received cutoff. Unit: points (1–5). Filters: Ship, sailing, itinerary, whole-sailing embarkation cohort period, cabin category, embarkation loyalty tier, party type, booking channel; common release as-of cutoff. Blank under venue, product, revenue center, issue type, hour, transaction-time tier/channel, campaign/promotion, arbitrary service day, receipt-date or rated-service-date filters (venue-rated measures are separately labeled). Blank no valid CSAT. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Guest Experience. Priority: retained. Version 1.0. |
| csat_top2_pct | Guest experience | Share of valid CSAT scores 4–5. Numerator: count CSAT 4 or 5; denominator: count valid CSAT scores. Grain: fct_survey_response. Date role: sailing/received cutoff. Unit: fraction. Filters: Ship, sailing, itinerary, whole-sailing embarkation cohort period, cabin category, embarkation loyalty tier, party type, booking channel; common release as-of cutoff. Blank under venue, product, revenue center, issue type, hour, transaction-time tier/channel, campaign/promotion, arbitrary service day, receipt-date or rated-service-date filters (venue-rated measures are separately labeled). Blank no valid CSAT. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Guest Experience. Priority: retained. Version 1.0. |
| survey_response_rate | Guest experience | Distinct responding guest-sailings / eligible guest-sailings as of cutoff. Numerator: distinct responding eligible guest-sailings; denominator: distinct eligible guest-sailings. Grain: fct_survey_response + fct_guest_sailing. Date role: sailing/received cutoff. Unit: fraction. Filters: Ship, sailing, itinerary, whole-sailing embarkation cohort period, cabin category, embarkation loyalty tier, party type, booking channel; common release as-of cutoff. Blank under venue, product, revenue center, issue type, hour, transaction-time tier/channel, campaign/promotion, arbitrary service day, receipt-date or rated-service-date filters (venue-rated measures are separately labeled). Blank if no eligible base; zero when eligible base exists and no valid responses. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Guest Experience. Priority: retained. Version 1.0. |

### Shared support names
- net_adjustment — net_adjustment
- other_variable_cost — other_variable_cost
- completed_receipts — Distinct completed sale receipts, not line events.
- eligible_guest_sailings — Distinct eligible guest-sailings, whole-sailing cohort, unchanged population under compatible product/venue filters.
- purchasing_guest_sailings — Distinct positive completed eligible purchasing guest-sailings.
- survey_responses — survey_responses
- budget_amount — Cutoff-valid named version family; exact allocated set and multiplicity compared to planned day/center set.
- budget_variance_usd — budget_variance_usd
- campaign_eligible — Distinct eligible assigned guest-instance-sailings.
- campaign_engaged — Distinct eligible assigned guest-instance-sailings; exposed and engaged.
- campaign_redeemed — Distinct eligible assigned guest-instance-sailings; exposed and redeemed.
- campaign_converted — Distinct eligible assigned guest-instance-sailings; converted.
- venue_csat_avg — Mean valid venue CSAT, separate from overall survey.
- venue_rating_count — Count valid venue-rating records.
- reservations_requested — Observed operation records through cutoff.
- reservations_fulfilled — Observed operation records through cutoff.
- lost_reservations — Observed operation records through cutoff.
- reservation_fulfillment_rate — Weighted fulfillment, not paid purchase conversion.
- available_capacity — Observed operation records through cutoff.
- planned_capacity — Observed operation records through cutoff.
- capacity_availability_rate — capacity_availability_rate
- average_wait_minutes — Record-level mean observed wait minutes.
- posting_net_amount — Posting control; posting and original service date roles.
- forecast_revenue — Q1 2026 historical scenario. Additive point forecast, never sum bounds.
- forecast_lower — Q1 2026 historical scenario. One ship/month empirical interval only; not calibrated 95% prediction interval.
- forecast_upper — Q1 2026 historical scenario. One ship/month empirical interval only; not calibrated 95% prediction interval.
- analytical_point_estimate — Exact promotion_measurement row; select declared component, estimand, outcome, status and scope.
- analytical_lower — Exact promotion_measurement row; select declared component, estimand, outcome, status and scope.
- analytical_upper — Exact promotion_measurement row; select declared component, estimand, outcome, status and scope.
- analytical_status — Exact promotion_measurement row; select declared component, estimand, outcome, status and scope.

## Analytical evidence
All 43 exports preserve original columns, provenance, scope, status, methods, limitations and uncertainty. Source-specific readouts export_name__column_name for numeric, status, outcome and diagnostic fields require exactly one compatible row. Use original local selectors for metric, grain, period, component, outcome, estimand, complementary pair as declared. Ship dimension selection: one ship selects that ship, full fleet selects certified null-ship rows; no mixed or summed ship/fleet estimates. Other global slicers blank unless explicitly supported (campaign/promotion for relevant exports); use local selectors for period and segment in disconnected exports. Generic analytical_* refers only to promotion_measurement. Registry promotion measures select supported exact window/full scope; signed disjoint cannibalisation components only, never CI sum. Cross-sell uses declared complementary pair. Forecast point revenue additive across selected ship/month; lower/upper only one ship/month; use local month/month_start selector. Q1 2026 historical scenario, not current outlook, empirical bands not calibrated 95% prediction intervals.

Preserve E4 placebo_failure_requires_review, clustered intervals, eligible-size balance and support; E5 capacity and eligible-preperiod coverage, structural exclusions and missing/mismatch flags, contribution interval crosses zero; Retail 28 unsupported treatment instances; E9 observational budget shortfall versus deterioration, no paid purchase conversion mechanism; E10/E11 associations and individual recommendation score not NPS. Unavailable n01_quality is unavailable, not Q1–Q14 pass. No reference estimate values hard-coded.

### Blocked dependencies
incremental_conversion and incremental_conversion_count return governed BLANK: matched certified counterfactual conversion fraction and aligned treatment population at assigned guest-instance-sailing outcome grain unavailable. No naive arm subtraction. Escalate to Guiding Agent. No generator, warehouse or notebook business logic modified.

## Security
Ship Manager dynamic RLS, normalized USERPRINCIPALNAME exact mapping. Actual source ship IDs dawn/horizon resolve keys. Director both, manager one, unknown none. Full fleet calculated from actual ship set; direct RLS on ship-bearing dimensions/facts, nullable/disconnected exports and quality, access mapping itself, all other tables/metadata. Null ship analytical rows director full-fleet only. Global product labels restricted unless demonstrably used by every actual ship; other shared dimensions require mapped identity. Hiding not security. Verify raw table queries, totals, drillthrough, tooltips, analytical/forecast/quality scopes and unknown identity in Desktop. No Service claim.

## Development verification
Generated source checked all relationship endpoints/key types, registry/shared names, 43 export schemas, JSON syntax and authorized path boundary. No Desktop, native TMDL/M/DAX parser, SQL oracle or RLS execution available. Verify source query types/lookup performance, privacy, connector and report format, date role marking, row counts, exact money/counts, unsupported/zero/blank and budget/YoY completeness, weighted totals, analytical scope, RLS and native integration with Agent 5.2. Independent-seed, controlled recovery, null-effect, unprofitable-promotion, Claude holdout audit and later fresh reproducibility remain outstanding; no final certification.

## What Jeff should be able to explain
- Import model, frozen one-way relationship paths, role-playing dates and nonspender PCD.
- Recognized service revenue vs posting, exact cents, distinct identity counts and weighted rates.
- Budget named family and allocation completeness; comparable periods and unsupported BLANK.
- Default-deny RLS, full-fleet suppression and exact estimand/uncertainty selection.
- Why source and native SQL/DAX/RLS gates differ, and why the accepted analytical caveats remain.

