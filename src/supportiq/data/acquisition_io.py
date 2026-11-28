"""Bounded transport and local path checks for pinned Cloudflare sources."""

import hashlib
import stat
from collections.abc import Iterable
from http.client import HTTPException, IncompleteRead
from pathlib import Path
from socket import EAI_AGAIN, gaierror
from time import sleep
from typing import Annotated
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

from pydantic import AfterValidator, TypeAdapter, ValidationError

from supportiq.schemas._common import GitCommit, NonBlankText
from supportiq.schemas.corpus import CanonicalUrl, SourceFile

_RAW_SOURCE = "https://raw.githubusercontent.com/cloudflare/cloudflare-docs"
_USER_AGENT = "SupportIQ/0.1.0 Cloudflare documentation acquisition"
_REQUEST_TIMEOUT = 15
_REQUEST_ATTEMPTS = 3
_RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}
_COMMIT = TypeAdapter(GitCommit)
_CANONICAL_URL = TypeAdapter(CanonicalUrl)
_REPOSITORY_PATH = TypeAdapter(
    Annotated[NonBlankText, AfterValidator(SourceFile.require_repository_relative_path)]
)


class AcquisitionError(RuntimeError):
    """An input, verification, transport, or destination error in acquisition."""


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl) -> None:
        return None


_OPENER = build_opener(_RejectRedirects())


def _repository_path(path: str) -> str:
    try:
        return _REPOSITORY_PATH.validate_python(path)
    except ValidationError as error:
        raise AcquisitionError(f"invalid repository-relative path {path!r}") from error


def _require_size(size: int) -> None:
    if type(size) is not int or size < 0:
        raise AcquisitionError("declared blob size must be a nonnegative integer")


def _transient_transport_error(error: OSError | HTTPException) -> bool:
    cause = error.reason if isinstance(error, URLError) else error
    return isinstance(cause, (TimeoutError, ConnectionError, IncompleteRead)) or (
        isinstance(cause, gaierror) and cause.errno == EAI_AGAIN
    )


def _request(request: Request, max_bytes: int) -> bytes:
    attempt = 1
    while True:
        try:
            with _OPENER.open(request, timeout=_REQUEST_TIMEOUT) as response:
                if response.status != 200 or response.geturl() != request.full_url:
                    raise AcquisitionError(
                        f"expected HTTP 200 at the requested URL {request.full_url}"
                    )
                return response.read(max_bytes) if max_bytes else b""
        except HTTPError as error:
            error.close()
            failure = error
            retryable = error.code in _RETRYABLE_STATUS
        except (OSError, HTTPException) as error:
            failure = error
            retryable = _transient_transport_error(error)

        if not retryable or attempt == _REQUEST_ATTEMPTS:
            raise AcquisitionError(
                f"{request.get_method()} {request.full_url} failed: {failure}"
            ) from failure
        sleep(0.25 * attempt)
        attempt += 1


def fetch_blob(commit: str, path: str, size: int) -> bytes:
    """Read at most the declared byte length plus one from the pinned repository."""
    try:
        commit = _COMMIT.validate_python(commit)
    except ValidationError as error:
        raise AcquisitionError(
            "source revision must be a complete commit SHA"
        ) from error
    path = _repository_path(path)
    _require_size(size)
    url = f"{_RAW_SOURCE}/{commit}/{quote(path, safe='/')}"
    return _request(Request(url, method="GET"), max_bytes=size + 1)


def verify_blob(content: bytes, size: int, blob_id: str) -> str:
    """Check upstream Git identity and return the independent raw-byte SHA-256."""
    _require_size(size)
    if len(content) != size:
        raise AcquisitionError(
            f"blob length mismatch: expected {size}, got {len(content)}"
        )
    git_blob = hashlib.sha1(f"blob {size}\0".encode("ascii"), usedforsecurity=False)
    git_blob.update(content)
    if git_blob.hexdigest() != blob_id:
        raise AcquisitionError(f"Git blob ID mismatch: expected {blob_id}")
    return hashlib.sha256(content).hexdigest()


def verify_route(url: str) -> None:
    """Require a current HTTP 200 at the exact published Cloudflare HTTPS URL."""
    try:
        canonical = _CANONICAL_URL.validate_python(url)
    except ValidationError as error:
        raise AcquisitionError(f"invalid canonical Cloudflare URL {url!r}") from error
    if str(canonical) != url:
        raise AcquisitionError(
            f"canonical Cloudflare URL must use its exact form: {url!r}"
        )
    request = Request(url, method="HEAD", headers={"User-Agent": _USER_AGENT})
    _request(request, max_bytes=0)


def safe_path(root: Path, relative_path: str) -> Path:
    """Resolve a path under an existing trusted root without following links below it."""
    parts = _repository_path(relative_path).split("/")
    try:
        root = root.resolve(strict=True)
    except (RuntimeError, OSError) as error:
        raise AcquisitionError(f"cannot resolve destination root {root}") from error
    if not root.is_dir():
        raise AcquisitionError(f"destination root is not a directory: {root}")

    destination = root
    for index, part in enumerate(parts):
        destination /= part
        try:
            entry = destination.lstat()
        except FileNotFoundError:
            continue
        except OSError as error:
            raise AcquisitionError(
                f"cannot inspect destination {destination}"
            ) from error
        attributes = getattr(entry, "st_file_attributes", 0)
        if (
            stat.S_ISLNK(entry.st_mode)
            or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise AcquisitionError(
                f"destination contains a symlink or reparse point: {destination}"
            )
        if index < len(parts) - 1 and not stat.S_ISDIR(entry.st_mode):
            raise AcquisitionError(
                f"destination parent is not a directory: {destination}"
            )

    try:
        resolved = destination.resolve()
    except (RuntimeError, OSError) as error:
        raise AcquisitionError(f"cannot resolve destination {destination}") from error
    if not resolved.is_relative_to(root):
        raise AcquisitionError(f"destination escapes the snapshot root: {destination}")
    return destination


def validate_destinations(paths: Iterable[str]) -> None:
    """Reject collisions between snapshot file paths and directory prefixes."""
    seen: dict[tuple[str, ...], tuple[tuple[str, ...], bool]] = {}
    for path in paths:
        parts = tuple(_repository_path(path).split("/"))
        folded = tuple(part.casefold() for part in parts)
        for end in range(1, len(parts) + 1):
            prefix = parts[:end]
            key = folded[:end]
            is_file = end == len(parts)
            previous = seen.get(key)
            if previous is not None:
                previous_prefix, previous_is_file = previous
                previous_path = "/".join(previous_prefix)
                if is_file != previous_is_file:
                    raise AcquisitionError(
                        f"file/directory collision: {previous_path}, {path}"
                    )
                if prefix != previous_prefix:
                    raise AcquisitionError(
                        f"case-insensitive collision: {previous_path}, {path}"
                    )
                if is_file:
                    raise AcquisitionError(f"duplicate destination: {path}")
            seen[key] = (prefix, is_file)
