# Revenue and guest intelligence — analytical operating guide

Synthetic data, fictional company, portfolio demonstration. These notebooks
contain executable methods, not certified findings. The accepted warehouse
is the data authority; the analysis commit is a separate implementation identity.

## Shared interface for both analysis workstreams

`analysis.common.load_context()` selects a fixed local target from
`AURELIA_ANALYSIS_ENVIRONMENT` (ci-small or release-full), verifies the
absolute `AURELIA_ANALYSIS_WAREHOUSE_ROOT` environment configuration and reads
only the BI password from that checkout's ignored .secrets/<environment>.json.
The returned context exposes environment, database, port, warehouse_root,
metadata, output_dir, notebook_git_commit, notebook_git_tree, and
notebook_git_clean. The password is excluded from its representation and exports.

`read_frame(sql, params=None, *, context)` executes a single SELECT or
SELECT CTE with psycopg as aurelia_bi, with transaction read-only enforced
and the PostgreSQL 16 database, authenticated role and published environment
marker checked for every connection. Use fully qualified marts relations and
parameter binding; no admin/pipeline connection or raw/staging/control
relation may be used by analytical code. The BI publication grants remain
the database access authority. Decimal monetary values are retained as
Decimal objects, not coerced to binary floating point. Use database
aggregation for large facts, rather than extracting financial line history.

`write_results(frame, name, *, context)` writes <name>.csv and <name>.json
beneath analysis/outputs/local/<build-id> in the **analysis** checkout.
Names use lowercase letters, digits and underscores, no extension or path.
It adds environment, run_id, build_id, cutoff, manifest_sha256,
warehouse_git_commit/tree and notebook_git_commit/tree/clean. JSON has an
identity object, column names and records; Decimal values are serialized as
strings to preserve cents and CSV columns can be typed as fixed decimal
in Power Query. Missing estimates are CSV blanks and JSON nulls. Never
commit the output folder, executed notebooks, credentials or private evidence.
For a new accepted execution use a clean source checkout; a dirty-code receipt
is not eligible for certification.

The common interface does not claim to independently authenticate an owner
metadata file or discover a live build ID from the BI role. The warehouse
publishes only an environment marker, not a build-ID marker. The owner must
export the current accepted receipt immediately before analysis and leave the
warehouse unchanged throughout execution. Do not run load/build concurrently.
Do not grant analysts control-schema access to work around this boundary.

## Owner-only metadata export and native execution

Use the existing, provisioned warehouse-owning checkout and the accepted dataset;
do not regenerate full-scale data or rebuild merely to run analytics. The
owner can export the minimal receipt using the already-authorized routine
pipeline role in that checkout, not the administrative role. The owner
controls this step separately from the notebooks; the notebooks never read
the control schemas.

The following PowerShell assumes the actual absolute warehouse checkout and
analysis checkout paths are known. Set them before executing. Select the
environment that actually contains the accepted warehouse, preferably
release-full for the final realistic analysis. The owner can repeat on an
existing accepted controlled warehouse for independent-seed validation.

```powershell
$WarehouseRoot = 'C:\projects\onboard-revenue-guest-satisfaction-analytics'
$AnalysisRoot = 'C:\projects\aurelia-phase4'
$env:AURELIA_ANALYSIS_ENVIRONMENT = 'release-full'
$env:AURELIA_ANALYSIS_WAREHOUSE_ROOT = (Resolve-Path $WarehouseRoot).Path
$env:AURELIA_ANALYSIS_METADATA = Join-Path $env:AURELIA_ANALYSIS_WAREHOUSE_ROOT `
    "local-verification\analysis\accepted-$($env:AURELIA_ANALYSIS_ENVIRONMENT).json"
Push-Location $WarehouseRoot
try {
@'
import json
import os
from pathlib import Path

from ingestion.control import guarded_connection
from scripts.environments import target_for

target = target_for(os.environ["AURELIA_ANALYSIS_ENVIRONMENT"])
with guarded_connection(target) as (conn, _passwords):
    rows = conn.execute("""
        select run_id::text, build_id::text, cutoff::text, manifest_sha256,
               git_commit, git_tree, build_evidence
        from control.pipeline_run
        where environment = %s and is_current and is_current_accepted
          and load_status = 'loaded' and build_status = 'accepted'
    """, (target.environment,)).fetchall()
    if len(rows) != 1:
        raise RuntimeError("Expected exactly one current accepted build")
    run, build, cutoff, manifest, commit, tree, evidence = rows[0]
    rejected = conn.execute("""
        select run_id::text from control.load_runs
        where environment = %s and status = 'rejected'
        order by attempted_at
    """, (target.environment,)).fetchall()

metadata = {
    "status": "accepted", "environment": target.environment,
    "run_id": run, "build_id": build, "cutoff": cutoff,
    "manifest_sha256": manifest,
    "warehouse_git_commit": commit, "warehouse_git_tree": tree,
    "build_evidence": {
        key: evidence[key] for key in (
            "row_counts", "quality_outcomes", "invocation_id",
            "models_passed", "tests_passed", "unit_tests_passed", "artifact_hashes"
        )
    },
    "quality_tests": [
        {
            "rule_id": "Q14", "source": "separate rejected load",
            "outcome": "rejected", "affected_count": 1,
            "evidence_scope": "historical invalid load; not this accepted build",
            "evidence_reference": item[0],
        } for item in rejected
    ],
}
path = Path(os.environ["AURELIA_ANALYSIS_METADATA"])
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
print("Exported accepted metadata:", build)
'@ | uv run --frozen python -
    if ($LASTEXITCODE -ne 0) { throw 'Accepted metadata export failed' }
} finally {
    Pop-Location
}
```

The mandatory receipt keys are status=accepted, environment, canonical UUID
run_id and build_id, ISO calendar-date cutoff, 64-hex manifest_sha256, and
40-hex warehouse_git_commit and warehouse_git_tree. Notebook 01 also consumes
build_evidence.row_counts (the accepted raw/included/excluded/corrected-included
counts), build_evidence.quality_outcomes, and optional rule-level
quality_tests. Source manifest counts are represented by raw counts because
Phase 3 reconciled them exactly. Additional owner-confirmed test evidence may
be supplied in quality_tests with rule_id, outcome, source, affected_count,
unresolved_count, evidence_scope and evidence_reference. Preserve its real
scope and never use expected injected counts or generator answers as observed
outcomes. No historical test result is inferred from absence of exceptions.

From the clean integrated analysis checkout:

```powershell
Set-Location $AnalysisRoot
uv sync --frozen
if ($LASTEXITCODE -ne 0) { throw 'Pinned environment setup failed' }
uv run --frozen ruff check analysis/common.py analysis/revenue_guest `
    analysis/01_data_profile.ipynb analysis/03_satisfaction_vs_spend.ipynb `
    tests/analysis/test_common.py tests/analysis/revenue_guest
if ($LASTEXITCODE -ne 0) { throw 'Focused Ruff failed' }
uv run --frozen python -m pytest tests/analysis/test_common.py tests/analysis/revenue_guest -q
if ($LASTEXITCODE -ne 0) { throw 'Focused analytical tests failed' }

$Meta = Get-Content $env:AURELIA_ANALYSIS_METADATA -Raw | ConvertFrom-Json
$Out = Join-Path (Get-Location).Path "analysis\outputs\local\$($Meta.build_id)"
New-Item -ItemType Directory -Force -Path $Out | Out-Null
uv run --frozen jupyter nbconvert --to notebook --execute `
    --ExecutePreprocessor.timeout=1800 --output-dir "$Out" `
    --output "01_data_profile.executed.ipynb" analysis/01_data_profile.ipynb
if ($LASTEXITCODE -ne 0) { throw 'Notebook 01 failed' }
uv run --frozen jupyter nbconvert --to notebook --execute `
    --ExecutePreprocessor.timeout=1800 --output-dir "$Out" `
    --output "03_satisfaction_vs_spend.executed.ipynb" analysis/03_satisfaction_vs_spend.ipynb
if ($LASTEXITCODE -ne 0) { throw 'Notebook 03 failed' }
git status --short
```

The owner can also use `uv run --frozen jupyter lab` and personally restart
each kernel and run all cells. Keep executed copies under the ignored output
directory; do not save output cells into the committed source notebooks.
Review the actual executed notebook, exported CSV/JSON files and timings.
A clean notebook source and passing focused tests alone do not certify
statistical recovery or any realistic finding.

## Output schema inventory

All named outputs have CSV and JSON forms. Metric tables share metric_id,
unit, numerator, denominator, point_estimate, ci_lower, ci_upper,
sample_size, method, grain, filter_scope, limitations, status and relevant
conformed keys. Inferential outputs additionally carry group sizes/cluster
counts where applicable. Diagnostic tables use explicitly named evidence
counts or reconciliation components and include grain/scope. A blank
confidence interval on a descriptive census is not an assertion of no
uncertainty. Fleet-only rows have null ship_key.

| Prefix / file stem | Grain and intended use |
| --- | --- |
| n01_inventory | Relation and layer/disposition; source/staging/published counts (39 required marts plus up to two approved optional supporting marts) |
| n01_date_roles | Fleet date role and coverage |
| n01_coverage | Fleet/ship, service dates, guest and sailing counts |
| n01_missingness | Selected published relation/field, observed nulls |
| n01_reconciliation | Fleet control and exact expected/observed/difference |
| n01_quality | Q1–Q14 by evidence scope, source/measure and ship if available |
| n01_commercial | Metric by scope_label: fleet, ship, sailing, center, venue, product, month, day_type, day_hour |
| n01_budget | Fleet/ship/sailing/month/center supported grains, approved version and covered planned days |
| n01_yoy | Fleet or ship × comparable calendar month and prior month |
| n01_purchases | Fleet/ship/sailing, eligible cohort purchase rates |
| n01_operations | Ship × venue or center × month; center × pre/post, observed interval measures |
| n01_segments | Fleet/ship × embarkation segment type and conformed segment key |
| n01_segment_adjusted | Fleet × segment/reference; matched sailing yield contrast |
| n01_spend_distribution | Ship × guest-sailing spend band |
| n01_cross_sell | Fleet/ship × declared complementary pair, all eligible guests |
| n01_spa | Sea/port yield by fleet/ship and matched fleet ratio |
| n01_dining_revenue | Ship × month or pre/post dining revenue and eligible PCD yield |
| n01_dining_budget | Ship × month or pre/post × specialty dining center |
| n01_dining_ratings | Ship × month/pre-post or venue × month, valid rated-service observations |
| n01_dining_comparison | Comparative capacity, waits, reservations, yield and rating contrasts |
| n03_satisfaction_metrics | Fleet/ship/sailing/embark month/itinerary/segment canonical survey measures |
| n03_response_diagnostics | Eligible cohort by response status, maturity or segment |
| n03_score_spend | Fleet/ship × individual score or score band, paired spend summary |
| n03_spending_associations | Fleet/ship × correlation method/sensitivity; adjusted fleet slopes |
| n03_venue_experience | Ship × venue/center, issue category or severity subgroup |
| n03_issue_associations | Canonical issue/no-issue group means and clustered contrasts |
| n03_issue_severity | Ship × response-level maximum severity or issue-count band |
| n03_dining_ratings | Ship × month/pre-post or venue × month |
| n03_dining_comparison | Comparative, pretrend, placebo and repeated-guest sensitivity |

Mixed-grain tables are not additive fact tables. Use grain, scope_label,
metric_id, method and filter_scope to choose the exact supported estimate;
do not sum distinct counts, ratios or confidence limits across overlapping
rows. Segment key must be interpreted using segment_type. Power BI imports
should type metric columns and keys explicitly, recompute valid ratios from
numerator/denominator when the base is disjoint, and suppress fleet-only
outputs under restricted ship roles. No row-level guest data is exported.

## Methods and limitations

- Financial values use exact decimal arithmetic and service-recognized
  transactions. No promotional execution cost is subtracted again from
  commercial contribution margin. PCD includes eligible nonpurchasers;
  APCD uses lower berths; debark-only or hourly PCD yield is unsupported.
  Receipt counts and guest-sailing counts are distinct in each SQL scope.
- Approved-v1 is selected across immutable monthly issue instances valid at
  cutoff; planned day/center completeness is checked before computing
  variance. No venue/product/segment budget is manufactured. Debark
  revenue is included in the selected period actual; a debark-only scope
  has no planned denominator. YoY is conservatively restricted to equivalent
  complete calendar months supported by the observed ship date bounds.
- Segment comparisons use common sailings with at least 10 eligible guests
  per level and positive PCD; reference level is the largest eligible
  group, independent of spend. Minimum PCD weights standardize the matched
  base, requiring 12 sailings for a 499-draw percentile bootstrap.
  This controls sailing mix, not every guest-level confounder.
- E1 uses observed sea/port eligible PCD and exact revenue components;
  ship/itinerary/quarter/weekday matched strata, minimum PCD weights,
  at least 12 sailing clusters and 24 service days per type, with 499
  sailing-bootstrap draws. The ratio is a standardized contrast, not an
  unconditional causal effect. Operations intervals are observed
  capacity-positive hours, not certified complete open-hour coverage.
- E9 compares Horizon and Dawn on shared itinerary support before/after
  2025-07-01; weighted regression adjusts season and operational day type.
  At least 12 sailings in each comparison cell are required, and at least
  200 valid ratings per cell for CSAT. The preperiod differential trend
  and 2024-07-01 placebo are diagnostics, not proof of parallel trends.
  Daily weighted cluster-robust intervals and a rating-level two-way
  guest/sailing sensitivity are provided; independent center budget
  shortfall is a separate measured ratio, not a forced effect.
- E10 compares individual recommendation score and spend, never individual
  NPS. Pearson/Spearman use 499 sailing-cluster bootstrap draws with
  ranks recomputed per Spearman draw; minimum 400 pairs and 12 sailings.
  First observed sailing per guest is a repeated-guest sensitivity.
  OLS uses embarkation segment, ship, itinerary and month controls and
  two-way guest/sailing cluster covariance; asinh spending is a skew
  sensitivity preserving zero and negative values.
- E11 compares canonical overall CSAT for any issue versus no observed
  issue; minimum 200 per arm and 12 sailings, sailing bootstrap. Adjusted
  comparison uses two-way clustered covariance and controls. Issue category
  and venue rating measures are separate; response-level severity uses
  maximum known reported severity, preserving unknowns and multi-issue
  counts. Survey nonresponse, temporal ordering and unmeasured confounding
  remain material limits; no causal or real-world commercial claim.
- Bootstrap draws use a deterministic analysis seed for reproducibility.
  These are analytical uncertainty estimates, not generator truth tests.
  Controlled-seed recovery, null scenarios and realistic warehouse execution
  remain owner/Guiding Agent acceptance tasks. No new dependencies, roles,
  schemas or warehouse changes are introduced.
