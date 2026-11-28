"""Measure raw MDX with lexical rules and leave the source bytes intact."""

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from itertools import pairwise


@dataclass(frozen=True)
class Profile:
    """Raw-document metrics and the token sequence used for similarity checks."""

    metrics: dict[str, object]
    similarity_words: tuple[str, ...]


_NEWLINE = re.compile(r"\r\n|\r|\n")
_NEWLINE_NAMES = {"\n": "lf", "\r\n": "crlf", "\r": "cr"}
_WORDS = re.compile(r"\w+")
_FRONTMATTER = re.compile(
    r"\A---[ \t]*(?:\r\n|\r|\n)(?P<fields>.*?)(?:^|(?<=\r))---[ \t]*(?:\r\n|\r|\n|\Z)",
    re.MULTILINE | re.DOTALL,
)
_METADATA_FIELDS = ("title", "description", "pcx_content_type")
_METADATA_FIELD = re.compile(r"^(title|description|pcx_content_type):[ \t]*(.*)$")
_QUOTED_SCALAR = re.compile(r"""("(?:\\.|[^"\\])*"|'(?:''|[^'])*')[ \t]*(?:#.*)?""")
_BLOCK_SCALAR = re.compile(r"[>|](?:[1-9][+-]?|[+-][1-9]?)?")

_FENCE_PREFIX = r"^[ \t]*(?:>[ \t]*)*(?:(?:[-+*]|[0-9]{1,9}[.)])[ \t]+)?"
_PROSE_BOUNDARY = re.compile(
    rf"{_FENCE_PREFIX}(?:(?P<backticks>`{{3,}})(?!`)(?P<backtick_info>[^`\n]*)"
    r"|(?P<tildes>~{3,})(?P<tilde_info>[^\n]*))$"
    r"|(?s:<!--.*?-->|\{\s*/\*.*?\*/\s*\})",
    re.MULTILINE,
)
_CONFIGURATION_FENCES = frozenset(
    {"apache", "conf", "ini", "json", "jsonc", "nginx", "toml", "xml", "yaml", "yml"}
)
_INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)[^\n]*?(?<!`)\1(?!`)")
_HEADING = re.compile(r"^[ \t]{0,3}(#{1,6})(?:[ \t]+|$)", re.MULTILINE)
_TABLE_DIVIDER = re.compile(
    r"(?=[^\n]*\|)[ \t]*\|?[ \t]*:?-{3,}:?[ \t]*(?:\|[ \t]*:?-{3,}:?[ \t]*)*\|?[ \t]*"
)
_WARNING = re.compile(
    r"^[ \t]*(?:(?:>[ \t]*)?\[!(?:warning|caution|danger)\]"
    r"|:{3,}(?:warning|caution|danger)\b|<(?:Warning|Caution|Danger)\b"
    r"|<(?:Aside|Callout|Alert)\b[^>]*\btype\s*=\s*[\"'](?:warning|caution|danger)[\"'])",
    re.IGNORECASE | re.MULTILINE,
)
_LINK = re.compile(
    r"(?<![!\\])\[[^\]\n]*\](?:\([^\n)]*\)|\[[^\]\n]*\])"
    r"|(?<!\\)<(?:https?://|mailto:)[^>\s]+>|<a\b[^>]*\bhref\s*=",
    re.IGNORECASE,
)
_NAMED_ERROR = re.compile(
    r"\b(?:ERR_[A-Z0-9_]+|(?:SEC|SSL|TLS)_ERROR_[A-Z0-9_]+|PR_[A-Z0-9_]+_ERROR"
    r"|DNS_PROBE_[A-Z0-9_]+|NXDOMAIN|SERVFAIL|REFUSED|FORMERR|NOTIMP)\b"
)
_NUMERIC_ERROR = re.compile(
    r"\b(?:HTTP(?:/[0-9]+(?:\.[0-9]+)?)?(?:[ \t]+(?:response|status|error))?"
    r"|(?:error|status)(?:[ \t]+code)?)[ \t:]+[*`_]*([45][0-9]{2}|1[0-9]{3,4})\b",
    re.IGNORECASE,
)


def _metadata_scalar(value: str, following: list[str]) -> str | None:
    value = value.strip()
    quoted = _QUOTED_SCALAR.fullmatch(value)
    if quoted:
        literal = quoted[1]
        return (
            literal[1:-1].replace("''", "'") if literal[0] == "'" else literal[1:-1]
        ).strip() or None

    value = re.sub(r"(?:^|[ \t]+)#.*$", "", value).rstrip()
    if _BLOCK_SCALAR.fullmatch(value):
        lines = []
        for line in following:
            if line and line[0] not in " \t":
                break
            lines.append(line.strip())
        separator = " " if value[0] == ">" else "\n"
        return separator.join(lines).strip() or None
    return None if value.casefold() in ("", "null", "~") else value


def _metadata_and_body(text: str) -> tuple[dict[str, object], str]:
    frontmatter = _FRONTMATTER.match(text)
    metadata: dict[str, object] = dict.fromkeys(_METADATA_FIELDS)
    metadata["frontmatter_present"] = frontmatter is not None
    if frontmatter is None:
        return metadata, text

    lines = _NEWLINE.split(frontmatter["fields"])
    for index, line in enumerate(lines):
        if field := _METADATA_FIELD.fullmatch(line):
            metadata[field[1]] = _metadata_scalar(field[2], lines[index + 1 :])
    return metadata, text[frontmatter.end() :]


@dataclass(frozen=True)
class _BodyShape:
    prose: str
    code_blocks: int
    unclosed_fences: int
    configuration_examples: int


def _body_shape(body: str) -> _BodyShape:
    # Match each comment or fence in source order so examples inside comments do not mask prose.
    position = 0
    prose_parts: list[str] = []
    code_blocks = unclosed = configuration_examples = 0
    while match := _PROSE_BOUNDARY.search(body, position):
        prose_parts.append(body[position : match.start()])
        position = match.end()
        marker = match["backticks"] or match["tildes"]
        if marker:
            code_blocks += 1
            info = match["backtick_info"] if match["backticks"] else match["tilde_info"]
            info_parts = info.split(maxsplit=1)
            if info_parts and info_parts[0].casefold() in _CONFIGURATION_FENCES:
                configuration_examples += 1

            closing = re.compile(
                rf"{_FENCE_PREFIX}{marker[0]}{{{len(marker)},}}[ \t]*$", re.MULTILINE
            ).search(body, position)
            if closing:
                position = closing.end()
            else:
                unclosed += 1
                position = len(body)
        prose_parts.append(" " + "\n" * body.count("\n", match.start(), position))
    prose_parts.append(body[position:])
    return _BodyShape(
        "".join(prose_parts), code_blocks, unclosed, configuration_examples
    )


def _structure(shape: _BodyShape) -> dict[str, int]:
    prose = _INLINE_CODE.sub(" ", shape.prose)
    levels = [len(match[1]) for match in _HEADING.finditer(prose)]
    # The title is the implicit level-one heading for the source page.
    jumps = sum(after > before + 1 for before, after in pairwise([1, *levels]))
    tables = sum(
        "|" in header and _TABLE_DIVIDER.fullmatch(divider) is not None
        for header, divider in pairwise(prose.split("\n"))
    )
    return {
        "headings": len(levels),
        "heading_jumps": jumps,
        "code_blocks": shape.code_blocks,
        "unclosed_fences": shape.unclosed_fences,
        "tables": tables,
        "warnings": len(_WARNING.findall(prose)),
        "links": len(_LINK.findall(prose)),
    }


def profile_mdx(
    content: bytes,
    *,
    chars_per_token: float,
    commands: tuple[str, ...],
    signals: dict[str, str],
) -> Profile:
    """Count raw text and recognize common source-level MDX patterns.

    Metadata recognizes simple top-level scalars. Structural and technical
    counts are lexical candidates, so a configured command counts as a mention
    and a configuration example counts by its fenced language tag.
    """

    if not math.isfinite(chars_per_token) or chars_per_token <= 0:
        raise ValueError("chars_per_token must be positive and finite")

    raw = content.decode("utf-8")
    line_breaks = _NEWLINE.findall(raw)
    endings = {_NEWLINE_NAMES[ending] for ending in line_breaks}
    metadata, body = _metadata_and_body(raw.removeprefix("\ufeff"))
    shape = _body_shape(_NEWLINE.sub("\n", body))

    title = metadata["title"]
    error_text = f"{title}\n{body}" if isinstance(title, str) else body
    error_codes = Counter(_NAMED_ERROR.findall(error_text))
    error_codes.update(_NUMERIC_ERROR.findall(error_text))
    command_counts = {}
    for name in sorted(set(commands)):
        count = len(
            re.findall(
                rf"(?<![\w.-]){re.escape(name)}(?![\w-]|\.\w)", body, re.IGNORECASE
            )
        )
        if count:
            command_counts[name] = count

    return Profile(
        metrics={
            "bytes": len(content),
            "characters": len(raw),
            "words": len(_WORDS.findall(raw)),
            "lines": len(line_breaks) + bool(raw and not raw.endswith(("\r", "\n"))),
            "estimated_tokens": math.ceil(len(raw) / chars_per_token),
            "encoding": {
                "name": "utf-8",
                "bom": raw.startswith("\ufeff"),
                "line_endings": "mixed"
                if len(endings) > 1
                else next(iter(endings), "none"),
                "replacement_characters": raw.count("\ufffd"),
                "control_characters": sum(
                    char not in "\r\n\t" and unicodedata.category(char) == "Cc"
                    for char in raw
                ),
            },
            "metadata": metadata,
            "structure": _structure(shape),
            "technical": {
                "error_codes": dict(sorted(error_codes.items())),
                "commands": command_counts,
                "configuration_examples": shape.configuration_examples,
                "coverage_signals": [
                    label
                    for label, pattern in sorted(signals.items())
                    if re.search(pattern, body, re.IGNORECASE)
                ],
            },
        },
        similarity_words=tuple(_WORDS.findall(shape.prose.casefold())),
    )
