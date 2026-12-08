# Local setup and verification

Prerequisites: Git, Python 3.12, uv 0.7.13, Docker with Compose v2 and a local
default Docker context. On Windows use PowerShell; GNU Make is optional.
Install Docker Desktop and ensure its Linux container engine is running.
Use a fresh, clean Git checkout. Never use real data.

## Complete foundation acceptance

Run from the repository root with the reviewed full commit and tree SHAs:

```powershell
pwsh -NoProfile -File scripts/verify-local.ps1 --environment ci-small --include-release-isolation --expected-commit <commit-sha> --expected-tree <tree-sha>
```

Windows PowerShell 5.1 can use powershell.exe in place of pwsh. The equivalent
cross-platform command is:

```sh
uv run --no-project --python 3.12 python -m scripts.verify_local --environment ci-small --include-release-isolation --expected-commit <commit-sha> --expected-tree <tree-sha>
```

Or use `make verify-local COMMIT=<commit-sha> TREE=<tree-sha>`.
Replace the placeholders with the approved identities, not arbitrary current
refs. The harness refuses a dirty or mismatched checkout and rechecks identity
after the run.

The explicit isolation option authorizes creation and teardown of **both fresh
disposable targets**, not use of an existing release database. Both must be
absent and ports 55432 and 55433 free. The harness refuses existing Compose
resources and each setup also uses the CLI's `--fresh` guard; do not stop or
delete another checkout's databases to make it pass.
Use a trusted local workstation and run one verification session at a time.

The harness executes source-only governance validation, version pins, lock
check, frozen install, tool versions, Git and Ruff whitespace formatting,
Ruff lint, applicable SQLFluff, pinned Gitleaks scans of
candidate history and tree, CLI and Windows wrapper behavior, unit and contract
tests, live database permissions for both environments, cross-environment
authentication denial and teardown. It stops on failed gates and attempts safe
cleanup of successfully provisioned targets. If setup fails partway through,
the incomplete resources are retained for inspection, not blindly deleted.

Machine-readable results are written under ignored
`local-verification/<timestamp>-<commit>/verification.json`. The report
contains exact checkout identities, commands, expected and actual native exit
codes, test counts, elapsed times, tool versions, final status and deferred
later-phase gates. Private pytest output is not persisted; parsed counts and sanitized diagnostic
codes and test names are retained. To diagnose a failed test, rerun that exact gate locally and
inspect the output privately. A nonzero harness exit blocks acceptance.
No GitHub-hosted verification is used.

## Individual operations

```sh
uv lock --check
uv sync --frozen
uv run --frozen python -m scripts.cli --help
uv run --frozen python -m scripts.cli setup --environment ci-small
uv run --frozen python -m scripts.cli test --environment ci-small
uv run --frozen python -m scripts.cli verify --environment ci-small
uv run --frozen python -m scripts.cli setup --environment ci-small --teardown
```

Use `pwsh -File scripts/run.ps1 test --environment ci-small` or
`make test ENVIRONMENT=ci-small` for the same CLI. The setup teardown command
is destructive and must target an explicitly selected project-owned database.
Preserve needed evidence before teardown.

Direct dependencies are pinned in pyproject.toml and uv.lock. Update the lock
only for intentional dependency changes using uv 0.7.13 and Python 3.12.
PostgreSQL is pinned to
`postgres:16.9-bookworm@sha256:253815cf7579ffa05e1673d92e78d37273e61be0e4414e9a1449337d7925be94`.
No extra dbt packages are selected. The verification report records server and
dependency versions. Record the installed Power BI Desktop build from Help >
About separately on Windows; do not infer it.

Generation, loading, dbt builds, reconciliation, notebooks, statistical
recovery and Power BI verification remain later-phase gates, not foundation
passes. Extend the local harness when those implementations are available.

## Resume and focused verification

After a failed gate, retain its `verification.json`. Use the same command with
`--resume <prior-verification.json>` and the reviewed current commit/tree.
Successful gates are reused only when their original source identity, exact
Git object diff, dependency scope and required runtime identity permit it.
The report preserves each original command, tested commit/tree and the
impact justification. Source changes invalidate affected gates; history
scanning runs again after any commit change. A matching installed package
inventory and Python environment avoid repeating frozen installation.

Use `--gate foundation-tests`, `--gate contract-tests`, `--gate ruff`, or
another named gate to force only selected work plus prerequisites. Repeat
`--gate` for several gates. Other successful receipts may carry forward.
An incomplete focused run exits 4; only a complete accepted gate inventory
exits 0. Use its new receipt with `--resume` to continue outstanding work.
The database gate is indivisible: fresh setup, both permission checks,
isolation and successful teardown are required. A failed or affected database
gate runs again from fresh targets, never from stale live assumptions.

Full acceptance requires actual tests under `tests/contracts/` in the combined
checkout. The contract gate discovers all non-foundation tests; its Phase 1
source scope covers the inspected contracts, registry, scenarios, generator
validator, schemas, relevant documentation/ADR inventory and test configuration.
Refresh these scopes as future phases introduce new dependencies. Do not run separate full acceptance for each foundation workstream.
Local receipts retain structured failure codes and test names without raw
failure output. Reports are trusted workstation evidence, not signed attestations.

Resume on the same trusted workstation and intact project virtual environment.
A different package inventory, Python installation or Docker engine invalidates
applicable receipts. A focused static gate does not install dependencies solely
to recover a prior receipt. An unavailable prerequisite may leave historical
receipts invalidated until they can be revalidated or executed. Do not edit
receipt JSON to claim acceptance.


## Synthetic sources (Phase 2)

Run the new generator locally, without starting a database:

```powershell
uv run --frozen python -m scripts.cli generate --environment ci-small --scenario config/scenarios/fixture.json --foundation-only --output fixture-foundation
uv run --frozen python -m scripts.cli generate --environment ci-small --scenario config/scenarios/small.json --foundation-only --output small-foundation
uv run --frozen python -m pytest tests/generator/foundation -q
```

Once both generator modules are integrated, omit `--foundation-only` to emit
the 22-entity raw dataset. For full scale use `--environment release-full`
and `--scenario config/scenarios/full.json`. Use a fresh output name each time;
existing datasets are never overwritten. See [generator design](generator.md).
Generation does not constitute loading, publication or E1–E11 certification.

## Warehouse load, build and verification

See [warehouse operation](warehouse_operation.md) for the manifest-controlled
loader, typed staging, quality evidence, guarded dbt build and publication
verification commands. Reuse the existing generated dataset for a rebuild.
