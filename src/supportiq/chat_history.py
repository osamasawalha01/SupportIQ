"""Bounded, session-owned dialogue. Only completed server responses can add history."""

import re
from collections import deque
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID, uuid4

from pydantic import UUID4

from supportiq.evidence_contracts import EvidenceQuery

LIMIT = 2000


class ChatTurn(EvidenceQuery):
    """Private gateway envelope. Never pass client history fields to retrieval."""

    thread: UUID4 | None = None
    parent: UUID4 | None = None
    mode: Literal["auto", "continue", "fresh"] = "auto"


@dataclass(frozen=True, repr=False)
class Exchange:
    key: UUID
    query: str
    reply: str | None
    kind: str
    linked: bool = False
    legacy_boundary: bool = False

    @property
    def size(self):
        return len(self.query) + (1 + len(self.reply) if self.reply else 0)


@dataclass(frozen=True, repr=False)
class Dialogue:
    """Keep complete exchanges only. Source positions survive renumbering of local IDs."""

    history: tuple[Exchange, ...]
    current: str
    key: UUID = field(default_factory=uuid4)

    def legacy_entries(self):
        """A selection decision cuts older search links, not interpretation history."""
        for entry in reversed(self.history):
            yield entry
            if entry.legacy_boundary:
                break

    def previous_question(self):
        """Filter only after complete exchanges have been bounded for this turn."""
        parts = []
        for entry in self.legacy_entries():
            if entry.kind == "clarification":
                continue
            if entry.kind != "references":
                break
            parts.append(entry.query)
            if not entry.linked:
                break
        return "\n".join(reversed(parts)) or None

    def sources(self):
        counters = {"U": 0, "A": 0, "C": 0}
        rows, refs = [], {}

        def add(prefix, key, text):
            role = "assistant" if prefix == "A" else "user"
            segments = []
            start = 0
            for boundary in re.finditer(r"(?<=[.!?؟])\s+(?=\S)|\Z", text):
                end = boundary.start()
                counters[prefix] += 1
                ident = f"{prefix}{counters[prefix]}"
                segments.append({"id": ident, "text": text[start:end]})
                refs[ident] = (key, role, start, end)
                start = boundary.end()
            rows.append({"role": role, "segments": segments})

        for exchange in self.history:
            add("U", exchange.key, exchange.query)
            if exchange.reply:
                add("A", exchange.key, exchange.reply)
        add("C", self.key, self.current)
        return rows, refs


def bounded(history, size):
    start = len(history)
    for entry in reversed(history):
        size += entry.size + 1
        if size > LIMIT:
            break
        start -= 1
    return history[start:]


@dataclass(repr=False)
class Chat:
    thread: UUID | None
    grants: deque = field(default_factory=lambda: deque(maxlen=30))
    history: tuple[Exchange, ...] = ()
    pending: Exchange | None = None
    active: UUID | None = None

    def clear(self):
        self.active = self.pending = None
        self.history = ()

    def begin(self, turn: ChatTurn):
        if turn.thread != self.thread:
            raise PermissionError
        if self.thread is None:
            if turn.parent or turn.mode != "auto":
                raise ValueError
            # Legacy clients can point to a stored source, never supply new context.
            history = self.confirmed() if turn.previous_question else ()
        else:
            if turn.previous_question or (turn.mode == "fresh" and turn.parent):
                raise ValueError
            if not turn.parent:
                history = ()
            elif self.pending and turn.parent == self.pending.key:
                history = self.confirmed()
            elif self.history and turn.parent == self.history[-1].key:
                # Retry or cancelled delivery: discard the unacknowledged exchange.
                history = self.history
            else:
                raise PermissionError
        dialogue = Dialogue(bounded(history, len(turn.query)), turn.query)
        prior = None
        if turn.previous_question:
            candidates = [dialogue.previous_question()]
            candidates.extend(
                e.query for e in dialogue.legacy_entries() if e.kind == "references"
            )
            prior = next((v for v in candidates if v == turn.previous_question), None)
            if prior is None:
                raise ValueError
        elif turn.mode == "continue":
            prior = dialogue.previous_question()
        # Retain the committed parent for retries, not as another context source.
        self.history = history
        self.pending = None
        self.active = dialogue.key
        return EvidenceQuery(
            query=turn.query, conversation=turn.conversation, previous_question=prior
        ), dialogue

    def confirmed(self):
        if self.pending is None:
            return self.history
        if self.pending.size > LIMIT:
            return ()
        return (*bounded(self.history[-29:], self.pending.size), self.pending)
