# Synthetic source generator

All business data are fictional. The accepted scenario validator is the sole
configuration authority. Scale controls the population and date range;
controlled, realistic, null-effect and unprofitable-promotion mechanisms are
commercial choices. Use normalized configuration and stable named random
streams; the master seed is never a process-randomized Python hash.

## Shared interfaces

`generator.generate.generate_foundation(config)` (also exported by
`generator.modules.foundation`) accepts normalized configuration and returns
exactly eleven named, compact, re-iterable sequences of immutable business
row mappings. Values use the source schema's JSON scalar types; provenance
is appended at serialization. Canonical rows are clean of intentional
business-invalid defects. Valid Q5 tier transitions are part of this canonical
population. No consumer may mutate the foundation.

`generator.modules.commercial.generate_commercial(config, foundation)`
returns exactly eleven named row iterables, in deterministic producer order.
Optional `quality_evidence` metadata is a mapping keyed by rule ID; an optional
`close()` releases disk-backed rows after serialization. The serializer
preserves supplied source_system, batch_id, source_row_number and schema_version,
assigning them when absent. Row ordinals must be strictly increasing inside
each entity/raw batch. The manifest batch_id identifies the file envelope;
a file may preserve multiple raw sub-batches (notably Q6). No sorting of
millions of commercial rows or in-memory transaction copy is required.

`generator.context.named_rng(seed, stream, *keys)` provides a fresh independent
stream. `guest_preferences(config, guest_id)` exposes stable pre-outcome latent
zero-spend and heterogeneous preferences for the commercial module, not extra
raw columns. The commercial generator must preserve every eligible guest in
the denominator, including those with no transactions.

## Population assumptions

The default fleet uses the certified lower-berth/physical capacities, with
fixture limited to twelve planned guests per sailing for hand verification.
Small/full use the configured occupancy bounds and higher seasonal demand.
Schedules begin two days before the reporting start and retain complete final
boundary sailings. Completed means debark by cutoff; future sailings remain
booked with no eligible days in the guest population. Same-day turnarounds
have distinct UTC embark/debark times. Fictional ship clocks use UTC−4 for
Caribbean/Bahamas and UTC−8 for Alaska. Horizon Alaska voyages remain within
May–September. Repeat guests never have overlapping bookings across ships.
Guest eligibility is half-open; cancelled/no-show/booked rows contribute no
eligible guest nights. No actual passenger names or real identities exist.

All nine revenue centers are represented on each ship, with ship-specific
venue and product IDs. Catalog prices/costs are synthetic USD cents; commission
and concession use their declared recognition fractions; gaming is net gaming,
not wager turnover. The catalog provides a baseline product per center.

Operations are generated from schedule, planned occupancy and independent
operational random streams, before commercial transactions or survey outcomes.
Horizon specialty dining capacity/waits/reservation conversion change after
the configured E9 onset; the null-effect variant disables disruption. No
realized CSAT or revenue target is imposed. Approved and revised monthly
budgets use planned PCD and independent center-level planning rates, not actual
guests, sales, waits, realized revenue or the E9 target. The independent dining planning
rate is 18% planned slots per planned guest × 94% normal fulfilled slot
utilization × 52% paid covers × the catalog unit price ($45 at present),
or $3.95928 per planned PCD before the existing monthly variation. Normal
reservation demand is uniform over 82–108% of planned slots and fulfillment
is capped at capacity, implying expected normal utilization of approximately
93.77%, rounded to 94% for planning. The paid-cover mix is a declared
ex-ante assumption consistent with the commercial design; the budget does
not read commercial rows or realized results. Approved and revised amounts
retain their independent named RNG and exact-cent rounding. Amounts are exact
decimal-text dollars; no allocation engine is implemented.

## Quality and provenance

Q5 produces complete valid tier histories, including exact embarkation and
later effective instants. Q10 injects impossible capacity or fulfillment
only after the clean population has been passed to the commercial generator.
Q10 requests are rounded half-up by source; fixture ensures one applicable
case per positive-rate stratum. Q11 and Q13 write separate negative
publication fixtures; these are not claims of implemented warehouse checks.
Q14 writes separate small incompatible 22-file batches with version, header,
type or hash defects; these are intended for atomic pre-load rejection.
The canonical manifest never points at those invalid batches. Quality
evidence records requested/achieved counts and affected identities, not
loader outcomes or certification.

CSV is UTF-8 with fixed header order, LF line endings and deterministic producer
row order. Blank fields represent null; booleans use true/false; decimal
values remain strings. Files receive SHA-256 over actual bytes and exact row
counts. The canonical config hash uses sorted-key compact UTF-8 JSON.
`business_hashes.json` excludes generation timestamps and timings.
`manifest.json` is the accepted 22-entity manifest; `foundation_manifest.json`
is explicitly diagnostic and not a valid 22-entity loader manifest.
Output is staged locally and published only as a complete directory. Generated
data and private configurations remain ignored. The full scale streams
commercial rows rather than materializing all transactions in RAM.

## Verification boundary

The local Phase 1 harness discovers generator tests in its non-foundation test
suite when integrated; focused development uses `make generator-foundation-test`
or `uv run --frozen python -m pytest tests/generator/foundation -q`.
The complete integrated full-scale generation and controlled E1–E11
calibration remain integration gates. No loader, warehouse allocation,
reconciliation, statistical rediscovery or report publication is implemented
by this foundation.
