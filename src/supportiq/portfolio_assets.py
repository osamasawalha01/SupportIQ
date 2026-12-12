"""Verify and distribute the pinned public corpus and persisted search index."""

import argparse
import stat
from hashlib import file_digest, sha256
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from supportiq.deployment import Artifact, inventory, ordinary, physical, portable_parts
from supportiq.schemas._common import SHA256, VersionedRecord

TRUSTED_MANIFEST = Path("config/retrieval/cloudflare-portfolio-assets.json")
TRUSTED_SHA256 = "04291e6983ee75c7cded4b9597eaa85d78525f45245167ae0371f315b6d6876c"
ARCHIVE_MANIFEST = "assets-manifest.json"
REGISTRY = Path("data/processed/releases/cloudflare")
INDEXES = Path("data/processed/retrieval/dense-indexes")
ATTRIBUTION = "ATTRIBUTION.md"
INDEX_FILES = frozenset(
    ("manifest.json", "qdrant/meta.json", "qdrant/collection/chunks/storage.sqlite")
)
LOCAL_LOCK = "qdrant/.lock"
MAX_ARCHIVE_BYTES = 32 * 2**20


class PortfolioManifest(VersionedRecord):
    release_id: str
    index_id: SHA256
    upstream_commit: str
    files: dict[str, Artifact]


def _trusted_manifest(data: bytes) -> PortfolioManifest:
    if sha256(data).hexdigest() != TRUSTED_SHA256:
        raise ValueError("asset manifest differs from the independently trusted pin")
    return PortfolioManifest.model_validate_json(data)


def _read_manifest(path: Path) -> bytes:
    physical(path.absolute().parent)
    info = ordinary(path)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 2**16:
        raise ValueError("invalid asset manifest file")
    data = path.read_bytes()
    _trusted_manifest(data)
    return data


def _verify_file(path: Path, artifact: Artifact) -> None:
    physical(path.absolute().parent)
    info = ordinary(path)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_size != artifact.size
    ):
        raise ValueError("asset is not a regular file of the pinned size")
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != artifact.sha256:
            raise ValueError(
                "asset checksum differs from the independently trusted pin"
            )


def verify_persisted_index(
    package: Path, assets: Path, release_id: str, index_id: str
) -> None:
    """Authenticate the exact persisted Qdrant paths before constructing a client."""
    data = _read_manifest(package / TRUSTED_MANIFEST)
    manifest = _trusted_manifest(data)
    if (release_id, index_id) != (manifest.release_id, manifest.index_id):
        raise ValueError("index or release identity differs from the portfolio pin")
    prefix = INDEXES / index_id
    directory = assets / prefix
    expected = {
        name: manifest.files[(prefix / name).as_posix()] for name in INDEX_FILES
    }
    # List only the known directory levels. Reject extra files before hashing them.
    for parent, required in (
        (".", {"manifest.json", "qdrant"}),
        ("qdrant", {"meta.json", "collection"}),
        ("qdrant/collection", {"chunks"}),
        ("qdrant/collection/chunks", {"storage.sqlite"}),
    ):
        path = directory / parent
        physical(path.absolute())
        names = {child.name for child in path.iterdir()}
        if parent == "qdrant" and ".lock" in names:
            lock = ordinary(directory / LOCAL_LOCK)
            if (
                not stat.S_ISREG(lock.st_mode)
                or lock.st_nlink != 1
                or lock.st_size > 1024
            ):
                raise ValueError("invalid local Qdrant lock")
            names.remove(".lock")
        if names != required:
            raise ValueError("persisted index has unexpected or missing entries")
    for name, artifact in expected.items():
        _verify_file(directory / name, artifact)


def verify_distribution(root: Path) -> PortfolioManifest:
    data = _read_manifest(root / ARCHIVE_MANIFEST)
    manifest = _trusted_manifest(data)
    expected = {
        **manifest.files,
        ARCHIVE_MANIFEST: Artifact(
            schema_version=1, size=len(data), sha256=TRUSTED_SHA256
        ),
    }
    if inventory(root) != expected:
        raise ValueError("asset directory differs from the trusted manifest")
    return manifest


def pack(package: Path, assets: Path, output: Path) -> None:
    data = _read_manifest(package / TRUSTED_MANIFEST)
    manifest = _trusted_manifest(data)
    verify_persisted_index(package, assets, manifest.release_id, manifest.index_id)
    physical(output.absolute().parent)
    payloads = {ARCHIVE_MANIFEST: data}
    for name, artifact in manifest.files.items():
        source = (
            package / "docs/PORTFOLIO_ASSET_ATTRIBUTION.md"
            if name == ATTRIBUTION
            else assets.joinpath(*portable_parts(name))
        )
        _verify_file(source, artifact)
        payload = source.read_bytes()
        if (
            len(payload) != artifact.size
            or sha256(payload).hexdigest() != artifact.sha256
        ):
            raise ValueError("asset changed while building the archive")
        payloads[name] = payload
    with ZipFile(output, "x", compression=ZIP_STORED) as packed:
        for name, data in sorted(payloads.items()):
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            packed.writestr(entry, data)


def unpack(source: Path, output: Path) -> PortfolioManifest:
    physical(source.absolute().parent)
    physical(output.absolute().parent)
    info = ordinary(source)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or info.st_size > MAX_ARCHIVE_BYTES
    ):
        raise ValueError("invalid or oversized asset archive")
    with ZipFile(source) as packed:
        entries = packed.infolist()
        names = {entry.filename for entry in entries}
        if (
            len(names) != len(entries)
            or len({name.casefold() for name in names}) != len(names)
            or ARCHIVE_MANIFEST not in names
            or packed.getinfo(ARCHIVE_MANIFEST).file_size > 2**16
            or sum(entry.file_size for entry in entries) > info.st_size
        ):
            raise ValueError("invalid asset archive inventory")
        for entry in entries:
            portable_parts(entry.filename)
            if (
                entry.orig_filename != entry.filename
                or entry.compress_type != ZIP_STORED
                or not stat.S_ISREG(entry.external_attr >> 16)
                or entry.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                raise ValueError("asset archive entries must be stored regular files")
        data = packed.read(ARCHIVE_MANIFEST)
        manifest = _trusted_manifest(data)
        if names != manifest.files.keys() | {ARCHIVE_MANIFEST}:
            raise ValueError(
                "asset archive inventory differs from the trusted manifest"
            )
        payloads = {ARCHIVE_MANIFEST: data}
        for name, artifact in manifest.files.items():
            if packed.getinfo(name).file_size != artifact.size:
                raise ValueError("asset archive entry differs from its pinned size")
            payload = packed.read(name)
            if sha256(payload).hexdigest() != artifact.sha256:
                raise ValueError("asset archive entry differs from its pinned checksum")
            payloads[name] = payload
    output.mkdir()
    for name, payload in payloads.items():
        target = output.joinpath(*portable_parts(name))
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(payload)
    return verify_distribution(output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("pack")
    build.add_argument("package", type=Path)
    build.add_argument("assets", type=Path)
    build.add_argument("output", type=Path)
    extract = commands.add_parser("unpack")
    extract.add_argument("archive", type=Path)
    extract.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "pack":
        pack(args.package, args.assets, args.output)
    else:
        unpack(args.archive, args.output)


if __name__ == "__main__":
    main()
