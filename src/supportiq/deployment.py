"""Build and verify a portable application package against an external digest."""

import argparse
import json
import re
import stat
import subprocess
from hashlib import file_digest, sha256
from io import BytesIO
from os import stat_result
from pathlib import Path, PureWindowsPath
from zipfile import ZIP_STORED, ZipFile, ZipInfo

from pydantic import Field

from supportiq.schemas._common import SHA256, VersionedRecord

MANIFEST = "application-manifest.json"
TRACKED = (
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
    "README.md",
    "pyproject.toml",
    "uv.lock",
    "src/supportiq",
    "migrations/postgresql",
    "frontend/.node-version",
    "frontend/package.json",
    "frontend/package-lock.json",
    "frontend/src/api/generated",
    "config/retrieval/cloudflare-selected.json",
    "config/retrieval/cloudflare-bm25.json",
    "config/retrieval/cloudflare-stage41-budget3000.json",
    "config/retrieval/dense-models.json",
    "data/manifests/cloudflare-expanded.release.json",
    "reports/evaluation/stage-4-2/retrieval-receipt.json",
    "reports/mvp/evidence-budget-candidate/summary.json",
    "reports/knowledge-gap/stage44/acceptance.json",
    "reports/knowledge-gap/stage44/performance.json",
    "reports/knowledge-gap/stage44/algorithm-freeze.json",
    "reports/generation/stage-3-5-1/summary.json",
    "reports/generation/groq-feasibility/summary.json",
)
REVIEWER_PATHS = (
    "QUICKSTART.md",
    "config/retrieval/cloudflare-portfolio-assets.json",
    "FRONTEND_LICENSES.txt",
    "docs/PORTFOLIO_WALKTHROUGH.md",
    "scripts/stage55_runtime.py",
    "scripts/setup-supportiq.ps1",
    "src/supportiq/compute_device.py",
    "src/supportiq/portfolio_assets.py",
)
COMMIT = re.compile(r"[0-9a-f]{40}")
COMPONENT = re.compile(r"[A-Za-z0-9._-]+")


class Artifact(VersionedRecord):
    size: int = Field(ge=0)
    sha256: SHA256


class ApplicationManifest(VersionedRecord):
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    files: dict[str, Artifact] = Field(min_length=1)
    review_source_sha256: SHA256 | None = None


def portable_parts(name: str) -> tuple[str, ...]:
    parts = tuple(name.split("/"))
    if any(
        not COMPONENT.fullmatch(part)
        or "env" in part.casefold().split(".")[1:]
        or part in {".", ".."}
        or part.endswith(".")
        or PureWindowsPath(part).is_reserved()
        for part in parts
    ):
        raise ValueError("unsafe portable package path")
    return parts


def ordinary(path: Path) -> stat_result:
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError("linked or reparse-point package path")
    return info


def physical(path: Path) -> None:
    for part in (path, *path.parents):
        if not stat.S_ISDIR(ordinary(part).st_mode):
            raise ValueError("package root and ancestors must be directories")


def inventory(root: Path) -> dict[str, Artifact]:
    physical(root.absolute())
    files = {}
    portable_names: set[str] = set()

    def scan(directory: Path) -> None:
        entries = list(directory.iterdir())
        if directory != root and not entries:
            raise ValueError("unexpected empty directory in package")
        for path in entries:
            name = path.relative_to(root).as_posix()
            portable_parts(name)
            folded = name.casefold()
            if folded in portable_names:
                raise ValueError("case-colliding package paths")
            portable_names.add(folded)
            info = ordinary(path)
            if stat.S_ISDIR(info.st_mode):
                scan(path)
            elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                with path.open("rb") as stream:
                    files[name] = Artifact(
                        schema_version=1,
                        size=info.st_size,
                        sha256=file_digest(stream, "sha256").hexdigest(),
                    )
            else:
                raise ValueError(
                    "package entries must be ordinary files and directories"
                )

    scan(root)
    return files


def required_paths(files: set[str]) -> None:
    if "frontend/dist/index.html" not in files:
        raise ValueError("required package entry absent: frontend/dist/index.html")
    for entry in (*TRACKED, "frontend/dist/index.html", "frontend/dist/assets"):
        if entry not in files and not any(
            name.startswith(f"{entry}/") for name in files
        ):
            raise ValueError(f"required package entry absent: {entry}")


def review_source_digest(files: dict[str, Artifact]) -> str:
    return sha256(
        json.dumps(
            {
                name: item.sha256
                for name, item in files.items()
                if not name.startswith("frontend/dist/")
            },
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def validate_manifest(manifest: ApplicationManifest) -> None:
    required_paths(set(manifest.files))
    if manifest.review_source_sha256 is not None and (
        not manifest.files.keys() >= set(REVIEWER_PATHS)
        or manifest.review_source_sha256 != review_source_digest(manifest.files)
    ):
        raise ValueError("reviewer inventory or source fingerprint mismatch")


def verify(root: Path, expected: str) -> ApplicationManifest:
    physical(root.absolute())
    path = root / MANIFEST
    info = ordinary(path)
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 2**20:
        raise ValueError("invalid application manifest file")
    data = path.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError("manifest does not match the separately trusted digest")
    manifest = ApplicationManifest.model_validate_json(data)
    validate_manifest(manifest)
    actual = inventory(root)
    del actual[MANIFEST]
    if actual != manifest.files:
        raise ValueError("package inventory or file checksum mismatch")
    return manifest


def build_review(repository: Path, frontend: Path, output: Path) -> str:
    """Package a reviewed working-tree candidate and label its actual base commit."""
    repository = repository.absolute()
    git = ["git", "-C", str(repository)]
    commit = subprocess.check_output([*git, "rev-parse", "HEAD"]).decode().strip()
    names = set(
        subprocess.check_output(
            [
                *git,
                "ls-files",
                "-z",
                "--cached",
                "--",
                *TRACKED,
                *REVIEWER_PATHS,
            ]
        )
        .decode("ascii")
        .rstrip("\0")
        .split("\0")
    )
    names.update(REVIEWER_PATHS)
    static = inventory(frontend)
    required_paths(names | {f"frontend/dist/{name}" for name in static})
    if not names >= set(REVIEWER_PATHS):
        raise ValueError("reviewer package prerequisites are missing")
    physical(output.absolute().parent)
    output.mkdir()
    source = {name: repository.joinpath(*portable_parts(name)) for name in names}
    source.update(
        {
            f"frontend/dist/{name}": frontend.joinpath(*portable_parts(name))
            for name in static
        }
    )
    for name, path in sorted(source.items()):
        physical(path.parent)
        info = ordinary(path)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("reviewer source is not an independent regular file")
        target = output.joinpath(*portable_parts(name))
        target.parent.mkdir(parents=True, exist_ok=True)
        if name == "README.md":
            target.write_text(
                "# SupportIQ reviewer package\n\n"
                "[Windows quickstart](QUICKSTART.md) · "
                "[Bilingual walkthrough](docs/PORTFOLIO_WALKTHROUGH.md) · "
                f"[Source baseline](https://github.com/osamasawalha01/SupportIQ/tree/{commit})\n",
                encoding="utf-8",
                newline="\n",
            )
        else:
            target.write_bytes(path.read_bytes())
    files = inventory(output)
    return write_manifest(
        output,
        ApplicationManifest(
            schema_version=1,
            commit=commit,
            files=files,
            review_source_sha256=review_source_digest(files),
        ),
    )


def build(repository: Path, commit: str, frontend: Path, output: Path) -> str:
    if not COMMIT.fullmatch(commit):
        raise ValueError("provide the complete Git commit ID")

    def git(*args: str) -> bytes:
        return subprocess.check_output(["git", "-C", str(repository), *args])

    if git("rev-parse", f"{commit}^{{commit}}").decode().strip() != commit:
        raise ValueError("release source does not match the requested commit")
    tree = {}
    for result in git("ls-tree", "-r", "-z", commit, "--", *TRACKED).split(b"\0"):
        if not result:
            continue
        details, name_bytes = result.split(b"\t", 1)
        mode, kind, _ = details.split()
        name = name_bytes.decode("ascii")
        portable_parts(name)
        if kind != b"blob" or mode not in {b"100644", b"100755"}:
            raise ValueError("release source contains a linked or non-file tree entry")
        tree[name] = True
    static = inventory(frontend)
    required_paths(set(tree) | {f"frontend/dist/{name}" for name in static})
    output = output.absolute()
    physical(output.parent)
    output.mkdir()
    with ZipFile(
        BytesIO(git("archive", "--format=zip", commit, "--", *TRACKED))
    ) as archive:
        entries = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
        if sorted(entries) != sorted(tree):
            raise ValueError("Git archive does not contain the exact selected tree")
        for name in entries:
            path = output.joinpath(*portable_parts(name))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(archive.read(name))
    for name in static:
        parts = portable_parts(name)
        path = output.joinpath("frontend", "dist", *parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(frontend.joinpath(*parts).read_bytes())
    manifest = ApplicationManifest(
        schema_version=1, commit=commit, files=inventory(output)
    )
    return write_manifest(output, manifest)


def write_manifest(output: Path, manifest: ApplicationManifest) -> str:
    data = (
        json.dumps(
            manifest.model_dump(mode="json", exclude_none=True),
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()
    (output / MANIFEST).write_bytes(data)
    digest = sha256(data).hexdigest()
    verify(output, digest)
    return digest


def archive(root: Path, expected: str, output: Path) -> None:
    manifest = verify(root, expected)
    with ZipFile(output, "x", compression=ZIP_STORED) as packed:
        for name in sorted((*manifest.files, MANIFEST)):
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = (stat.S_IFREG | 0o644) << 16
            packed.writestr(entry, root.joinpath(*portable_parts(name)).read_bytes())


def unpack(source: Path, expected: str, output: Path) -> ApplicationManifest:
    info = ordinary(source)
    if not stat.S_ISREG(info.st_mode) or info.st_size > 64 * 2**20:
        raise ValueError("invalid or oversized application archive")
    physical(output.absolute().parent)
    with ZipFile(source) as packed:
        entries = packed.infolist()
        names = {entry.filename for entry in entries}
        if (
            len(names) != len(entries)
            or MANIFEST not in names
            or sum(entry.file_size for entry in entries) > info.st_size
        ):
            raise ValueError("invalid archive inventory")
        for entry in entries:
            portable_parts(entry.filename)
            if (
                entry.compress_type != ZIP_STORED
                or not stat.S_ISREG(entry.external_attr >> 16)
                or entry.external_attr & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                raise ValueError(
                    "archive entries must be stored independent regular files"
                )
        if packed.getinfo(MANIFEST).file_size > 2**20:
            raise ValueError("invalid application manifest file")
        data = packed.read(MANIFEST)
        if sha256(data).hexdigest() != expected:
            raise ValueError("manifest does not match the separately trusted digest")
        manifest = ApplicationManifest.model_validate_json(data)
        validate_manifest(manifest)
        if names != manifest.files.keys() | {MANIFEST} or len(
            {name.casefold() for name in names}
        ) != len(names):
            raise ValueError("archive inventory does not match the trusted manifest")
        matching = {}
        for name, artifact in manifest.files.items():
            if packed.getinfo(name).file_size != artifact.size:
                raise ValueError("archive member size differs from trusted manifest")
            contents = packed.read(name)
            if sha256(contents).hexdigest() != artifact.sha256:
                raise ValueError(
                    "archive member checksum differs from trusted manifest"
                )
            matching[name] = contents
    output.mkdir()
    for name, contents in matching.items():
        path = output.joinpath(*portable_parts(name))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(contents)
    (output / MANIFEST).write_bytes(data)
    return verify(output, expected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("build")
    create.add_argument("repository", type=Path)
    create.add_argument("commit")
    create.add_argument("frontend", type=Path)
    create.add_argument("output", type=Path)
    review = commands.add_parser("build-review")
    review.add_argument("repository", type=Path)
    review.add_argument("frontend", type=Path)
    review.add_argument("output", type=Path)
    check = commands.add_parser("verify")
    check.add_argument("root", type=Path)
    check.add_argument("expected_manifest_sha256")
    for action in ("archive", "unpack"):
        command = commands.add_parser(action)
        command.add_argument("root", type=Path)
        command.add_argument("expected_manifest_sha256")
        command.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.command == "build":
        print(build(args.repository, args.commit, args.frontend, args.output))
    elif args.command == "build-review":
        print(build_review(args.repository, args.frontend, args.output))
    elif args.command == "verify":
        print(verify(args.root, args.expected_manifest_sha256).commit)
    elif args.command == "archive":
        archive(args.root, args.expected_manifest_sha256, args.output)
    else:
        print(unpack(args.root, args.expected_manifest_sha256, args.output).commit)


if __name__ == "__main__":
    main()
