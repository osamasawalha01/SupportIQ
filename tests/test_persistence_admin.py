import sys
from datetime import UTC
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from supportiq import persistence_admin


def test_maintenance_commands_use_utc_and_preserve_scope():
    scope, key = uuid4(), uuid4()
    repository = Mock()
    repository.purge.return_value = (2, 1)
    repository.delete_observation.return_value = True
    repository.delete_feedback.return_value = False
    assert persistence_admin.execute(SimpleNamespace(action="purge"), repository) == {
        "observations_expired": 2,
        "feedback_expired": 1,
    }
    assert repository.purge.call_args.args[0].tzinfo == UTC
    assert persistence_admin.execute(
        SimpleNamespace(action="delete-observation", scope=scope, observation=key),
        repository,
    ) == {"deleted": True}
    assert persistence_admin.execute(
        SimpleNamespace(action="delete-feedback", scope=scope, feedback=key), repository
    ) == {"deleted": False}
    assert persistence_admin.execute(
        SimpleNamespace(action="delete-scope", scope=scope), repository
    ) == {"status": "complete"}
    repository.delete_observation.assert_called_once_with(scope, key)
    repository.delete_feedback.assert_called_once_with(scope, key)
    repository.delete_scope.assert_called_once_with(scope)


def test_maintenance_cli_requires_confirmation_and_sanitizes_failures(
    monkeypatch, capsys
):
    scope = uuid4()
    prompt = Mock(return_value="synthetic-only-password")
    monkeypatch.setattr(persistence_admin, "getpass", prompt)
    monkeypatch.setattr(sys, "argv", ["admin", "testdb", "delete-scope", str(scope)])
    with pytest.raises(SystemExit) as missing_confirmation:
        persistence_admin.main()
    assert missing_confirmation.value.code == 2
    prompt.assert_not_called()
    capsys.readouterr()
    engine, repository = Mock(), Mock()
    repository.delete_scope.side_effect = OSError("do not print synthetic exception")
    factory = Mock(return_value=engine)
    monkeypatch.setitem(
        sys.modules,
        "supportiq.postgres",
        SimpleNamespace(
            local_engine=factory, PostgresRetentionRepository=lambda _: repository
        ),
    )
    monkeypatch.setattr(
        sys, "argv", ["admin", "testdb", "delete-scope", str(scope), "--confirm-delete"]
    )
    with pytest.raises(SystemExit) as failed:
        persistence_admin.main()
    assert failed.value.code == 1
    engine.dispose.assert_called_once()
    error = capsys.readouterr().err
    assert "Maintenance failed" in error
    assert "synthetic" not in error
