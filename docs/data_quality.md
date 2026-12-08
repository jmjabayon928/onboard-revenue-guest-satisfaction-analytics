# Data quality policies

Detected expected defects are not unresolved release failures when approved correction/quarantine is complete and accounted for. Deliberately invalid publication fixtures must fail; do not label the invalid run certified. Preserve raw records and immutable rejected batch evidence.

Evidence fields: run_id, rule_id, source, layer, batch_id, outcome, affected_count, expected_injected_count, evidence_reference, reason, publication_blocking, unresolved_count. All counts reconcile raw to accepted/corrected/quarantined/excluded outcomes; lifecycle and cutoff exclusions explicitly classified, not silent loss. Structural batch rejection happens before raw table load but preserves source evidence.

## Q1

Scope: transactions/raw→staging. Detection: Same event ID and identical business payload; compare conflicting copies separately. Treatment: Keep one exact copy deterministically by batch/ordinal, retain all raw copies; conflicting duplicate identity quarantine. Evidence: Injected duplicate count, duplicate groups, canonical and rejected row IDs. Configuration: `quality.Q1`. Blocks publication: Unexplained identity collision or unaccounted row. Acceptance fixture: Duplicate exact and distinct receipts; prove distinct purchases survive.

## Q2

Scope: transactions/staging→intermediate. Detection: Invalid event-field applicability/sign, void/refund original-sale link or state, cumulative refund/tax/cost reversal above original limits, adjustment without reason/authority or cancellation not fully reversed. Treatment: Apply financial_event_policy after raw capture; exclude valid voided sale and void from recognized revenue; explicit monetary refunds/adjustments and signed tax/cost evidence; quarantine invalid lifecycle. Evidence: Counts by sale/void/refund/adjustment, original links, signed amounts, refundable balances, authority and delivery/reversal evidence. Configuration: `quality.Q2`. Blocks publication: Unresolved lifecycle or money mismatch. Acceptance fixture: Arbitrary partial/full/late monetary refunds, tax-only reversal, signed adjustment, invalid link/sign/over-refund, void, cancelled service.

## Q3

Scope: transactions/staging. Detection: Missing venue. Treatment: Recover only unique effective product/sailing/ship mapping; otherwise quarantine. Evidence: Recovered and quarantined counts, mapping candidate count, original null. Configuration: `quality.Q3`. Blocks publication: Ambiguous unresolved mapping published or unaccounted row. Acceptance fixture: Unique vs ambiguous and no mapping cases.

## Q4

Scope: surveys/staging→intermediate. Detection: Received after debark and at/before or after cutoff. Treatment: Keep raw; attribute to original sailing; exclude after cutoff from current canonical selection. Evidence: Late counts, lag days, cutoff exclusions, response IDs. Configuration: `quality.Q4`. Blocks publication: Wrong sailing or cutoff leakage. Acceptance fixture: Late within 30 days and after cutoff, duplicate response selection.

## Q5

Scope: guest_loyalty_history/intermediate. Detection: Multiple effective tier events per stable guest. Treatment: Build full half-open history; retain all events; separate transaction-time and embarkation-time joins. Evidence: Guests with changes, event/version counts, as-of matches. Configuration: `quality.Q5`. Blocks publication: Lost history or ambiguous historical join. Acceptance fixture: Multiple transitions and exact boundaries.

## Q6

Scope: transactions/raw→staging. Detection: Batch/venue-month outlier with corroborated cents unit evidence. Treatment: Normalize every nonnull monetary field listed in financial_event_policy.amounts.money_unit_fields exactly once from corroborated integer cents; preserve sign/null and never scale quantity; quarantine ambiguous evidence. Evidence: Batch key, outlier diagnostics, unit proof, pre/post money and correction marker. Configuration: `quality.Q6`. Blocks publication: Unresolved anomaly, repeat correction or residual mismatch. Acceptance fixture: 100× raw amount batch including signed refund/tax/adjustment/cost components; exact correction, idempotence and unsupported evidence.

## Q7

Scope: all referenced sources/staging. Detection: Unresolved FK, including composite and effective references. Treatment: Quarantine unresolved row and account for dependent rows. Evidence: Orphan counts by FK, source row IDs and reason. Configuration: `quality.Q7`. Blocks publication: Published orphan or unexplained loss. Acceptance fixture: Missing guest/sailing/product and temporal mapping cases.

## Q8

Scope: sailings/itinerary_days/transactions/surveys/intermediate. Detection: Impossible relationship between distinct date roles; invalid service itinerary or arrival chronology. Treatment: Quarantine invalid roles; allow legitimate pre-cruise purchase/late refunds and surveys. Evidence: Role-specific failures, accepted exceptions, row IDs. Configuration: `quality.Q8`. Blocks publication: Published impossible roles or cutoff leakage. Acceptance fixture: Pre-cruise booking, port excursion, valid late refund, invalid service date.

## Q9

Scope: surveys/venue_ratings/staging. Detection: Recommendation outside 0–10 or CSAT outside 1–5. Treatment: Reject invalid score row with evidence; canonical selection only from valid responses. Evidence: Invalid counts by field and rejected IDs. Configuration: `quality.Q9`. Blocks publication: Invalid published score. Acceptance fixture: Boundary valid values, out-of-range values and late duplicate.

## Q10

Scope: ships/sailings/venue_operational_events/staging. Detection: Impossible physical capacity or negative service counts; fulfilled above available/requested. Treatment: Reject impossible rows; retain valid >100% lower berth occupancy. Evidence: Capacity, lower berths, occupancy and rejected IDs. Configuration: `quality.Q10`. Blocks publication: Impossible published capacity. Acceptance fixture: 105% valid if physical capacity permits; above maximum rejected.

## Q11

Scope: budget/intermediate→marts. Detection: Missing/duplicate allocation key, mixed version or exact-cent allocation difference. Treatment: Fail publication; no unexplained adjustment; retain source and allocation comparison. Evidence: Every source month/ship/center/version key with expected, actual, difference cents. Configuration: `quality.Q11`. Blocks publication: Any missing key or nonzero difference. Acceptance fixture: Residual cent tie-break, zero driver, multiple versions, unmatched key.

## Q12

Scope: transactions/intermediate→marts. Detection: Independent normalized raw event components and lifecycle controls disagree with recognized/posting component totals, unexplained cents, invalid recognition or adjustment authority. Treatment: Fail publication; explain timing/correction differences using evidence. Evidence: Expected/actual cents by event component, original sale/service and actual posting date; explicit timing, void, delivery, cancellation and cost differences. Configuration: `quality.Q12`. Blocks publication: Any unexplained cent or invalid lifecycle. Acceptance fixture: Void, arbitrary monetary partial/full/late refund, signed adjustments, tax and appropriate cost reversal, commission/concession, net gaming, prepaid/cancelled and late restatement.

## Q13

Scope: guest_loyalty_history/intermediate→marts. Detection: Overlapping effective intervals, duplicate instant or !=1 current version per guest. Treatment: Fail publication; no arbitrary match; retain intervals and offending IDs. Evidence: Overlap/current violations and unmatched/ambiguous temporal joins. Configuration: `quality.Q13`. Blocks publication: Any ambiguous temporal join or overlap. Acceptance fixture: Half-open exact boundary accepted; overlap and multiple current rejected.

## Q14

Scope: manifest and every source/before load. Detection: Unknown schema version, missing/extra fields, incompatible type or file/hash/count mismatch. Treatment: Reject incompatible batch atomically before load or publication. Evidence: Manifest/schema version, offending file, field/path and reason. Configuration: `quality.Q14`. Blocks publication: Any incompatible batch or attempted partial publication. Acceptance fixture: Extra/missing field, retyped column, unsupported version, tampered hash.

