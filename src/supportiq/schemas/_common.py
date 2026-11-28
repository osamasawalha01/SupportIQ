"""Field types and validation policy shared by the data contracts."""

from enum import StrEnum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints


def _validate_text(value: str) -> str:
    if not value.strip():
        raise ValueError("text must contain a non-whitespace character")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as error:
        raise ValueError("text must be valid UTF-8") from error
    return value


# Check for content without changing code indentation or multilingual punctuation.
NonBlankText = Annotated[
    str, StringConstraints(strict=True), AfterValidator(_validate_text)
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
