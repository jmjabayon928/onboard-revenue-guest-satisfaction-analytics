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
        for schema in ("raw", "staging", "intermediate", "control", "marts"):
            pipeline.execute(f"CREATE TABLE {schema}.foundation_probe (id integer)")
            pipeline.execute(f"INSERT INTO {schema}.foundation_probe VALUES (1)")
        pipeline.execute("CREATE VIEW marts.foundation_public_probe AS SELECT 1 AS id")
        pipeline.execute("GRANT SELECT ON marts.foundation_public_probe TO aurelia_bi")
    try:
        with connect(target, passwords, "bi") as bi:
            assert_identity(bi, target, published=True)
            assert bi.execute("SELECT id FROM marts.foundation_public_probe").fetchone() == (1,)
            for statement in (
                "SELECT * FROM raw.foundation_probe",
                "SELECT * FROM staging.foundation_probe",
                "SELECT * FROM intermediate.foundation_probe",
                "SELECT * FROM control.foundation_probe",
                "SELECT * FROM foundation.identity",
                "CREATE TEMP TABLE unauthorized_temp (id integer)",
                "SELECT * FROM marts.foundation_probe",
                "INSERT INTO marts.foundation_probe VALUES (2)",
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
            for schema in ("raw", "staging", "intermediate", "control", "marts"):
                pipeline.execute(f"DROP TABLE {schema}.foundation_probe")
