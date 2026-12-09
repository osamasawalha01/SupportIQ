from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from supportiq.persistence import GrantPersistenceError


@pytest.fixture
def adapter():
    pytest.importorskip("sqlalchemy")
    from sqlalchemy import exc

    from supportiq.postgres import PostgresOperationalRepository

    return exc, PostgresOperationalRepository


@pytest.mark.parametrize(
    ("stage", "kind", "sqlstate", "invalidated", "outcome"),
    [
        ("checkout", "TimeoutError", None, False, "pool_timeout"),
        ("checkout", "OperationalError", None, False, "connection_failure"),
        ("transaction", "DBAPIError", "08006", False, "connection_failure"),
        ("transaction", "DBAPIError", None, True, "connection_failure"),
        ("transaction", "DBAPIError", "55P03", False, "lock_unavailable"),
        ("transaction", "DBAPIError", "57014", False, "statement_cancelled"),
        ("transaction", "IntegrityError", None, False, "transaction_failure"),
        ("transaction", "DBAPIError", "40001", False, "transaction_failure"),
        ("transaction", "DBAPIError", "40003", False, "unknown"),
        ("transaction", "SQLAlchemyError", None, False, "unknown"),
        ("checkout", "DBAPIError", "28000", False, "unknown"),
        ("commit", "DBAPIError", "08007", False, "commit_unconfirmed"),
        ("commit", "DBAPIError", "40003", False, "commit_unconfirmed"),
        ("commit", "OperationalError", None, True, "commit_unconfirmed"),
        ("commit", "IntegrityError", None, False, "transaction_failure"),
    ],
)
def test_grant_sql_failure_reports_only_safe_classification(
    adapter, stage, kind, sqlstate, invalidated, outcome
):
    exc, repository = adapter
    error_type = getattr(exc, kind)
    if issubclass(error_type, exc.DBAPIError):
        original = RuntimeError("private driver diagnostic")
        original.sqlstate = sqlstate
        error = error_type(
            "private SQL",
            {"secret": "private parameter"},
            original,
            connection_invalidated=invalidated,
        )
    else:
        error = error_type("private driver diagnostic")
    connection = Mock()
    checkpoints = []

    @contextmanager
    def begin():
        if stage == "checkout":
            raise error
        try:
            yield connection
        except exc.SQLAlchemyError:
            checkpoints.append("rollback")
            raise
        if stage == "commit":
            checkpoints.append("commit")
            raise error

    if stage == "transaction":
        connection.execute.side_effect = error
    repo = repository(SimpleNamespace(begin=begin))
    repo._insert_observation = Mock()
    with pytest.raises(GrantPersistenceError) as caught:
        repo.issue_feedback_observation(
            uuid4(),
            SimpleNamespace(observation_id=uuid4()),
            "a" * 64,
            datetime.now(UTC),
        )
    assert caught.value.outcome == outcome
    assert str(caught.value) == outcome
    assert caught.value.__suppress_context__
    assert (
        checkpoints
        == {"checkout": [], "transaction": ["rollback"], "commit": ["commit"]}[stage]
    )
