"""Verified offline inputs and per-article identities for corpus releases."""

import json
import sys
from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from typing import Self

from pydantic import model_validator

from supportiq.schemas._common import VersionedRecord
from supportiq.schemas.corpus import SourceFile

from .acquire import _REPOSITORY, _json_bytes, _snapshot_path, verify
from .acquisition_io import AcquisitionError, safe_path, verify_blob
from .chunking import ChunkingConfig
from .enrichment import EnrichmentConfig
from .enrichment_report import ReferenceReview
from .enrichment_rules import Taxonomy
from .evidence_review import EvidenceReview, ExclusionReview, ReviewKey, review_index
from .preprocess import PreprocessConfig, _json
from .selection import Selection

_MODULES = (
    "acquire",
    "acquisition_io",
    "mdx_inventory",
    "selection",
    "preprocess",
    "preprocess_models",
    "preprocess_report",
    "source_parse",
    "mdx_normalize",
    "evidence_review",
    "enrichment_rules",
    "enrichment_models",
    "enrichment_report",
    "enrichment",
    "chunking",
    "chunk_structure",
    "chunk_models",
    "release_inputs",
    "release_models",
    "release",
    "release_store",
)
_INPUTS = {
    "selection.json",
    "acquisition.json",
    "preprocess.json",
    "enrichment.json",
    "chunking.json",
    "taxonomy.json",
}


def digest(content: bytes) -> str:
    return sha256(content).hexdigest()


class ReleaseConfig(VersionedRecord):
    registry: str
    preprocessing: str
    enrichment: str
    chunking: str

    @model_validator(mode="after")
    def verify_locations(self) -> Self:
        for path, prefix in (
            (self.registry, "data/processed/releases/"),
            (self.preprocessing, "config/preprocess/"),
            (self.enrichment, "config/enrichment/"),
            (self.chunking, "config/chunking/"),
        ):
            SourceFile.require_repository_relative_path(path)
            if not path.startswith(prefix):
                raise ValueError(f"{path} must be under {prefix}")
        return self


def implementation() -> dict[str, str]:
    """Hash the executing transforms and domain contracts, including parser versions."""
    data = Path(__file__).parent
    return {
        **{
            f"data/{name}.py": digest((data / f"{name}.py").read_bytes())
            for name in _MODULES
        },
        **{
            f"schemas/{name}.py": digest(
                (data.parent / "schemas" / f"{name}.py").read_bytes()
            )
            for name in ("_common", "corpus")
        },
        **{
            name: version(name)
            for name in (
                "markdown-it-py",
                "PyYAML",
                "pydantic",
                "pydantic-core",
                "mdurl",
            )
        },
        "python": ".".join(map(str, sys.version_info[:3])),
    }


@dataclass(frozen=True)
class ArticleInput:
    record: dict
    files: dict[str, dict]
    review: dict[ReviewKey, ExclusionReview] | None

    def identities(self, commit: str, processor: str) -> tuple[str, str, str]:
        # The selection's rationale is audited separately from the emitted article.
        source = digest(
            _json(
                {
                    "primary": self.record["path"],
                    "files": [
                        {
                            key: value
                            for key, value in row.items()
                            if key not in {"source_url", "rationale"}
                        }
                        for _, row in sorted(self.files.items())
                    ],
                }
            )
        )
        review = (
            None
            if self.review is None
            else [
                entry.model_dump(mode="json")
                for _, entry in sorted(self.review.items())
            ]
        )
        return (
            source,
            digest(_json(review)),
            digest(_json([commit, processor, source, review])),
        )


@dataclass(frozen=True)
class Inputs:
    artifacts: dict[str, bytes]
    selection: Selection
    acquisition: dict
    preprocess: PreprocessConfig
    chunking: ChunkingConfig
    taxonomy: Taxonomy
    review: dict[ReviewKey, ExclusionReview] | None
    articles: dict[str, ArticleInput]

    def processor(self, code: dict[str, str]) -> str:
        # Physical work directories and unrelated review entries do not change a transform.
        settings = self.preprocess.model_dump(
            mode="json",
            exclude={
                "output_directory",
                "report_directory",
                "selection",
                "eda_summary",
                "evidence_review",
            },
        )
        return digest(
            _json(
                {
                    "implementation": code,
                    "preprocessing": settings,
                    "sizing": self.chunking.sizing.model_dump(mode="json"),
                    "taxonomy_sha256": digest(self.artifacts["taxonomy.json"]),
                    "reference_review_sha256": digest(
                        self.artifacts["reference-review.json"]
                    )
                    if "reference-review.json" in self.artifacts
                    else None,
                }
            )
        )


def _article_inputs(
    files: dict[str, dict], entries: dict | None
) -> dict[str, ArticleInput]:
    articles = {}
    for path, row in files.items():
        if row["role"] != "primary_article":
            continue
        pending = [path]
        closure = {}
        while pending:
            dependency = pending.pop()
            if dependency in closure:
                continue
            item = files.get(dependency)
            if item is None or (
                dependency != path and item["role"] != "text_dependency"
            ):
                raise AcquisitionError(
                    f"missing or invalid recursive dependency: {dependency}"
                )
            closure[dependency] = item
            pending.extend(ref["path"] for ref in item["text_dependencies"])
        review = (
            None
            if entries is None
            else {key: value for key, value in entries.items() if key[0] in closure}
        )
        articles[row["article_id"]] = ArticleInput(row, closure, review)
    return articles


def decode_inputs(artifacts: dict[str, bytes]) -> Inputs:
    """Bind the small, portable input inventory to the pinned acquisition."""
    if not _INPUTS <= artifacts.keys():
        raise AcquisitionError("release lacks required pinned inputs")
    selection = Selection.model_validate_json(artifacts["selection.json"])
    acquisition = json.loads(artifacts["acquisition.json"])
    preprocess = PreprocessConfig.model_validate_json(artifacts["preprocess.json"])
    enrichment = EnrichmentConfig.model_validate_json(artifacts["enrichment.json"])
    chunking = ChunkingConfig.model_validate_json(artifacts["chunking.json"])
    taxonomy = Taxonomy.model_validate_json(artifacts["taxonomy.json"])
    pin = (selection.snapshot_id, selection.upstream_commit)
    notices = sorted(source.path for source in selection.license_files)
    optional = {
        name
        for name, path in (
            ("eda.json", preprocess.eda_summary),
            ("evidence-review.json", preprocess.evidence_review),
            ("reference-review.json", enrichment.reference_review),
        )
        if path is not None
    }
    if artifacts.keys() != _INPUTS | optional | {f"notices/{path}" for path in notices}:
        raise AcquisitionError(
            "release input artifact inventory differs from configuration"
        )
    if (
        enrichment.input_directory != preprocess.output_directory
        or chunking.input_directory != enrichment.output_directory
    ):
        raise AcquisitionError(
            "release stage configurations do not form an input chain"
        )
    if (
        (acquisition["snapshot_id"], acquisition["upstream_commit"]) != pin
        or acquisition["schema_version"] != 1
        or acquisition["upstream_repository"] != _REPOSITORY
        or acquisition["raw_snapshot_path"] != _snapshot_path(selection)
        or acquisition["selection_sha256"]
        != digest(_json_bytes(selection.model_dump(mode="json")))
        or acquisition["license_policy"]
        != {
            "documentation": "CC-BY-4.0",
            "upstream_code": "MIT",
            "license_notice_paths": notices,
        }
    ):
        raise AcquisitionError("release acquisition and selection identities differ")
    files = {row["path"]: row for row in acquisition["files"]}
    selected = (*selection.articles, *selection.dependencies, *selection.license_files)
    if len(files) != len(acquisition["files"]) or files.keys() != {
        item.path for item in selected
    }:
        raise AcquisitionError(
            "release acquisition file inventory differs from selection"
        )
    for items, role in (
        (selection.articles, "primary_article"),
        (selection.dependencies, "text_dependency"),
        (selection.license_files, "license_notice"),
    ):
        for item in items:
            row = files[item.path]
            SourceFile(path=item.path, sha256=row["sha256"], commit=pin[1])
            if (row["size"], row["blob_id"], row["role"]) != (
                item.size,
                item.blob_id,
                role,
            ):
                raise AcquisitionError(
                    f"release acquisition identity mismatch: {item.path}"
                )
            if role != "license_notice" and (row["license"], row["attribution"]) != (
                "CC-BY-4.0",
                "Cloudflare and contributors",
            ):
                raise AcquisitionError(f"unapproved source rights: {item.path}")
    for article in selection.articles:
        row = files[article.path]
        if (row["category"], row["canonical_url"], row["article_id"]) != (
            article.category,
            str(article.canonical_url),
            f"cf-{digest(article.path.encode())[:20]}",
        ):
            raise AcquisitionError(
                f"release selection metadata mismatch: {article.path}"
            )
    for notice in notices:
        row = files[notice]
        if (
            verify_blob(artifacts[f"notices/{notice}"], row["size"], row["blob_id"])
            != row["sha256"]
        ):
            raise AcquisitionError(
                f"release license notice checksum mismatch: {notice}"
            )
    entries = None
    if "evidence-review.json" in artifacts:
        entries = review_index(
            EvidenceReview.model_validate_json(artifacts["evidence-review.json"]), *pin
        )
    if "eda.json" in artifacts:
        eda = json.loads(artifacts["eda.json"])
        if eda["inputs"]["manifest_sha256"] != digest(artifacts["acquisition.json"]):
            raise AcquisitionError("release EDA does not match verified acquisition")
    if "reference-review.json" in artifacts:
        review = ReferenceReview.model_validate_json(artifacts["reference-review.json"])
        if (review.snapshot_id, review.upstream_commit) != pin:
            raise AcquisitionError("release metadata review is for another snapshot")
    articles = _article_inputs(files, entries)
    used = {path for article in articles.values() for path in article.files}
    if used != files.keys() - set(notices):
        raise AcquisitionError("release acquisition contains unused text dependencies")
    return Inputs(
        artifacts,
        selection,
        acquisition,
        preprocess,
        chunking,
        taxonomy,
        entries,
        articles,
    )


def load_inputs(root: Path, config: ReleaseConfig) -> Inputs:
    artifacts = {
        name: safe_path(root, path).read_bytes()
        for name, path in (
            ("preprocess.json", config.preprocessing),
            ("enrichment.json", config.enrichment),
            ("chunking.json", config.chunking),
        )
    }
    preprocess = PreprocessConfig.model_validate_json(artifacts["preprocess.json"])
    enrichment = EnrichmentConfig.model_validate_json(artifacts["enrichment.json"])
    artifacts["selection.json"] = safe_path(root, preprocess.selection).read_bytes()
    selection = Selection.model_validate_json(artifacts["selection.json"])
    artifacts["acquisition.json"] = verify(root, selection)
    for name, path in (
        ("taxonomy.json", enrichment.taxonomy),
        ("eda.json", preprocess.eda_summary),
        ("evidence-review.json", preprocess.evidence_review),
        ("reference-review.json", enrichment.reference_review),
    ):
        if path is not None:
            artifacts[name] = safe_path(root, path).read_bytes()
    for notice in selection.license_files:
        path = f"{_snapshot_path(selection)}/{notice.path}"
        artifacts[f"notices/{notice.path}"] = safe_path(root, path).read_bytes()
    return decode_inputs(artifacts)
