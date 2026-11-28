import stat
from email.message import Message
from io import BytesIO
from pathlib import Path
from ssl import SSLCertVerificationError
from types import SimpleNamespace
from unittest.mock import Mock, call
from urllib.error import HTTPError, URLError
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener
from urllib.response import addinfourl

import pytest

from supportiq.data import acquisition_io
from supportiq.data.acquisition_io import (
    AcquisitionError,
    fetch_blob,
    safe_path,
    validate_destinations,
    verify_blob,
    verify_route,
)

COMMIT = "a" * 40
SOURCE_PATH = "src/content/docs/dns/example.mdx"
RAW_URL = f"https://raw.githubusercontent.com/cloudflare/cloudflare-docs/{COMMIT}/{SOURCE_PATH}"
CANONICAL_URL = "https://developers.cloudflare.com/dns/example/"
HELLO_BLOB = "ce013625030ba8dba906f756967f9e9ca394464a"
HELLO_SHA256 = "5891b5b522d5df086d0ff0b110fbd9d21bb4fc7163af34d08286a2e846f6be03"


def _response(url: str, content: bytes = b"", status: int = 200) -> addinfourl:
    response = addinfourl(BytesIO(content), Message(), url, status)
    response.msg = "test response"
    return response


def test_fetch_quotes_git_path_and_bounds_raw_byte_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = "src/content/docs/dns/with space.mdx"
    expected_url = RAW_URL.replace(SOURCE_PATH, "src/content/docs/dns/with%20space.mdx")
    open_request = Mock(return_value=_response(expected_url, b"abc\r\nexcess"))
    monkeypatch.setattr(acquisition_io._OPENER, "open", open_request)

    assert fetch_blob(COMMIT, path, 4) == b"abc\r\n"

    (request,) = open_request.call_args.args
    assert request.get_method() == "GET"
    assert request.full_url == expected_url
    assert open_request.call_args.kwargs == {"timeout": 15}


def test_fetch_retries_transient_failures(monkeypatch: pytest.MonkeyPatch) -> None:
    open_request = Mock(
        side_effect=[
            HTTPError(RAW_URL, 503, "unavailable", Message(), None),
            URLError(TimeoutError("timed out")),
            _response(RAW_URL, b"hello\n"),
        ]
    )
    delay = Mock()
    monkeypatch.setattr(acquisition_io._OPENER, "open", open_request)
    monkeypatch.setattr(acquisition_io, "sleep", delay)

    assert fetch_blob(COMMIT, SOURCE_PATH, 6) == b"hello\n"
    assert open_request.call_count == 3
    assert delay.call_args_list == [call(0.25), call(0.5)]


def test_fetch_stops_after_transient_retry_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    open_request = Mock(side_effect=TimeoutError("timed out"))
    delay = Mock()
    monkeypatch.setattr(acquisition_io._OPENER, "open", open_request)
    monkeypatch.setattr(acquisition_io, "sleep", delay)

    with pytest.raises(AcquisitionError, match="timed out"):
        fetch_blob(COMMIT, SOURCE_PATH, 6)

    assert open_request.call_count == 3
    assert delay.call_count == 2


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (HTTPError(RAW_URL, 404, "missing", Message(), None), "404"),
        (
            URLError(SSLCertVerificationError("untrusted certificate")),
            "untrusted certificate",
        ),
    ],
)
def test_fetch_does_not_retry_permanent_failures(
    monkeypatch: pytest.MonkeyPatch, failure: Exception, message: str
) -> None:
    open_request = Mock(side_effect=failure)
    delay = Mock()
    monkeypatch.setattr(acquisition_io._OPENER, "open", open_request)
    monkeypatch.setattr(acquisition_io, "sleep", delay)

    with pytest.raises(AcquisitionError, match=message):
        fetch_blob(COMMIT, SOURCE_PATH, 6)

    open_request.assert_called_once()
    delay.assert_not_called()


@pytest.mark.parametrize(
    ("commit", "path", "size"),
    [
        ("production", SOURCE_PATH, 6),
        (COMMIT, "../outside.mdx", 6),
        (COMMIT, SOURCE_PATH, -1),
    ],
)
def test_fetch_rejects_invalid_requests_before_transport(
    monkeypatch: pytest.MonkeyPatch, commit: str, path: str, size: int
) -> None:
    open_request = Mock()
    monkeypatch.setattr(acquisition_io._OPENER, "open", open_request)

    with pytest.raises(AcquisitionError):
        fetch_blob(commit, path, size)

    open_request.assert_not_called()


def test_verify_blob_checks_git_identity_and_returns_sha256() -> None:
    assert verify_blob(b"hello\n", 6, HELLO_BLOB) == HELLO_SHA256

    with pytest.raises(AcquisitionError, match="length mismatch"):
        verify_blob(b"hello\r\n", 6, HELLO_BLOB)
    with pytest.raises(AcquisitionError, match="blob ID mismatch"):
        verify_blob(b"hellO\n", 6, HELLO_BLOB)


def test_verify_route_uses_head_at_the_exact_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    response = _response(CANONICAL_URL)
    read = Mock(side_effect=AssertionError("HEAD must not read a body"))
    response.read = read
    open_request = Mock(return_value=response)
    monkeypatch.setattr(acquisition_io._OPENER, "open", open_request)

    verify_route(CANONICAL_URL)

    (request,) = open_request.call_args.args
    assert request.get_method() == "HEAD"
    assert request.full_url == CANONICAL_URL
    assert request.get_header("User-agent", "").startswith("SupportIQ/")
    read.assert_not_called()


@pytest.mark.parametrize(
    "url",
    [
        "http://developers.cloudflare.com/dns/example/",
        "https://developers.cloudflare.com.example.org/dns/example/",
        "https://@developers.cloudflare.com/dns/example/",
        CANONICAL_URL + "#setup",
    ],
)
def test_verify_route_rejects_invalid_urls_before_transport(
    monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    open_request = Mock()
    monkeypatch.setattr(acquisition_io._OPENER, "open", open_request)

    with pytest.raises(AcquisitionError, match="canonical Cloudflare URL"):
        verify_route(url)

    open_request.assert_not_called()


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_urllib_opener_never_follows_redirects(
    monkeypatch: pytest.MonkeyPatch, method: str
) -> None:
    calls: list[tuple[str, str]] = []

    class RedirectingTransport(HTTPSHandler):
        def https_open(self, request: Request) -> addinfourl:
            calls.append((request.get_method(), request.full_url))
            response = _response(request.full_url, status=302)
            response.headers["Location"] = "https://example.org/outside-allowlist"
            return response

    opener = build_opener(
        ProxyHandler({}), acquisition_io._RejectRedirects(), RedirectingTransport()
    )
    monkeypatch.setattr(acquisition_io, "_OPENER", opener)

    with pytest.raises(AcquisitionError, match="HTTP Error 302"):
        if method == "GET":
            fetch_blob(COMMIT, SOURCE_PATH, 6)
        else:
            verify_route(CANONICAL_URL)

    assert calls == [(method, RAW_URL if method == "GET" else CANONICAL_URL)]


def test_verify_route_rejects_unexpected_response_target(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    open_request = Mock(
        return_value=_response("https://developers.cloudflare.com/dns/")
    )
    monkeypatch.setattr(acquisition_io._OPENER, "open", open_request)

    with pytest.raises(
        AcquisitionError, match="expected HTTP 200 at the requested URL"
    ):
        verify_route(CANONICAL_URL)


def test_safe_path_allows_missing_segments_without_creating_them(
    tmp_path: Path,
) -> None:
    root = tmp_path.resolve()
    (root / "src").mkdir()

    assert safe_path(root, SOURCE_PATH) == root / SOURCE_PATH
    assert not (root / "src" / "content").exists()


def test_safe_path_rejects_regular_file_as_parent(tmp_path: Path) -> None:
    (tmp_path / "src").write_bytes(b"not a directory")

    with pytest.raises(AcquisitionError, match="parent is not a directory"):
        safe_path(tmp_path, SOURCE_PATH)


@pytest.mark.parametrize(
    ("mode", "attributes"),
    [(stat.S_IFLNK, 0), (stat.S_IFDIR, stat.FILE_ATTRIBUTE_REPARSE_POINT)],
)
def test_safe_path_rejects_descendant_symlink_and_reparse_points(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: int, attributes: int
) -> None:
    root = tmp_path.resolve()
    original_lstat = Path.lstat

    def simulated_lstat(path: Path):
        if path == root / "src":
            return SimpleNamespace(st_mode=mode, st_file_attributes=attributes)
        return original_lstat(path)

    monkeypatch.setattr(Path, "lstat", simulated_lstat)

    with pytest.raises(AcquisitionError, match="symlink or reparse point"):
        safe_path(root, SOURCE_PATH)


def test_safe_path_rejects_resolved_destination_outside_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path.resolve()
    original_resolve = Path.resolve

    def simulated_resolve(path: Path, strict: bool = False) -> Path:
        if path == root / SOURCE_PATH:
            return root.parent / "outside.mdx"
        return original_resolve(path, strict=strict)

    monkeypatch.setattr(Path, "resolve", simulated_resolve)

    with pytest.raises(AcquisitionError, match="escapes the snapshot root"):
        safe_path(root, SOURCE_PATH)


def test_validate_destinations_accepts_a_shared_directory_and_generator() -> None:
    paths = (f"src/content/{name}.mdx" for name in ("example", "another"))

    validate_destinations(paths)


@pytest.mark.parametrize(
    ("paths", "message"),
    [
        (("docs/a.mdx", "docs/a.mdx"), "duplicate destination"),
        (("docs/a.mdx", "docs/A.mdx"), "case-insensitive collision"),
        (("docs/DNS/a.mdx", "docs/dns/b.mdx"), "case-insensitive collision"),
        (("docs/dns", "docs/dns/a.mdx"), "file/directory collision"),
        (("docs/dns/a.mdx", "docs/dns"), "file/directory collision"),
    ],
)
def test_validate_destinations_rejects_conflicting_paths(
    paths: tuple[str, str], message: str
) -> None:
    with pytest.raises(AcquisitionError, match=message):
        validate_destinations(paths)
