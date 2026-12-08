# Warehouse reconciliation and publication gates

## Financial control

`int_financial_events` retains normalized as-of events (UTC event date and
actual posting date through inclusive cutoff). `int_financial_lifecycle`
preserves completed sale identity and cumulative linked balances; financial
violations are retained in `int_financial_violations` and block the dbt build
before dependent posting/recognition models. Field applicability, signs,
original-sale chronology and attribution, over-refunds/reversed tax/cost,
void conflict, adjustment authority and known cancellation full reversal are
checked. Staging has separate raw-to-normalized evidence, including original
amounts and quarantined linked rows. Invalid lifecycle is not resolved by
invented corrections.

Gross and extended COGS are rounded independently with PostgreSQL numeric
rounding. Amounts are company tax-exclusive; never multiply transaction
company-share price by catalogue recognition rate again. Explicit refunds
and signed adjustment/tax/COGS/variable cost deltas remain independent.
Standalone governed adjustments have no fabricated receipt, units, purchase
date or hour. An observed delivery timestamp on the actual local service date
supports the original service hour; a later-known outcome supports service
date but not an invented hour. Explicit same-day net-gaming settlement time
is retained. Posting retains the actual event date and service attribution,
original outcome timestamp and all normalized components. Valid void posting
is a derived reversal of the original posting components. A future void cannot
suppress an earlier recognized sale. Prepaid/never-delivered events remain
posting controls and contribute no service components.

`int_financial_reconciliation` independently reconstructs expected integer
cents from normalized staging (not from posting or fact values). It compares
every completed event's gross, discount, refund, adjustment, tax, COGS,
variable cost, net, original-sale identity, service and posting date against
actual posting and recognized events. Recognized guest/sailing and effective
product/venue keys are independently checked. Explained exclusion reasons:
voided, future service, outcome not known, prepaid, never delivered. Actual
posting versus service differences are not automatically revenue or COGS;
date-role timing differences remain visible in the daily posting control.
Any unexplained component cent, omitted/extra event or wrong attribution
blocks publication. Stage raw-to-normalized reconciliation must also pass;
these controls alone do not prove raw quarantine correctness.

## Denominators and budget

The detailed PCD test independently derives eligible guest-day identities from
typed booking and itinerary input. Aggregate tests compare every segment slice
and sailing-day count; APCD is independently recalculated from lower berths
and eligible days. Guest-sailing spend ties to independent service cents;
survey flags and segment joins are reconciled. Source schedule/booking
completeness and physical capacity are tested, including debark zero.

Budget control retains each source month/ship/center/version and issue date.
Allocate integer cents by planned PCD, not actual passengers or commercial
outcomes. Divide the exact integer numerator by the sum of planned weights;
floor then allocate residual by descending fractional numerator and stable
sailing_key/date_key. Both monthly source totals and every allocated daily
amount are checked with independent floor/remainder arithmetic. Approved and
forecast versions are separate; positive budget without a driver blocks the
release. A zero source amount with no driver has zero allocated amount but
zero allocation rows and is explicitly visible.

Q10 quarantine can remove a sailing whose actual passenger count is invalid.
If it also removes independently valid planned schedule rows, a monthly
budget tie-out could still redistribute the plan incorrectly. The ingestion
lane must preserve the independently valid planned driver or block/explicitly
approve the affected release scope. Do not use generator correction
instructions to recover missing planned counts. This integration dependency
requires joint verification; no native reconciliation result is claimed here.

## Test and evidence commands

After the ingestion lane loads the selected existing dataset into the isolated
local target and sets the active run/profile variables, execute one combined
dbt build with the manifest cutoff and any required ingestion run variables.
No new full-scale synthetic generation or statistical generator run is needed.

```powershell
uv run pytest tests/warehouse -q
uv run python -m scripts.cli load --environment ci-small --dataset $Dataset
if ($LASTEXITCODE -ne 0) { throw "Load failed" }
uv run python -m scripts.cli build --environment ci-small
if ($LASTEXITCODE -ne 0) { throw "Warehouse build or data test failed" }
uv run python -m scripts.cli verify --environment ci-small
if ($LASTEXITCODE -ne 0) { throw "Warehouse verification failed" }
```

The ingestion CLI supplies the active manifest cutoff and run/build UUIDs,
retains artifacts and enforces the publication guard. The dbt unit tests are
included in the build; the orchestrator must account for manifest unit-test
nodes as well as ordinary model/data-test nodes. Extend the explicit BI
allowlist only to reviewed safe supporting marts; do not grant raw, staging,
intermediate or control access. The ingestion lane owns that coordination.
Use the exact build UUID printed by the CLI to locate artifacts beneath
`local-verification/warehouse/ci-small/<build UUID>/compiled/aurelia/`.
Lint compiled PostgreSQL intermediate/mart/test SQL (the repository's existing
SQLFluff templater is raw; do not lint unresolved Jinja as PostgreSQL).
The owner must execute SQLFluff on the compiled selected sources and resolve
material findings; no lint pass is claimed before execution.

`tests/reconciliation/phase3_warehouse.sql` is the read-only machine-readable
evidence query set for the verified target. Save result sets and dbt manifest,
run_results.json and relevant ingestion receipts. Validate zero unexplained
cents, exact count/grain tests, and repeat rebuild identity as coordinated by
the Guiding Agent. Do not publish or grant BI access after a failed or skipped
material gate. No full-scale generator rerun, analytical rediscovery, Power BI
page or Phase 4 work is part of this release.
