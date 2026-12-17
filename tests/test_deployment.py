import json
import stat
import subprocess
from hashlib import sha256
from pathlib import Path, PurePosixPath, PureWindowsPath
from types import SimpleNamespace
from zipfile import ZipFile, ZipInfo

import pytest

from supportiq import deployment


@pytest.mark.parametrize(
    "name",
    [
        "../x",
        "a/../x",
        "/index.html",
        "C:/index.html",
        "a\\index.html",
        "//server/share",
        "a/file:stream",
        "a/CON.txt",
        "a/LPT1.js",
        "a/trailing.",
        "a/trailing ",
        "a//x",
        ".env",
        "frontend/dist/.env.local",
        "src/supportiq/secret.ENV",
        "assets/dev.env.production",
    ],
)
def test_rejects_paths_with_unsafe_windows_or_posix_meaning(name):
    with pytest.raises(ValueError, match="unsafe portable"):
        deployment.portable_parts(name)
    safe = deployment.portable_parts("frontend/dist/assets/index-0.js")
    assert PurePosixPath(*safe).as_posix() == PureWindowsPath(*safe).as_posix()


@pytest.fixture
def package_inputs(tmp_path, monkeypatch):
    repository = tmp_path / "source with spaces"
    repository.mkdir()
    monkeypatch.setattr(deployment, "TRACKED", ("src/supportiq", "uv.lock"))

    def git(*args):
        return subprocess.check_output(
            [
                "git",
                "-C",
                str(repository),
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@example.invalid",
                "-c",
                "commit.gpgsign=false",
                *args,
            ],
            stderr=subprocess.PIPE,
        )

    git("init", "--quiet")
    source = repository / "src/supportiq"
    source.mkdir(parents=True)
    (source / "__init__.py").touch()
    (repository / "uv.lock").write_text("tracked lock", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "Synthetic release")
    commit = git("rev-parse", "HEAD").decode().strip()
    frontend = tmp_path / "frontend"
    (frontend / "assets").mkdir(parents=True)
    (frontend / "index.html").write_text("<main>Fixture</main>", encoding="utf-8")
    (frontend / "assets/index-0.js").touch()
    # The builder must use the tracked commit and exclude private worktree files.
    (source / "private-development.py").touch()
    (repository / "uv.lock").write_text("modified lock", encoding="utf-8")
    return repository, commit, frontend


def test_review_package_fingerprints_current_allowlisted_source(
    tmp_path, package_inputs, monkeypatch
):
    repository, commit, frontend = package_inputs
    monkeypatch.setattr(deployment, "REVIEWER_PATHS", ("QUICKSTART.md",))
    (repository / "QUICKSTART.md").write_text("Reviewer instructions", encoding="utf-8")
    first, second = tmp_path / "review-a", tmp_path / "review-b"
    digest = deployment.build_review(repository, frontend, first)
    assert digest == deployment.build_review(repository, frontend, second)
    manifest = deployment.verify(first, digest)
    assert manifest.commit == commit
    assert manifest.review_source_sha256 == deployment.review_source_digest(
        manifest.files
    )
    assert (first / "uv.lock").read_text(encoding="utf-8") == "modified lock"
    assert "src/supportiq/private-development.py" not in manifest.files
    assert b"Reviewer instructions" in (first / "QUICKSTART.md").read_bytes()
    archive = tmp_path / "review.zip"
    deployment.archive(first, digest, archive)
    assert deployment.unpack(archive, digest, tmp_path / "extracted") == manifest


def test_packages_repeat_identically_and_verify_against_separate_checksum(
    tmp_path, package_inputs
):
    first, second = tmp_path / "first", tmp_path / "second"
    expected = deployment.build(*package_inputs, first)
    assert deployment.build(*package_inputs, second) == expected
    manifest = deployment.verify(second, expected)
    assert manifest.commit == package_inputs[1]
    assert (second / "src/supportiq/__init__.py").read_bytes() == b""
    assert (second / "uv.lock").read_bytes() == b"tracked lock"
    assert not (second / "src/supportiq/private-development.py").exists()
    archive_a, archive_b = tmp_path / "a.zip", tmp_path / "b.zip"
    deployment.archive(first, expected, archive_a)
    deployment.archive(second, expected, archive_b)
    assert archive_a.read_bytes() == archive_b.read_bytes()
    assert deployment.unpack(archive_b, expected, tmp_path / "extracted") == manifest


@pytest.mark.parametrize(
    "change", ["traversal", "link", "unexpected", "tampered", "size"]
)
def test_archive_rejects_corruption_before_extracting(tmp_path, package_inputs, change):
    source, output = tmp_path / "source.zip", tmp_path / "extracted"
    package = tmp_path / "package"
    expected = deployment.build(*package_inputs, package)
    deployment.archive(package, expected, source)
    altered = tmp_path / "altered.zip"
    with ZipFile(source) as original, ZipFile(altered, "x") as modified:
        for entry in original.infolist():
            payload = original.read(entry)
            if entry.filename == "uv.lock":
                if change == "tampered":
                    payload = b"x" * len(payload)
                elif change == "size":
                    payload = payload + b"x"
            modified.writestr(entry, payload)
        if change in {"traversal", "link", "unexpected"}:
            entry = ZipInfo("../escape" if change == "traversal" else "extra")
            kind = stat.S_IFLNK if change == "link" else stat.S_IFREG
            entry.external_attr = (kind | 0o644) << 16
            modified.writestr(entry, b"x")
    with pytest.raises(ValueError, match="unsafe|archive"):
        deployment.unpack(altered, expected, output)
    assert not output.exists()
    assert not (tmp_path / "escape").exists()


def test_wrong_archive_digest_and_malformed_git_pin_fail_before_writes(
    tmp_path, package_inputs
):
    failed = tmp_path / "failed"
    repository, commit, frontend = package_inputs
    with pytest.raises(ValueError, match="complete Git commit ID"):
        deployment.build(repository, commit[:12], frontend, failed)
    assert not failed.exists()
    package = tmp_path / "package"
    expected = deployment.build(*package_inputs, package)
    source = tmp_path / "release.zip"
    deployment.archive(package, expected, source)
    with pytest.raises(ValueError, match="separately trusted digest"):
        deployment.unpack(source, "0" * 64, failed)
    assert not failed.exists()


@pytest.mark.parametrize(
    "change",
    ["changed", "missing", "extra_file", "empty_directory", "rewritten_manifest"],
)
def test_verification_rejects_changed_package(tmp_path, package_inputs, change):
    output = tmp_path / "candidate"
    expected = deployment.build(*package_inputs, output)
    if change == "changed":
        (output / "uv.lock").write_bytes(b"replace")
    elif change == "missing":
        (output / "uv.lock").unlink()
    elif change == "extra_file":
        (output / "unlisted.json").touch()
    elif change == "empty_directory":
        (output / "unlisted").mkdir()
    else:
        p = output / deployment.MANIFEST
        content = json.loads(p.read_bytes())
        content["commit"] = "0" * 40
        p.write_text(json.dumps(content), encoding="utf-8")
    with pytest.raises(ValueError, match="trusted digest|inventory|unexpected empty"):
        deployment.verify(output, expected)


@pytest.mark.parametrize(
    ("mode", "attributes"),
    [(stat.S_IFDIR, stat.FILE_ATTRIBUTE_REPARSE_POINT), (stat.S_IFLNK, 0)],
)
def test_rejects_junction_and_symlink_metadata_before_opening(
    tmp_path, monkeypatch, mode, attributes
):
    entry = tmp_path / "linked"
    entry.mkdir()
    original = Path.lstat

    def lstat(path):
        if path == entry:
            return SimpleNamespace(st_mode=mode, st_file_attributes=attributes)
        return original(path)

    monkeypatch.setattr(Path, "lstat", lstat)
    with pytest.raises(ValueError, match="linked or reparse-point"):
        deployment.inventory(tmp_path)
    with pytest.raises(ValueError, match="linked or reparse-point"):
        deployment.physical(entry)


def test_manifest_with_known_checksum_still_requires_full_runtime_layout(tmp_path):
    content = json.dumps(
        {
            "schema_version": 1,
            "commit": "a" * 40,
            "files": {"uv.lock": {"schema_version": 1, "size": 0, "sha256": "0" * 64}},
        }
    ).encode()
    (tmp_path / deployment.MANIFEST).write_bytes(content)
    with pytest.raises(ValueError, match="required package entry"):
        deployment.verify(tmp_path, sha256(content).hexdigest())


def test_package_refuses_hard_link_and_a_linked_manifest(tmp_path, monkeypatch):
    manifest = tmp_path / deployment.MANIFEST
    manifest.write_bytes(b"invalid")
    original = Path.lstat

    def lstat(path):
        if path == manifest:
            return SimpleNamespace(st_mode=stat.S_IFREG, st_nlink=2, st_size=7)
        return original(path)

    monkeypatch.setattr(Path, "lstat", lstat)
    with pytest.raises(ValueError, match="invalid application manifest file"):
        deployment.verify(tmp_path, sha256(b"invalid").hexdigest())
    with pytest.raises(ValueError, match="ordinary files"):
        deployment.inventory(tmp_path)


def test_git_export_cannot_drop_a_tracked_artifact(tmp_path, package_inputs):
    repository, _, frontend = package_inputs
    (repository / ".gitattributes").write_text(
        "uv.lock export-ignore\n", encoding="utf-8"
    )
    subprocess.run(["git", "-C", str(repository), "add", ".gitattributes"], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(repository),
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "Simulate a file omitted by the exporter",
        ],
        check=True,
    )
    commit = subprocess.check_output(
        ["git", "-C", str(repository), "rev-parse", "HEAD"],
        text=True,
    ).strip()
    with pytest.raises(ValueError, match="exact selected tree"):
        deployment.build(repository, commit, frontend, tmp_path / "candidate")
