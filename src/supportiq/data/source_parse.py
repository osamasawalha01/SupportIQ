"""Parse frontmatter and classify Markdown source without rewriting code."""

import re
from collections import Counter
from dataclasses import dataclass
from typing import Literal

import yaml
from markdown_it import MarkdownIt
from markdown_it.token import Token
from yaml.events import AliasEvent
from yaml.nodes import MappingNode, Node

_MAX_YAML_DEPTH = 32
_MARKDOWN = MarkdownIt("commonmark", {"html": False}).enable("table")
_CODE_BLOCKS = frozenset({"fence", "code_block"})
_WARNING = re.compile(
    r"^[ \t]*(?:>[ \t]*)*(?:\[!(?:warning|caution|danger)\](?:\s|$)"
    r"|:{3,}(?:warning|caution|danger)\b)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class SourceLine:
    """Original physical line number and text without the newline."""

    number: int
    text: str
    kind: Literal["markdown", "code"]


@dataclass(frozen=True)
class ParsedSource:
    """Frontmatter and untouched source lines after its closing delimiter."""

    metadata: dict[str, object]
    lines: tuple[SourceLine, ...]


class _FrontmatterLoader(yaml.SafeLoader):
    """Reject ambiguous mappings and bound depth before constructing values."""

    def __init__(self, stream: str) -> None:
        super().__init__(stream)
        self._depth = 0

    def compose_node(self, parent: Node | None, index: int | Node | None) -> Node:
        event = self.peek_event()
        if isinstance(event, AliasEvent) or getattr(event, "anchor", None) is not None:
            raise ValueError("frontmatter YAML aliases and anchors are unsupported")
        if self._depth >= _MAX_YAML_DEPTH:
            raise ValueError("frontmatter YAML exceeds maximum nesting depth")
        self._depth += 1
        try:
            return super().compose_node(parent, index)
        finally:
            self._depth -= 1

    def construct_mapping(
        self, node: MappingNode, deep: bool = False
    ) -> dict[str, object]:
        mapping = {}
        for key_node, value_node in node.value:
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str):
                raise ValueError("frontmatter YAML mapping keys must be strings")
            if key in mapping:
                raise ValueError(f"duplicate frontmatter YAML key {key!r}")
            mapping[key] = self.construct_object(value_node, deep=deep)
        return mapping

    def get_single_data(self) -> dict[str, object]:
        root = self.get_single_node()
        if root is None:
            return {}
        if not isinstance(root, MappingNode):
            raise ValueError("frontmatter YAML must be a mapping")
        result = self.construct_document(root)
        if not isinstance(result, dict):
            raise ValueError("frontmatter YAML must be a mapping")
        return result


def _read_frontmatter(text: str) -> dict[str, object]:
    try:
        return yaml.load(text, Loader=_FrontmatterLoader)
    except yaml.YAMLError as error:
        raise ValueError(f"invalid YAML frontmatter: {error}") from error


def _physical_lines(text: str) -> list[str]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def _code_lines(tokens: list[Token]) -> set[int]:
    return {
        line_index
        for token in tokens
        if token.type in _CODE_BLOCKS and token.map is not None
        for line_index in range(*token.map)
    }


def parse_source(content: bytes) -> ParsedSource:
    """Decode UTF-8, parse optional top frontmatter, and locate code blocks."""
    lines = _physical_lines(content.decode("utf-8-sig"))
    metadata = {}
    body_start = 0
    if lines and lines[0].rstrip(" \t") == "---":
        for closing_index in range(1, len(lines)):
            if lines[closing_index].rstrip(" \t") == "---":
                metadata = _read_frontmatter("\n".join(lines[1:closing_index]) + "\n")
                body_start = closing_index + 1
                break
        else:
            raise ValueError("unterminated YAML frontmatter")

    body = lines[body_start:]
    code = _code_lines(_MARKDOWN.parse("\n".join(body)))
    return ParsedSource(
        metadata=metadata,
        lines=tuple(
            SourceLine(
                number=body_start + index + 1,
                text=text,
                kind="code" if index in code else "markdown",
            )
            for index, text in enumerate(body)
        ),
    )


def markdown_metrics(text: str) -> dict[str, int]:
    """Count Markdown structure and warning markers without interpreting HTML."""
    tokens = _MARKDOWN.parse(text)
    counts = Counter(token.type for token in tokens)
    code = _code_lines(tokens)
    return {
        "headings": counts["heading_open"],
        "code_blocks": counts["fence"] + counts["code_block"],
        "tables": counts["table_open"],
        "list_items": counts["list_item_open"],
        "links": sum(
            child.type == "link_open"
            for token in tokens
            for child in token.children or ()
        ),
        "warnings": sum(
            index not in code and _WARNING.match(line) is not None
            for index, line in enumerate(_physical_lines(text))
        ),
    }


def markdown_evidence(text: str) -> dict[str, list]:
    """Read structural evidence and literal destinations in their original order."""
    tokens = _MARKDOWN.parse(text)
    lines = _physical_lines(text)
    code = _code_lines(tokens)
    evidence = {"headings": [], "tables": [], "warnings": [], "links": [], "fences": []}
    for token in tokens:
        if token.type == "heading_open":
            evidence["headings"].append("\n".join(lines[slice(*token.map)]))
        elif token.type == "table_open":
            evidence["tables"].append("\n".join(lines[slice(*token.map)]))
        elif token.type == "fence":
            evidence["fences"].append((token.info, token.content))
        if token.children:
            evidence["links"].extend(
                child.attrGet("href")
                for child in token.children
                if child.type == "link_open"
            )
    evidence["warnings"] = [
        line
        for index, line in enumerate(lines)
        if index not in code and _WARNING.match(line)
    ]
    return evidence
