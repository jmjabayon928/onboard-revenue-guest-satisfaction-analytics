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

Operational slots are generated from schedule, planned occupancy and independent
operational random streams, before commercial transactions or survey outcomes.
For Spa, foundation-only rows carry the slot plan and zero reservation outcomes;
the full commercial run supplies the actual allocation counts before serialization.
This diagnostic foundation-only output is not completed commercial evidence.
Horizon specialty dining capacity/waits/reservation conversion change after
the configured E9 onset; the null-effect variant disables disruption. No
realized CSAT or revenue target is imposed. Approved and revised monthly
budgets use planned PCD and independent center-level planning rates, not actual
guests, sales, waits, realized revenue or the E9 target. The independent dining planning
rate is 18% planned slots per planned guest × 94% normal fulfilled slot
utilization × 52% paid covers × the catalog unit price ($45 at present),
or $3.95928 per planned PCD before the existing monthly variation. Normal
dining reservation demand is uniform over 82–108% of planned slots and fulfillment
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


## Promotion design remediation

Happy hour selects the existing first sea day (first port day only when no sea
day exists). The prospective block is ship, itinerary, warehouse operational-date
season and weekday, day type, local 16:00 start, effective Bars venue and effective
Photo component set. Only completed, occupied sailings inside the reporting
period and evaluation cutoff participate. Each block of at least three eligible
sailings receives a seed-stable shuffled assignment: approximately half treatment,
with at least two independent randomized control sailings. Smaller blocks have
no promotion instance or randomized assignment. They retain normal baseline
16–18 and 18–20 bar demand and the baseline Photo window. The full calendar must
provide at least 24 independent clusters per arm; smaller diagnostic scales may
remain underpowered. No outcomes are consulted. The existing retail experiment
uses its original independent stream. Photo displacement uses independent 10%
thinning of baseline late-window demand, consuming identical daily random draws
in both E4 arms so the displacement does not alter subsequent ordinary demand. The generator's observed E4 audit checks
the actual exact-block control counts; the downstream warehouse remains
authoritative for attribution, component completeness, receipt minima and
matched inference.

Spa planned slots remain 12% of planned guests, rounded half-up, determined
before assignment and demand. The standard port-day opportunity probability is
3.5% times individual propensity, multiplied by 1.40 for assigned treatment
(50% of eligible guests in expectation). This provides prospective headroom at
ordinary propensities; it is not a guarantee of unlimited capacity or a license
to modify it after demand. Sea-day demand retains the E1/E5 adjustment. Each
eligible guest's actual request is drawn, then requests are shuffled using the
existing Spa stream and allocated against the planned available slots. Every
fulfilled reservation creates exactly one original paid booking; excess demand
is recorded as lost, including when alternate parameters or small populations
bind capacity. Null-effect removes the promotion demand multiplier and discount,
not the allocation mechanism. The daily Spa service window is 10–16 local on
sea/port days, within the planned 08–22 open interval; the existing model has no
Spa sales on embark/debark days. The generator verifies actual allocation coverage of every planned Spa interval
(and actual happy-hour participation against the prospective design), together
with original booking identity, quantity and service-time reconciliation before
intentional quality injection;
subsequent voids/refunds/adjustments can reduce recognized bookings or revenue
without changing the original reservation allocation. Existing exact-cent
financial rules are unchanged.

`generate_commercial` exposes bounded, in-memory `spa_reservations` metadata keyed
by the existing operation-event identity, not a new source entity. Both integrated
serialization and generator effect validation call
`generator.promotion_design.integrated_foundation` to overlay only the three
reservation counts on immutable planned rows. Q10 operates after the overlay,
retaining its existing intentional defect behavior. Direct consumers of
foundation-only rows must not interpret zero reservations as observed commercial
demand. Published integrated data retain the 22-entity contract; no new grants,
tables or columns are required. Capacity validation requires interval coverage,
positive slots, no excess requests or lost demand, and reconciled counts. An
exactly filled capacity with no lost demand is not classified as constrained.
Bahamas port days remain before the first sea day; no artificial placebo day is
added.

### Owner-only regeneration procedure (pending release authorization)

In a clean worktree at the approved remediation commit, preserve the accepted
original dataset directory and its immutable manifest, normalized scenario,
hashes and evidence. Use that exact normalized configuration (including seed,
scale, variant, cutoff and all quality settings); do not substitute defaults
or overwrite the old output. Example PowerShell (edit the two paths):

```powershell
$ErrorActionPreference = 'Stop'
$Scenario = 'C:\path\to\accepted-dataset\normalized_config.json'
$NewData = 'C:\path\to\new-promotion-remediation-dataset'
if (!(Test-Path -LiteralPath $Scenario)) { throw 'Missing accepted configuration' }
if (Test-Path -LiteralPath $NewData) { throw 'Refusing existing output' }
uv run --frozen --no-sync python -m generator.promotion_design --scenario $Scenario
if ($LASTEXITCODE -ne 0) { throw 'Calendar preflight failed' }
uv run --frozen --no-sync python -m pytest tests/generator tests/contracts -q
if ($LASTEXITCODE -ne 0) { throw 'Focused source verification failed' }
# Execute only after Guiding Agent approves full-scale source regeneration.
uv run --frozen --no-sync python -m generator.generate --scenario $Scenario --output $NewData
if ($LASTEXITCODE -ne 0) { throw 'Source generation failed' }
Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $NewData 'manifest.json')
Get-Content -Raw -LiteralPath (Join-Path $NewData 'generation_evidence.json')
```

Compare the new `business_hashes.json` with the original and retain the new
manifest and preflight evidence. The normalized config hash should remain
identical for the same input. Unrelated foundation population, itinerary,
capacity plan and budget inputs should remain identical. Changed promotion arms
and purchases may change sale identifiers, lifecycle draws, quality-injection
identities, pre-cruise lead-time draws, derived spend and surveys because the
existing transaction serial is sailing-wide; do not claim byte identity for
those dependent entities.
Spa allocation uses the prior demand stream and unchanged capacity. Existing
generator controlled/null/unprofitable validation must be recertified on its
prespecified seeds under separately authorized execution. The source generation
command does not load or build any database; loading, warehouse certification
and analytical recertification are separate approval gates.
