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


def test_document_round_trips_without_altering_multilingual_technical_content(
    source_file: SourceFile,
    source_span: SourceSpan,
    document_metadata: DocumentMetadata,
) -> None:
    text = "# افحص سجلات DNS\n\n```sh\n  dig example.com\n```\n"
    document = Document(
        schema_version=1,
        document_id="dns-example",
        metadata=document_metadata,
        source=source_file,
        text=text,
        source_spans=(source_span,),
    )
    decoded = Document.model_validate_json(document.model_dump_json())

    assert decoded == document
    assert decoded.text == text
    assert decoded.model_dump(mode="json")["metadata"]["canonical_url"] == CANONICAL_URL


def test_chunk_keeps_anchor_separate_from_page_and_supports_page_fallback(
    source_span: SourceSpan,
) -> None:
    payload = {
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

    page_chunk = Chunk.model_validate(payload)
    section_chunk = Chunk.model_validate({**payload, "anchor": "diagnostic-steps"})

    assert page_chunk.anchor is None
    assert section_chunk.anchor == "diagnostic-steps"
    assert str(section_chunk.canonical_url) == CANONICAL_URL
    assert section_chunk.heading_path == ("Synthetic DNS example", "Diagnostic steps")

    payload["schema_version"] = 2
    with pytest.raises(ValidationError, match="schema_version"):
        Chunk.model_validate(payload)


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
    with pytest.raises(ValidationError, match="canonical URL"):
        DocumentMetadata.model_validate({**payload, "canonical_url": url})


@pytest.mark.parametrize(
    "path", ["/absolute.mdx", "../escape.mdx", "C:/absolute.mdx", "a/.. /b.mdx"]
)
def test_source_file_rejects_paths_outside_repository(path: str) -> None:
    with pytest.raises(ValidationError, match="repository-relative"):
        SourceFile(path=path, commit=SOURCE_REVISION, sha256=RAW_CHECKSUM)


@pytest.mark.parametrize("start_line, end_line", [(0, 1), (7, 6), (True, 1)])
def test_source_span_rejects_invalid_line_range(
    source_file: SourceFile, start_line: int, end_line: int
) -> None:
    with pytest.raises(ValidationError, match="start_line|end_line"):
        SourceSpan(source=source_file, start_line=start_line, end_line=end_line)


@pytest.mark.parametrize("include_primary_span", [False, True])
def test_document_rejects_source_span_from_another_revision(
    source_file: SourceFile,
    source_span: SourceSpan,
    document_metadata: DocumentMetadata,
    include_primary_span: bool,
) -> None:
    partial = SourceFile(
        path="src/content/partials/example.mdx", commit="c" * 40, sha256=RAW_CHECKSUM
    )
    partial_span = SourceSpan(source=partial, start_line=1, end_line=2)
    spans = (source_span, partial_span) if include_primary_span else (partial_span,)

    with pytest.raises(ValidationError, match="same revision"):
        Document(
            schema_version=1,
            document_id="dns-example",
            metadata=document_metadata,
            source=source_file,
            text="Review the sample DNS records.",
            source_spans=spans,
        )


def test_document_rejects_inconsistent_primary_checksum(
    source_file: SourceFile, document_metadata: DocumentMetadata
) -> None:
    conflicting_source = SourceFile(
        path=source_file.path, commit=source_file.commit, sha256="c" * 64
    )
    with pytest.raises(ValidationError, match="conflicting checksum"):
        Document(
            schema_version=1,
            document_id="dns-example",
            metadata=document_metadata,
            source=source_file,
            text="Review the sample DNS records.",
            source_spans=(
                SourceSpan(source=conflicting_source, start_line=4, end_line=7),
            ),
        )


def test_chunk_rejects_conflicting_checksums_for_the_same_source_path(
    source_span: SourceSpan,
) -> None:
    conflicting_source = SourceFile(
        path=source_span.source.path, commit=source_span.source.commit, sha256="c" * 64
    )
    with pytest.raises(ValidationError, match="one checksum per revision"):
        Chunk(
            schema_version=1,
            chunk_id="dns-example-0",
            document_id="dns-example",
            ordinal=0,
            topic=Topic.DNS,
            canonical_url=CANONICAL_URL,
            heading_path=(),
            text="Review the sample DNS records.",
            source_spans=(
                source_span,
                SourceSpan(source=conflicting_source, start_line=8, end_line=10),
            ),
        )
