"""Only synthetic credentials in isolated directories."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import provider_keys as keys  # noqa: E402


@pytest.fixture
def env_file(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    monkeypatch.setattr(keys, "ENV_FILE", path)
    for name in keys.KEYS:
        monkeypatch.delenv(name, raising=False)
    return path


@pytest.mark.parametrize("name", sorted(keys.KEYS))
def test_one_key_only(env_file, name, monkeypatch):
    assert keys.provider_key(name) == ""
    env_file.write_text(
        f'# comment\n{name} = "fake=token#part"\nUNRELATED=test\n',
        encoding="utf-8-sig",
    )
    monkeypatch.delenv("UNRELATED", raising=False)
    assert keys.provider_key(name) == "fake=token#part"
    assert name not in os.environ and "UNRELATED" not in os.environ
    for explicit in ("override", ""):
        monkeypatch.setenv(name, explicit)
        assert keys.provider_key(name) == explicit


def test_bad_input_is_redacted(env_file, capsys):
    name = "OPENROUTER_API_KEY"
    for text in ("'sample", "sample value", "sample\n" + name + "=other"):
        env_file.write_text(name + "=" + text, encoding="utf-8")
        with pytest.raises(ValueError) as caught:
            keys.provider_key(name)
        assert "sample" not in str(caught.value)
    with pytest.raises(ValueError):
        keys.provider_key("UNRELATED")
    assert capsys.readouterr() == ("", "")
