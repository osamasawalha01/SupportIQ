"""Per-attempt customer context. No provider text, persistence or authority."""

from dataclasses import dataclass

from supportiq.chat_history import LIMIT, Dialogue


@dataclass(frozen=True, repr=False, slots=True)
class Span:
    """Half-open Python character offsets within one issued sentence."""

    source: str
    start: int = 0
    end: int | None = None


@dataclass(frozen=True, repr=False, slots=True)
class Selection:
    """Keep prior customer spans. Pair each superseded span with its replacement."""

    # The server adapter attaches the invocation token, never a provider field.
    attempt: object
    keep: tuple[Span, ...]
    replacements: tuple[tuple[Span, Span], ...] = ()


@dataclass(frozen=True, repr=False, slots=True)
class ContextualClarification:
    """A proposed question and the attempt-bound selection it depends on."""

    selection: Selection
    question: str


@dataclass(frozen=True, repr=False, slots=True)
class Context:
    """Structural preview for independent acceptance and subsequent verification."""

    dialogue: Dialogue
    selection: Selection
    previous_question: str | None


def require(condition):
    if not condition:
        raise ValueError("invalid context selection")


def project(dialogue: Dialogue, attempt: object, selection: Selection) -> Context:
    """Resolve only against the server snapshot, never the router's mutable rows."""
    require(selection.attempt is attempt)
    keep, changes = selection.keep, selection.replacements
    require(type(keep) is tuple and type(changes) is tuple)
    require(len(keep) + len(changes) <= LIMIT)
    _, refs = dialogue.sources()
    original = {entry.key: entry.query for entry in dialogue.history}
    original[dialogue.key] = dialogue.current
    order = {key: i for i, key in enumerate(original)}

    def resolve(span):
        require(type(span) is Span and type(span.source) is str and span.source in refs)
        key, role, begin, stop = refs[span.source]
        require(role == "user")
        text = original[key][begin:stop]
        a, b = span.start, span.end if span.end is not None else len(text)
        require(type(a) is int and type(b) is int and 0 <= a < b <= len(text))
        # No cuts inside tokens. Multi-token meaning still requires explicit review.
        require(
            (not a or text[a - 1].isspace()) and (b == len(text) or text[b].isspace())
        )
        require(bool(text[a:b].strip()))
        return order[key], begin + a, begin + b

    retained = [resolve(s) for s in keep]
    require(retained == sorted(retained))
    by_source = {}
    parts = []
    for span, (index, a, b) in zip(keep, retained, strict=True):
        require(index < len(dialogue.history))
        parts.append(dialogue.history[index].query[a:b])
        by_source.setdefault(span.source, []).append((a, b, True))
    for pair in changes:
        require(type(pair) is tuple and len(pair) == 2)
        old, new = pair
        index, a, b = resolve(old)
        replacement = resolve(new)
        require(index < replacement[0])
        require(replacement[0] == len(dialogue.history) or replacement in retained)
        by_source.setdefault(old.source, []).append((a, b, False))

    for source, pieces in by_source.items():
        key, _, begin, stop = refs[source]
        cursor = begin
        for a, b, _ in sorted(pieces):
            require(cursor <= a and not original[key][cursor:a].strip())
            cursor = b
        require(cursor == stop)
        if len(pieces) > 1:
            require({kept for _, _, kept in pieces} == {True, False})

    return Context(dialogue, selection, "\n".join(parts) or None)
