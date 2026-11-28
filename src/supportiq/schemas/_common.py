"""Field types and validation policy shared by the data contracts."""

from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints


def _reject_blank(value: str) -> str:
    if not value.strip():
        raise ValueError("text must contain a non-whitespace character")
    return value


# Check for content without changing code indentation or multilingual punctuation.
NonBlankText = Annotated[
    str, StringConstraints(strict=True), AfterValidator(_reject_blank)
]
RecordId = Annotated[
    str, StringConstraints(strict=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
]
SHA256 = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9a-f]{64}$")]
GitCommit = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9a-f]{40}$")]


class Topic(StrEnum):
    DNS = "dns"
    SSL_TLS = "ssl_tls"
    HTTP = "http"


class Contract(BaseModel):
    """Reject unexpected fields and protect validated field assignments."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class VersionedRecord(Contract):
    """Require a schema version on top-level persisted data."""

    schema_version: int = Field(strict=True, ge=1, le=1)
