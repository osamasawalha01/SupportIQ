import json
from collections.abc import Callable
from hashlib import sha1, sha256
from pathlib import Path
from typing import NoReturn

import pytest

from supportiq.data.acquire import acquire, main, verified_blob_reader, verify
from supportiq.data.acquisition_io import AcquisitionError
from supportiq.data.selection import Selection

_REVISION = "a" * 40
_ARTICLE = "src/content/docs/dns/fixture.mdx"
_ROUTE = "https://developers.cloudflare.com/dns/fixture/"
_PARTIAL = "src/content/partials/dns/fixture-note.mdx"
_NESTED = "src/content/partials/dns/fixture-nested.mdx"
_LICENSE_FILES = ("LICENSE", "LICENSE-CODE", "README.md")


@pytest.fixture
def source_bytes() -> dict[str, bytes]:
    return {
        _ARTICLE: (
            "\ufeff---\r\ntitle: DNS fixture\r\n---\r\n"
            "# Diagnose DNS\r\n\r\nتحقق من DNS.\r\n"
            '<Render product="dns" file="fixture-note" />\r\n'
        ).encode("utf-8"),
        _PARTIAL: b'First note.\n\n<Render product="dns" file="fixture-nested" />\n',
        _NESTED: b"A nested note.\n",
        "LICENSE": b"Fixture documentation license.\n",
        "LICENSE-CODE": b"Fixture code license.\n",
        "README.md": b"Fixture attribution.\n",
    }


def _selection(files: dict[str, bytes], snapshot_id: str = "fixture") -> Selection:
    records = {
        path: {
            "path": path,
            "size": len(content),
            "blob_id": sha1(
                f"blob {len(content)}\0".encode("ascii") + content,
                usedforsecurity=False,
            ).hexdigest(),
        }
        for path, content in files.items()
    }
    return Selection.model_validate(
        {
            "schema_version": 1,
            "snapshot_id": snapshot_id,
            "upstream_commit": _REVISION,
            "articles": [
                dict(
                    records[_ARTICLE],
                    canonical_url=_ROUTE,
                    category="dns",
                    rationale="Synthetic troubleshooting fixture.",
                )
            ],
            "dependencies": [
                records[path]
                for path in files
                if path.startswith("src/content/partials/")
            ],
            "license_files": [records[path] for path in _LICENSE_FILES],
        }
    )


def _reader(files: dict[str, bytes]) -> Callable[[str, str, int], bytes]:
    def read_blob(commit: str, path: str, size: int) -> bytes:
        assert commit == _REVISION
        content = files[path]
        assert len(content) == size
        return content

    return read_blob


def _unexpected_network(*arguments: object, **options: object) -> NoReturn:
    pytest.fail(f"unexpected transport call: {arguments}, {options}")


def _accept_route(url: str) -> None:
    assert url == _ROUTE


def _snapshot_path(root: Path, snapshot_id: str = "fixture") -> Path:
    return root / "data" / "raw" / "cloudflare" / _REVISION / snapshot_id


def _manifest_path(root: Path, snapshot_id: str = "fixture") -> Path:
    return root / "data" / "manifests" / f"{snapshot_id}.corpus.json"


def _report_path(root: Path, snapshot_id: str = "fixture") -> Path:
    slug = snapshot_id.upper().replace("-", "_")
    return root / "docs" / f"{slug}_ACQUISITION_REPORT.md"


def _assert_not_published(root: Path, snapshot_id: str = "fixture") -> None:
    assert not _snapshot_path(root, snapshot_id).exists()
    assert not _manifest_path(root, snapshot_id).exists()
    assert not _report_path(root, snapshot_id).exists()


def test_acquire_preserves_raw_bytes_and_exports_provenance(
    tmp_path: Path, source_bytes: dict[str, bytes]
) -> None:
    selection = _selection(source_bytes)
    routes: list[str] = []

    snapshot = acquire(
        tmp_path, selection, read_blob=_reader(source_bytes), check_route=routes.append
    )

    assert snapshot == _snapshot_path(tmp_path)
    assert routes == [_ROUTE]
    for path, original in source_bytes.items():
        assert (snapshot / path).read_bytes() == original

    manifest = json.loads(_manifest_path(tmp_path).read_bytes())
    assert manifest["raw_snapshot_path"] == snapshot.relative_to(tmp_path).as_posix()
    assert manifest["upstream_commit"] == _REVISION
    assert manifest["license_policy"]["license_notice_paths"] == list(_LICENSE_FILES)
    records = {record["path"]: record for record in manifest["files"]}
    assert list(records) == sorted(source_bytes)
    for path, original in source_bytes.items():
        record = records[path]
        assert record["sha256"] == sha256(original).hexdigest()
        assert record["size"] == len(original)
        assert record["source_url"].endswith(f"/blob/{_REVISION}/{path}")
    assert records[_ARTICLE]["role"] == "primary_article"
    assert records[_ARTICLE]["canonical_url"] == _ROUTE
    assert records[_ARTICLE]["published_route_status"] == 200
    assert records[_ARTICLE]["blob_id"] == selection.articles[0].blob_id
    assert records[_ARTICLE]["license"] == "CC-BY-4.0"
    assert records[_ARTICLE]["components"] == ["Render"]
    assert records[_ARTICLE]["text_dependencies"] == [{"path": _PARTIAL, "line": 7}]
    assert records[_PARTIAL]["role"] == "text_dependency"
    assert records[_PARTIAL]["text_dependencies"] == [{"path": _NESTED, "line": 3}]
    assert records[_NESTED]["text_dependencies"] == []
    assert records["LICENSE"]["role"] == "license_notice"

    report = _report_path(tmp_path).read_text(encoding="utf-8")
    assert "| dns | 1 |" in report
    assert "2 reviewed MDX partials" in report
    assert "published routes returned HTTP 200" in report
    verify(tmp_path, selection)


def test_reacquire_reverifies_offline_and_restores_a_missing_export(
    tmp_path: Path, source_bytes: dict[str, bytes]
) -> None:
    selection = _selection(source_bytes)
    snapshot = acquire(
        tmp_path, selection, read_blob=_reader(source_bytes), check_route=_accept_route
    )
    manifest_path = _manifest_path(tmp_path)
    report_path = _report_path(tmp_path)
    manifest = manifest_path.read_bytes()
    report = report_path.read_bytes()

    manifest_path.unlink()
    with pytest.raises(AcquisitionError, match="exported acquisition artifact differs"):
        verify(tmp_path, selection)

    again = acquire(
        tmp_path,
        selection,
        read_blob=_unexpected_network,
        check_route=_unexpected_network,
    )

    assert again == snapshot
    assert manifest_path.read_bytes() == manifest
    assert report_path.read_bytes() == report
    verify(tmp_path, selection)


def test_acquire_leaves_flagged_license_outside_snapshot(
    tmp_path: Path, source_bytes: dict[str, bytes]
) -> None:
    source_bytes[_NESTED] = b"SPDX-License-Identifier: Other\n"
    selection = _selection(source_bytes)

    with pytest.raises(AcquisitionError, match="source license notice needs review"):
        acquire(
            tmp_path,
            selection,
            read_blob=_reader(source_bytes),
            check_route=_unexpected_network,
        )

    _assert_not_published(tmp_path)


def test_acquire_preserves_a_competing_manifest_export(
    tmp_path: Path, source_bytes: dict[str, bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    selection = _selection(source_bytes)
    competing = b'{"from": "competing acquisition"}\n'
    manifest = _manifest_path(tmp_path)

    def export_first(source: Path, destination: Path) -> None:
        assert destination == manifest
        assert source.is_file()
        destination.write_bytes(competing)
        raise FileExistsError(destination)

    monkeypatch.setattr("supportiq.data.acquire.os.link", export_first)
    with pytest.raises(AcquisitionError, match="existing acquisition artifact differs"):
        acquire(
            tmp_path,
            selection,
            read_blob=_reader(source_bytes),
            check_route=_accept_route,
        )

    assert manifest.read_bytes() == competing
    assert not _report_path(tmp_path).exists()


def test_verify_rejects_a_tampered_internal_manifest(
    tmp_path: Path, source_bytes: dict[str, bytes]
) -> None:
    selection = _selection(source_bytes)
    snapshot = acquire(
        tmp_path, selection, read_blob=_reader(source_bytes), check_route=_accept_route
    )
    internal = snapshot / ".acquisition" / "manifest.json"
    manifest = json.loads(internal.read_bytes())
    manifest["upstream_commit"] = "b" * 40
    internal.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(
        AcquisitionError, match="manifest differs from verified raw bytes"
    ):
        verify(tmp_path, selection)


def test_acquire_rejects_a_conflicting_export_before_publication(
    tmp_path: Path, source_bytes: dict[str, bytes]
) -> None:
    selection = _selection(source_bytes)
    manifest = _manifest_path(tmp_path)
    manifest.parent.mkdir(parents=True)
    original = b'{"from": "previous run"}\n'
    manifest.write_bytes(original)

    with pytest.raises(AcquisitionError, match="existing acquisition artifact differs"):
        acquire(
            tmp_path,
            selection,
            read_blob=_reader(source_bytes),
            check_route=_accept_route,
        )

    assert manifest.read_bytes() == original
    assert not _snapshot_path(tmp_path).exists()
    assert not _report_path(tmp_path).exists()


def test_acquire_rejects_an_excessively_deep_partial_chain(
    tmp_path: Path, source_bytes: dict[str, bytes]
) -> None:
    source_bytes.pop(_NESTED)
    source_bytes[_PARTIAL] = b'<Render product="dns" file="depth-0" />\n'
    for index in range(33):
        partial_path = f"src/content/partials/dns/depth-{index}.mdx"
        source_bytes[partial_path] = (
            f'<Render product="dns" file="depth-{index + 1}" />\n'.encode()
            if index < 32
            else b"End of chain.\n"
        )

    with pytest.raises(AcquisitionError, match="dependency depth exceeded"):
        acquire(
            tmp_path,
            _selection(source_bytes),
            read_blob=_reader(source_bytes),
            check_route=_unexpected_network,
        )

    _assert_not_published(tmp_path)


def test_verify_rejects_nonregular_snapshot_entries(
    tmp_path: Path, source_bytes: dict[str, bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    selection = _selection(source_bytes)
    snapshot = acquire(
        tmp_path, selection, read_blob=_reader(source_bytes), check_route=_accept_route
    )
    original = Path.is_file

    def regular_file(path: Path) -> bool:
        return path != snapshot / _NESTED and original(path)

    monkeypatch.setattr(Path, "is_file", regular_file)
    with pytest.raises(AcquisitionError, match="snapshot entry is not a regular file"):
        verify(tmp_path, selection)


def test_acquire_cleans_staging_if_writing_fails(
    tmp_path: Path, source_bytes: dict[str, bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    original = Path.write_bytes

    def write_bytes(path: Path, content: bytes) -> int:
        if path.name == Path(_NESTED).name:
            raise OSError("synthetic disk failure")
        return original(path, content)

    monkeypatch.setattr(Path, "write_bytes", write_bytes)
    with pytest.raises(OSError, match="synthetic disk failure"):
        acquire(
            tmp_path,
            _selection(source_bytes),
            read_blob=_reader(source_bytes),
            check_route=_accept_route,
        )

    _assert_not_published(tmp_path)
    assert not list(_snapshot_path(tmp_path).parent.glob(".stage-*"))


def test_reverify_detects_modified_raw_bytes_without_refetching(
    tmp_path: Path, source_bytes: dict[str, bytes]
) -> None:
    selection = _selection(source_bytes)
    snapshot = acquire(
        tmp_path, selection, read_blob=_reader(source_bytes), check_route=_accept_route
    )
    modified = source_bytes[_NESTED].replace(b"nested", b"edited")
    (snapshot / _NESTED).write_bytes(modified)

    with pytest.raises(AcquisitionError, match="Git blob ID mismatch"):
        verify(tmp_path, selection)
    with pytest.raises(AcquisitionError, match="Git blob ID mismatch"):
        acquire(
            tmp_path,
            selection,
            read_blob=_unexpected_network,
            check_route=_unexpected_network,
        )
    assert (snapshot / _NESTED).read_bytes() == modified


@pytest.mark.parametrize(
    ("problem", "error"),
    [
        ("missing", r"missing=\['src/content/partials/dns/fixture-nested\.mdx'\]"),
        ("unused", r"unused=\['src/content/partials/dns/extra\.mdx'\]"),
        ("cycle", "cyclic MDX partial dependency"),
    ],
)
def test_dependency_resolution_errors_prevent_publication(
    tmp_path: Path, source_bytes: dict[str, bytes], problem: str, error: str
) -> None:
    if problem == "missing":
        del source_bytes[_NESTED]
    elif problem == "unused":
        source_bytes["src/content/partials/dns/extra.mdx"] = b"An unused fixture.\n"
    else:
        source_bytes[_NESTED] = b'<Render product="dns" file="fixture-note" />\n'

    with pytest.raises(AcquisitionError, match=error):
        acquire(
            tmp_path,
            _selection(source_bytes),
            read_blob=_reader(source_bytes),
            check_route=_unexpected_network,
        )
    _assert_not_published(tmp_path)


def test_bad_fetched_git_identity_prevents_publication(
    tmp_path: Path, source_bytes: dict[str, bytes]
) -> None:
    selection = _selection(source_bytes)
    source_bytes["README.md"] = source_bytes["README.md"].replace(
        b"Fixture", b"Altered"
    )

    with pytest.raises(AcquisitionError, match="Git blob ID mismatch"):
        acquire(
            tmp_path,
            selection,
            read_blob=_reader(source_bytes),
            check_route=_unexpected_network,
        )
    _assert_not_published(tmp_path)


def test_source_transport_failure_prevents_publication(
    tmp_path: Path, source_bytes: dict[str, bytes]
) -> None:
    read = _reader(source_bytes)

    def unavailable(commit: str, path: str, size: int) -> bytes:
        if path == "README.md":
            raise AcquisitionError("source unavailable")
        return read(commit, path, size)

    with pytest.raises(AcquisitionError, match="source unavailable"):
        acquire(
            tmp_path,
            _selection(source_bytes),
            read_blob=unavailable,
            check_route=_unexpected_network,
        )
    _assert_not_published(tmp_path)


def test_route_failure_preserves_a_prior_snapshot(
    tmp_path: Path, source_bytes: dict[str, bytes]
) -> None:
    previous = _selection(source_bytes)
    read = _reader(source_bytes)
    snapshot = acquire(tmp_path, previous, read_blob=read, check_route=_accept_route)
    previous_manifest = _manifest_path(tmp_path).read_bytes()
    previous_report = _report_path(tmp_path).read_bytes()

    def unavailable(url: str) -> None:
        assert url == _ROUTE
        raise AcquisitionError("route unavailable")

    with pytest.raises(AcquisitionError, match="route unavailable"):
        acquire(
            tmp_path,
            _selection(source_bytes, "fixture-next"),
            read_blob=read,
            check_route=unavailable,
        )

    _assert_not_published(tmp_path, "fixture-next")
    assert (snapshot / _ARTICLE).read_bytes() == source_bytes[_ARTICLE]
    assert _manifest_path(tmp_path).read_bytes() == previous_manifest
    assert _report_path(tmp_path).read_bytes() == previous_report
    verify(tmp_path, previous)


@pytest.fixture
def offline_cli(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "supportiq.data.acquisition_io._OPENER.open", _unexpected_network
    )


def _cli_args(selection: Selection, mode: str) -> list[str]:
    path = Path("fixture.selection.json")
    path.write_text(selection.model_dump_json(), encoding="utf-8")
    return ["--selection", str(path), mode]


@pytest.mark.usefixtures("offline_cli")
def test_cli_inspect_reports_missing_dependency_without_publishing(
    tmp_path: Path,
    source_bytes: dict[str, bytes],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    del source_bytes[_NESTED]
    monkeypatch.setattr("supportiq.data.acquire.fetch_blob", _reader(source_bytes))

    assert main(_cli_args(_selection(source_bytes), "--inspect")) == 0

    output = capsys.readouterr()
    inventory = json.loads(output.out)
    assert inventory["missing_dependencies"] == [_NESTED]
    assert inventory["unused_dependencies"] == []
    assert _ARTICLE in inventory["review_notes"]
    assert output.err == ""
    _assert_not_published(tmp_path)


@pytest.mark.usefixtures("offline_cli")
@pytest.mark.parametrize(
    ("snapshot_status", "message"),
    [("missing", "snapshot"), ("corrupt", "Git blob ID mismatch")],
)
def test_cli_verify_returns_nonzero_for_an_invalid_snapshot(
    tmp_path: Path,
    source_bytes: dict[str, bytes],
    capsys: pytest.CaptureFixture[str],
    snapshot_status: str,
    message: str,
) -> None:
    selection = _selection(source_bytes)
    if snapshot_status == "corrupt":
        snapshot = acquire(
            tmp_path,
            selection,
            read_blob=_reader(source_bytes),
            check_route=_accept_route,
        )
        (snapshot / _NESTED).write_bytes(
            source_bytes[_NESTED].replace(b"nested", b"edited")
        )

    assert main(_cli_args(selection, "--verify")) == 1

    output = capsys.readouterr()
    assert output.out == ""
    assert output.err.startswith("Acquisition failed:")
    assert message in output.err


@pytest.mark.usefixtures("offline_cli")
def test_cli_verifies_a_published_snapshot_offline(
    tmp_path: Path, source_bytes: dict[str, bytes], capsys: pytest.CaptureFixture[str]
) -> None:
    selection = _selection(source_bytes)
    acquire(
        tmp_path, selection, read_blob=_reader(source_bytes), check_route=_accept_route
    )

    assert main(_cli_args(selection, "--verify")) == 0

    output = capsys.readouterr()
    assert output.out == "Verified fixture offline.\n"
    assert output.err == ""


def test_reuse_rechecks_pinned_bytes_and_rejects_post_verification_tampering(
    tmp_path: Path, source_bytes: dict[str, bytes]
) -> None:
    selection = _selection(source_bytes)
    snapshot = acquire(
        tmp_path, selection, read_blob=_reader(source_bytes), check_route=_accept_route
    )
    requests = []

    def fallback(commit: str, path: str, size: int) -> bytes:
        requests.append((commit, path, size))
        return b"remote fixture"

    read = verified_blob_reader(tmp_path, selection, fallback=fallback)
    original = source_bytes[_PARTIAL]
    assert read(_REVISION, _PARTIAL, len(original)) == original
    assert not requests
    assert read("b" * 40, _PARTIAL, len(original)) == b"remote fixture"
    assert read(_REVISION, "a-new-file", 2) == b"remote fixture"
    assert len(requests) == 2
    with pytest.raises(AcquisitionError, match="size disagrees"):
        read(_REVISION, _PARTIAL, len(original) + 1)
    (snapshot / _PARTIAL).write_bytes(b"x" + original[1:])
    with pytest.raises(AcquisitionError, match="Git blob ID mismatch"):
        read(_REVISION, _PARTIAL, len(original))
    assert len(requests) == 2


def test_invalid_license_utf8_blocks_snapshot(
    tmp_path: Path, source_bytes: dict[str, bytes]
) -> None:
    source_bytes["LICENSE"] = b"Invalid UTF-8 \xff"
    with pytest.raises(
        AcquisitionError, match="license or attribution file is not valid UTF-8"
    ):
        acquire(
            tmp_path,
            _selection(source_bytes),
            read_blob=_reader(source_bytes),
            check_route=_accept_route,
        )
    _assert_not_published(tmp_path)
