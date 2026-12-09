# Source ingestion and warehouse operation

Phase 3 uses the certified 22-entity CSV contract and the existing PostgreSQL
16 local targets. No administrative credentials are used for routine ingestion
or dbt. No additional environment, loader service or incremental pipeline exists.

## Local lifecycle

From the clean combined candidate checkout:

```powershell
uv sync --frozen
uv run --frozen python -m scripts.cli setup --environment ci-small
uv run --frozen python -m scripts.cli load --environment ci-small --dataset "data/generated/ci-small/small-integrated"
uv run --frozen python -m scripts.cli build --environment ci-small
uv run --frozen python -m scripts.cli verify --environment ci-small
```

Substitute the actual existing dataset directory. Do not regenerate a small
or full dataset merely to rebuild the warehouse. For release-full use the
owned release-full project and a full-scale dataset. A target owned by another
checkout is refused; do not delete or take over unrelated Docker resources.
PowerShell equivalents use `scripts/run.ps1` with the same arguments. Make
uses `make load ENVIRONMENT=ci-small DATASET=...`, `make build`, `make verify`.
`test` runs Python non-database tests; `verify` checks the current accepted
warehouse rather than rebuilding it. The Phase 1 native verification script
remains available for its independent setup and permission gates.

## PostgreSQL shared memory — existing-volume container recreation

The PostgreSQL service sets `shm_size: "1gb"` (1,073,741,824 bytes) to
provide additional POSIX shared memory for parallel warehouse queries. This
does not reserve sufficient host memory by itself: confirm Docker Desktop
resource availability and stop other warehouse sessions before recreation.
The named `postgres-data` database volume is unchanged.

For an already-loaded, owned Stage A target, the owner runs the following
from the integrated checkout containing this Compose correction. Set
`$Environment` to the exact existing target used in Stage A; never select
another target or bypass ownership checks. Retain the original local secret
file and existing backup/evidence. This procedure uses existing credentials
and identity checks, recreates only the PostgreSQL container, and verifies
the same named volume before and after. It does not execute bootstrap,
load, build, or role/grant changes.

```powershell
$Environment = 'release-full' # Set to the actual Stage A target (ci-small or release-full).
@'
import json
import sys

from scripts.database import assert_identity, connect
from scripts.environments import (
    compose, credentials, docker_output, inspect_resources, target_for,
)

target = target_for(sys.argv[1])
if not inspect_resources(target):
    raise RuntimeError("Existing owned Compose resources are required")
passwords = credentials(target)
container = f"{target.project}-postgres-1"
volume = f"{target.project}_postgres-data"


def inspect_container():
    result = json.loads(docker_output("container", "inspect", container))[0]
    mounts = [m for m in result["Mounts"]
              if m["Destination"] == "/var/lib/postgresql/data"]
    if len(mounts) != 1 or mounts[0]["Type"] != "volume" or mounts[0]["Name"] != volume:
        raise RuntimeError("Existing named database volume mount is required")
    return result


def inspect_volume():
    result = json.loads(docker_output("volume", "inspect", volume))[0]
    return (result["Name"], result["CreatedAt"], result["Mountpoint"])


before = inspect_container()
before_volume = inspect_volume()
with connect(target, passwords, "admin") as conn:
    assert_identity(conn, target)

compose(target, passwords, "up", "-d", "--no-deps", "--force-recreate",
        "--wait", "postgres")

if not inspect_resources(target):
    raise RuntimeError("Owned resources missing after recreation")
after = inspect_container()
if before["Id"] == after["Id"] or inspect_volume() != before_volume:
    raise RuntimeError("Container recreation or volume continuity not verified")
if after["HostConfig"]["ShmSize"] != 1073741824:
    raise RuntimeError("Expected PostgreSQL shared-memory size was not applied")
with connect(target, passwords, "admin") as conn:
    assert_identity(conn, target)
print(docker_output("exec", container, "df", "-h", "/dev/shm"))
print("PASS: recreated PostgreSQL container, retained named volume and database identity")
'@ | uv run --frozen python - $Environment
if ($LASTEXITCODE -ne 0) { throw 'PostgreSQL container recreation verification failed' }
```

Do not run Compose down (especially down with volumes), volume removal,
fresh setup, teardown, or data generation. If any check fails, stop and
retain the volume and evidence. A regular container restart does not apply
the changed shared-memory configuration. Resume only the coordinated
native verification after successful recreation and owner confirmation of
Docker resource availability.

## Manifest preflight and raw storage

The loader verifies exact entity inventory, schema versions, CSV headers,
types/formats, raw batch/ordinal uniqueness, row counts and SHA-256 for every
source. Relative POSIX paths only; traversal, duplicate paths, symlinks and
Windows device aliases are rejected. The optional normalized configuration
sidecar must agree with the manifest identity if supplied. Only CSV is currently
implemented. Source values outside the PostgreSQL precision envelope are
structurally rejected, never rounded silently.

Files are hashed as original bytes, then parsed into private canonical CSV
snapshots. This preserves logical raw fields and avoids copying an unverified
file after validation. No existing raw relations are replaced until all
22 files pass. COPY writes into `raw.<entity>` text columns with original
source/batch/ordinal fields and nullable fields retained. All 22 replacements,
count checks, active-run switch and revocation of old BI publication grants
are one PostgreSQL transaction. A repeated load creates a new audit run,
not duplicate source rows. Invalid batches do not alter the active run or
previously accepted publication. Source files are never overwritten by the
loader. Keep original files and manifests as immutable local evidence.

## Staging contract

Exactly 22 dbt models named `stg_<entity>` in schema `staging`. Field names
and provenance are unchanged. PostgreSQL types: identifiers/text/categorical
values text, integers integer, flags boolean, dates date, UTC instants
timestamptz, monetary amounts numeric(18,2) USD, other decimals numeric(38,18).
The shared dbt variable `cutoff` is the inclusive UTC reporting cutoff from
the current loaded manifest; it is never taken from the wall clock.

Staging preserves the purchase/event/service/posting date roles and all
structurally valid sale, void, refund and adjustment inputs whose references
and chronology survive source quality checks. It does not apply cutoff-based
recognition, infer financial event values, select canonical survey responses,
or build SCD2 intervals. Those are downstream responsibilities.

Each staging model prepares a transaction-local work table using validated
raw values and already accepted parent source models, publishes only accepted
rows, then records row dispositions in the same model transaction. All source
rows are accounted for. Composite keys, source links, capacity, dates and
unresolved defects have independent dbt data tests.

| Rule | Source detection and treatment |
| --- | --- |
| Q1 | Exact event payload duplicates retain the lowest batch/ordinal; conflicting event or original sale-line identity is quarantined and blocks publication. Distinct receipts survive. |
| Q3 | Recover a missing venue only when the effective product and ship/venue mapping identify exactly one candidate; otherwise quarantine. |
| Q6 | Check homogeneous source unit declaration, integer encoding of every nonnull money field, a single corroborated effective venue-month, and catalogue-scale price/cost evidence. Divide the nine contracted monetary fields by 100 once; preserve signs, nulls and quantity; staged unit is dollars. Unsupported or mixed evidence, or a whole paid dollars batch showing the 100x outlier pattern, blocks publication. Unusual prices are not silently repaired. |
| Q7 | Missing parent/composite/effective references are quarantined, including dependent records of rejected sailings, transactions and surveys. |
| Q8 | Validate local service roles, itinerary boundaries and chronology; retain legitimate pre-cruise purchases, late events, future prepayments and late surveys. |
| Q9 | Reject invalid recommendation/CSAT scores and quarantine dependent ratings. |
| Q10 | Reject impossible physical capacity or reservation counts. For an impossible reported actual count on a completed sailing with a valid independent plan, replace only that count when all source guest-booking identities and eligibility intervals independently corroborate a unique count within physical capacity. Preserve the original raw count and evidence; otherwise block publication. |
| Q14 | Reject incompatible batches before replacement, recording offending file/field/row/reason and manifest/hash evidence. |

Q2, Q4, Q5, Q11, Q12 and Q13 remain downstream financial, survey, history,
allocation and reconciliation gates. A valid-looking linked event cannot
survive a source-quarantined original sale. Downstream must additionally
reject dependents of financially invalid originals under Q2/Q12. An independent source-to-staging planned-driver gate checks every eligible
sailing-day key and weight; any missing, duplicated or altered driver blocks
publication rather than redistributing the original monthly plan. An independent
staged booking count must corroborate each recovered actual count.
No generator answer key or injection evidence controls source classification.

## Run evidence and publication

`control.load_runs`, `control.build_runs` and `control.current_run` retain
load/run identities, cutoff, manifest/config SHA-256, Git commit/tree, status,
counts, timings and evidence locations. `control.pipeline_run` is a convenient
joined history. `control.quality_evidence` stores original raw identities,
business identities, reasons, raw values, corrected values and diagnostics;
`control.quality_summary`, `control.data_quality_result` and
`control.staging_counts` expose counts, rejection evidence and accounting.
A row has one terminal disposition; included rows may have multiple
corrections. Rule overlap is not counted as multiple excluded rows.
Expected injected counts are not substituted for observed detections.

The build uses dbt with the pipeline role and an environment-only password,
passing the loaded run ID and manifest cutoff. Actual dbt schema names are
staging, intermediate and marts. It requires the 22 source models, all
contracted published relations and reviewed supporting marts, required
reconciliation and unit-test names, every enabled project model/data-test/
unit-test execution to pass, row accounting, zero unresolved
blocking staging issues and exact source identity. A diagnostic staging-only
build is never accepted. A failed full build leaves BI publication closed,
even if some dbt relations were materialized. Previous accepted evidence is
retained; the relations themselves are not a historical snapshot.

Only the nine contracted facts, nineteen conformed dimensions,
`mart_bi_pcd_aggregate`, the twelve reviewed supporting marts listed explicitly in
`ingestion.control.SUPPORTING_MARTS`, and the existing environment marker may
be read by `aurelia_bi`. All other relations remain private. No default grants
are created. Guest-level or fleet-only report data remains subject to the
planned BI import and RLS scope restrictions.
Successful dbt artifacts and logs are retained under
`local-verification/warehouse/<environment>/<build_id>/`; artifact hashes
are checked by verify. The session advisory lock prevents concurrent normal
load/build operations on one target. This is a local full rebuild, not a
production service or incremental loading system.

## Focused acceptance

```powershell
uv run --frozen ruff check ingestion scripts/cli.py scripts/pipeline.py tests/ingestion
uv run --frozen python -m pytest tests/ingestion -m "not database" -q
uv run --frozen python -m pytest tests/foundation/test_cli.py -q
$env:AURELIA_RUN_INGESTION_DB = '1'
$env:AURELIA_TEST_ENVIRONMENT = 'ci-small'
uv run --frozen python -m pytest tests/ingestion/test_native_ingestion.py -m database -q
Remove-Item Env:AURELIA_RUN_INGESTION_DB
```

The explicit database tests replace the current **disposable ci-small**
dataset, including a generated fixture, a hand-authored quality fixture, a
duplicate load and an expected failed staging build. Set optional
`AURELIA_INGESTION_FIXTURE` to an existing generated 22-entity fixture to
avoid regeneration. Never point these tests at release-full. After tests,
load the already generated small dataset and execute build/verify once.
The locked SQLFluff raw templater remains the standalone SQL lint gate;
dbt Jinja/hook syntax and model/test execution are verified by the dbt build.
No PostgreSQL/dbt execution is claimed from offline unit tests.
