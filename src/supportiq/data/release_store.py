"""Local release registry with single-writer, compare-and-swap publication."""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Self

from pydantic import TypeAdapter, model_validator

from supportiq.schemas._common import VersionedRecord

from .acquisition_io import AcquisitionError, safe_path
from .release_models import Bundle, ReleaseId, record_bytes, regular_file, verify_bundle

_ID = TypeAdapter(ReleaseId)
_POINTER = "active.json"


class ActiveRelease(VersionedRecord):
    active: ReleaseId
    previous: ReleaseId | None

    @model_validator(mode="after")
    def exclude_self_reference(self) -> Self:
        if self.active == self.previous:
            raise ValueError("active and previous releases must differ")
        return self


def release_directory(registry: Path, identity: str) -> Path:
    return safe_path(registry, _ID.validate_python(identity))


def read_release(registry: Path, identity: str) -> Bundle:
    return verify_bundle(release_directory(registry, identity), identity)


def read_active(registry: Path) -> ActiveRelease | None:
    try:
        payload = regular_file(registry, _POINTER).read_bytes()
    except FileNotFoundError:
        return None
    pointer = ActiveRelease.model_validate_json(payload)
    if payload != record_bytes(pointer):
        raise AcquisitionError("active release pointer is not canonical")
    return pointer


@contextmanager
def _writer(registry: Path) -> Iterator[None]:
    lock = safe_path(registry, ".writer.lock")
    try:
        with lock.open("xb"):
            pass
    except FileExistsError as error:
        raise AcquisitionError("release registry already has a writer") from error
    try:
        yield
    finally:
        lock.unlink()


def install_candidate(registry: Path, staged: Path, identity: str) -> Path:
    """Install a complete, same-filesystem candidate without changing the pointer."""
    if staged.parent != registry or not staged.name.startswith(".candidate-"):
        raise AcquisitionError("candidate must be staged inside the registry")
    staged = safe_path(registry, staged.name)
    verify_bundle(staged, identity, replay=True)
    with _writer(registry):
        destination = release_directory(registry, identity)
        if destination.exists():
            read_release(registry, identity)
        else:
            staged.rename(destination)
    return destination


def _write_active(registry: Path, pointer: ActiveRelease) -> None:
    destination = safe_path(registry, _POINTER)
    temp = None
    try:
        with NamedTemporaryFile(
            dir=registry, prefix=".active-", suffix=".tmp", delete=False
        ) as stream:
            temp = Path(stream.name)
            stream.write(record_bytes(pointer))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, destination)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def _checked_active(registry: Path, expected: str | None) -> ActiveRelease | None:
    current = read_active(registry)
    if (current.active if current is not None else None) != expected:
        raise AcquisitionError("active release changed since review")
    return current


def activate(registry: Path, identity: str, *, expected: str | None) -> ActiveRelease:
    with _writer(registry):
        current = _checked_active(registry, expected)
        read_release(registry, identity)
        if current is not None:
            if current.active == identity:
                return current
            read_release(registry, current.active)
        pointer = ActiveRelease(
            schema_version=1,
            active=identity,
            previous=current.active if current else None,
        )
        _write_active(registry, pointer)
        return pointer


def rollback(registry: Path, *, expected: str) -> ActiveRelease:
    with _writer(registry):
        current = _checked_active(registry, expected)
        if current is None or current.previous is None:
            raise AcquisitionError("there is no previous release to roll back to")
        read_release(registry, current.previous)
        pointer = ActiveRelease(
            schema_version=1, active=current.previous, previous=current.active
        )
        _write_active(registry, pointer)
        return pointer
