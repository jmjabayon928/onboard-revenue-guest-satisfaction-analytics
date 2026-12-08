"""Bootstrap roles and verify the local database identity before use."""

from .environments import ROOT, Target, compose, credentials, inspect_resources, validate_target


def connect(target: Target, passwords: dict[str, str], role: str):
    import psycopg

    validate_target(target)
    users = {"admin": "postgres", "pipeline": "aurelia_pipeline", "bi": "aurelia_bi"}
    return psycopg.connect(
        host="127.0.0.1", hostaddr="127.0.0.1", port=target.port, dbname=target.database,
        user=users[role], password=passwords[role], connect_timeout=5,
        options="-c search_path=pg_catalog", sslmode="disable",
    )


def assert_identity(conn, target: Target, *, published: bool = False) -> None:
    validate_target(target)
    row = conn.execute(
        "SELECT current_database(), current_setting('server_version_num')::integer"
    ).fetchone()
    if row[0] != target.database or not 160000 <= row[1] < 170000:
        raise ValueError("Unexpected PostgreSQL target or major version")
    relation = "marts.foundation_environment" if published else "foundation.identity"
    marker = conn.execute(f"SELECT environment FROM {relation}").fetchall()
    if marker != [(target.environment,)]:
        raise ValueError("Database ownership marker does not match selected environment")


def setup(target: Target, *, require_fresh: bool = False) -> None:
    existing = inspect_resources(target)
    if require_fresh and existing:
        raise ValueError("Fresh setup refuses pre-existing Compose resources")

    from psycopg import sql
    passwords = credentials(target, create=not existing)
    compose(target, passwords, "up", "-d", "--wait")
    with connect(target, passwords, "admin") as conn:
        row = conn.execute(
            "SELECT current_database(), current_setting('server_version_num')::integer"
        ).fetchone()
        if row[0] != target.database or not 160000 <= row[1] < 170000:
            raise ValueError("Unexpected database identity")
        exists = conn.execute("SELECT to_regclass('foundation.identity')").fetchone()[0]
        if exists is not None:
            assert_identity(conn, target)
        else:
            schemas = conn.execute(
                "SELECT nspname FROM pg_namespace WHERE nspname NOT LIKE 'pg_%' "
                "AND nspname NOT IN ('public', 'information_schema')"
            ).fetchall()
            roles = conn.execute(
                "SELECT rolname FROM pg_roles WHERE rolname IN "
                "('aurelia_pipeline', 'aurelia_bi')"
            ).fetchall()
            public_objects = conn.execute(
                "SELECT 1 FROM pg_class WHERE relnamespace = "
                "(SELECT oid FROM pg_namespace WHERE nspname = 'public')"
            ).fetchall()
            if schemas or roles or public_objects:
                raise ValueError("Refusing to bootstrap a nonempty or unrecognized target")
        for role in ("pipeline", "bi"):
            name = f"aurelia_{role}"
            if not conn.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s", (name,)
            ).fetchone():
                conn.execute(sql.SQL("CREATE ROLE {} LOGIN").format(sql.Identifier(name)))
            conn.execute(sql.SQL(
                "ALTER ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                "NOINHERIT NOREPLICATION NOBYPASSRLS PASSWORD {}"
            ).format(sql.Identifier(name), sql.Literal(passwords[role])))
        conn.execute(sql.SQL("REVOKE CONNECT, TEMPORARY ON DATABASE {} FROM PUBLIC")
                     .format(sql.Identifier(target.database)))
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO aurelia_pipeline, aurelia_bi")
                     .format(sql.Identifier(target.database)))
        conn.execute(sql.SQL("GRANT TEMPORARY ON DATABASE {} TO aurelia_pipeline")
                     .format(sql.Identifier(target.database)))
        for database in ("postgres", "template1"):
            conn.execute(sql.SQL("REVOKE CONNECT, TEMPORARY ON DATABASE {} FROM PUBLIC")
                         .format(sql.Identifier(database)))
        conn.execute((ROOT / "infrastructure" / "bootstrap.sql").read_text())
        conn.execute(
            "INSERT INTO foundation.identity (environment) VALUES (%s) ON CONFLICT DO NOTHING",
            (target.environment,),
        )
        assert_identity(conn, target)


def teardown(target: Target) -> None:
    if not inspect_resources(target):
        raise ValueError("No owned Compose resources found")
    passwords = credentials(target)
    # Authenticate and check identity before any deletion. Never delete a volume
    # merely because its name resembles this project's name.
    with connect(target, passwords, "admin") as conn:
        assert_identity(conn, target)
    compose(target, passwords, "down", "--volumes")
