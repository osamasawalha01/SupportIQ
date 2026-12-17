"""Owner-only metadata. No generation calls or activation mechanism."""

import json
import os
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import monotonic
from typing import Literal
from uuid import UUID

from pydantic import Field

from supportiq.provider_keys import provider_key
from supportiq.schemas._common import Contract
from supportiq.schemas.persistence import FeedbackCode, Language


class ConversationRow(Contract):
    scope: UUID
    started: datetime
    updated: datetime
    turns: int = Field(gt=0)
    responses: int = Field(ge=0)
    latest_signal: UUID | None
    searches: int = Field(ge=0)
    latency_ms: int | None
    languages: list[Language] | None
    empty_count: int
    failures: (
        list[
            Literal[
                "busy",
                "not_ready",
                "deadline_exceeded",
                "retrieval_unavailable",
                "integrity_error",
                "internal_error",
            ]
        ]
        | None
    )
    votes: int
    useful: int
    feedback: list[FeedbackCode] | None
    resolved: bool
    provider: Literal["documentation"]


class Conversations(Contract):
    enabled: bool
    rows: list[ConversationRow] = Field(max_length=50)


type Selection = Literal["disabled", "ollama", "gemini", "openrouter", "groq"]


class Preference(Contract):
    selected: Selection


class ProviderState(Preference):
    active: Literal[False] = False
    models: dict[Selection, str]
    configured: dict[Selection, bool]


MODELS = {
    "disabled": "—",
    "ollama": "qwen3:8b",
    "gemini": "gemini-4-hydrogen",
    "openrouter": "google/gemma-4-26b-a4b-it:free",
    "groq": "qwen/qwen3.8-27b",
}


def providers(root: Path, path: Path, choice: Preference | None = None):
    if choice is not None:
        path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        with NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
            json.dump(choice.model_dump(), stream)
        try:
            os.replace(stream.name, path)
        finally:
            Path(stream.name).unlink(missing_ok=True)
    current = (
        Preference.model_validate_json(path.read_bytes())
        if path.exists()
        else Preference(selected="disabled")
    )
    configured = {}
    for name in ("gemini", "openrouter", "groq"):
        try:
            configured[name] = bool(
                provider_key(name.upper() + "_API_KEY", root / ".env")
            )
        except ValueError:
            configured[name] = False
    try:
        from supportiq.ollama_generation import loopback

        tags = loopback(11434, "/api/tags", None, monotonic() + 0.6)
        configured["ollama"] = any(
            m["name"] == MODELS["ollama"] for m in tags["models"]
        )
    except Exception:
        configured["ollama"] = False
    return ProviderState(
        selected=current.selected, models=MODELS, configured=configured
    )
