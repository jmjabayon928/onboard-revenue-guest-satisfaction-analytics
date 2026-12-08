# Financial and metric definitions

Management accounting, synthetic USD exact cents. No implementation certification. All ratios recompute using aggregate numerator and denominator, never average rates. Undefined/no data/unsupported scope is blank; valid measured zero is zero. Use distinct identities at requested scope.

Revenue recognition is service-date based. Prepaid undelivered services are not recognized until delivery; cancelled/unfulfilled services fully reverse with no cancellation-fee revenue. Voided sales contribute zero. Refunds retain original sale links and restate original service period through cutoff; posting-date view is separate and reconciles timing. Refunds cannot exceed original net sale. Cost reversal depends on economic circumstances. Tax is separate, not revenue. Commission/concession use recognized revenue rather than booking value; Casino uses net gaming revenue. No IFRS/GAAP claim. Campaign execution costs are deducted once. All registry metrics are definitions only; SQL and DAX certification are later gates. Optional definitions remain even if formally deferred.

## Financial event inputs and sign conventions

`config/contracts/sources.json` → `entities.transactions.financial_event_policy` is normative. Sale gross = decimal round-half-up of quantity × company unit price to cents, then subtract nonnegative total discount; sale COGS = rounded quantity × unit cost. Refund amount is an explicit positive tax-exclusive monetary magnitude, not negative quantity or price. Adjustments have explicit signed net adjustment and required reason/authority evidence. Tax is signed (refund negative), cost deltas are signed (refund reversal negative only when economically justified), and variable delivery cost is a signed event total. Refund and adjustment quantity, price and unit cost are null; sale-only fields do not fabricate purchases. Void has zero own monetary components and invalidates original sale as of cutoff; it is not a refund. Cumulative refunds cannot exceed original company net sale and reversed tax/cost cannot exceed original corresponding amounts. Adjustments cannot bypass refundable limits.

For a delivered sale, recognized event net revenue = gross_sales − discount_amount − refund_amount + net_adjustment. Sale, refund and adjustment populate only applicable components, tax excluded. Valid full refunds retain the original sale receipt and gross, with zero net revenue; linked late refunds use original service attribution and actual event/posting date. Only completed valid events known and posted by cutoff count. Prepaid undelivered services have no recognized components until known delivery. Cancelled/unfulfilled never-delivered services require full original net sale and tax reversal (or valid void), retain posting evidence, and do not enter recognized service revenue. Source service_status_at prevents future terminal outcomes leaking into earlier cutoffs. Recognized COGS reflects delivery and economically valid reversal, not automatic pro-rata reversal. Independent posting components and raw lifecycle tie out to the service view with explicit timing, void, cancellation, cost and cutoff differences.

Commission/concession sale price is the company's undiscounted recognizable share, not the customer booking value; only company-borne discounts count. Effective product recognition rate supports the basis but is not applied twice. Refunds reverse the company share. Casino uses modeled net gaming revenue (positive settlement one unit; negative settlement governed adjustment), not wagers. No pass-through or double counting. Q6 scales all declared monetary fields once, never quantity. All monetary calculations use exact cents and independent raw reconciliation.

## Survey cohort and segment compatibility

Overall NPS, overall CSAT and survey response rate use canonical eligible guest-sailing responses. Cabin, embarkation loyalty tier, party type and booking channel filter the response and eligible guest-sailing populations identically through direct conformed dimensions. Select whole sailings by embarkation cohort; received date is diagnostic, not a response-rate date filter. Response rate can use the eligible guest-sailing survey_responded flag (equivalent to distinct canonical response numerator); zero for positive base/no respondents, blank for no eligible base. Multiple venue ratings never multiply responses. Separately labeled venue CSAT/issue measures may use venue-rated rows and their own supported filters; venue/product/revenue center/issue/hour, transaction-time tier or channel, campaign/promotion, arbitrary service-day, received-date or rated-service-date filters return blank for overall survey measures. No bidirectional or fact-to-fact BI relationship.

## Gross Sales — `gross_sales`

Sum completed nonvoid sale quantity × tax-exclusive undiscounted unit price. Numerator: gross_sales; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for valid scope with no sales. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Discount Amount — `discount_amount`

Sum commercial discounts on valid completed nonvoid sales; no double deduction. Numerator: discount_amount; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for valid scope with no discounts. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Sales After Discounts — `sales_after_discounts`

Gross Sales − Discount Amount. Numerator: gross_sales - discount_amount; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for valid scope with no sales. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Refund Amount — `refund_amount`

Positive sum validated tax-exclusive refunds linked to original sale. Numerator: refund_amount; denominator: none. Grain: fct_transaction_line. Date role: original service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for no refunds. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Net Revenue / Net Sales Revenue — `net_revenue`

Sales After Discounts − Refund Amount ± governed net adjustments, subject to service recognition. Numerator: gross_sales - discount_amount - refund_amount + net_adjustment; denominator: none. Grain: fct_transaction_line. Date role: service (refund original service). Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for valid no-revenue population; negative permitted. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Tax Collected — `tax_collected`

Separate net tax, after valid reversals, excluded from revenue. Numerator: tax_collected; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for no tax. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Recognized COGS — `cogs`

Recognized cost of delivered goods/services including economically valid reversals. Numerator: recognized_cogs; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for no recognized cost. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Gross Profit — `gross_profit`

Net Revenue − recognized COGS. Numerator: net_revenue - recognized_cogs; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for valid no revenue or cost. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Contribution Margin — `contribution_margin`

Net Revenue − COGS − attributable variable delivery costs; campaign cost only in evaluation unless explicitly allocated once. Numerator: net_revenue - recognized_cogs - other_variable_cost; denominator: none. Grain: fct_transaction_line. Date role: service. Unit: USD. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Zero for valid no revenue or cost. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Contribution Margin % — `contribution_margin_pct`

Contribution Margin / Net Revenue. Numerator: contribution_margin; denominator: net_revenue. Grain: fct_transaction_line. Date role: service. Unit: fraction. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Blank if revenue ≤ 0. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## PCD — `pcd`

Sum eligible guest cruise days including nonspenders. Numerator: sum(eligible_pcd); denominator: none. Grain: fct_guest_cruise_day. Date role: operational. Unit: guest-days. Filters: Ship, sailing, eligible operational date, embarkation segment; venue/revenue center only with unchanged eligible denominator; no hour, debark-only or product-purchaser restriction. Zero for eligible scope with no PCD. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## APCD — `apcd`

Sum available lower berths over eligible sailing days. Numerator: sum(apcd); denominator: none. Grain: fct_sailing_day. Date role: operational. Unit: berth-days. Filters: Ship, sailing, eligible date; no guest segment or venue/hour. Zero for no eligible days. Sum disjoint compatible rows only. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Occupancy % — `occupancy_pct`

PCD / APCD; may exceed 100%. Numerator: pcd; denominator: apcd. Grain: fct_sailing_day. Date role: operational. Unit: fraction. Filters: Ship, sailing, eligible date; no guest segment or venue/hour. Blank if APCD ≤ 0. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Revenue per PCD — `revenue_per_pcd`

Net Revenue / PCD in same supported scope. Numerator: net_revenue; denominator: pcd. Grain: fct_transaction_line + fct_guest_cruise_day. Date role: service/operational. Unit: USD/guest-day. Filters: Ship, sailing, eligible operational date, embarkation segment; venue/revenue center only with unchanged eligible denominator; no hour, debark-only or product-purchaser restriction. Blank if PCD ≤ 0. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Revenue per APCD — `revenue_per_apcd`

Net Revenue / APCD in same supported scope. Numerator: net_revenue; denominator: apcd. Grain: fct_transaction_line + fct_sailing_day. Date role: service/operational. Unit: USD/berth-day. Filters: Ship, sailing, eligible operational periods; no segment or hour. Blank if APCD ≤ 0. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Penetration — `penetration`

Distinct guest-sailing purchasers of valid positive completed purchases / eligible guest-sailings; counted once per scope. Numerator: distinct purchaser guest-sailings; denominator: distinct eligible guest-sailings. Grain: fct_transaction_line + fct_guest_sailing. Date role: service/sailing cohort. Unit: fraction. Filters: Sailing cohort, venue/product purchaser numerator only; daily cohort unsupported without eligible day denominator. Blank if no eligible base; zero when eligible base exists and no valid responses. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## ATV — `atv`

Net Revenue / distinct completed nonvoid sale receipts; refunds excluded from receipt count. Numerator: net_revenue; denominator: distinct completed nonvoid receipt_id. Grain: fct_transaction_line. Date role: service. Unit: USD/receipt. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Blank if no receipts. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Spend per Spender — `spend_per_spender`

Net Revenue / distinct purchasing guest-sailings in scope. Numerator: net_revenue; denominator: distinct purchasing guest-sailings. Grain: fct_transaction_line + fct_guest_sailing. Date role: service/sailing cohort. Unit: USD/guest-sailing. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled. Blank if no purchasers. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Revenue vs Budget % — `revenue_vs_budget_pct`

Net Revenue / selected valid budget − 1. Numerator: net_revenue; denominator: allocated_amount. Grain: fct_transaction_line + fct_budget_allocated. Date role: service/operational. Unit: fraction. Filters: Ship, sailing, revenue center, allocated operational period, exactly one selected version; blank for venue/product, guest/segment, hour, campaign or unsupported drilldown. Blank missing/zero budget or unsupported filter. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Revenue YoY % — `revenue_yoy_pct`

Comparable current revenue / prior-year comparable revenue − 1. Numerator: current comparable net_revenue; denominator: prior-year comparable net_revenue. Grain: fct_transaction_line. Date role: service. Unit: fraction. Filters: Ship, sailing, supported service period, revenue center, venue/product, embarkation segment; transaction-time tier separately labeled; equivalent calendar and completeness. Blank if no positive comparable baseline. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Campaign Reach — `campaign_reach`

Count unique exposed eligible guest-instances. Numerator: distinct exposed eligible guest-instances; denominator: none. Grain: fct_campaign_exposure. Date role: assignment/exposure window. Unit: guest-instances. Filters: Campaign/promotion instance, assigned arm, ship/sailing and compatible eligibility window; distinct guest-instances. Zero if eligible base exists and none exposed. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: SHOULD. Version 1.0.

## Exposure Rate — `exposure_rate`

Exposed eligible guest-instances / eligible guest-instances. Numerator: campaign_reach; denominator: distinct eligible guest-instances. Grain: fct_campaign_exposure. Date role: eligibility/exposure window. Unit: fraction. Filters: Campaign/promotion instance, assigned arm, ship/sailing and compatible eligibility window; distinct guest-instances. Blank if no eligible base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: SHOULD. Version 1.0.

## Engagement Rate — `engagement_rate`

Unique engaged exposed eligible guest-instances / exposed eligible guest-instances. Numerator: distinct engaged exposed eligible guest-instances; denominator: campaign_reach. Grain: fct_campaign_exposure. Date role: exposure/engagement window. Unit: fraction. Filters: Campaign/promotion instance, assigned arm, ship/sailing and compatible eligibility window; distinct guest-instances. Blank if no exposed base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: SHOULD. Version 1.0.

## Redemption Rate — `redemption_rate`

Unique redeemed exposed eligible guest-instances / exposed eligible guest-instances. Numerator: distinct redeemed exposed eligible guest-instances; denominator: campaign_reach. Grain: fct_campaign_exposure. Date role: exposure/redemption window. Unit: fraction. Filters: Campaign/promotion instance, assigned arm, ship/sailing and compatible eligibility window; distinct guest-instances. Blank if no exposed base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: SHOULD. Version 1.0.

## Conversion Rate — `conversion_rate`

Unique eligible assigned guests achieving prespecified outcome / eligible assigned guests; report arms separately. Numerator: distinct converted eligible assigned guest-instances; denominator: distinct eligible assigned guest-instances. Grain: fct_campaign_exposure. Date role: assignment/outcome window. Unit: fraction. Filters: Campaign/promotion instance, assigned arm, ship/sailing and compatible eligibility window; distinct guest-instances. Blank if no eligible assigned base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0.

## Incremental Conversion — `incremental_conversion`

100 × (treatment conversion fraction − estimated counterfactual conversion fraction); report percentage points. Numerator: 100 × (treatment conversion fraction - counterfactual conversion fraction); denominator: none. Grain: fct_campaign_exposure. Date role: assignment/outcome window. Unit: percentage points. Filters: Campaign/promotion instance, assigned arm, ship/sailing and compatible eligibility window; distinct guest-instances. Blank for unsupported or insufficient comparison. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0.

## Incremental Conversion Count — `incremental_conversion_count`

Incremental conversion percentage points / 100 × eligible treatment guest-instances. Numerator: Incremental conversion percentage points / 100 × eligible treatment guest-instances; denominator: none. Grain: fct_campaign_exposure. Date role: assignment/outcome window. Unit: estimated guests. Filters: Campaign/promotion instance, assigned arm, ship/sailing and compatible eligibility window; distinct guest-instances. Blank if incremental conversion undefined. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0.

## Cross-sell Rate — `cross_sell_rate`

Eligible guest-sailings buying prespecified complementary products / declared eligible base. Numerator: distinct eligible complementary buyers; denominator: declared eligible guest-sailings. Grain: fct_transaction_line + fct_guest_sailing. Date role: sailing cohort. Unit: fraction. Filters: Declared complementary pair and cohort; no outcome-conditioned denominator. Blank if no eligible base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: COULD. Version 1.0.

## Pre-cruise Purchase Rate — `precruise_purchase_rate`

Pre-cruise purchasing guest-sailings / eligible guest-sailings. Numerator: distinct pre-cruise purchasers; denominator: distinct eligible guest-sailings. Grain: fct_transaction_line + fct_guest_sailing. Date role: purchase before embarkation; sailing cohort. Unit: fraction. Filters: Ship, sailing cohort, declared product scope. Blank if no eligible base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Revenue Analytics. Priority: retained. Version 1.0.

## Promotion Window Uplift % — `promotion_window_uplift_pct`

(Observed window net revenue − estimated counterfactual window net revenue) / counterfactual window net revenue. Numerator: observed window net revenue - counterfactual window net revenue; denominator: counterfactual window net revenue. Grain: fct_promotion_evaluation. Date role: window. Unit: fraction. Filters: Instance and complete nonoverlapping evaluation scope; no unsupported subset or pooled confidence bounds. Blank if counterfactual ≤ 0 or insufficient evidence. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0.

## Cannibalisation — `cannibalisation`

Counterfactual minus observed net revenue in prespecified adjacent hours/other venues; signed. Numerator: counterfactual adjacent/other net revenue - observed adjacent/other net revenue; denominator: none. Grain: fct_promotion_evaluation. Date role: evaluation windows. Unit: USD. Filters: Instance and complete nonoverlapping evaluation scope; no unsupported subset or pooled confidence bounds. Blank unsupported; zero when estimated no displacement. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0.

## Incremental Net Revenue — `incremental_net_revenue`

Observed minus counterfactual net revenue across full evaluation scope; discounts included. Numerator: sum(observed_net_revenue - counterfactual_net_revenue); denominator: none. Grain: fct_promotion_evaluation. Date role: evaluation windows. Unit: USD. Filters: Instance and complete nonoverlapping evaluation scope; no unsupported subset or pooled confidence bounds. Blank if comparison unsupported. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0.

## Incremental Contribution Margin — `incremental_contribution_margin`

Observed minus counterfactual margin across full scope less incremental execution cost not already included. Numerator: sum(observed_margin - counterfactual_margin - execution_cost); denominator: none. Grain: fct_promotion_evaluation. Date role: evaluation windows. Unit: USD. Filters: Instance and complete nonoverlapping evaluation scope; no unsupported subset or pooled confidence bounds. Blank if comparison unsupported; may be negative. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0.

## Campaign ROI — `campaign_roi`

Incremental contribution margin after execution cost / incremental execution cost. Numerator: incremental_contribution_margin; denominator: sum(execution_cost). Grain: fct_promotion_evaluation. Date role: evaluation windows. Unit: fraction. Filters: Instance and complete nonoverlapping evaluation scope; no unsupported subset or pooled confidence bounds. Blank if execution cost ≤ 0. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Marketing Analytics. Priority: retained. Version 1.0.

## NPS — `nps`

100 × (promoters 9–10 − detractors 0–6) / valid recommendation responses. Numerator: 100 × (count promoters - count detractors); denominator: count valid responses. Grain: fct_survey_response. Date role: sailing/received cutoff. Unit: points (-100 to 100). Filters: Ship, sailing, itinerary, whole-sailing embarkation cohort period, cabin category, embarkation loyalty tier, party type, booking channel; common release as-of cutoff. Blank under venue, product, revenue center, issue type, hour, transaction-time tier/channel, campaign/promotion, arbitrary service day, receipt-date or rated-service-date filters (venue-rated measures are separately labeled).. Blank no valid recommendation responses. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Guest Experience. Priority: retained. Version 1.0.

## CSAT Avg — `csat_avg`

Mean valid overall 1–5 CSAT scores; venue CSAT separately labeled. Numerator: sum valid CSAT scores; denominator: count valid CSAT scores. Grain: fct_survey_response. Date role: sailing/received cutoff. Unit: points (1–5). Filters: Ship, sailing, itinerary, whole-sailing embarkation cohort period, cabin category, embarkation loyalty tier, party type, booking channel; common release as-of cutoff. Blank under venue, product, revenue center, issue type, hour, transaction-time tier/channel, campaign/promotion, arbitrary service day, receipt-date or rated-service-date filters (venue-rated measures are separately labeled).. Blank no valid CSAT. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Guest Experience. Priority: retained. Version 1.0.

## CSAT Top-2-Box % — `csat_top2_pct`

Share of valid CSAT scores 4–5. Numerator: count CSAT 4 or 5; denominator: count valid CSAT scores. Grain: fct_survey_response. Date role: sailing/received cutoff. Unit: fraction. Filters: Ship, sailing, itinerary, whole-sailing embarkation cohort period, cabin category, embarkation loyalty tier, party type, booking channel; common release as-of cutoff. Blank under venue, product, revenue center, issue type, hour, transaction-time tier/channel, campaign/promotion, arbitrary service day, receipt-date or rated-service-date filters (venue-rated measures are separately labeled).. Blank no valid CSAT. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Guest Experience. Priority: retained. Version 1.0.

## Survey Response Rate — `survey_response_rate`

Distinct responding guest-sailings / eligible guest-sailings as of cutoff. Numerator: distinct responding eligible guest-sailings; denominator: distinct eligible guest-sailings. Grain: fct_survey_response + fct_guest_sailing. Date role: sailing/received cutoff. Unit: fraction. Filters: Ship, sailing, itinerary, whole-sailing embarkation cohort period, cabin category, embarkation loyalty tier, party type, booking channel; common release as-of cutoff. Blank under venue, product, revenue center, issue type, hour, transaction-time tier/channel, campaign/promotion, arbitrary service day, receipt-date or rated-service-date filters (venue-rated measures are separately labeled).. Blank if no eligible base. Recompute from valid base identities/components at requested scope; do not sum rates, distinct counts or confidence bounds. Owner: Guest Experience. Priority: retained. Version 1.0.

