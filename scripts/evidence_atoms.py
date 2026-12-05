"""Extractive contracts for the offline evidence synthesis feasibility pilot."""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import Field, TypeAdapter

from supportiq.data.chunk_structure import line_offsets, structure_blocks
from supportiq.rag_evidence import EvidenceViolation, ensure_plain_text
from supportiq.schemas._common import Contract
from supportiq.schemas.corpus import SourceSpan

type Role = Literal["fact", "condition", "procedure"]
_LITERAL = re.compile(
    r"`([^`\r\n]+)`|(?<![\w-])("
    r"[A-Z][A-Z0-9]{1,}(?:-[A-Za-z0-9]+)*|[A-Za-z]{2,}(?:-[A-Za-z0-9]+)+"
    r"|\d+(?:[.:]\d+)*|--?[a-zA-Z][\w-]*)(?![\w-])"
)
LABELS = {
    "en": {"fact": "Finding", "condition": "Condition", "procedure": "Procedure"},
    "msa": {"fact": "النتيجة", "condition": "الشرط", "procedure": "الإجراء"},
    "ar_jo": {"fact": "شو النتيجة", "condition": "الشرط", "procedure": "شو تعمل"},
    "ar_en_mixed": {"fact": "النتيجة", "condition": "الشرط", "procedure": "الخطوات"},
}


@dataclass(frozen=True)
class Excerpt:
    ident: str
    chunk_id: str
    start: int
    end: int
    text: str
    source_spans: tuple[SourceSpan, ...]


class AtomSelection(Contract):
    role: Role
    spans: list[str] = Field(min_length=1, max_length=3)


class Selection(Contract):
    outcome: Literal["selected", "insufficient"]
    atoms: list[AtomSelection] = Field(max_length=10)


class LocalizedAtom(Contract):
    atom_id: str
    text: str = Field(min_length=1, max_length=1200)


class Localization(Contract):
    atoms: list[LocalizedAtom] = Field(max_length=10)


SELECT = TypeAdapter(Selection)
LOCALIZE = TypeAdapter(Localization)


def catalog(evidence):
    """Issue IDs for whole prepared structure blocks and resolve pinned line ranges."""
    result = {}
    for ref, chunk in evidence.items():
        lines = chunk.text.splitlines(keepends=True)
        offsets = line_offsets(lines)
        blocks = structure_blocks(chunk.text, lines, offsets)
        for index, block in enumerate(blocks, 1):
            text = chunk.text[block.start : block.end]
            if not text.strip():
                continue
            start = block.start + chunk.prepared_range.start
            end = block.end + chunk.prepared_range.start
            sources = tuple(
                dict.fromkeys(
                    item.source
                    for item in chunk.source_map
                    if item.prepared_range.start < end
                    and item.prepared_range.end > start
                )
            )
            if not sources:
                raise EvidenceViolation("excerpt has no pinned source mapping")
            ident = f"{ref}-s{index}"
            result[ident] = Excerpt(ident, chunk.chunk_id, start, end, text, sources)
    return result


def resolve(selection, excerpts):
    """Validate issued references and keep all complementary spans in each atom."""
    if bool(selection.atoms) != (selection.outcome == "selected"):
        raise EvidenceViolation("extraction outcome disagrees with span selections")
    groups = []
    seen = set()
    for atom in selection.atoms:
        key = frozenset(atom.spans)
        if len(key) != len(atom.spans) or key in seen or not key <= excerpts.keys():
            raise EvidenceViolation("duplicate or unissued excerpt reference")
        seen.add(key)
        groups.append((atom.role, tuple(excerpts[part] for part in atom.spans)))
    return tuple(groups)


def required_literals(text):
    return frozenset(first or second for first, second in _LITERAL.findall(text))


def render(atoms, language, localized=None):
    """Compose a fixed layout; a localizer may translate atom text, not select facts."""
    source = {item["id"]: item for item in atoms}
    if not source or len(source) != len(atoms):
        raise EvidenceViolation("composition requires unique atoms")
    if localized is None:
        values = {ident: item["text"] for ident, item in source.items()}
    else:
        values = {item.atom_id: item.text for item in localized.atoms}
        if values.keys() != source.keys() or len(values) != len(localized.atoms):
            raise EvidenceViolation(
                "localized atoms changed or omitted the source inventory"
            )
    output = []
    for ident, atom in source.items():
        text = values[ident]
        ensure_plain_text(text)
        if not text.strip() or not required_literals(atom["text"]) <= required_literals(
            text
        ):
            raise EvidenceViolation("localization lost a protected literal")
        output.append(
            {
                "id": ident,
                "label": LABELS[language][atom["role"]],
                "text": text,
                "sources": atom["sources"],
            }
        )
    return output
