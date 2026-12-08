"""Opt-in owner-native verification of two simultaneously provisioned environments."""

import os

import pytest

from scripts.database import assert_identity, connect
from scripts.environments import credentials, inspect_resources, target_for

pytestmark = [pytest.mark.database, pytest.mark.native_isolation]


def test_live_environment_isolation():
    from psycopg import OperationalError

    if os.getenv("GITHUB_ACTIONS") == "true":
        pytest.fail("The two-environment isolation test must not run in CI")
    small, full = target_for("ci-small"), target_for("release-full")
    assert inspect_resources(small)
    assert inspect_resources(full)
    small_passwords, full_passwords = credentials(small), credentials(full)
    assert not set(small_passwords.values()) & set(full_passwords.values())
    for target, passwords, wrong in (
        (small, small_passwords, full_passwords),
        (full, full_passwords, small_passwords),
    ):
        for role in ("pipeline", "bi"):
            with connect(target, passwords, role) as connection:
                assert_identity(connection, target, published=role == "bi")
                assert connection.execute("SELECT inet_server_port()").fetchone() == (5432,)
            with pytest.raises(OperationalError, match="password authentication failed"):
                with connect(target, wrong, role):
                    pytest.fail("Other environment credentials unexpectedly authenticated")
