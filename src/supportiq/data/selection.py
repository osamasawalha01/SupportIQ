"""Validate the reviewed inputs to Cloudflare snapshot acquisition."""

from typing import Annotated, Literal, Self

from pydantic import AfterValidator, Field, StringConstraints, model_validator

from supportiq.schemas._common import Contract, GitCommit, NonBlankText, VersionedRecord
from supportiq.schemas.corpus import CanonicalUrl, SourceFile

from .acquisition_io import AcquisitionError, validate_destinations

_ARTICLES_ROOT = "src/content/docs/"
_DEPENDENCIES_ROOT = "src/content/partials/"
_REQUIRED_LICENSES = {"LICENSE", "LICENSE-CODE"}
_ALLOWED_LICENSE_FILES = _REQUIRED_LICENSES | {"README.md"}

type AcquisitionCategory = Literal[
    "dns",
    "ssl_tls",
    "http_origin",
    "cdn_caching",
    "security_waf",
    "general_diagnostics",
]

_SourcePath = Annotated[
    NonBlankText, AfterValidator(SourceFile.require_repository_relative_path)
]
_SnapshotId = Annotated[
    str,
    StringConstraints(
        strict=True, max_length=32, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
    ),
    AfterValidator(SourceFile.require_repository_relative_path),
]


class SourceBlob(Contract):
    """A file's expected upstream Git blob identity and raw byte length."""

    path: _SourcePath
    blob_id: GitCommit
    size: int = Field(strict=True, gt=0, le=1024 * 1024)


class Article(SourceBlob):
    """Primary MDX source with a single acquisition category and citation URL."""

    canonical_url: CanonicalUrl
    category: AcquisitionCategory
    rationale: NonBlankText

    @model_validator(mode="after")
    def require_matching_route(self) -> Self:
        if not self.path.startswith(_ARTICLES_ROOT) or not self.path.endswith(".mdx"):
            raise ValueError("article path must be an MDX file under src/content/docs/")

        slug = self.path.removeprefix(_ARTICLES_ROOT).removesuffix(".mdx")
        if slug.rsplit("/", 1)[-1] == "index":
            slug = slug.rpartition("/")[0]
        route = f"/{slug}/" if slug else "/"
        if self.canonical_url.path != route:
            raise ValueError(f"article canonical URL path must be {route}")
        return self


class Selection(VersionedRecord):
    """An explicit set of articles, reviewed dependencies, and license files."""

    snapshot_id: _SnapshotId
    upstream_commit: GitCommit
    articles: tuple[Article, ...] = Field(min_length=1)
    dependencies: tuple[SourceBlob, ...] = ()
    license_files: tuple[SourceBlob, ...]

    @model_validator(mode="after")
    def require_consistent_selection(self) -> Self:
        for dependency in self.dependencies:
            if not dependency.path.startswith(
                _DEPENDENCIES_ROOT
            ) or not dependency.path.endswith(".mdx"):
                raise ValueError(
                    "dependency path must be an MDX file under src/content/partials/"
                )

        license_paths = {blob.path for blob in self.license_files}
        if not _REQUIRED_LICENSES <= license_paths <= _ALLOWED_LICENSE_FILES:
            raise ValueError(
                "license files must include LICENSE and LICENSE-CODE, "
                "with only README.md allowed in addition"
            )

        if len({article.canonical_url for article in self.articles}) != len(
            self.articles
        ):
            raise ValueError("article canonical URLs must be unique")
        if len({article.blob_id for article in self.articles}) != len(self.articles):
            raise ValueError("article blob IDs must be unique")

        sources = (*self.articles, *self.dependencies, *self.license_files)
        try:
            validate_destinations(source.path for source in sources)
        except AcquisitionError as error:
            raise ValueError(str(error)) from error
        return self
