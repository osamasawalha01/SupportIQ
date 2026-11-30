import pytest

from supportiq.data.source_parse import SourceLine, markdown_metrics, parse_source


def test_frontmatter_preserves_first_body_line_and_technical_text() -> None:
    content = (
        "\ufeff---\r\n"
        "title: 'فحص DNS'\r\n"
        "description: >\r\n"
        "  Inspect the record.\r\n"
        "  Keep the error code.\r\n"
        "sidebar:\r\n"
        "  order: 4\r\n"
        "---\t\r\n"
        "## Check SERVFAIL\r\n"
        "\r\n"
        "```sh\r\n"
        "\tdig example.com  \r\n"
        "```\r\n"
    ).encode("utf-8")

    result = parse_source(content)

    assert result.metadata == {
        "title": "فحص DNS",
        "description": "Inspect the record. Keep the error code.\n",
        "sidebar": {"order": 4},
    }
    assert result.lines == (
        SourceLine(9, "## Check SERVFAIL", "markdown"),
        SourceLine(10, "", "markdown"),
        SourceLine(11, "```sh", "code"),
        SourceLine(12, "\tdig example.com  ", "code"),
        SourceLine(13, "```", "code"),
    )


@pytest.mark.parametrize(
    ("content", "first_line"),
    [(b"# Partial\r\n", 1), (b"---\n# no metadata\n---\n# Partial", 4)],
)
def test_partial_can_omit_frontmatter_or_provide_an_empty_mapping(
    content: bytes, first_line: int
) -> None:
    result = parse_source(content)

    assert result.metadata == {}
    assert result.lines == (SourceLine(first_line, "# Partial", "markdown"),)


def test_utf8_and_newline_normalization_leave_other_line_characters_untouched() -> None:
    result = parse_source("\ufeffA\u2028B\rC\n\n".encode("utf-8"))

    assert result.lines == (
        SourceLine(1, "A\u2028B", "markdown"),
        SourceLine(2, "C", "markdown"),
        SourceLine(3, "", "markdown"),
    )
    assert parse_source(b"").lines == ()


def test_frontmatter_preserves_final_block_scalar_chomping() -> None:
    result = parse_source(b"---\ndescription: |\n  Keep this newline.\n---\n")

    assert result.metadata["description"] == "Keep this newline.\n"


@pytest.mark.parametrize(
    ("yaml_body", "message"),
    [
        ("title: First\ntitle: Second", "duplicate frontmatter YAML key"),
        ("sidebar: { order: 1, order: 2 }", "duplicate frontmatter YAML key"),
        ("title: &article Hello", "aliases and anchors"),
        ("title: *article", "aliases and anchors"),
        ("title: " + "[" * 40 + "nested" + "]" * 40, "maximum nesting depth"),
        ("title: !!python/name:builtins.str ''", "invalid YAML frontmatter"),
        ("title: [unfinished", "invalid YAML frontmatter"),
        ("title: invalid\x00yaml", "invalid YAML frontmatter"),
        ("[first, second]", "must be a mapping"),
        ("null", "must be a mapping"),
        ("1: numeric key", "mapping keys must be strings"),
    ],
)
def test_rejects_unsafe_or_invalid_frontmatter(yaml_body: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_source(f"---\n{yaml_body}\n---\n# Content\n".encode())


def test_rejects_unterminated_frontmatter_and_invalid_utf8() -> None:
    with pytest.raises(ValueError, match="unterminated YAML frontmatter"):
        parse_source(b"---\ntitle: Incomplete\n# Body")
    with pytest.raises(UnicodeDecodeError):
        parse_source(b"Invalid byte: \xff")


def test_marks_nested_fences_without_rewriting_indentation_or_delimiters() -> None:
    text = (
        "> ~~~md\n"
        "> `<Component />`  \n"
        "> ~~~\n"
        "\n"
        "- ````js\n"
        "  const sample = `text`;\n"
        "  ```\n"
        "  ````\n"
        "\n"
        "  ```sh\n"
        "  curl https://example.com/\n"
        "  ```\n"
        "\n"
        "After the examples."
    )

    lines = parse_source(text.encode()).lines

    assert [line.number for line in lines if line.kind == "code"] == [
        1,
        2,
        3,
        5,
        6,
        7,
        8,
        10,
        11,
        12,
    ]
    assert [line.text for line in lines] == text.split("\n")


def test_marks_indented_code_and_unclosed_fence_to_end_of_source() -> None:
    lines = parse_source(
        b"    <Literal />  \n\nParagraph\n\n```sh\n\t<AlsoLiteral />\n"
    ).lines

    assert [line.number for line in lines if line.kind == "code"] == [1, 5, 6]
    assert lines[-1] == SourceLine(6, "\t<AlsoLiteral />", "code")


def test_markdown_metrics_use_tokens_and_exclude_warning_text_in_code() -> None:
    source = (
        "<div>\n"
        "# Inside an inert HTML element\n"
        "</div>\n"
        "\n"
        "- [Reference][ref]\n"
        "- [Direct link](./guide/) and ![Diagram](./diagram.svg)\n"
        "\n"
        "[ref]: ./reference/\n"
        "\n"
        "| Code | Meaning |\n"
        "| --- | --- |\n"
        "| SERVFAIL | Possible DNS failure |\n"
        "\n"
        "> [!WARNING]\n"
        "> Preserve the origin certificate.\n"
        "\n"
        ":::caution\n"
        "Review the origin TLS requirements.\n"
        ":::\n"
        "\n"
        "```md\n"
        "> [!DANGER]\n"
        "# Literal heading\n"
        "```\n"
    )

    assert markdown_metrics(source) == {
        "headings": 1,
        "code_blocks": 1,
        "tables": 1,
        "list_items": 2,
        "links": 2,
        "warnings": 2,
    }
