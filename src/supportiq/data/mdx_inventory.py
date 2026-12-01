"""Inspect raw Cloudflare MDX without executing or rewriting the source."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class PartialReference:
    path: str
    line: int


@dataclass(frozen=True)
class Inventory:
    components: tuple[str, ...]
    partials: tuple[PartialReference, ...]
    review_notes: tuple[str, ...]


class MdxInventoryError(ValueError):
    """An inventory problem that prevents safe dependency resolution."""


_FENCE_PREFIX = r"^[ \t]*(?:>[ \t]*)*(?:(?:[-+*]|[0-9]{1,9}[.)])[ \t]+)?"
_COMMENTS = r"(?s:<!--.*?-->|\{\s*/\*.*?\*/\s*\})"
_COMMENT = re.compile(_COMMENTS)
_EXAMPLES_OR_COMMENTS = re.compile(
    rf"{_FENCE_PREFIX}(?:(?P<backticks>`{{3,}})(?!`)[^`\r\n]*|(?P<tildes>~{{3,}})[^\r\n]*)\r?$"
    rf"|(?P<comment>{_COMMENTS})"
    r"|(?<!`)(?P<inline_ticks>`+)(?!`)[^\r\n]*?(?<!`)(?P=inline_ticks)(?!`)",
    re.MULTILINE,
)
_FRONTMATTER = re.compile(
    r"\A---[ \t]*\r?\n.*?^---[ \t]*(?:\r?\n|$)", re.DOTALL | re.MULTILINE
)
_IMPORT = re.compile(
    r"^[ \t]*import[ \t]+(?P<bindings>[^\"';\n{}]*(?:\{[^}]*\})?)\s+from\s+"
    r"(?P<quote>[\"'])(?P<source>[^\"'\r\n]+)(?P=quote)",
    re.MULTILINE,
)
_BINDING = re.compile(r"\b(?P<original>[A-Za-z_$][\w$]*)(?:\s+as\s+(?P<alias>[\w$]+))?")
_NAMESPACE = re.compile(r"\*\s+as\s+([A-Za-z_$][\w$]*)")
_TAG = re.compile(
    r"(?<!\\)<(?P<name>[A-Z][\w.:]*|[a-z_$][\w$]*\.[A-Z][\w.:]*|"
    r"img|iframe|video|audio|source|script)(?=[\s/>]|$)"
)
_QUOTED = r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`"""
_TOKENS = re.compile(rf"{_QUOTED}|[{{}}<>]", re.DOTALL)
_STRING = re.compile(_QUOTED, re.DOTALL)
_PROPERTY = re.compile(r"\s+([A-Za-z_$][\w$:-]*)(?:\s*(=)\s*)?")
_PARTIAL_NAME = re.compile(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*")
# These pinned articles reference a collection ID rather than the spelling
# of the source filename. Keep the mapping revision-bound and reviewable.
_PINNED_PARTIAL_ALIASES = {
    "be75601da344ef0b015d0c3b6d31b97b26f684cd": {
        "src/content/partials/ssl/tls-13-cipher-limitations.mdx": "src/content/partials/ssl/tls-1.3-cipher-limitations.mdx",
    },
}
_ASSET = re.compile(
    r"!\[[^\]]*\][(\[]|<(?:img|Image|iframe|video|audio|source|script)(?=[\s/>])"
)
_ASSET_IMPORT = re.compile(
    r"\.(?:avif|gif|jpeg|jpg|png|svg|webp|webm|mp4|pdf)$", re.IGNORECASE
)
_URL = re.compile(r"(?<![\w/:])(?:https?:)?//[^\s<>'\")\]]+", re.IGNORECASE)
_CLOUDFLARE_DOCS_URL = re.compile(
    r"^(?:https?:)?//developers\.cloudflare\.com(?:[/?#]|$)", re.IGNORECASE
)
_SPDX_NOTICE = re.compile(r"\bSPDX-License-Identifier[ \t]*:", re.IGNORECASE)
_LICENSE_NOTICE = re.compile(
    r"\blicense\s*:|\bcopyright\s*(?:\(c\)|©|\d{4})|©\s*\d{4}|"
    r"\blicensed under\b|\ball rights reserved\b",
    re.IGNORECASE,
)


def _mask(text: str) -> str:
    return re.sub(r"[^\r\n]", " ", text)


def _without_examples(text: str) -> str:
    # Keep comments for license review, and let only real fences end a code block.
    masked = list(text)
    position = 0
    while match := _EXAMPLES_OR_COMMENTS.search(text, position):
        position = match.end()
        if match["comment"]:
            continue
        marker = match["backticks"] or match["tildes"]
        if marker:
            closing = re.compile(
                rf"{_FENCE_PREFIX}{marker[0]}{{{len(marker)},}}[ \t]*\r?$", re.MULTILINE
            ).search(text, position)
            position = closing.end() if closing else len(text)
        masked[match.start() : position] = _mask(text[match.start() : position])
    return "".join(masked)


def _tag_end(text: str, start: int) -> int | None:
    depth = 0
    for token in _TOKENS.finditer(text, start):
        value = token[0]
        if value == "{":
            depth += 1
        elif value == "}":
            if depth == 0:
                return None
            depth -= 1
        elif value in ("<", ">") and depth == 0:
            return token.start() if value == ">" else None
    return None


def _expression_end(text: str, start: int) -> int | None:
    depth = 0
    for token in _TOKENS.finditer(text, start):
        if token[0] == "{":
            depth += 1
        elif token[0] == "}":
            depth -= 1
            if depth == 0:
                return token.end()
    return None


def _read_render(attributes: str, location: str) -> tuple[str, set[str]]:
    values: dict[str, str | None] = {}
    notes: set[str] = set()
    attributes = attributes.rstrip().removesuffix("/").rstrip()
    position = 0
    while position < len(attributes):
        prop = _PROPERTY.match(attributes, position)
        if prop is None:
            raise MdxInventoryError(
                f"{location}: malformed or spread Render properties"
            )

        name, assignment = prop.groups()
        if name in values:
            raise MdxInventoryError(f"{location}: duplicate Render {name} property")
        position = prop.end()
        value = None
        if assignment:
            quoted = _STRING.match(attributes, position)
            if quoted:
                if quoted[0][0] != "`":
                    value = quoted[0][1:-1]
                position = quoted.end()
            elif attributes[position : position + 1] == "{":
                expression_end = _expression_end(attributes, position)
                if expression_end is None:
                    raise MdxInventoryError(
                        f"{location}: unclosed Render {name} expression"
                    )
                position = expression_end
            else:
                raise MdxInventoryError(f"{location}: malformed Render {name} property")
        values[name] = value
        if name not in ("file", "product"):
            notes.add(f"Render {name} requires review")

    file = values.get("file")
    product = values.get("product")
    if (
        not file
        or not product
        or not all(_PARTIAL_NAME.fullmatch(segment) for segment in file.split("/"))
        or not _PARTIAL_NAME.fullmatch(product)
        or file.casefold().endswith(".mdx")
    ):
        raise MdxInventoryError(
            f"{location}: Render requires safe literal file and product names"
        )
    return f"src/content/partials/{product}/{file}.mdx", notes


def resolve_render_path(path: str, upstream_commit: str | None) -> str:
    """Return the physical file for a reviewed collection ID."""
    return _PINNED_PARTIAL_ALIASES.get(upstream_commit, {}).get(path, path)


def inspect_mdx(
    content: bytes, path: str, *, upstream_commit: str | None = None
) -> Inventory:
    """Collect literal Render dependencies and review flags with one-based lines."""

    try:
        original = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise MdxInventoryError(f"{path}: invalid UTF-8") from error

    text = _without_examples(original)
    # Explicit SPDX headers can apply to borrowed code inside fenced examples.
    notes: set[tuple[int, str]] = {
        (source.count("\n", 0, match.start()) + 1, "license notice candidate")
        for source, pattern in ((original, _SPDX_NOTICE), (text, _LICENSE_NOTICE))
        for match in pattern.finditer(source)
    }
    frontmatter = _FRONTMATTER.match(text)
    if frontmatter:
        for line, value in enumerate(frontmatter[0].split("\n"), 1):
            if re.match(r"^(?:params|inputParameters)\s*:", value):
                notes.add((line, "partial params require review"))
        text = _mask(frontmatter[0]) + text[frontmatter.end() :]
    text = _COMMENT.sub(lambda match: _mask(match[0]), text)

    components: set[str] = set()
    partials: list[PartialReference] = []
    render_names = {"Render"}
    for declaration in _IMPORT.finditer(text):
        line = text.count("\n", 0, declaration.start()) + 1
        source = declaration["source"]
        bindings = declaration["bindings"]
        namespace = _NAMESPACE.fullmatch(bindings.strip())
        if namespace:
            components.add(namespace[1])
            notes.add((line, f"import {namespace[1]}"))
            if source == "~/components":
                render_names.add(f"{namespace[1]}.Render")
        else:
            for binding in _BINDING.finditer(bindings):
                name = binding["alias"] or binding["original"]
                components.add(name)
                notes.add((line, f"import {name}"))
                if source == "~/components/Render.astro" or (
                    source == "~/components" and binding["original"] == "Render"
                ):
                    render_names.add(name)
        if _ASSET_IMPORT.search(source):
            notes.add((line, "imported asset reference"))
        if _URL.fullmatch(source):
            notes.add(
                (
                    line,
                    "external asset reference"
                    if _ASSET_IMPORT.search(source)
                    else "external import reference",
                )
            )
    text = _IMPORT.sub(lambda match: _mask(match[0]), text)

    consumed = 0
    tag_spans: list[tuple[int, int]] = []
    for tag in _TAG.finditer(text):
        if tag.start() < consumed:
            continue
        name = tag["name"]
        line = text.count("\n", 0, tag.start()) + 1
        location = f"{path}:{line}"
        end = _tag_end(text, tag.end())
        if name[0].isupper() or "." in name:
            components.add(name)
            notes.add((line, f"component {name}"))
        if name in render_names:
            if end is None:
                raise MdxInventoryError(f"{location}: unclosed Render tag")
            dependency, flags = _read_render(text[tag.end() : end], location)
            physical = resolve_render_path(dependency, upstream_commit)
            if physical != dependency:
                notes.add((line, "pinned Render slug alias"))
                dependency = physical
            partials.append(PartialReference(path=dependency, line=line))
            notes.update((line, flag) for flag in flags)
        if end is not None:
            consumed = end + 1
            tag_spans.append((tag.start(), consumed))
            if name not in render_names and re.search(
                r"(?<!\\)\{", text[tag.end() : end]
            ):
                notes.add((line, "dynamic MDX expression requires review"))

    for line, value in enumerate(text.split("\n"), 1):
        asset = _ASSET.search(value)
        if asset:
            notes.add((line, "image or media reference"))
        if any(not _CLOUDFLARE_DOCS_URL.match(url[0]) for url in _URL.finditer(value)):
            notes.add((line, "external asset reference" if asset else "external link"))

    outside_tags = list(text)
    for start, end in tag_spans:
        outside_tags[start:end] = _mask(text[start:end])
    for line, value in enumerate("".join(outside_tags).split("\n"), 1):
        if re.search(r"(?<!\\)\{|^\s*export\b", value):
            notes.add((line, "dynamic MDX expression requires review"))

    return Inventory(
        components=tuple(sorted(components)),
        partials=tuple(partials),
        review_notes=tuple(f"line {line}: {note}" for line, note in sorted(notes)),
    )
