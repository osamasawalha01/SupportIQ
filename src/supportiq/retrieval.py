"""Provider-neutral ranked results and an offline lexical retriever."""

import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from math import isfinite, log1p
from typing import Protocol
from unicodedata import normalize

from supportiq.data.chunk_models import ChunkRecord

_ARABIC_MARKS = re.compile(r"[ـ\u064b-\u065f\u0670]")
_ARABIC_FOLD = str.maketrans("أإآٱى٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "ااااي01234567890123456789")
_WORDS = re.compile(
    r"(?<![A-Za-z0-9_])(?:[A-Fa-f0-9]{0,4}:){2,}[A-Fa-f0-9]{0,4}(?![A-Za-z0-9_])"
    r"|(?:--?(?=[A-Za-z]))?[A-Za-z0-9_]+(?:[.-][A-Za-z0-9_]+)*"
    r"|[\u0621-\u063a\u0641-\u064a\u066e-\u06d3\u06fa-\u06fc]+"
)


def lexical_terms(text: str) -> tuple[str, ...]:
    """Keep both folded words and exact technical forms in the search index."""
    surface = _WORDS.findall(
        _ARABIC_MARKS.sub("", normalize("NFC", text)).translate(_ARABIC_FOLD)
    )
    terms = []
    for token in surface:
        terms.append(token.casefold())
        if token.isascii() and (token.isupper() or not token.isalpha()):
            terms.append(f"={token}")
    return tuple(terms)


@dataclass(frozen=True)
class SearchHit:
    chunk: ChunkRecord
    score: float


class Retriever(Protocol):
    """A retriever instance searches a scope resolved by its caller."""

    def search(self, query: str, *, limit: int) -> tuple[SearchHit, ...]: ...


class BM25:
    """Index the resolved document scope and precompute BM25 term weights."""

    def __init__(
        self,
        chunks: Iterable[ChunkRecord],
        *,
        allowed_documents: Collection[str],
        k1: float,
        b: float,
    ) -> None:
        if not isfinite(k1) or k1 <= 0 or not 0 <= b <= 1:
            raise ValueError("invalid BM25 parameters")
        self._chunks = {}
        frequencies = {}
        for chunk in chunks:
            if chunk.document_id not in allowed_documents:
                continue
            if chunk.chunk_id in self._chunks:
                raise ValueError("duplicate chunk ID in lexical index")
            self._chunks[chunk.chunk_id] = chunk
            frequencies[chunk.chunk_id] = Counter(lexical_terms(chunk.text))
        lengths = {ident: counts.total() for ident, counts in frequencies.items()}
        if not sum(lengths.values()):
            raise ValueError("lexical index has no searchable text in scope")
        count = len(frequencies)
        mean_length = sum(lengths.values()) / count
        document_frequencies = Counter(
            term for terms in frequencies.values() for term in terms
        )
        self._postings = defaultdict(list)
        for ident, terms in frequencies.items():
            length_norm = k1 * (1 - b + b * lengths[ident] / mean_length)
            for term, frequency in terms.items():
                df = document_frequencies[term]
                idf = log1p((count - df + 0.5) / (df + 0.5))
                weight = idf * frequency * (k1 + 1) / (frequency + length_norm)
                self._postings[term].append((ident, weight))

    @property
    def chunk_count(self) -> int:
        return len(self._chunks)

    def search(self, query: str, *, limit: int) -> tuple[SearchHit, ...]:
        if limit < 1:
            raise ValueError("search limit must be positive")
        scores: Counter[str] = Counter()
        for term in dict.fromkeys(lexical_terms(query)):
            for ident, weight in self._postings.get(term, ()):
                scores[ident] += weight
        ranking = sorted(scores, key=lambda ident: (-scores[ident], ident))[:limit]
        return tuple(SearchHit(self._chunks[ident], scores[ident]) for ident in ranking)
