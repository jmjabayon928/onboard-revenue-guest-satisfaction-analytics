# Architecture

The project is a local, synthetic analytics demonstration. The intended flow is
seeded sources, validated ingestion, PostgreSQL raw data, dbt staging and
intermediate models, published marts, Python notebooks and Power BI Import.
The foundation creates only empty schemas and a local ownership marker.
The two environments use distinct Compose projects, ports, databases, volumes
and credentials. There is no cloud deployment, incremental processing or
production service guarantee.

See [ADR-001](decisions/ADR-001-stack-and-deployment.md) and
[security](security.md). Financial calculations will use exact cents or fixed
precision; published metrics will follow the governed metric registry.
