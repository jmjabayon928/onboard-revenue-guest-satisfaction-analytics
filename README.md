# Onboard Revenue & Marketing Intelligence

**Synthetic data — fictional company — portfolio demonstration.**

Aurelia Seas Cruise Line is a fictional cruise operator. This project is designed
to demonstrate reproducible onboard revenue, marketing effectiveness and guest
satisfaction analytics. It is not a production system or evidence of real
commercial performance.

## Current status

Engineering foundation in development. Source generation, ingestion, warehouse
models, analysis and Power BI reporting are not yet implemented or certified.
No empirical findings are available.

## Getting started

Use Python 3.12, uv and Docker Compose v2. See [setup](docs/setup.md),
[architecture](docs/architecture.md) and [database security](docs/security.md).
The local environments are `ci-small` and `release-full`. Verification runs
locally using the consolidated harness, including on Windows; GitHub is source
storage and version control only.

## Planned workflow

Synthetic sources → validated loader → PostgreSQL/dbt → certified marts →
Python analysis and Power BI Desktop. Power BI Service deployment is excluded.

See [CHANGELOG](CHANGELOG.md) for implementation history and [LICENSE](LICENSE)
for the MIT license.
