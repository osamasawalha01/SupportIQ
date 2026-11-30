"""Find section boundaries and pack exact, structure-aware text windows."""

import re
from dataclasses import dataclass, replace
from itertools import accumulate
from typing import Self

from pydantic import Field, model_validator

from supportiq.schemas._common import Contract

from .chunk_models import Heading, ProtectedKind
from .source_parse import _MARKDOWN

_PROTECTED = {
    "heading_open": "heading",
    "fence": "code",
    "code_block": "code",
    "table_open": "table",
    "ordered_list_open": "ordered_steps",
    "bullet_list_open": "list",
    "blockquote_open": "quote",
}
_PRIORITY = ("callout", "table", "ordered_steps", "list", "quote", "code", "heading")
_CALLOUT = re.compile(r"^[ \t]*(:::+)(?:[a-zA-Z][\w-]*(?:\[.*\])?[ \t]*|[ \t]*)$")
_TABLE_START = re.compile(r"^[ \t]*<table(?:\s|>)", re.IGNORECASE)
_TABLE_END = re.compile(r"</table[ \t]*>", re.IGNORECASE)
_INLINE = re.compile(
    r"(?<!`)(?P<backticks>`+)(?!`)[\s\S]*?(?<!`)(?P=backticks)(?!`)"
    r"|\[[^\]\n]*\]\((?:[^()\n]|\([^()\n]*\))*\)"
)
_CUT = re.compile(r"\s+")
_SENTENCE_END = re.compile(r"[.!?؟။][\"')\]]?$")


class ChunkSizing(Contract):
    target_tokens: int = Field(strict=True, ge=1)
    soft_max_tokens: int = Field(strict=True, ge=1)
    overlap_tokens: int = Field(strict=True, ge=0)
    chars_per_token: int = Field(strict=True, ge=1)
    small_chunk_tokens: int = Field(strict=True, ge=1)

    @model_validator(mode="after")
    def require_ordered_limits(self) -> Self:
        if not self.overlap_tokens < self.target_tokens <= self.soft_max_tokens:
            raise ValueError(
                "overlap must be smaller than the target and target at most the soft maximum"
            )
        if self.small_chunk_tokens > self.target_tokens:
            raise ValueError("small chunk threshold must not exceed the target")
        return self

    def estimate(self, characters: int) -> int:
        return (characters + self.chars_per_token - 1) // self.chars_per_token


@dataclass(frozen=True)
class Block:
    start: int
    end: int
    kind: ProtectedKind | None = None
    heading: Heading | None = None
    replayable: bool = False


@dataclass(frozen=True)
class Window:
    start: int
    core_start: int
    end: int
    heading_path: tuple[Heading, ...]
    oversized: ProtectedKind | None = None


def line_offsets(lines: list[str]) -> list[int]:
    """Return the start of every LF-terminated line and the final offset."""
    return list(accumulate((len(line) for line in lines), initial=0))


def _extra_blocks(lines: list[str], code: set[int]) -> list[Block]:
    """Recognize preserved Starlight callouts and literal HTML table markup."""
    extras = []
    callouts: list[tuple[int, int]] = []
    table = None
    for number, line in enumerate(lines):
        if number in code:
            continue
        if table is None and _TABLE_START.match(line):
            table = number
        if table is not None:
            if _TABLE_END.search(line):
                extras.append(Block(table, number + 1, "table"))
                table = None
            continue
        value = line.rstrip("\n")
        marker = _CALLOUT.fullmatch(value)
        if marker is None:
            continue
        if value.strip() != marker[1]:
            callouts.append((number, len(marker[1])))
        elif callouts and len(marker[1]) >= callouts[-1][1]:
            first, _ = callouts.pop()
            extras.append(Block(first, number + 1, "callout"))
    if table is not None:
        extras.append(Block(table, len(lines), "table"))
    extras.extend(Block(first, len(lines), "callout") for first, _ in callouts)
    return extras


def structure_blocks(text: str, lines: list[str], offsets: list[int]) -> list[Block]:
    """Collect indivisible blocks and assign every source character to a block."""
    tokens = _MARKDOWN.parse(text)
    blocks = []
    code = set()
    prior_steps = None
    for index, token in enumerate(tokens):
        if token.map is None:
            continue
        start, end = token.map
        if token.type in {"code_block", "fence"}:
            code.update(range(start, end))
        if token.level:
            continue
        heading = None
        if token.type == "heading_open":
            prior_steps = None
            title = tokens[index + 1].content.strip()
            if title:
                heading = Heading(level=int(token.tag[1:]), line=start + 1, title=title)
        if token.type == "ordered_list_open":
            if int(token.attrGet("start") or 1) > 1 and prior_steps is not None:
                # Captions between steps can make CommonMark start a second list.
                start = prior_steps
            prior_steps = start
        blocks.append(
            Block(
                start,
                end,
                _PROTECTED.get(token.type),
                heading,
                token.type == "paragraph_open",
            )
        )
    blocks.extend(_extra_blocks(lines, code))
    merged: list[Block] = []
    for block in sorted(blocks, key=lambda item: (item.start, -item.end)):
        if merged and block.start < merged[-1].end:
            previous = merged.pop()
            kind = next(
                (kind for kind in _PRIORITY if kind in (previous.kind, block.kind)),
                None,
            )
            heading = previous.heading or block.heading
            merged.append(
                Block(
                    previous.start,
                    max(previous.end, block.end),
                    kind,
                    heading if kind == "heading" else None,
                )
            )
        else:
            merged.append(block)
    if not merged:
        return [Block(0, len(text))]
    return [
        replace(
            block,
            start=0 if index == 0 else offsets[block.start],
            end=offsets[merged[index + 1].start]
            if index + 1 < len(merged)
            else len(text),
        )
        for index, block in enumerate(merged)
    ]


def _split_prose(text: str, block: Block, sizing: ChunkSizing) -> list[Block]:
    """Recursively split long prose without cutting inline code or one token."""
    if (
        sizing.estimate(block.end - block.start) <= sizing.soft_max_tokens
        or block.kind is not None
    ):
        return [block]
    value = text[block.start : block.end]
    left = len(value) - len(value.lstrip())
    right = len(value.rstrip())
    protected = [match.span() for match in _INLINE.finditer(value)]
    middle = len(value) // 2
    candidates = [
        match
        for match in _CUT.finditer(value)
        if left < match.start()
        and match.end() < right
        and not any(first < match.end() < last for first, last in protected)
    ]
    if not candidates:
        return [replace(block, kind="unbreakable_prose", replayable=False)]
    # Prefer natural boundaries near the midpoint. A balanced cut bounds recursion.
    cut = (
        min(
            candidates,
            key=lambda match: (
                abs(match.end() - middle)
                + (
                    0
                    if _SENTENCE_END.search(
                        value[max(0, match.start() - 3) : match.start()]
                    )
                    else sizing.chars_per_token * (4 if "\n" in match[0] else 8)
                ),
                match.end(),
            ),
        ).end()
        + block.start
    )
    return _split_prose(text, Block(block.start, cut), sizing) + _split_prose(
        text, Block(cut, block.end), sizing
    )


def _pack_section(
    blocks: list[Block], heading_path: tuple[Heading, ...], sizing: ChunkSizing
) -> list[Window]:
    if sizing.estimate(blocks[-1].end - blocks[0].start) <= sizing.soft_max_tokens:
        return [Window(blocks[0].start, blocks[0].start, blocks[-1].end, heading_path)]
    windows = []
    index = 0
    while index < len(blocks):
        first = index
        start = blocks[first].start
        current = sizing.estimate(blocks[first].end - start)
        index += 1
        while index < len(blocks) and current < sizing.target_tokens:
            combined = sizing.estimate(blocks[index].end - start)
            if combined > sizing.soft_max_tokens or (
                combined > sizing.target_tokens
                and combined - sizing.target_tokens > sizing.target_tokens - current
                and blocks[first].kind != "heading"
            ):
                break
            current = combined
            index += 1
        end = blocks[index - 1].end
        if current > sizing.soft_max_tokens:
            windows.append(Window(start, start, end, heading_path, blocks[first].kind))
            continue
        overlap_start = start
        previous_start = windows[-1].core_start if windows else start
        for earlier in reversed(blocks[:first]):
            if (
                earlier.start < previous_start
                or not earlier.replayable
                or sizing.estimate(start - earlier.start) > sizing.overlap_tokens
                or sizing.estimate(end - earlier.start) > sizing.soft_max_tokens
            ):
                break
            overlap_start = earlier.start
        windows.append(Window(overlap_start, start, end, heading_path))
    return windows


def plan_chunks(text: str, blocks: list[Block], sizing: ChunkSizing) -> list[Window]:
    """Split by heading hierarchy, paragraph boundaries, then safe prose cuts."""
    windows = []
    hierarchy: list[Heading] = []
    section: list[Block] = []
    for block in blocks:
        if block.heading is not None:
            if section:
                windows.extend(_pack_section(section, tuple(hierarchy), sizing))
                section = []
            hierarchy = [
                heading for heading in hierarchy if heading.level < block.heading.level
            ]
            hierarchy.append(block.heading)
        section.extend(_split_prose(text, block, sizing))
    windows.extend(_pack_section(section, tuple(hierarchy), sizing))
    return windows
