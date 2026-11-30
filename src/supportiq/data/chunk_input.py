"""Verify the Stage 1.5 input bundle and its prepared parent."""

from pathlib import Path
from typing import Self

from pydantic import Field, model_validator

from supportiq.schemas._common import (
    SHA256,
    GitCommit,
    NonBlankText,
    RecordId,
    VersionedRecord,
)

from .acquisition_io import AcquisitionError, safe_path
from .enrichment import (
    EnrichmentConfig,
    PreparedManifest,
    _load_prepared,
    _read_verified,
)
from .enrichment_models import EnrichedDocument
from .enrichment_rules import Taxonomy


class EnrichmentManifest(VersionedRecord):
    snapshot_id: NonBlankText
    upstream_commit: GitCommit
    config: EnrichmentConfig
    taxonomy_version: RecordId
    taxonomy_sha256: SHA256
    reference_review_sha256: SHA256 | None
    prepared_manifest_sha256: SHA256
    prepared_documents_sha256: SHA256
    documents: int = Field(gt=0, strict=True)
    documents_sha256: SHA256
    report_sha256: dict[str, SHA256]

    @model_validator(mode="after")
    def require_bundle_inventory(self) -> Self:
        if self.report_sha256.keys() != {"quality.json", "report.md"}:
            raise ValueError("enrichment manifest does not cover its report inventory")
        if (self.config.reference_review is None) != (
            self.reference_review_sha256 is None
        ):
            raise ValueError("enrichment review path and checksum must be paired")
        return self


def load_enriched(
    root: Path, directory: str
) -> tuple[EnrichmentManifest, bytes, list[EnrichedDocument]]:
    manifest_bytes = safe_path(root, f"{directory}/manifest.json").read_bytes()
    manifest = EnrichmentManifest.model_validate_json(manifest_bytes)
    if manifest.config.output_directory != directory:
        raise AcquisitionError("enriched manifest directory differs from chunk input")
    taxonomy = Taxonomy.model_validate_json(
        _read_verified(
            root,
            manifest.config.taxonomy,
            manifest.taxonomy_sha256,
        )
    )
    if taxonomy.version != manifest.taxonomy_version:
        raise AcquisitionError("enrichment taxonomy version differs from manifest")
    if manifest.config.reference_review is not None:
        _read_verified(
            root, manifest.config.reference_review, manifest.reference_review_sha256
        )
    for name, digest in sorted(manifest.report_sha256.items()):
        _read_verified(root, f"{manifest.config.report_directory}/{name}", digest)
    payload = _read_verified(
        root, f"{directory}/documents.jsonl", manifest.documents_sha256
    )
    if not payload.endswith(b"\n"):
        raise AcquisitionError("enriched JSONL must end with LF")
    documents = [
        EnrichedDocument.model_validate_json(row) for row in payload.split(b"\n")[:-1]
    ]
    if len(documents) != manifest.documents:
        raise AcquisitionError("enriched document count differs from manifest")
    prepared_dir = manifest.config.input_directory
    prepared = PreparedManifest.model_validate_json(
        _read_verified(
            root,
            f"{prepared_dir}/manifest.json",
            manifest.prepared_manifest_sha256,
        )
    )
    if (prepared.snapshot_id, prepared.upstream_commit, prepared.documents_sha256) != (
        manifest.snapshot_id,
        manifest.upstream_commit,
        manifest.prepared_documents_sha256,
    ):
        raise AcquisitionError("enriched manifest disagrees with its prepared parent")
    original = {
        doc.document_id: doc for doc in _load_prepared(root, prepared_dir, prepared)
    }
    identities = {item.document.document_id for item in documents}
    if identities != original.keys() or len(identities) != len(documents):
        raise AcquisitionError("enriched document IDs differ from the prepared parent")
    for item in documents:
        if (
            item.taxonomy_version != manifest.taxonomy_version
            or item.document != original[item.document.document_id]
        ):
            raise AcquisitionError(
                f"enriched article differs from its prepared parent: {item.document.document_id}"
            )
    return (
        manifest,
        manifest_bytes,
        sorted(documents, key=lambda item: item.document.document_id),
    )
