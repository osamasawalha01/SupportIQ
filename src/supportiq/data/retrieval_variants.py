"""Bounded query planning and packing for independent retrieval experiments."""

import re
from collections.abc import Mapping, Sequence

from supportiq.retrieval import SearchHit, lexical_terms

from .retrieval_context import pack_context

_LITERAL = re.compile(
    r"```[\s\S]*?```|`[^`\r\n]+`|(?:https?://|/)[^\s,;،؛؟]+"
    r"|(?<![\w-])(?:[\w-]+\.)+[a-zA-Z0-9-]+"
    r"|(?<![\w-])(?:--?[a-zA-Z][\w-]*|[A-Z][A-Z0-9_-]{1,}|"
    r"[a-zA-Z]+(?:-[a-zA-Z]+){1,}|\d+(?::\d+)*(?:[.%])?)(?![\w-])"
)
_SPLIT = re.compile(
    r"[?؟;؛]\s*(?=\S)|"
    r"\s+(?=(?:and|then)\s+(?:what|which|why|how|does|do|can|should|is|are)\b)"
    r"|\s+(?=(?:و\s*)?(?:شو|كيف|ليش|هل|لماذا|أي)\s)",
    re.IGNORECASE,
)


def words(text: str) -> tuple[str, ...]:
    return tuple(term for term in lexical_terms(text) if not term.startswith("="))


def expansion(query: str, glossary: Mapping[str, Sequence[str]]) -> str | None:
    """Append up to three approved technical labels to the original query."""
    searchable = _LITERAL.sub(
        lambda m: " " if m[0].startswith(("`", "/", "http")) else m[0], query
    )
    padded = " " + " ".join(words(searchable)) + " "
    targets = []
    for target, aliases in sorted(glossary.items()):
        if " " + " ".join(words(target)) + " " in padded:
            continue
        if any(" " + " ".join(words(alias)) + " " in padded for alias in aliases):
            targets.append(target)
    return query + " " + " ".join(targets[:3]) if targets else None


def decompose(query: str) -> tuple[str, ...]:
    """Split an explicit two-part question while retaining shared technical literals."""
    protected = tuple(_LITERAL.finditer(query))
    boundaries = [
        match
        for match in _SPLIT.finditer(query)
        if not any(
            literal.start() <= match.start() < literal.end() for literal in protected
        )
    ]
    if len(boundaries) != 1:
        return ()
    split = boundaries[0]
    clauses = (query[: split.start()].strip(), query[split.end() :].strip())
    if min(len(words(clause)) for clause in clauses) < 4:
        return ()
    literals = tuple(dict.fromkeys(match[0] for match in protected))
    return tuple(
        " ".join((clause, *(item for item in literals if item not in clause)))
        for clause in clauses
    )


def merge(
    original: tuple[SearchHit, ...],
    extras: Sequence[Sequence[SearchHit]],
    *,
    k: int,
    weight: float,
    limit: int,
) -> tuple[SearchHit, ...]:
    if not any(extras):
        return original
    scores = {
        hit.chunk.chunk_id: 1 / (k + rank) for rank, hit in enumerate(original, 1)
    }
    chunks = {hit.chunk.chunk_id: hit.chunk for hit in original}
    boost: dict[str, float] = {}
    for ranking in extras:
        for rank, hit in enumerate(ranking, 1):
            ident = hit.chunk.chunk_id
            chunks[ident] = hit.chunk
            boost[ident] = max(boost.get(ident, 0.0), weight / (k + rank))
    for ident, value in boost.items():
        scores[ident] = scores.get(ident, 0.0) + value
    ranked = sorted(scores, key=lambda ident: (-scores[ident], ident))[:limit]
    return tuple(SearchHit(chunks[ident], scores[ident]) for ident in ranked)


def pack_native_cost(
    hits: Sequence[SearchHit], *, budget: int, costs: Mapping[str, int], window: int
) -> tuple[tuple[str, ...], int, int]:
    """Use native costs within small rank windows and retain original output order."""
    anchor = next(
        (
            i + 1
            for i, hit in enumerate(hits)
            if not hit.chunk.evidence.requires_additional_evidence
        ),
        len(hits),
    )
    ordered = list(hits[:anchor])
    for start in range(anchor, len(hits), window):
        group = hits[start : start + window]
        ordered.extend(sorted(group, key=lambda hit: costs[hit.chunk.chunk_id]))
    ids, tokens, skips = pack_context(ordered, budget=budget)
    included = set(ids)
    return (
        tuple(hit.chunk.chunk_id for hit in hits if hit.chunk.chunk_id in included),
        tokens,
        skips,
    )
