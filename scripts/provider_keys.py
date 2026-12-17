"""Project-root wrapper for the isolated provider runners."""

from pathlib import Path

from supportiq.provider_keys import KEYS as KEYS
from supportiq.provider_keys import provider_key as read_key

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def provider_key(name: str) -> str:
    return read_key(name, ENV_FILE)
