"""Read one provider credential from the environment or the project .env file."""

import os
from pathlib import Path

KEYS = {"GEMINI_API_KEY", "OPENROUTER_API_KEY", "GROQ_API_KEY"}


def provider_key(name: str, env_file: Path) -> str:
    if name not in KEYS:
        raise ValueError("unknown provider credential")
    if name in os.environ:
        return os.environ[name].strip()
    # Single-line assignments only. Never interpolate, execute or export values.
    try:
        lines = env_file.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeError):
        raise ValueError("unreadable project environment file") from None
    found = None
    for line in lines:
        field, sep, value = line.partition("=")
        if not sep or field.strip() != name:
            continue
        if found is not None:
            raise ValueError("duplicate provider credential")
        value = value.strip()
        if value.startswith(("'", '"')):
            if len(value) < 2 or value[-1] != value[0]:
                raise ValueError("invalid provider credential quoting")
            value = value[1:-1]
        if value and (not value.isascii() or not value.isprintable() or " " in value):
            raise ValueError("invalid provider credential format")
        found = value
    return found or ""
