import os

import pytest

from scripts.database import assert_identity, connect
from scripts.environments import credentials, target_for

pytestmark = pytest.mark.database


def test_role_permissions():
    from psycopg.errors import InsufficientPrivilege

    target = target_for(os.environ.get("AURELIA_TEST_ENVIRONMENT", "ci-small"))
    passwords = credentials(target)
    with connect(target, passwords, "pipeline") as pipeline:
        assert_identity(pipeline, target)
        pipeline.execute("CREATE TEMP TABLE foundation_temporary (id integer)")
        for statement in (
            "CREATE ROLE unauthorized",
            "CREATE SCHEMA unauthorized",
            "UPDATE foundation.identity SET environment = 'release-full'",
        ):
            with pytest.raises(InsufficientPrivilege), pipeline.transaction():
                pipeline.execute(statement)
        for schema in ("raw", "staging", "intermediate", "control", "marts"):
            pipeline.execute(f"CREATE TABLE {schema}.foundation_probe (id integer)")
            pipeline.execute(f"INSERT INTO {schema}.foundation_probe VALUES (1)")
        pipeline.execute("CREATE VIEW marts.foundation_public_probe AS SELECT 1 AS id")
        pipeline.execute("GRANT SELECT ON marts.foundation_public_probe TO aurelia_bi")
        pipeline.execute("CREATE TABLE marts.foundation_published_probe (id integer)")
        pipeline.execute("INSERT INTO marts.foundation_published_probe VALUES (1)")
        pipeline.execute("GRANT SELECT ON marts.foundation_published_probe TO aurelia_bi")
    try:
        with connect(target, passwords, "bi") as bi:
            assert_identity(bi, target, published=True)
            assert bi.execute("SELECT id FROM marts.foundation_public_probe").fetchone() == (1,)
            assert bi.execute("SELECT id FROM marts.foundation_published_probe").fetchone() == (1,)
            row = bi.execute(
                "SELECT rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls "
                "FROM pg_roles WHERE rolname = current_user"
            ).fetchone()
            assert row == (False, False, False, False, False)
            assert bi.execute(
                "SELECT has_database_privilege(current_user, 'postgres', 'CONNECT'), "
                "has_database_privilege(current_user, 'template1', 'CONNECT')"
            ).fetchone() == (False, False)
            for statement in (
                "SELECT * FROM raw.foundation_probe",
                "SELECT * FROM staging.foundation_probe",
                "SELECT * FROM intermediate.foundation_probe",
                "SELECT * FROM control.foundation_probe",
                "SELECT * FROM foundation.identity",
                "CREATE TEMP TABLE unauthorized_temp (id integer)",
                "SELECT * FROM marts.foundation_probe",
                "INSERT INTO marts.foundation_probe VALUES (2)",
                "INSERT INTO marts.foundation_published_probe VALUES (2)",
                "UPDATE marts.foundation_published_probe SET id = 2",
                "DELETE FROM marts.foundation_published_probe",
                "CREATE TABLE marts.unauthorized (id integer)",
                "CREATE ROLE unauthorized",
                "CREATE SCHEMA unauthorized",
                "UPDATE foundation.identity SET environment = 'release-full'",
            ):
                with pytest.raises(InsufficientPrivilege), bi.transaction():
                    bi.execute(statement)
    finally:
        with connect(target, passwords, "pipeline") as pipeline:
            pipeline.execute("DROP VIEW marts.foundation_public_probe")
            pipeline.execute("DROP TABLE marts.foundation_published_probe")
            for schema in ("raw", "staging", "intermediate", "control", "marts"):
                pipeline.execute(f"DROP TABLE {schema}.foundation_probe")
