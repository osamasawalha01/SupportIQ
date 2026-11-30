"""Apply a controlled vocabulary to prepared Markdown without running examples."""

import re
from collections import defaultdict
from collections.abc import Iterator
from typing import Self

from pydantic import Field, model_validator

from supportiq.schemas._common import Contract, NonBlankText, RecordId, VersionedRecord

from .enrichment_models import (
    DocumentType,
    EnrichedDocument,
    EvidenceContext,
    Tag,
    TagKind,
    TextEvidence,
    TopicLink,
    TypeDecision,
    line_sources,
)
from .preprocess_models import PreparedDocument
from .selection import AcquisitionCategory
from .source_parse import _MARKDOWN

# Mask destinations, not visible link labels. Keep offsets against the source line.
_DESTINATION = re.compile(
    r"(?<=\])\((?:[^()\n]|\([^()\n]*\))*\)|(?:https?://|mailto:)[^\s<>`|]+"
    r"|^\s*\[[^\]\n]+\]:[ \t]+.+"
)
_SHELL = frozenset({"bash", "sh", "shell", "zsh", "powershell", "ps1", "cmd"})
_SHELL_PROMPT = re.compile(r"^[ \t]*(?:\$[ \t]+|PS [^>]*>[ \t]+)?")
_INLINE_CODE = re.compile(r"(?<![\\`])`([^`\n]+)`(?!`)")
_PREFERRED_CONTEXTS = frozenset({"heading", "shell"})


class TermRule(Contract):
    label: RecordId
    kind: TagKind
    pattern: NonBlankText = Field(max_length=500)


class Taxonomy(VersionedRecord):
    version: RecordId
    content_types: dict[NonBlankText, DocumentType]
    title_overrides: dict[NonBlankText, DocumentType]
    secondary_signals: dict[AcquisitionCategory, tuple[RecordId, ...]]
    terms: tuple[TermRule, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def verify_vocabulary(self) -> Self:
        ids = {term.label for term in self.terms}
        if len(ids) != len(self.terms):
            raise ValueError("term labels must be globally unique")
        heading_ids = {
            term.label
            for term in self.terms
            if term.kind in {"entity", "protocol", "error_code"}
        }
        for labels in self.secondary_signals.values():
            if (
                not labels
                or len(set(labels)) != len(labels)
                or not set(labels) <= heading_ids
            ):
                raise ValueError(
                    "secondary category signals must be unique entity, protocol, or error terms"
                )
        for rule in self.terms:
            try:
                pattern = re.compile(rule.pattern)
            except re.error as error:
                raise ValueError(
                    f"invalid pattern for {rule.label}: {error}"
                ) from error
            if pattern.search("") is not None:
                raise ValueError(f"pattern must match content for {rule.label}")
        return self


def _type_decision(document: PreparedDocument, taxonomy: Taxonomy) -> TypeDecision:
    if document.title in taxonomy.title_overrides:
        return TypeDecision(
            document_type=taxonomy.title_overrides[document.title],
            basis="title",
            source_value=document.title,
        )
    kind = taxonomy.content_types.get(document.content_type)
    return TypeDecision(
        document_type=kind,
        basis="content_type" if kind else "unmapped",
        source_value=document.content_type,
    )


def _sections(
    text: str, lines: list[str]
) -> Iterator[tuple[int, EvidenceContext, int, str]]:
    code, headings, shell = set(), set(), set()
    for token in _MARKDOWN.parse(text):
        if token.type == "heading_open":
            headings.add(token.map[0])
        if token.type in {"fence", "code_block"}:
            start, end = token.map
            code.update(range(start, end))
            language = token.info.casefold().split()
            if (
                token.type == "fence"
                and language
                and language[0] in _SHELL
                and "output" not in language[1:]
            ):
                shell.update(range(start + 1, end))
    for index, original in enumerate(lines[:-1]):
        if index in shell:
            offset = _SHELL_PROMPT.match(original).end()
            yield index, "shell", offset, original[offset:]
        elif index not in code:
            candidate = _DESTINATION.sub(lambda match: " " * len(match[0]), original)
            yield index, "heading" if index in headings else "prose", 0, candidate
            # Use the original inline snippet so command arguments such as URLs stay exact.
            # Discover snippets in the masked text to avoid code-shaped link destinations.
            for snippet in _INLINE_CODE.finditer(candidate):
                start, end = snippet.span(1)
                if re.search(r"\S[ \t]+\S", original[start:end]):
                    yield index, "inline_code", start, original[start:end]


class Extractor:
    """Compile the reviewed rule set once for an entire corpus."""

    def __init__(self, taxonomy: Taxonomy) -> None:
        self.taxonomy = taxonomy
        self.rules = {rule.label: rule for rule in taxonomy.terms}
        self.patterns = defaultdict(list)
        for rule in taxonomy.terms:
            self.patterns[rule.kind == "diagnostic_command"].append(
                (rule, re.compile(rule.pattern))
            )

    def enrich(self, document: PreparedDocument) -> EnrichedDocument:
        lines = document.text.split("\n")
        origins = line_sources(document)
        matches = {}
        for index, section, offset, candidate in _sections(document.text, lines):
            command = section in {"shell", "inline_code"}
            for rule, pattern in self.patterns[command]:
                match = (
                    pattern.match(candidate) if command else pattern.search(candidate)
                )
                existing = matches.get(rule.label)
                if match is None or (
                    existing is not None
                    and (
                        section not in _PREFERRED_CONTEXTS
                        or existing.context in _PREFERRED_CONTEXTS
                    )
                ):
                    continue
                group = "value" if "value" in pattern.groupindex else 0
                first, last = match.span(group)
                # Optional captures and zero-width context rules yield no tag.
                if (
                    first < 0
                    or not (
                        sample := lines[index][first + offset : last + offset]
                    ).strip()
                ):
                    continue
                matches[rule.label] = TextEvidence(
                    text=sample,
                    line=index + 1,
                    column=first + offset + 1,
                    source=origins[index + 1],
                    context=section,
                )

        tags = tuple(
            Tag(kind=self.rules[label].kind, label=label, evidence=evidence)
            for label, evidence in sorted(
                matches.items(), key=lambda pair: (self.rules[pair[0]].kind, pair[0])
            )
        )
        secondary = []
        for category, labels in sorted(self.taxonomy.secondary_signals.items()):
            if category == document.category:
                continue
            for label in labels:
                if label in matches and matches[label].context == "heading":
                    secondary.append(
                        TopicLink(
                            category=category, signal=label, evidence=matches[label]
                        )
                    )
                    break
        return EnrichedDocument(
            schema_version=1,
            document=document,
            taxonomy_version=self.taxonomy.version,
            classification=_type_decision(document, self.taxonomy),
            tags=tags,
            secondary_categories=tuple(secondary),
        )
