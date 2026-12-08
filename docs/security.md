# Database security

Only the shared CLI selects database targets. No host, port, database or
Compose-project overrides are supported. PostgreSQL is bound to loopback.
Local credentials are generated independently in ignored .secrets files.
Keep those files private and retain them for existing volumes. On Windows,
restrict their NTFS permissions to your account. The administrative postgres
role is for setup and explicit teardown, not normal execution.

The pipeline role owns the raw, staging, intermediate, marts and control
schemas. The BI role has usage on marts and SELECT on explicitly approved
published relations only. Analysis uses the same read boundary. The only published foundation relation is
`marts.foundation_environment`, a non-sensitive environment marker; BI cannot
read the underlying administrative identity table. Publishing
must grant SELECT individually; there is no default grant on new relations.
Both routine roles have no superuser, role creation or database creation
authority. Do not expose the PostgreSQL port or reuse local credentials.

Setup and teardown check Compose ownership labels and reject conflicting resources.
A checkout must retain its original local credentials and cannot take over a
running project belonging to another checkout. Teardown verifies the database identity marker before removing its Compose
volume. It is destructive and must be explicitly requested. Never use
global Docker prune or reset an arbitrary database.

The consolidated acceptance harness requires both targets to be absent before
provisioning. It deletes only targets it successfully provisioned, using the
ordinary guarded teardown. Partial setup failures may require manual recovery;
never remove an unverified database. Secret scanning uses a pinned local
container and a temporary self-contained Git checkout. Evidence stays ignored
under `local-verification/`; do not publish private diagnostic material.
