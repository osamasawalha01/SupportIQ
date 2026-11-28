import pytest
from pydantic import ValidationError

from supportiq.schemas._common import Topic
from supportiq.schemas.corpus import (
    Chunk,
    Document,
    DocumentMetadata,
    SourceFile,
    SourceSpan,
)

CANONICAL_URL = "https://developers.cloudflare.com/dns/example/"
RAW_CHECKSUM = "b" * 64
SOURCE_REVISION = "a" * 40


def _assert_error(error: ValidationError, location: tuple[str, ...], code: str) -> None:
    (detail,) = error.errors(include_input=False, include_url=False)
    assert (detail["loc"], detail["type"]) == (location, code)


@pytest.fixture
def source_file() -> SourceFile:
    return SourceFile(
        path="src/content/docs/dns/example.mdx",
        commit=SOURCE_REVISION,
        sha256=RAW_CHECKSUM,
    )


@pytest.fixture
def source_span(source_file: SourceFile) -> SourceSpan:
    return SourceSpan(source=source_file, start_line=4, end_line=7)


@pytest.fixture
def document_metadata() -> DocumentMetadata:
    return DocumentMetadata(
        title="Synthetic DNS example",
        topic=Topic.DNS,
        canonical_url=CANONICAL_URL,
        attribution="Cloudflare and contributors",
        license="CC-BY-4.0",
    )


@pytest.fixture
def document_payload(
    source_file: SourceFile,
    source_span: SourceSpan,
    document_metadata: DocumentMetadata,
) -> dict[str, object]:
    return {
        "schema_version": 1,
        "document_id": "dns-example",
        "metadata": document_metadata,
        "source": source_file,
        "text": "# افحص سجلات DNS\n\n```sh\n  dig example.com\n```\n",
        "source_spans": (source_span,),
    }


@pytest.fixture
def chunk_payload(source_span: SourceSpan) -> dict[str, object]:
    return {
        "schema_version": 1,
        "chunk_id": "dns-example-0",
        "document_id": "dns-example",
        "ordinal": 0,
        "topic": "dns",
        "canonical_url": CANONICAL_URL,
        "heading_path": ["Synthetic DNS example", "Diagnostic steps"],
        "text": "Run `dig example.com`.",
        "source_spans": [source_span],
    }


def test_document_round_trips_text_and_provenance(
    document_payload: dict[str, object], source_span: SourceSpan
) -> None:
    partial = SourceFile(
        path="src/content/partials/example.mdx", commit=SOURCE_REVISION, sha256="c" * 64
    )
    spans = (
        source_span,
        SourceSpan(source=source_span.source, start_line=9, end_line=12),
        SourceSpan(source=partial, start_line=2, end_line=2),
    )
    document = Document.model_validate({**document_payload, "source_spans": spans})
    decoded = Document.model_validate_json(document.model_dump_json())

    assert decoded == document
    assert decoded.text == document_payload["text"]
    assert decoded.source_spans == spans
    assert decoded.model_dump(mode="json")["metadata"]["canonical_url"] == CANONICAL_URL


def test_chunk_keeps_anchor_separate_from_page_and_supports_page_fallback(
    chunk_payload: dict[str, object],
) -> None:
    page_chunk = Chunk.model_validate(chunk_payload)
    section_chunk = Chunk.model_validate(
        {**chunk_payload, "anchor": "diagnostic-steps"}
    )
    decoded = Chunk.model_validate_json(section_chunk.model_dump_json())

    assert page_chunk.anchor is None
    assert decoded == section_chunk
    assert decoded.anchor == "diagnostic-steps"
    assert str(decoded.canonical_url) == CANONICAL_URL
    assert decoded.heading_path == ("Synthetic DNS example", "Diagnostic steps")


@pytest.mark.parametrize("anchor", ["فحص-dns", "record%20%23", "%D9%81%D8%AD%D8%B5"])
def test_chunk_preserves_valid_anchor(
    chunk_payload: dict[str, object], anchor: str
) -> None:
    chunk = Chunk.model_validate({**chunk_payload, "anchor": anchor})

    assert chunk.anchor == anchor


@pytest.mark.parametrize(
    ("anchor", "code"),
    [
        ("#diagnostic-steps", "string_pattern_mismatch"),
        ("diagnostic steps", "string_pattern_mismatch"),
        ("steps%2", "string_pattern_mismatch"),
        ("steps%xx", "string_pattern_mismatch"),
        ("records\x00", "value_error"),
        ("records%7f", "value_error"),
        ("records%C2%80", "value_error"),
        ("records%FF", "value_error"),
        ("records\ud800", "string_unicode"),
    ],
)
def test_chunk_rejects_invalid_anchor(
    chunk_payload: dict[str, object], anchor: str, code: str
) -> None:
    with pytest.raises(ValidationError) as error:
        Chunk.model_validate({**chunk_payload, "anchor": anchor})
    _assert_error(error.value, ("anchor",), code)


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("text", " \n\t", "value_error"),
        ("text", "bad\ud800", "value_error"),
        ("ordinal", -1, "greater_than_equal"),
        ("ordinal", True, "int_type"),
        ("source_spans", (), "too_short"),
    ],
)
def test_chunk_rejects_invalid_fields(
    chunk_payload: dict[str, object], field: str, value: object, code: str
) -> None:
    with pytest.raises(ValidationError) as error:
        Chunk.model_validate({**chunk_payload, field: value})
    _assert_error(error.value, (field,), code)


def test_document_rejects_empty_source_spans(
    document_payload: dict[str, object],
) -> None:
    with pytest.raises(ValidationError) as error:
        Document.model_validate({**document_payload, "source_spans": ()})
    _assert_error(error.value, ("source_spans",), "too_short")


@pytest.mark.parametrize(
    "url",
    [
        "http://developers.cloudflare.com/dns/",
        "https://developers.cloudflare.com.example.org/dns/",
        "https://developer@developers.cloudflare.com/dns/",
        "https://developers.cloudflare.com:8443/dns/",
        "https://developers.cloudflare.com/dns/?view=example",
        "https://developers.cloudflare.com/dns/#records",
    ],
)
def test_document_metadata_rejects_noncanonical_url(
    document_metadata: DocumentMetadata, url: str
) -> None:
    payload = document_metadata.model_dump(mode="json")
    with pytest.raises(ValidationError) as error:
        DocumentMetadata.model_validate({**payload, "canonical_url": url})
    _assert_error(error.value, ("canonical_url",), "value_error")


@pytest.mark.parametrize(
    "path",
    [
        "/absolute.mdx",
        "../escape.mdx",
        "C:/absolute.mdx",
        "a/.. /b.mdx",
        "docs/NUL.mdx",
        "AUX/LICENSE",
        "docs/CoM¹.mdx",
        "docs/LPT2 .mdx",
    ],
)
def test_source_file_rejects_nonportable_repository_paths(path: str) -> None:
    with pytest.raises(ValidationError) as error:
        SourceFile(path=path, commit=SOURCE_REVISION, sha256=RAW_CHECKSUM)
    _assert_error(error.value, ("path",), "value_error")


def test_source_file_accepts_names_that_only_resemble_devices() -> None:
    path = "docs/NUL-safe/COM10.mdx"
    source = SourceFile(path=path, commit=SOURCE_REVISION, sha256=RAW_CHECKSUM)

    assert source.path == path


@pytest.mark.parametrize(
    ("field", "value"), [("commit", "a" * 39), ("sha256", "b" * 63 + "g")]
)
def test_source_file_rejects_malformed_digest(
    source_file: SourceFile, field: str, value: str
) -> None:
    with pytest.raises(ValidationError) as error:
        SourceFile.model_validate({**source_file.model_dump(), field: value})
    _assert_error(error.value, (field,), "string_pattern_mismatch")


@pytest.mark.parametrize(
    ("start_line", "end_line", "location", "code"),
    [
        (0, 1, ("start_line",), "greater_than_equal"),
        (1, 0, ("end_line",), "greater_than_equal"),
        (7, 6, (), "value_error"),
        (True, 1, ("start_line",), "int_type"),
    ],
)
def test_source_span_rejects_invalid_line_range(
    source_file: SourceFile,
    start_line: int,
    end_line: int,
    location: tuple[str, ...],
    code: str,
) -> None:
    with pytest.raises(ValidationError) as error:
        SourceSpan(source=source_file, start_line=start_line, end_line=end_line)
    _assert_error(error.value, location, code)


@pytest.mark.parametrize(
    ("include_primary_span", "location"), [(False, ()), (True, ("source_spans",))]
)
def test_document_rejects_source_span_from_another_revision(
    document_payload: dict[str, object],
    source_span: SourceSpan,
    include_primary_span: bool,
    location: tuple[str, ...],
) -> None:
    partial = SourceFile(
        path="src/content/partials/example.mdx", commit="c" * 40, sha256=RAW_CHECKSUM
    )
    partial_span = SourceSpan(source=partial, start_line=1, end_line=2)
    spans = (source_span, partial_span) if include_primary_span else (partial_span,)

    with pytest.raises(ValidationError) as error:
        Document.model_validate({**document_payload, "source_spans": spans})
    _assert_error(error.value, location, "value_error")


def test_document_rejects_inconsistent_primary_checksum(
    source_file: SourceFile, document_payload: dict[str, object]
) -> None:
    conflicting_source = SourceFile(
        path=source_file.path, commit=source_file.commit, sha256="c" * 64
    )
    spans = (SourceSpan(source=conflicting_source, start_line=4, end_line=7),)
    with pytest.raises(ValidationError) as error:
        Document.model_validate({**document_payload, "source_spans": spans})
    _assert_error(error.value, (), "value_error")


def test_chunk_rejects_conflicting_checksums_for_the_same_source_path(
    source_span: SourceSpan, chunk_payload: dict[str, object]
) -> None:
    conflicting_source = SourceFile(
        path=source_span.source.path, commit=source_span.source.commit, sha256="c" * 64
    )
    spans = (
        source_span,
        SourceSpan(source=conflicting_source, start_line=8, end_line=10),
    )
    with pytest.raises(ValidationError) as error:
        Chunk.model_validate({**chunk_payload, "source_spans": spans})
    _assert_error(error.value, ("source_spans",), "value_error")
