import asyncio
import json
import logging
from contextlib import contextmanager
from pathlib import Path
from threading import Event, get_ident
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from streamlit.testing.v1 import AppTest

from supportiq.data.chunk_models import (
    ChunkRecord,
    InheritedMetadata,
    PinnedRange,
    TextRange,
)
from supportiq.data.retrieval_context import (
    SELECTED_CONFIG,
    RetrievalExecutionError,
    SelectedRetrieval,
)
from supportiq.evidence_api import BODY_LIMIT, SEARCH, SearchBodyLimit, create_app
from supportiq.evidence_contracts import EvidenceError, EvidenceQuery, pinned_source_url
from supportiq.evidence_service import EvidenceService
from supportiq.evidence_ui import evidence_html
from supportiq.retrieval import SearchHit
from supportiq.schemas.corpus import SourceFile, SourceSpan


@pytest.fixture
def service():
    config = SelectedRetrieval.model_validate_json(Path(SELECTED_CONFIG).read_bytes())
    span = SourceSpan(
        source=SourceFile(path="docs/dns.mdx", commit="a" * 40, sha256="b" * 64),
        start_line=3,
        end_line=6,
    )
    chunk = ChunkRecord.model_construct(
        chunk_id="one",
        document_id="dns",
        canonical_url="https://developers.cloudflare.com/dns/",
        text="<script>alert(1)</script> Cloudflare DNS",
        estimated_tokens=12,
        inherited=InheritedMetadata.model_construct(title="<DNS>"),
        heading_path=(),
        source_map=(
            PinnedRange(prepared_range=TextRange(start=0, end=12), source=span),
        ),
        evidence=Mock(requires_additional_evidence=False),
        attribution="Cloudflare",
        license="CC BY 4.0",
    )
    retriever = Mock()
    retriever.search.return_value = (SearchHit(chunk, 2.0),)
    return EvidenceService(config, {"one": chunk}, retriever)


def client_for(service, *, deadline=5.0):
    @contextmanager
    def loader():
        yield service

    return TestClient(
        create_app(loader, deadline_seconds=deadline), base_url="http://127.0.0.1"
    )


def test_search_preserves_literal_and_returns_verified_escaped_evidence(
    service, caplog
):
    caplog.set_level(logging.INFO, logger="supportiq.evidence")
    query = "  شو يعني X-Request-ID on EXAMPLE.com?  "
    with client_for(service) as client:
        assert client.get("/health/live").json()["status"] == "live"
        assert (
            client.get("/health/ready").json()["release_id"]
            == service.selected.release_id
        )
        response = client.post(SEARCH, json={"query": query})
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
    service.retriever.search.assert_called_once_with(query, limit=20)
    assert query not in response.text and "EXAMPLE.com" not in caplog.text
    assert "alert" not in caplog.text
    item = service.search(query, "direct").evidence[0]
    assert (item.evidence_id, item.rank) == ("e1", 1)
    assert (
        "https://developers.cloudflare.com/dns/"
        == response.json()["evidence"][0]["canonical_url"]
    )
    assert pinned_source_url(item.source_spans[0]).endswith("/docs/dns.mdx#L3-L6")
    rendered = evidence_html(item)
    assert "&lt;script&gt;" in rendered and "<script>" not in rendered
    assert "&lt;DNS&gt;" in rendered and 'dir="auto"' in rendered


@pytest.mark.parametrize("restricted", [True, False])
def test_empty_and_restricted_evidence_have_the_same_safe_outcome(service, restricted):
    if restricted:
        service.scope["one"].evidence.requires_additional_evidence = True
    else:
        service.retriever.search.return_value = ()
    with client_for(service) as client:
        response = client.post(SEARCH, json={"query": "اختبار"})
    assert response.status_code == 200
    assert response.json()["status"] == "no_eligible_evidence"
    assert response.json()["evidence"] == []


@pytest.mark.parametrize(
    ("exception", "status", "code"),
    [
        (TimeoutError, 504, "deadline_exceeded"),
        (RetrievalExecutionError, 503, "retrieval_unavailable"),
        (ValueError, 500, "integrity_error"),
        (RuntimeError, 500, "internal_error"),
    ],
)
def test_operational_failures_are_sanitized(service, exception, status, code, caplog):
    caplog.set_level(logging.INFO, logger="supportiq.evidence")
    service.retriever.search.side_effect = exception("SECRET_PATH")
    with client_for(service) as client:
        result = client.post(SEARCH, json={"query": "secret query"})
    assert result.status_code == status
    assert result.json()["code"] == code
    assert "SECRET_PATH" not in caplog.text + result.text
    assert "secret query" not in caplog.text + result.text


@pytest.mark.parametrize(
    "url",
    [
        "http://developers.cloudflare.com/dns/",
        "https://developers.cloudflare.com.example.test/dns/",
        "https://secret@developers.cloudflare.com/dns/?private=value",
    ],
)
def test_dangerous_citation_fails_closed(service, url):
    chunk = service.scope["one"].model_copy(update={"canonical_url": url})
    service.scope["one"] = chunk
    service.retriever.search.return_value = (SearchHit(chunk, 2.0),)
    with client_for(service) as client:
        response = client.post(SEARCH, json={"query": "DNS"})
    assert response.status_code == 500
    assert response.json()["code"] == "integrity_error"
    assert url not in response.text


@pytest.mark.parametrize(
    "payload",
    [
        {"query": " "},
        {"query": 123},
        {"query": "x" * 2001},
        {"query": "test", "scope": "private"},
        {"query": "foo\x00bar"},
        {"query": "\ud800"},
    ],
)
def test_invalid_query_is_rejected_without_echo(service, payload):
    with client_for(service) as client:
        response = client.post(
            SEARCH,
            content=json.dumps(payload),
            headers={"Content-Type": "application/json"},
        )
    assert response.status_code == 422
    assert set(response.json()) == {"code", "request_id"}
    service.retriever.search.assert_not_called()


def test_body_limits_and_local_host(service):
    with client_for(service) as client:
        assert (
            client.post(
                SEARCH, content=b"{}", headers={"Content-Type": "text/plain"}
            ).status_code
            == 415
        )
        assert (
            client.post(
                SEARCH,
                content=b"invalid" * BODY_LIMIT,
                headers={"Content-Type": "application/json"},
            ).status_code
            == 413
        )
        assert (
            client.post(
                SEARCH, json={"query": "DNS"}, headers={"Host": "remote.test"}
            ).status_code
            == 400
        )
    service.retriever.search.assert_not_called()


def test_streamed_body_is_bounded_with_no_content_length():
    app = Mock()
    received = iter(
        [
            {"type": "http.request", "body": b"x" * BODY_LIMIT, "more_body": True},
            {"type": "http.request", "body": b"x", "more_body": False},
        ]
    )
    messages = []

    async def receive():
        return next(received)

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http",
        "method": "POST",
        "path": SEARCH,
        "headers": [(b"content-type", b"application/json")],
    }
    asyncio.run(SearchBodyLimit(app)(scope, receive, send))
    assert messages[0]["status"] == 413
    app.assert_not_called()


def test_startup_failure_keeps_health_available(caplog):
    @contextmanager
    def loader():
        raise ValueError("PRIVATE_PATH")
        yield

    with TestClient(create_app(loader), base_url="http://127.0.0.1") as client:
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503
        assert client.post(SEARCH, json={"query": "DNS"}).json()["code"] == "not_ready"
    assert "PRIVATE_PATH" not in caplog.text


def test_cleanup_failure_has_no_provider_details(service, caplog):
    @contextmanager
    def loader():
        yield service
        raise OSError("PRIVATE_PROVIDER_PATH")

    caplog.set_level(logging.INFO, logger="supportiq.evidence")
    with TestClient(create_app(loader), base_url="http://127.0.0.1") as client:
        assert client.get("/health/ready").status_code == 200
    assert "shutdown_cleanup_failed" in caplog.text
    assert "PRIVATE_PROVIDER_PATH" not in caplog.text


def test_timeout_keeps_worker_busy_and_closes_on_owner_thread(service):
    entered, release = Event(), Event()
    threads = []
    original = service.retriever.search.return_value

    def delayed(*_args, **_kwargs):
        threads.append(get_ident())
        entered.set()
        assert release.wait(3)
        return original

    @contextmanager
    def loader():
        threads.append(get_ident())
        try:
            yield service
        finally:
            threads.append(get_ident())

    service.retriever.search.side_effect = delayed
    with TestClient(
        create_app(loader, deadline_seconds=0.05), base_url="http://127.0.0.1"
    ) as client:
        try:
            response = client.post(SEARCH, json={"query": "DNS"})
            assert response.status_code == 504 and entered.is_set()
            assert client.get("/health/live").status_code == 200
            assert client.post(SEARCH, json={"query": "TLS"}).json()["code"] == "busy"
            service.retriever.search.assert_called_once()
        finally:
            release.set()
    assert len(threads) == 3 and len(set(threads)) == 1


def test_streamlit_renders_results_in_both_languages(service, monkeypatch):
    import supportiq.evidence_ui as ui

    result = service.search("DNS", "local")
    # AppTest runs a small wrapper so the module's thin client can be injected.
    monkeypatch.setattr(ui, "request_evidence", lambda _query: result)
    app = AppTest.from_string(
        "from supportiq.evidence_ui import render\nrender()"
    ).run()
    app.text_area[0].set_value("DNS")
    app.button[0].click().run()
    assert not app.exception
    assert any("Ranked evidence" in item.value for item in app.get("html"))
    app.radio[0].set_value("ar").run()
    assert any('dir="rtl"' in item.value for item in app.get("html"))
    assert any("&lt;script&gt;" in item.value for item in app.get("html"))


def test_streamlit_distinguishes_empty_from_outage(service, monkeypatch):
    import supportiq.evidence_ui as ui

    service.retriever.search.return_value = ()
    empty = service.search("DNS", "local")
    responses = iter((empty, EvidenceError(code="busy", request_id="local")))
    monkeypatch.setattr(ui, "request_evidence", lambda _query: next(responses))
    app = AppTest.from_string(
        "from supportiq.evidence_ui import render\nrender()"
    ).run()
    app.text_area[0].set_value("DNS")
    app.button[0].click().run()
    assert "No eligible evidence" in app.info[0].value
    app.button[0].click().run()
    assert "busy" in app.error[0].value


def test_query_contract_preserves_bidi_text():
    assert EvidenceQuery(query=" شو DNS؟ ").query == " شو DNS؟ "
    with pytest.raises(ValidationError):
        EvidenceQuery(query="")


@pytest.mark.parametrize("active", [None, SimpleNamespace(active="wrong-release")])
def test_loader_rejects_wrong_release_before_loading_native_resources(
    monkeypatch, active
):
    import supportiq.evidence_service as module

    load_native = Mock()
    monkeypatch.setattr(module, "read_active", lambda _path: active)
    monkeypatch.setattr(module, "open_pinned_live", load_native)
    with pytest.raises(ValueError, match="active release differs"):
        with module.open_evidence_service(Path.cwd()):
            pytest.fail("unverified service opened")
    load_native.assert_not_called()
