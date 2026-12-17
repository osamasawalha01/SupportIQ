import sys
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from supportiq import owner_account
from supportiq.administration import Conversations, Preference
from supportiq.dashboard_api import SESSION, create_dashboard_app
from supportiq.dashboard_auth import AuthenticationDenied, OwnerSessions
from supportiq.owner_account import OwnerAccount, provision
from supportiq.provider_keys import KEYS, provider_key

PASSWORD = "temporary synthetic passphrase"


def test_account_and_reset(tmp_path, monkeypatch):
    path = tmp_path / "owner.json"
    for username, password in [
        ("ab", PASSWORD),
        ("abc", "short"),
        ("abc", " " * 30),
        ("abc", "🌵" * 64),
    ]:
        with pytest.raises(ValueError):
            provision(path, username, password, reset=False)
    with pytest.raises(ValueError):
        provision(path, "owner", PASSWORD, reset=True)
    provision(path, "owner", PASSWORD, reset=False)
    assert PASSWORD not in path.read_text()
    account = OwnerAccount.load(path)
    assert account.accepts("owner", PASSWORD)
    with pytest.raises(ValueError):
        provision(path, "owner", PASSWORD, reset=False)
    provision(path, "مالك", PASSWORD + "2", reset=True)
    other = OwnerAccount.load(path)
    assert other.salt != account.salt and not other.accepts("مالك", PASSWORD)
    assert other.accepts("مالك", PASSWORD + "2")
    path.write_text('{"salt":"00","digest":"00","version":1,"username":"owner"}')
    with pytest.raises(ValueError):
        OwnerAccount.load(path)
    monkeypatch.setattr(sys, "argv", ["setup", "create"])
    monkeypatch.setattr(sys, "stdin", Mock(isatty=lambda: False))
    with pytest.raises(SystemExit):
        owner_account.main()
    monkeypatch.setattr(sys, "stdin", Mock(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", lambda _: "owner")
    monkeypatch.setattr(
        owner_account,
        "getpass",
        Mock(side_effect=["a", "b", PASSWORD, PASSWORD, PASSWORD, PASSWORD]),
    )
    monkeypatch.setattr(owner_account, "ACCOUNT", tmp_path / "new")
    with pytest.raises(SystemExit):
        owner_account.main()
    owner_account.main()
    with pytest.raises(SystemExit):
        owner_account.main()


@pytest.fixture
def sessions(monkeypatch):
    monkeypatch.setattr(
        owner_account, "derive", lambda password, salt: password.encode()
    )
    return OwnerSessions(OwnerAccount("owner", b"salt", PASSWORD.encode()))


def test_protected_monitor_and_preferences(tmp_path, monkeypatch, sessions):
    for name in KEYS:
        monkeypatch.delenv(name, raising=False)
    (tmp_path / ".env").write_text("GEMINI_API_KEY=test-hidden\nGROQ_API_KEY=bad value")
    tags = Mock(return_value={"models": [{"name": "qwen3:8b"}]})
    monkeypatch.setattr("supportiq.ollama_generation.loopback", tags)
    reader = Mock(return_value=Conversations(enabled=True, rows=[]))
    pref = tmp_path / "config" / "providers.json"
    api = "/v1/dashboard/"
    with TestClient(
        create_dashboard_app(
            tmp_path, sessions, conversation_reader=reader, settings_file=pref
        ),
        base_url="http://localhost",
    ) as client:
        for route in ["providers", "conversations"]:
            assert client.get(api + route).status_code == 401
        assert (
            client.post(api + "providers", json={"selected": "ollama"}).status_code
            == 401
        )
        login = {"username": "owner", "secret": PASSWORD}
        for change in [{"username": None}, {"username": "other"}, {"secret": "wrong"}]:
            assert client.post(SESSION, json=login | change).status_code == 401
        token = client.post(SESSION, json=login).json()["token"]
        auth = {"Authorization": "Bearer " + token}
        assert client.get(api + "conversations", headers=auth).json() == {
            "enabled": True,
            "rows": [],
        }
        reader.side_effect = PermissionError
        assert client.get(api + "conversations", headers=auth).status_code == 403
        reader.side_effect = RuntimeError("private")
        assert client.get(api + "conversations", headers=auth).status_code == 503
        state = client.get(api + "providers", headers=auth)
        assert (
            state.json()["selected"] == "disabled" and "test-hidden" not in state.text
        )
        assert state.json()["configured"] == dict(
            ollama=True, openrouter=False, gemini=True, groq=False
        )
        for body in [dict(selected="paid"), dict(selected="gemini", active=True)]:
            assert (
                client.post(api + "providers", json=body, headers=auth).status_code
                == 400
            )
        tags.side_effect = OSError
        saved = client.post(
            api + "providers", json=dict(selected="gemini"), headers=auth
        ).json()
        assert saved["active"] is False and saved["configured"]["ollama"] is False
        assert saved == client.get(api + "providers", headers=auth).json()
        assert Preference.model_validate_json(pref.read_bytes()).selected == "gemini"
        assert client.delete(SESSION, headers=auth).status_code == 204
        assert client.get(api + "providers", headers=auth).status_code == 401
        assert client.post(SESSION, json=login).status_code == 200
        assert client.post(SESSION, json=login).status_code == 429
    with TestClient(
        create_dashboard_app(tmp_path, sessions), base_url="http://localhost"
    ) as client:
        with pytest.raises(AuthenticationDenied):
            sessions.require(token)
        sessions.attempts.clear()
        auth = {"Authorization": "Bearer " + sessions.login(PASSWORD, "owner")}
        assert not client.get(api + "conversations", headers=auth).json()["enabled"]


def test_keys(tmp_path, monkeypatch):
    name = "GEMINI_API_KEY"
    path = tmp_path / "config"
    monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValueError):
        provider_key("bad", path)
    assert not provider_key(name, path)
    with pytest.raises(ValueError):
        provider_key(name, tmp_path)
    for value in ["'bad", "x\nGEMINI_API_KEY=y"]:
        path.write_text(name + "=" + value)
        with pytest.raises(ValueError):
            provider_key(name, path)
    path.write_text("garbage\n" + name + "='ok'")
    assert provider_key(name, path) == "ok"
    monkeypatch.setenv(name, "override")
    assert provider_key(name, path) == "override"
