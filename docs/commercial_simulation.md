# Commercial simulation (synthetic)

The integration interface is `generate_commercial(config, foundation)`. Supply the
normalized scenario and the read-only, re-iterable eleven-entity canonical foundation.
The result is a mapping containing exactly the eleven commercial source entities.
Rows are stored in temporary UTF-8 JSONL files with stable provenance; each iteration
reads a fresh copy. The mapping has a `quality_evidence` attribute, not a twelfth
entity, and a `close()` method for deterministic cleanup. The orchestration layer
owns manifests and calls close after serialization.

## Demand, timing and financial events

Demand uses SHA-256-derived named local RNG streams keyed by seed, purpose and stable
guest/sailing/day identities. Repeat guests retain their pre-outcome spending
heterogeneity, and a subset has zero spending propensity. Ordinary opportunities
follow Poisson counts; embarkation, pre-cruise and port opportunities use separate
purchase mechanisms. Catalog and dated ship-specific venue mappings come from
foundation. All nine revenue centers are represented at sufficient scale; a tiny
fixture need not contain every rare event by chance.

Amounts are decimal text and exact cents. Extended sale amounts use decimal
ROUND_HALF_UP. The source price for commission/concession sales is the company
share of the customer list price; booking value is separate. Positive casino
settlements are modeled company net gaming revenue; negative settlements are
governed standalone signed adjustments. No wager turnover is generated.
Discounts, tax, COGS and attributable variable costs remain distinct. Monetary
refunds have nullable non-sale unit fields, use original-sale references and
explicit cents (including arbitrary partial refunds); tax and cost reversals use
separate signed components. Valid voids invalidate the original and carry no
own monetary components. Consumed-service refunds do not automatically reverse
costs. Cancelled/unfulfilled prepaid service is fully reversed at its known
outcome; future scheduled service may have a prepaid event without recognition.
Event/posting dates remain distinct from original service dates. The audit
projection is not production recognition, ingestion, or reconciliation.

## Promotions and operations

Happy hour uses randomized sailing arms in ship/itinerary pairs and separate
16–18 and 18–20 bar windows; Photo 18–20 is an additional spillover component.
Both bar windows use the configured E4 all-in variable cost per unit, represented
as unit COGS with no additional delivery-cost deduction. Control sailings
supply observed counterfactuals. Port spa uses guest-level
randomization before exposure; requests are limited by observed venue capacity.
Retail timing uses separate randomized sailing arms with two windows (last
sea day and debark morning). Eligibility retains all qualifying guests,
including unexposed, non-redeeming and non-converting guests. Assignment precedes
exposure; engagement follows exposure. A digitally exposed treated guest may
redeem a valid positive completed discounted purchase. Venue-wide discounts are
available in treatment even when the guest did not receive a digital exposure.
Conversion is derived from eligible assigned members' observed valid purchases
in the declared venue/window; it is not inferred from redemption.

Dining reservations and available slots come from foundation's operational
events, not target revenue or CSAT. The ex-ante paid-cover assumption is 52%
before guest heterogeneity/capping: included or complimentary fulfilled
reservations are zero-price service sales with actual service costs. Paid cover
selection depends on spending propensity. Wait exposure includes unsuccessful
reservation requests; dining venue ratings respond to observed waits. Independent
approved budget is consumed only in validation, never to set realized revenue.
The assumption is explicit and must be reviewed with foundation planning inputs.

Survey response depends on segment, and not every guest responds. Individual
recommendation scores have a noisy association with observed guest-sailing spend;
issue reports aggregate from multiple venue ratings, with severity retained.
Operational waits affect venue CSAT; overall CSAT has a noisy issue association.
These are synthetic mechanisms, not evidence of real causal effects.

## Defects

Q1, Q3, Q4, Q7, Q8 and Q9 use deterministic cumulative rounded sampling.
Q2 random valid void/refund counts and mandatory service reversals are separately
reported; Bernoulli realization need not equal requested expected count.
Q6 selects complete original venue-month batches, records batch identities and
affected event IDs, and encodes every applicable money component in integer
cents without changing quantity or signs. Q12 enabled negative scenarios
contain explicit over-refund events; such a run is deliberately invalid, not
certified. Evidence contains requested and achieved counts and affected
identities. Raw records are never corrected or dropped by generation.

The read-only validation boundary may reconstruct explicitly recorded injected
fields in transient audit copies, deduplicate only corroborated Q1 copies and
normalize only corroborated Q6 batches. This is not a production quality
correction path and never changes emitted source files. Negative Q12 events are
excluded only from effect measurement and prevent certification.
