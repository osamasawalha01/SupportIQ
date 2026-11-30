from hashlib import sha256

import pytest
from pydantic import ValidationError

from supportiq.data.preprocess_models import OutputSpan, PreparedDocument
from supportiq.schemas.corpus import SourceFile, SourceSpan

_COMMIT = "a" * 40
_ARTICLE = "src/content/docs/dns/fixture #1.mdx"
_PARTIAL = "src/content/partials/dns/fixture-note.mdx"
_PINNED_URL = (
    f"https://github.com/cloudflare/cloudflare-docs/blob/{_COMMIT}/"
    "src/content/docs/dns/fixture%20%231.mdx"
)


def _span(first: int, last: int, path: str = _ARTICLE, **origin: str) -> dict:
    return {
        "output_start_line": first,
        "output_end_line": last,
        "source": SourceSpan(
            source=SourceFile(
                **{"path": path, "commit": _COMMIT, "sha256": "b" * 64, **origin}
            ),
            start_line=7,
            end_line=8,
        ),
        "rule": "copy-markdown",
    }


@pytest.fixture
def record() -> dict:
    text = "  # افحص DNS\n\n\tdig example.com  \n\n"
    return {
        "schema_version": 1,
        "document_id": "cf-test",
        "source": SourceFile(path=_ARTICLE, commit=_COMMIT, sha256="b" * 64),
        "title": "افحص DNS",
        "category": "general_diagnostics",
        "canonical_url": "https://developers.cloudflare.com/dns/fixture/",
        "source_url": _PINNED_URL,
        "license": "CC-BY-4.0",
        "attribution": "Cloudflare and contributors",
        "text": text,
        "text_sha256": sha256(text.encode("utf-8")).hexdigest(),
        "source_map": [
            _span(1, 2),
            _span(3, 4, _PARTIAL, sha256="c" * 64),
        ],
    }


def test_prepared_document_round_trips_exact_text_and_partial_origin(
    record: dict,
) -> None:
    prepared = PreparedDocument.model_validate(record)
    decoded = PreparedDocument.model_validate_json(prepared.model_dump_json())

    assert decoded == prepared
    assert decoded.text.encode("utf-8") == record["text"].encode("utf-8")
    assert decoded.source_url == _PINNED_URL
    assert decoded.source_map[1].source.source.path == _PARTIAL
    assert decoded.description is decoded.content_type is None


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"output_start_line": 0}, "output_start_line"),
        ({"output_end_line": True}, "output_end_line"),
        ({"output_end_line": 1}, "output end line"),
        ({"rule": " \t"}, "rule"),
    ],
)
def test_output_span_requires_valid_inclusive_range_and_rule(
    overrides: dict, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        OutputSpan.model_validate({**_span(2, 3), **overrides})


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("line without newline", "use LF line endings"),
        ("line with CRLF\r\n", "use LF line endings"),
        (" \t\n", "non-whitespace character"),
        ("invalid \ud800\n", "valid UTF-8"),
    ],
)
def test_prepared_document_rejects_invalid_text(
    record: dict, text: str, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        PreparedDocument.model_validate({**record, "text": text})


def test_prepared_document_rejects_changed_text_digest(record: dict) -> None:
    with pytest.raises(ValidationError, match="SHA-256 mismatch"):
        PreparedDocument.model_validate({**record, "text": record["text"] + " " + "\n"})


@pytest.mark.parametrize(
    "source_url",
    [
        _PINNED_URL.replace(_COMMIT, "b" * 40),
        _PINNED_URL.replace("%20%23", " #"),
        _PINNED_URL.replace("/blob/", "/tree/"),
    ],
)
def test_prepared_document_rejects_missing_exact_source_url(
    record: dict, source_url: str
) -> None:
    with pytest.raises(ValidationError, match="source URL does not match"):
        PreparedDocument.model_validate({**record, "source_url": source_url})


@pytest.mark.parametrize(
    ("source_map", "message"),
    [
        ([], "source_map"),
        ([_span(2, 4)], "consecutive output lines from line 1"),
        ([_span(1, 2), _span(2, 4)], "consecutive output lines"),
        ([_span(1, 1), _span(3, 4)], "consecutive output lines"),
        ([_span(1, 3)], "every output line exactly once"),
        ([_span(1, 5)], "every output line exactly once"),
    ],
)
def test_prepared_document_rejects_missing_overlapping_or_extra_ranges(
    record: dict, source_map: list[dict], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        PreparedDocument.model_validate({**record, "source_map": source_map})


@pytest.mark.parametrize(
    ("source_map", "message"),
    [
        ([_span(1, 4, _PARTIAL, commit="c" * 40)], "primary source revision"),
        ([_span(1, 4, sha256="c" * 64)], "one checksum per revision"),
        (
            [_span(1, 2, _PARTIAL), _span(3, 4, _PARTIAL, sha256="c" * 64)],
            "one checksum per revision",
        ),
    ],
)
def test_prepared_document_rejects_conflicting_source_provenance(
    record: dict, source_map: list[dict], message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        PreparedDocument.model_validate({**record, "source_map": source_map})
