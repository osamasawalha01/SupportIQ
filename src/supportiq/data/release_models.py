"""Corpus release contracts and offline bundle validation."""

import stat
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from pydantic import Field, StringConstraints

from supportiq.schemas._common import (
    SHA256,
    Contract,
    GitCommit,
    RecordId,
    VersionedRecord,
)

from .acquisition_io import AcquisitionError, safe_path, validate_destinations
from .chunk_models import ChunkRecord, InheritedMetadata
from .chunking import ArticleChunker
from .enrichment_models import EnrichedDocument
from .evidence_review import ReviewKey
from .preprocess import _json
from .preprocess_models import PreparedDocument
from .release_inputs import Inputs, decode_inputs, digest

type ReleaseId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^cf-[a-f0-9]{64}$")
]
_DATASETS = {"prepared.jsonl", "enriched.jsonl", "chunks.jsonl"}


class Artifact(Contract):
    size: int = Field(strict=True, ge=0)
    sha256: SHA256


class ArticleReceipt(Contract):
    source: SHA256
    review: SHA256
    processing: SHA256
    reviewed: tuple[ReviewKey, ...]


class ReleaseManifest(VersionedRecord):
    release_id: ReleaseId
    snapshot_id: RecordId
    upstream_commit: GitCommit
    acquisition_sha256: SHA256
    processing_fingerprint: SHA256
    implementation: dict[str, str]
    artifacts: dict[str, Artifact]
    articles: dict[RecordId, ArticleReceipt]
    documents: int = Field(strict=True, gt=0)
    chunks: int = Field(strict=True, gt=0)
    restricted_documents: int = Field(strict=True, ge=0)
    restricted_chunks: int = Field(strict=True, ge=0)


@dataclass(frozen=True)
class Bundle:
    manifest: ReleaseManifest
    prepared: dict[str, PreparedDocument]
    enriched: dict[str, EnrichedDocument]
    chunks: dict[str, list[ChunkRecord]]


def record_bytes(value: Contract) -> bytes:
    return _json(value.model_dump(mode="json"))


def release_id(fields: dict) -> str:
    return f"cf-{digest(_json(fields))}"


def regular_file(root: Path, name: str) -> Path:
    path = safe_path(root, name)
    details = path.lstat()
    if not stat.S_ISREG(details.st_mode) or details.st_nlink != 1:
        raise AcquisitionError(f"release requires independent regular files: {name}")
    return path


def _artifact_names(directory: Path) -> set[str]:
    names = set()
    directories = set()
    for parent, folders, files in directory.walk(follow_symlinks=False):
        for name in folders:
            relative = (parent / name).relative_to(directory).as_posix()
            safe_path(directory, relative)
            directories.add(relative)
        names.update(
            (parent / name).relative_to(directory).as_posix() for name in files
        )
    expected = {
        ancestor.as_posix()
        for name in names
        for ancestor in Path(name).parents
        if ancestor != Path(".")
    }
    if directories != expected:
        raise AcquisitionError("release contains unexpected directories")
    return names


def _records[T: Contract](data: bytes, model: type[T]) -> list[T]:
    lines = data.split(b"\n")[:-1]
    records = [model.model_validate_json(line) for line in lines]
    if data != b"".join(map(record_bytes, records)):
        raise AcquisitionError("release JSONL must use canonical UTF-8 records")
    return records


def _verify_prepared(
    inputs: Inputs, document: PreparedDocument, receipt: ArticleReceipt
) -> None:
    article = inputs.articles[document.document_id]
    row = article.record
    root = document.source
    origins = [span.source.source for span in document.source_map]
    if (
        (root.path, root.sha256, root.commit)
        != (row["path"], row["sha256"], inputs.selection.upstream_commit)
        or str(document.canonical_url) != row["canonical_url"]
        or document.category != row["category"]
        or (document.license, document.attribution)
        != (row["license"], row["attribution"])
        or any(
            origin.path not in article.files
            or origin.sha256 != article.files[origin.path]["sha256"]
            for origin in origins
        )
    ):
        raise AcquisitionError(
            f"release prepared provenance differs from acquisition: {root.path}"
        )
    if document.exclusions_reviewed != (article.review is not None):
        raise AcquisitionError(
            f"release exclusion state differs from reviewed inputs: {root.path}"
        )
    reviewed = set(receipt.reviewed)
    review = article.review or {}
    if tuple(sorted(reviewed)) != receipt.reviewed or not reviewed <= review.keys():
        raise AcquisitionError(
            f"release contains invalid exclusion receipts: {root.path}"
        )
    restrictions = {
        (
            item.source.source.path,
            item.source.start_line,
            item.source.end_line,
            item.kind,
        ): item.reason
        for item in document.evidence_restrictions
    }
    for key in reviewed:
        entry = review[key]
        if (
            entry.impact == "support_critical"
            and restrictions.get(key) != entry.rationale
        ) or (entry.impact != "support_critical" and key in restrictions):
            raise AcquisitionError(
                f"release changes a reviewed evidence restriction: {key}"
            )


def _verify_chunks(article: EnrichedDocument, rows: list[ChunkRecord]) -> None:
    document = article.document
    inherited = InheritedMetadata(
        title=document.title,
        description=document.description,
        primary_category=document.category,
        document_type=article.classification,
        secondary_categories=article.secondary_categories,
        document_tag_labels=tuple(tag.label for tag in article.tags),
        taxonomy_version=article.taxonomy_version,
    )
    cursor = 0
    for ordinal, row in enumerate(rows):
        start, end = row.prepared_range.start, row.prepared_range.end
        if (
            row.ordinal != ordinal
            or row.core_range.start != cursor
            or row.text != document.text[start:end]
            or (row.canonical_url, row.source_url, row.source)
            != (document.canonical_url, document.source_url, document.source)
            or (row.prepared_sha256, row.license, row.attribution)
            != (document.text_sha256, document.license, document.attribution)
            or (row.evidence.exclusions_reviewed, row.evidence.restrictions)
            != (document.exclusions_reviewed, document.evidence_restrictions)
            or row.inherited != inherited
        ):
            raise AcquisitionError(
                f"release chunk differs from its article: {row.chunk_id}"
            )
        cursor = end
    if cursor != len(document.text):
        raise AcquisitionError(
            f"release chunk cores do not cover {document.document_id}"
        )


def verify_bundle(directory: Path, expected: str, *, replay: bool = False) -> Bundle:
    """Check the manifest identity, every file, and cross-record consistency."""
    payload = regular_file(directory, "manifest.json").read_bytes()
    manifest = ReleaseManifest.model_validate_json(payload)
    fields = manifest.model_dump(mode="json", exclude={"release_id"})
    if (
        expected != manifest.release_id
        or release_id(fields) != expected
        or payload != record_bytes(manifest)
    ):
        raise AcquisitionError("release manifest identity mismatch")
    validate_destinations([*manifest.artifacts, "manifest.json"])
    if _artifact_names(directory) != manifest.artifacts.keys() | {"manifest.json"}:
        raise AcquisitionError("release artifact inventory mismatch")
    artifacts = {}
    for name, item in manifest.artifacts.items():
        path = regular_file(directory, name)
        with path.open("rb") as stream:
            data = stream.read(item.size + 1)
        if Artifact(size=len(data), sha256=digest(data)) != item:
            raise AcquisitionError(
                f"release artifact checksum or size mismatch: {name}"
            )
        artifacts[name] = data
    if not _DATASETS <= artifacts.keys() or any(
        name not in _DATASETS and not name.startswith("inputs/") for name in artifacts
    ):
        raise AcquisitionError("release lacks the complete required artifact set")
    inputs = decode_inputs(
        {
            name.removeprefix("inputs/"): data
            for name, data in artifacts.items()
            if name.startswith("inputs/")
        }
    )
    processor = inputs.processor(manifest.implementation)
    if (
        manifest.processing_fingerprint != processor
        or manifest.acquisition_sha256 != digest(inputs.artifacts["acquisition.json"])
        or (manifest.snapshot_id, manifest.upstream_commit)
        != (inputs.selection.snapshot_id, inputs.selection.upstream_commit)
    ):
        raise AcquisitionError("release manifest does not match its pinned inputs")
    prepared = _records(artifacts["prepared.jsonl"], PreparedDocument)
    enriched = _records(artifacts["enriched.jsonl"], EnrichedDocument)
    chunks = _records(artifacts["chunks.jsonl"], ChunkRecord)
    article_ids = sorted(inputs.articles)
    if (
        list(manifest.articles) != article_ids
        or [doc.document_id for doc in prepared] != article_ids
        or [doc.document.document_id for doc in enriched] != article_ids
        or len({chunk.chunk_id for chunk in chunks}) != len(chunks)
        or [chunk.document_id for chunk in chunks]
        != sorted(chunk.document_id for chunk in chunks)
    ):
        raise AcquisitionError("release has duplicate, missing, or misordered records")
    grouped: dict[str, list[ChunkRecord]] = defaultdict(list)
    for chunk in chunks:
        grouped[chunk.document_id].append(chunk)
    if grouped.keys() != inputs.articles.keys() or (
        len(prepared),
        len(chunks),
        sum(doc.requires_additional_evidence for doc in prepared),
        sum(chunk.evidence.requires_additional_evidence for chunk in chunks),
    ) != (
        manifest.documents,
        manifest.chunks,
        manifest.restricted_documents,
        manifest.restricted_chunks,
    ):
        raise AcquisitionError(
            "release record counts or chunk ownership differ from manifest"
        )
    reviewed = set()
    for document, article in zip(prepared, enriched, strict=True):
        ident = document.document_id
        source = inputs.articles[ident]
        receipt = manifest.articles[ident]
        if (receipt.source, receipt.review, receipt.processing) != source.identities(
            manifest.upstream_commit, processor
        ):
            raise AcquisitionError(
                f"release article processing fingerprint mismatch: {ident}"
            )
        _verify_prepared(inputs, document, receipt)
        reviewed.update(receipt.reviewed)
        if (
            article.document != document
            or article.taxonomy_version != inputs.taxonomy.version
        ):
            raise AcquisitionError(
                f"release enrichment differs from prepared inputs: {ident}"
            )
        rows = grouped[ident]
        _verify_chunks(article, rows)
        if replay:
            ArticleChunker(article, inputs.chunking.sizing).validate(rows)
    if reviewed != (inputs.review or {}).keys():
        raise AcquisitionError("release has unused evidence review locations")
    return Bundle(
        manifest,
        dict(zip(article_ids, prepared, strict=True)),
        dict(zip(article_ids, enriched, strict=True)),
        dict(grouped),
    )
