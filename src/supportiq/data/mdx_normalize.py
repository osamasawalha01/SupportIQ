"""Normalize approved MDX presentation constructs with source line mappings."""

import re
from bisect import bisect_right
from dataclasses import dataclass
from html import unescape
from itertools import accumulate
from typing import Iterator
from urllib.parse import urlsplit

from supportiq.schemas.corpus import SourceFile, SourceSpan

from .mdx_inventory import _expression_end, _tag_end
from .source_parse import SourceLine


@dataclass(frozen=True)
class MappedLine:
    text: str
    source: SourceSpan
    rule: str = "verbatim"


@dataclass(frozen=True)
class ContentIssue:
    source: SourceSpan
    kind: str
    reason: str
    disposition: str


@dataclass(frozen=True)
class _Edit:
    start: int
    end: int
    text: str
    rule: str


_MARKUP = re.compile(
    r"(?P<inline_code>(?<!`)(?P<ticks>`+)(?!`)[^\n]*?(?<!`)(?P=ticks)(?!`))"
    r"|(?P<comment>(?s:<!--.*?-->|\{\s*/\*.*?\*/\s*\}))"
    r"|(?P<import_declaration>^[ \t]*import[ \t]+[^\"';\n{}]*(?:\{[^}]*\})?\s+from\s+"
    r"(?P<quote>[\"'])[^\"'\r\n]+(?P=quote)[ \t]*;?[ \t]*$)"
    r"|(?P<export_declaration>^[ \t]*export(?:[ \t]+(?:default|const|let|var|function|class)\b|[ \t]*[{*])[^\n]*)"
    r"|(?<!\\)!\[(?P<alt>(?:\\.|[^\[\]\\\n]|\[[^\]\n]*\])*)\]"
    r"\((?P<asset><[^>\n]+>|[^\s()\n]+)(?:[ \t]+[\"'][^\n]*?[\"'])?\)"
    r"|(?P<link_destination>(?<=\])\([^\n)]*\))"
    r"|(?<!\\)<(?P<closing>/)?(?P<name>[A-Za-z][\w.-]*)(?=[\s/>]|$)"
    r"|(?P<expression>(?<!\\)\{)",
    re.MULTILINE,
)
_ATTRIBUTE = re.compile(r"\s+([A-Za-z_$][\w$:-]*)\s*=\s*")
_QUOTED = re.compile(r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*' """, re.VERBOSE)
_STATIC_OBJECT = re.compile(
    r"""(?:[\s{}\[\]:,]|[A-Za-z_$][\w$]*(?=\s*:)|(?:true|false|null)\b|"""
    r"""-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')+"""
)
_WRAPPERS = {
    "Details": "header",
    "Example": "title",
    "Steps": None,
    "TabItem": "label",
    "Tabs": None,
}
_HTTP_METHODS = frozenset({"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"})
_CLOSING_TABLE = re.compile(r"</table\s*>", re.IGNORECASE)
_CLOSING_GLOSSARY = re.compile(r"</GlossaryTooltip\s*>")
_CLOSING_SCRIPT = re.compile(r"</script\s*>", re.IGNORECASE)
_ACTIVE_HTML = re.compile(
    r"<\s*(?:script|iframe|embed|object)\b|\bon[a-z]+\s*=|javascript\s*:", re.IGNORECASE
)


def _source_span(file: SourceFile, first: int, last: int) -> SourceSpan:
    return SourceSpan(source=file, start_line=first, end_line=last)


def _attributes(text: str) -> tuple[dict[str, str], dict[str, str]]:
    literals: dict[str, str] = {}
    expressions: dict[str, str] = {}
    text = text.rstrip().removesuffix("/").rstrip()
    position = 0
    while position < len(text):
        prop = _ATTRIBUTE.match(text, position)
        if prop is None or prop[1] in literals or prop[1] in expressions:
            raise ValueError("Unrecognized or repeated JSX attribute.")
        position = prop.end()
        quoted = _QUOTED.match(text, position)
        if quoted:
            literals[prop[1]] = unescape(quoted[0][1:-1])
            position = quoted.end()
            continue
        if text[position : position + 1] == "{":
            end = _expression_end(text, position)
            if end is not None:
                expressions[prop[1]] = text[position + 1 : end - 1]
                position = end
                continue
        raise ValueError(f"Unsupported JSX attribute value for {prop[1]}.")
    return literals, expressions


def _safe_url(value: str, origin: str) -> str | None:
    if not value or any(char.isspace() or char in "\\<>()" for char in value):
        return None
    if value.startswith("/") and not value.startswith("//"):
        return origin + value
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    if parsed.scheme == "https" and parsed.netloc == urlsplit(origin).netloc:
        return value
    return None


def _label(value: str) -> str:
    return re.sub(r"([\\`*_{}\[\]<>])", r"\\\1", " ".join(value.split()))


def _contains_markup(value: str) -> bool:
    return any(not match["inline_code"] for match in _MARKUP.finditer(value))


def _longest_backticks(value: str) -> int:
    return max((len(run) for run in re.findall(r"`+", value)), default=0)


def _api_request(
    literals: dict[str, str], expressions: dict[str, str]
) -> tuple[str, bool]:
    method, path = literals.get("method", ""), literals.get("path", "")
    if (
        method not in _HTTP_METHODS
        or not path.startswith("/")
        or any(char.isspace() for char in path)
    ):
        return "", False

    command = f"{method} {path}"
    delimiter = "`" * (_longest_backticks(command) + 1)
    padding = " " if command.endswith("`") else ""
    result = f"**API request** {delimiter}{padding}{command}{padding}{delimiter}"
    supported = set(literals) == {"method", "path"} and set(expressions) <= {
        "json",
        "parameters",
    }
    for key, heading in (
        ("json", "Request body as written"),
        ("parameters", "Request parameters as written"),
    ):
        if key not in expressions:
            continue
        value = expressions[key].strip()
        if (
            value.startswith("{")
            and value.endswith("}")
            and _STATIC_OBJECT.fullmatch(value)
        ):
            fence = "`" * max(3, _longest_backticks(value) + 1)
            result += f"\n\n**{heading}**\n\n{fence}text\n{value}\n{fence}"
        else:
            supported = False
    return result, supported


def _component(
    name: str,
    literals: dict[str, str],
    expressions: dict[str, str],
    span: SourceSpan,
) -> tuple[str, str, ContentIssue | None]:
    if name == "APIRequest":
        value, complete = _api_request(literals, expressions)
        reason = (
            "Website-generated API samples excluded. Literal request inputs are retained."
            if complete
            else "Website-generated API samples excluded. Some request inputs require review."
        )
        return (
            value,
            "api_request",
            ContentIssue(
                span, name, reason, "excluded" if complete else "review_required"
            ),
        )
    if name == "Stream" and not expressions:
        title = literals.get("title", "")
        details = ", ".join(
            f"{key}={literals[key]}" for key in ("id", "thumbnail") if key in literals
        )
        reason = "Video asset excluded." + (
            f" Source attributes: {details}." if details else ""
        )
        return (
            _label(title),
            "preserve_video_title",
            ContentIssue(span, name, reason, "excluded"),
        )
    if name == "DashButton" and not expressions and set(literals) <= {"url", "label"}:
        url = _safe_url(literals.get("url", ""), "https://dash.cloudflare.com")
        if url is not None:
            label = _label(literals.get("label", "Open Cloudflare dashboard"))
            return f"[{label}]({url})", "dashboard_link", None
    if name in _WRAPPERS and not expressions:
        attribute = _WRAPPERS[name]
        allowed = {"syncKey"} if name == "Tabs" else {attribute} if attribute else set()
        if set(literals) <= allowed:
            label = _label(literals.get(attribute, "")) if attribute else ""
            return (f"\n**{label}**\n" if label else ""), "unwrap_presentation", None
    issue = ContentIssue(
        span,
        name,
        "Markup requires an explicit static interpretation.",
        "review_required",
    )
    return "", "omit_unresolved_markup", issue


def _line_index(starts: tuple[int, ...], offset: int) -> int:
    return bisect_right(starts, offset) - 1


def _markup_edits(
    text: str,
    lines: tuple[SourceLine, ...],
    starts: tuple[int, ...],
    file: SourceFile,
    render_lines: frozenset[int],
) -> tuple[list[_Edit], list[ContentIssue]]:
    edits = []
    issues = []
    position = 0
    while match := _MARKUP.search(text, position):
        first = _line_index(starts, match.start())
        next_line = starts[first + 1] if first + 1 < len(starts) else len(text)
        if lines[first].kind == "code":
            position = next_line
            continue
        position = match.end()
        if match["inline_code"] or match["link_destination"]:
            continue
        if match["comment"] or match["import_declaration"]:
            rule = "remove_comment" if match["comment"] else "remove_import"
            edits.append(_Edit(match.start(), position, "", rule))
            continue
        if match["export_declaration"]:
            span = _source_span(file, lines[first].number, lines[first].number)
            issues.append(
                ContentIssue(
                    span, "export", "Dynamic MDX export excluded.", "review_required"
                )
            )
            edits.append(_Edit(match.start(), position, "", "omit_dynamic_export"))
            continue
        if match["alt"] is not None:
            span = _source_span(file, lines[first].number, lines[first].number)
            issues.append(
                ContentIssue(
                    span, "image", f"Media asset excluded: {match['asset']}", "excluded"
                )
            )
            description = match["alt"]
            if _contains_markup(description):
                description = _label(description)
            edits.append(
                _Edit(
                    match.start(), position, description, "preserve_image_description"
                )
            )
            continue
        if match["expression"]:
            position = _expression_end(text, match.start()) or position
            last = _line_index(starts, position - 1)
            span = _source_span(file, lines[first].number, lines[last].number)
            issues.append(
                ContentIssue(
                    span,
                    "expression",
                    "Dynamic MDX expression excluded.",
                    "review_required",
                )
            )
            edits.append(_Edit(match.start(), position, "", "omit_dynamic_expression"))
            continue

        end = _tag_end(text, position)
        if end is not None:
            position = end + 1
        name = match["name"]
        if name == "Render" or (
            lines[first].number in render_lines
            and not text[starts[first] : match.start()].strip()
        ):
            continue
        if name.casefold() == "table" and match["closing"] is None:
            closing = _CLOSING_TABLE.search(text, position)
            position = closing.end() if closing else len(text)
            last = _line_index(starts, position - 1)
            span = _source_span(file, lines[first].number, lines[last].number)
            retained = closing and not _ACTIVE_HTML.search(
                text[match.start() : position]
            )
            issues.append(
                ContentIssue(
                    span,
                    "html_table",
                    "Raw HTML table retained verbatim for inert indexing and manual review.",
                    "retained" if retained else "review_required",
                )
            )
            continue
        raw_attributes = text[match.end() : end] if end is not None else ""
        if name.casefold() == "script" and not match["closing"]:
            if not raw_attributes.rstrip().endswith("/"):
                closing = _CLOSING_SCRIPT.search(text, position)
                position = closing.end() if closing else len(text)
            last = _line_index(starts, position - 1)
            span = _source_span(file, lines[first].number, lines[last].number)
            issues.append(
                ContentIssue(
                    span,
                    "script",
                    "Executable HTML script excluded.",
                    "review_required",
                )
            )
            edits.append(_Edit(match.start(), position, "", "omit_script"))
            continue
        if (
            end is not None
            and name == "br"
            and not match["closing"]
            and raw_attributes.strip() in ("", "/")
        ):
            before = text[starts[first] : match.start()].strip()
            after = text[position:next_line].strip()
            break_text = "  \n" if before and after else ""
            edits.append(
                _Edit(match.start(), position, break_text, "preserve_line_break")
            )
            continue
        if end is not None and name == "strong" and not raw_attributes.strip():
            edits.append(
                _Edit(match.start(), position, "**", "preserve_strong_emphasis")
            )
            continue

        last = _line_index(starts, position - 1)
        span = _source_span(file, lines[first].number, lines[last].number)
        if match["closing"] and (name in _WRAPPERS or name == "GlossaryTooltip"):
            edits.append(_Edit(match.start(), position, "", "unwrap_presentation"))
            continue
        if end is None:
            issues.append(
                ContentIssue(span, name, "Markup tag is unclosed.", "review_required")
            )
            edits.append(_Edit(match.start(), position, "", "omit_unresolved_markup"))
            continue
        if name == "DirectoryListing":
            issues.append(
                ContentIssue(span, name, "Generated navigation excluded.", "excluded")
            )
            edits.append(_Edit(match.start(), position, "", "omit_navigation"))
            continue
        try:
            literals, expressions = _attributes(raw_attributes)
        except ValueError as error:
            issues.append(ContentIssue(span, name, str(error), "review_required"))
            edits.append(_Edit(match.start(), position, "", "omit_unresolved_markup"))
            continue

        if (
            name == "GlossaryTooltip"
            and not expressions
            and set(literals) <= {"term", "link"}
        ):
            url = _safe_url(
                literals.get("link", ""), "https://developers.cloudflare.com"
            )
            closing = _CLOSING_GLOSSARY.search(text, position, next_line)
            if closing:
                label = text[position : closing.start()]
                if _contains_markup(label):
                    edits.append(
                        _Edit(match.start(), position, "", "unwrap_presentation")
                    )
                    issues.append(
                        ContentIssue(
                            span,
                            name,
                            "Nested glossary contents require review.",
                            "review_required",
                        )
                    )
                    continue
                position = closing.end()
            else:
                label = _label(literals.get("term", ""))
            if url and label:
                label = f"[{label.replace(']', r'\]')}]({url})"
            edits.append(
                _Edit(match.start(), position, label, "preserve_glossary_text")
            )
            if "link" in literals and url is None:
                issues.append(
                    ContentIssue(
                        span,
                        name,
                        "Non-documentation glossary link excluded.",
                        "review_required",
                    )
                )
            continue

        value, rule, issue = _component(name, literals, expressions, span)
        edits.append(_Edit(match.start(), position, value, rule))
        if issue is not None:
            issues.append(issue)
    return edits, issues


def _apply_edits(
    lines: tuple[SourceLine, ...],
    starts: tuple[int, ...],
    edits: list[_Edit],
    file: SourceFile,
) -> Iterator[MappedLine]:
    outputs = [line.text for line in lines]
    last_numbers = [line.number for line in lines]
    removed: set[int] = set()
    rules: dict[int, str] = {}

    # Earlier offsets stay valid while edits are applied right to left.
    for edit in reversed(edits):
        first = bisect_right(starts, edit.start) - 1
        last = bisect_right(starts, edit.end - 1) - 1
        prefix = outputs[first][: edit.start - starts[first]]
        suffix = outputs[last][edit.end - starts[last] :]
        outputs[first] = prefix + edit.text + suffix
        last_numbers[first] = max(last_numbers[first], last_numbers[last])
        removed.update(range(first + 1, last + 1))
        rules[first] = edit.rule

    for index, line in enumerate(lines):
        if index not in removed:
            source = _source_span(file, line.number, last_numbers[index])
            for text in outputs[index].split("\n"):
                yield MappedLine(text, source, rules.get(index, "verbatim"))


def normalize_lines(
    lines: tuple[SourceLine, ...],
    file: SourceFile,
    *,
    render_lines: frozenset[int] = frozenset(),
) -> tuple[tuple[MappedLine, ...], tuple[ContentIssue, ...]]:
    """Return source-mapped Markdown and issues for review."""

    text = "\n".join(line.text for line in lines)
    starts = tuple(accumulate((len(line.text) + 1 for line in lines), initial=0))[:-1]
    edits, issues = _markup_edits(text, lines, starts, file, render_lines)
    return tuple(_apply_edits(lines, starts, edits, file)), tuple(issues)
