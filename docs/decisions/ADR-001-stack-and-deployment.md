# ADR-001 — Stack and deployment boundary

Status: Accepted design; implementation verification pending.

## Decision

Use Python 3.12 and uv, PostgreSQL 16 in local Docker Compose, dbt Core with
dbt-postgres, scientific Python and Jupyter, and Windows-native Power BI Desktop.
Use a reproducible local harness for disposable database checks and acceptance
evidence. GitHub is source storage and version control only. Keep only two
execution environments and two routine database roles.

## Alternatives

SQLite would reduce setup but would not exercise PostgreSQL permissions or the
selected dbt adapter. Managed cloud warehouses and Power BI Service would add
deployment, account and cost dependencies beyond the portfolio scope.

## Consequences

Docker and a Python installation are prerequisites. Power BI verification
requires Windows; no service deployment is claimed. Pin direct dependencies,
commit a resolver-produced lockfile, and verify frozen installation. Record
the actual Power BI build on the owner machine. No dbt packages are selected
in the foundation; later packages must be explicitly versioned and locked.

## Acceptance tests

Fresh locked installation, CLI help and invalid-target rejection, independent
environment identity and isolation, pipeline write permissions and BI denial
of unpublished objects and writes, local secret scans, formatting and static checks.
Later pipeline and Desktop checks remain separate release gates.
