import math

import pytest

from supportiq.data.eda_profile import profile_mdx


def test_profile_keeps_raw_sizes_and_reads_lexical_metadata() -> None:
    raw = (
        '\ufeff---\r\ntitle: "DNS: Troubleshooting" # metadata comment\r\n'
        "description: >-\r\n  Review the source\r\n  and then retry.\r\n"
        "pcx_content_type: how-to\r\n---\r\n"
        "Check \x00 DNS � and اسم النطاق."
    )
    content = raw.encode()

    result = profile_mdx(content, chars_per_token=3.5, commands=(), signals={})

    assert result.metrics["bytes"] == len(content)
    assert result.metrics["characters"] == len(raw)
    assert result.metrics["lines"] == 8
    assert result.metrics["words"] == 20
    assert result.metrics["estimated_tokens"] == math.ceil(len(raw) / 3.5)
    assert result.metrics["encoding"] == {
        "name": "utf-8",
        "bom": True,
        "line_endings": "crlf",
        "replacement_characters": 1,
        "control_characters": 1,
    }
    assert result.metrics["metadata"] == {
        "frontmatter_present": True,
        "title": "DNS: Troubleshooting",
        "description": "Review the source and then retry.",
        "pcx_content_type": "how-to",
    }
    assert result.similarity_words == ("check", "dns", "and", "اسم", "النطاق")


def test_profile_counts_structure_outside_comments_and_code_examples() -> None:
    content = b"""<!--
```mdx
# Hidden fixture
-->
## Summary
#### Troubleshooting
| Symptom | Check |
| :--- | ---: |
| Failed | Inspect the response |
:::warning
Do not replace the source files.
:::
<Aside type="caution">Review this.</Aside>
[DNS](/dns/) and <https://example.test/>.
![Figure](/images/example.svg) and `[fixture](/ignore/)`.

````json title="example"
{"key": "value"}
```
### This line still belongs to the example
````
> ~~~sh
> printf 'markdown'
> ~~~
"""

    result = profile_mdx(content, chars_per_token=4, commands=(), signals={})

    assert result.metrics["structure"] == {
        "headings": 2,
        "heading_jumps": 1,
        "code_blocks": 2,
        "unclosed_fences": 0,
        "tables": 1,
        "warnings": 2,
        "links": 2,
    }
    assert isinstance(result.metrics["technical"], dict)
    assert result.metrics["technical"]["configuration_examples"] == 1
    assert not {"hidden", "key", "belongs", "printf"}.intersection(
        result.similarity_words
    )


def test_profile_counts_title_errors_and_body_technical_mentions() -> None:
    content = (
        b"---\n"
        b"title: Metadata-only clue NXDOMAIN: test\n"
        b"---\n"
        b"Run CURL and curl.exe; curl-config is distinct. Port 443 is not a status.\r\n"
        b"HTTP status code 522 and Error 522 can accompany ERR_CONNECTION_RESET.\n"
        b"Check SERVFAIL and Error 1001.\n"
        b"~~yaml\n"
        b"~~~yaml\ttitle=example\n"
        b"tool: dig\n"
        b"~~~\n"
    )
    result = profile_mdx(
        content,
        chars_per_token=4,
        commands=("dig", "curl", "openssl"),
        signals={
            "dns_example": r"tool: dig",
            "origin_status": r"http status code 522",
            "metadata_only": "Metadata-only clue",
            "raw_ending": r"status\.\r\nHTTP",
        },
    )

    assert result.metrics["technical"] == {
        "error_codes": {
            "1001": 1,
            "522": 2,
            "ERR_CONNECTION_RESET": 1,
            "NXDOMAIN": 1,
            "SERVFAIL": 1,
        },
        "commands": {"curl": 1, "dig": 1},
        "configuration_examples": 1,
        "coverage_signals": ["dns_example", "origin_status", "raw_ending"],
    }
    assert "dig" not in result.similarity_words


def test_profile_detects_an_unclosed_fence_and_excludes_its_tail() -> None:
    result = profile_mdx(
        b"### Title\n~~~~yaml\nkey: value\n~~~\n## Still a code example\n",
        chars_per_token=4,
        commands=(),
        signals={},
    )

    assert result.metrics["structure"] == {
        "headings": 1,
        "heading_jumps": 1,
        "code_blocks": 1,
        "unclosed_fences": 1,
        "tables": 0,
        "warnings": 0,
        "links": 0,
    }
    assert result.similarity_words == ("title",)


def test_profile_handles_missing_and_literal_metadata_values() -> None:
    result = profile_mdx(
        b"---\ntitle: 'Where it''s defined'\ndescription: |-\n"
        b"  Line one\n  Line two\npcx_content_type: null\n---\nSTRASSE and Stra\xc3\x9fe",
        chars_per_token=4,
        commands=(),
        signals={},
    )

    assert result.metrics["metadata"] == {
        "frontmatter_present": True,
        "title": "Where it's defined",
        "description": "Line one\nLine two",
        "pcx_content_type": None,
    }
    assert result.similarity_words == ("strasse", "and", "strasse")


@pytest.mark.parametrize(
    ("content", "kind", "line_count"),
    [
        (b"", "none", 0),
        (b"content", "none", 1),
        (b"one\ntwo\n", "lf", 2),
        (b"one\rtwo", "cr", 2),
        (b"one\r\ntwo\nthree", "mixed", 3),
    ],
)
def test_profile_counts_physical_lines_and_reports_endings(
    content: bytes, kind: str, line_count: int
) -> None:
    result = profile_mdx(content, chars_per_token=4, commands=(), signals={})

    assert isinstance(result.metrics["encoding"], dict)
    assert result.metrics["encoding"]["line_endings"] == kind
    assert result.metrics["lines"] == line_count
    assert result.metrics["metadata"] == {
        "frontmatter_present": False,
        "title": None,
        "description": None,
        "pcx_content_type": None,
    }


@pytest.mark.parametrize("factor", [0.0, -1.0, math.inf, math.nan])
def test_profile_requires_a_positive_finite_token_factor(factor: float) -> None:
    with pytest.raises(ValueError, match="positive and finite"):
        profile_mdx(b"Text", chars_per_token=factor, commands=(), signals={})


def test_profile_rejects_invalid_utf8() -> None:
    with pytest.raises(UnicodeDecodeError):
        profile_mdx(b"Invalid \xff", chars_per_token=4, commands=(), signals={})


def test_profile_counts_status_in_title_and_distinguishes_command_aliases() -> None:
    result = profile_mdx(
        b"---\ntitle: Error 403\n---\nRun curl.exe or curl. The curl.example link is distinct.\n",
        chars_per_token=4,
        commands=("curl", "curl.exe"),
        signals={},
    )

    assert result.metrics["technical"]["error_codes"] == {"403": 1}
    assert result.metrics["technical"]["commands"] == {"curl": 1, "curl.exe": 1}
