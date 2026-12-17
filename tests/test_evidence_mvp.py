import asyncio
import json
import logging
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from threading import Event, get_ident
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from streamlit.testing.v1 import AppTest

from supportiq.dashboard_api import OPERATIONS, SESSION, create_dashboard_app
from supportiq.dashboard_auth import OwnerSessions
from supportiq.dashboard_release import CohortReleaseGuard, DashboardUnavailable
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
from supportiq.evidence_api import (
    BODY_LIMIT,
    FEEDBACK,
    SEARCH,
    SearchBodyLimit,
    create_app,
)
from supportiq.evidence_contracts import (
    EvidenceError,
    EvidenceQuery,
    FeedbackGrant,
    FeedbackReceipt,
    FeedbackSubmission,
    pinned_source_url,
)
from supportiq.evidence_feedback import FeedbackWorker, SessionFeedback
from supportiq.evidence_service import (
    CANDIDATE_CONFIG,
    CANDIDATE_PROFILE,
    DEFAULT_EVIDENCE_PROFILE,
    EvidenceService,
    read_evidence_profile,
)
from supportiq.evidence_ui import evidence_html
from supportiq.persistence import (
    GrantPersistenceError,
    InvalidCapability,
    RecordConflict,
    UnknownEvidence,
)
from supportiq.retrieval import SearchHit
from supportiq.schemas.corpus import SourceFile, SourceSpan
from supportiq.telemetry import local_telemetry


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


def client_for(service, *, deadline=5.0, repository=None, writer=None):
    @contextmanager
    def loader():
        yield service

    return TestClient(
        create_app(
            loader,
            deadline_seconds=deadline,
            feedback_repository=repository,
            chat_writer=writer,
        ),
        base_url="http://127.0.0.1",
    )


def test_redacted_linkage(service):
    from uuid import uuid4

    from supportiq.evidence_api import EVENTS

    repo = Mock()
    service.profile_sha256 = "b" * 64
    handle = str(uuid4())
    body = dict(conversation=handle, kind="greeting", language="ar")
    with client_for(service, repository=repo, writer=repo.record_chat_event) as client:
        assert client.get("/health/ready").json()["conversation_monitoring"]
        for extra in [dict(kind="internal_error"), dict(text="private")]:
            response = client.post(EVENTS, json=body | extra)
            assert response.status_code == 422 and "private" not in response.text
        assert not repo.record_chat_event.called
        assert client.post(EVENTS, json=body).status_code == 204
        scope = repo.record_chat_event.call_args.args[0]
        assert str(scope) != handle
        request = dict(conversation=handle, query="private query")
        assert client.post(SEARCH, json=request).status_code == 200
        assert repo.issue_feedback_observation.call_args.args[0] == scope
        assert client.post(EVENTS, json=body | dict(kind="resolved")).status_code == 204
        assert repo.record_chat_event.call_args.args[:2] == (scope, "resolved")
        service.retriever.search.side_effect = ValueError
        assert client.post(SEARCH, json=request).status_code == 500
        assert repo.record_chat_event.call_args.args[:2] == (scope, "integrity_error")
        assert "private" not in repr(repo.mock_calls)
        repo.record_chat_event.side_effect = RuntimeError("private")
        assert client.post(EVENTS, json=body).status_code == 503


def test_stage41_profile_changes_only_the_budget():
    baseline, original = read_evidence_profile(Path.cwd(), "selected")
    candidate, expanded = read_evidence_profile(Path.cwd(), CANDIDATE_PROFILE)
    assert candidate == baseline
    assert (original, expanded, baseline.estimated_token_budget) == (2000, 3000, 2000)


def test_stage41_promoted_profile_matches_the_evaluation_receipts():
    baseline, budget = read_evidence_profile(Path.cwd(), DEFAULT_EVIDENCE_PROFILE)
    receipt = json.loads(
        Path("reports/mvp/evidence-budget-candidate/summary.json").read_bytes()
    )
    assert receipt["status"] == "promoted_default"
    assert (
        receipt["baseline_config_sha256"]
        == sha256(Path(SELECTED_CONFIG).read_bytes()).hexdigest()
    )
    assert (
        receipt["replay"]["candidate_sha256"]
        == sha256(Path(CANDIDATE_CONFIG).read_bytes()).hexdigest()
    )
    assert (
        receipt["replay"]["release_id"]
        == receipt["live"]["candidate"]["release_id"]
        == baseline.release_id
    )
    assert (
        receipt["live"]["candidate"]["profile"],
        receipt["live"]["candidate"]["budget"],
    ) == (
        DEFAULT_EVIDENCE_PROFILE,
        budget,
    )
    historical = json.loads(
        Path("reports/retrieval/cloudflare-dense/summary.json").read_bytes()
    )
    baseline.verify_pins(
        historical["evaluation"], historical["method_results"]["qwen3-0.6b"]
    )


@pytest.mark.parametrize(
    ("flags", "expected", "compute_mode"),
    [
        ([], CANDIDATE_PROFILE, "auto"),
        (["--profile", "selected"], "selected", "auto"),
        (["--compute-device", "cpu"], CANDIDATE_PROFILE, "cpu"),
        (["--compute-device", "cuda"], CANDIDATE_PROFILE, "cuda"),
    ],
)
def test_evidence_cli_uses_promoted_default_and_explicit_rollback(
    monkeypatch, flags, expected, compute_mode
):
    import uvicorn

    from supportiq import evidence_api

    app = Mock()
    server = Mock()
    monkeypatch.setattr(evidence_api, "create_app", app)
    monkeypatch.setattr(evidence_api, "os", SimpleNamespace(environ={}))
    monkeypatch.setattr(evidence_api, "LOG", Mock())
    monkeypatch.setattr(uvicorn, "run", server)
    monkeypatch.setattr(sys, "argv", ["supportiq.evidence_api", *flags])
    evidence_api.main()
    assert app.call_args.args[0].keywords == {
        "profile": expected,
        "compute_mode": compute_mode,
    }
    assert server.call_args.kwargs["host"] == "127.0.0.1"
    assert server.call_args.kwargs["timeout_graceful_shutdown"] == 5


@pytest.mark.parametrize(
    "change",
    [{"baseline_sha256": "a" * 64}, {"estimated_token_budget": 4000}, {"fusion_k": 61}],
)
def test_stage41_candidate_fails_closed_for_changed_pins(tmp_path, change):
    for config in (SELECTED_CONFIG, CANDIDATE_CONFIG):
        path = tmp_path / config
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(Path(config).read_bytes())
    candidate = tmp_path / CANDIDATE_CONFIG
    candidate.write_text(
        json.dumps(json.loads(candidate.read_bytes()) | change), encoding="utf-8"
    )
    with pytest.raises(ValueError):
        read_evidence_profile(tmp_path, CANDIDATE_PROFILE)
    assert read_evidence_profile(tmp_path, "selected")[1] == 2000


def test_stage41_rejects_an_unknown_profile():
    with pytest.raises(ValueError, match="unknown evidence profile"):
        read_evidence_profile(Path.cwd(), "unsupported")


def test_stage41_expands_pack_without_issuing_restricted_evidence(service):
    template = service.scope["one"]
    chunks = (
        template.model_copy(update={"estimated_tokens": 1200}),
        template.model_copy(
            update={
                "chunk_id": "restricted",
                "estimated_tokens": 850,
                "evidence": Mock(requires_additional_evidence=True),
            }
        ),
        template.model_copy(update={"chunk_id": "three", "estimated_tokens": 400}),
        template.model_copy(update={"chunk_id": "four", "estimated_tokens": 550}),
    )
    scope = {chunk.chunk_id: chunk for chunk in chunks}
    service.retriever.search.return_value = tuple(
        SearchHit(chunk, 4 - index) for index, chunk in enumerate(chunks)
    )
    baseline = EvidenceService(service.selected, scope, service.retriever)
    candidate = EvidenceService(
        service.selected, scope, service.retriever, evidence_budget=3000
    )
    with client_for(baseline) as client:
        old = client.post(SEARCH, json={"query": "Cloudflare DNS"}).json()["evidence"]
    with client_for(candidate) as client:
        new = client.post(SEARCH, json={"query": "Cloudflare DNS"}).json()["evidence"]
    assert [(i["evidence_id"], i["rank"], i["chunk_id"]) for i in old] == [
        ("e1", 1, "one"),
        ("e2", 3, "three"),
    ]
    assert [(i["evidence_id"], i["rank"], i["chunk_id"]) for i in new] == [
        ("e1", 1, "one"),
        ("e3", 3, "three"),
        ("e4", 4, "four"),
    ]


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


def test_malformed_length_and_disconnected_feedback_do_not_enter_handler(service):
    repository = Mock()
    with client_for(service, repository=repository) as client:
        rejected = client.post(
            FEEDBACK,
            json={"capability": "a" * 43, "code": "useful"},
            headers={"Content-Length": "not-a-length"},
        )
        assert rejected.status_code == 422
        assert rejected.json()["code"] == "invalid_request"
        assert rejected.headers["cache-control"] == "no-store"
        repository.submit_capability_feedback.assert_not_called()

    handler = Mock()
    scope = {
        "type": "http",
        "method": "POST",
        "path": FEEDBACK,
        "headers": [(b"content-type", b"application/json")],
    }
    chunks = iter(
        [
            {"type": "http.request", "body": b'{"capability":', "more_body": True},
            {"type": "http.disconnect"},
        ]
    )

    async def receive():
        return next(chunks)

    send = Mock()
    asyncio.run(SearchBodyLimit(handler)(scope, receive, send))
    handler.assert_not_called()
    send.assert_not_called()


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


def test_context_and_temporary_feedback(service):
    service.profile_sha256 = "b" * 64
    repo = SessionFeedback()
    with client_for(service, repository=repo) as client:
        for prior in (" ", "x" * 1999, "\x00"):
            bad = client.post(
                SEARCH, json={"previous_question": prior, "query": "why?"}
            )
            assert bad.status_code == 422 and "why?" not in bad.text
        service.retriever.search.assert_not_called()
        result = client.post(SEARCH, json={"query": "ليش؟", "previous_question": "DNS"})
        service.retriever.search.assert_called_once_with("DNS\nليش؟", limit=20)
        grant = result.json()["feedback"]
        assert grant["temporary"] is True
        body = {"capability": grant["capability"], "code": "useful", "citation": "one"}
        assert (
            client.post(FEEDBACK, json=body | {"citation": "other"}).status_code == 422
        )
        for _ in range(2):
            assert client.post(FEEDBACK, json=body).status_code == 200
        assert client.post(FEEDBACK, json=body | {"citation": None}).status_code == 409
        assert (
            client.post(FEEDBACK, json=body | {"capability": "x" * 43}).status_code
            == 403
        )
        assert grant["capability"] not in repr(vars(repo))
        assert "ليش" not in repr(vars(repo))


def test_feedback_requires_a_committed_observation_and_submits_only_hashes(
    service, caplog
):
    caplog.set_level(logging.INFO, logger="supportiq.evidence")
    repo = Mock()
    service.profile_sha256 = "b" * 64
    query = "شو DNS synthetic-email@example.invalid؟"
    with client_for(service, repository=repo) as client:
        search = client.post(SEARCH, json={"query": query})
        grant = search.json()["feedback"]
        capability = grant["capability"]
        digest = sha256(capability.encode()).hexdigest()
        scope, observation, stored_digest, expiry = (
            repo.issue_feedback_observation.call_args.args
        )
        assert (stored_digest, observation.citations, observation.language) == (
            digest,
            ("one",),
            "mixed",
        )
        assert observation.profile_sha256 == service.profile_sha256
        assert observation.observation_id != scope
        assert expiry > datetime.now(UTC)
        assert query not in repr(observation) and capability not in repr(
            repo.mock_calls
        )
        assert search.headers["cache-control"] == "no-store"
        body = {"capability": capability, "code": "useful", "citation": "one"}
        for _ in range(2):
            response = client.post(FEEDBACK, json=body)
            assert response.json() == {"status": "saved"}
            assert response.headers["cache-control"] == "no-store"
        assert repo.submit_capability_feedback.call_count == 2
        repo.submit_capability_feedback.assert_called_with(digest, "useful", "one")
        assert (
            client.post(FEEDBACK, json={**body, "scope": str(scope)}).status_code == 422
        )
        assert client.post(FEEDBACK, json={**body, "comment": query}).status_code == 422
        assert (
            client.post(FEEDBACK, json={**body, "code": "fake-code"}).status_code == 422
        )
        assert (
            client.post(FEEDBACK, json={**body, "capability": "malformed"}).status_code
            == 422
        )
        assert (
            client.post(FEEDBACK, json={**body, "comment": "x" * 3000}).status_code
            == 413
        )
        assert client.post(FEEDBACK, data={"capability": capability}).status_code == 415
        assert repo.submit_capability_feedback.call_count == 2
    for private in (query, capability, digest, str(scope)):
        assert private not in caplog.text


def test_reported_missing_detail_does_not_mark_search_as_no_evidence(service):
    repo = Mock()
    service.profile_sha256 = "b" * 64
    with client_for(service, repository=repo) as client:
        search = client.post(SEARCH, json={"query": "DNS"}).json()
        observation = repo.issue_feedback_observation.call_args.args[1]
        assert search["status"] == "evidence_found"
        assert observation.unanswered_reason is None
        assert observation.citations == ("one",)
        response = client.post(
            FEEDBACK,
            json={
                "capability": search["feedback"]["capability"],
                "code": "missing_detail",
                "citation": "one",
            },
        )
        assert response.json() == {"status": "saved"}
        assert repo.submit_capability_feedback.call_args.args[1:] == (
            "missing_detail",
            "one",
        )

        service.retriever.search.return_value = ()
        search = client.post(SEARCH, json={"query": "DNS"}).json()
        observation = repo.issue_feedback_observation.call_args.args[1]
        assert search["status"] == "no_eligible_evidence"
        assert observation.unanswered_reason == "no_eligible_evidence"
        assert observation.citations == ()
        assert repo.submit_capability_feedback.call_count == 1


@pytest.mark.parametrize(
    "outcome",
    [
        "connection_failure",
        "pool_timeout",
        "lock_unavailable",
        "statement_cancelled",
        "transaction_failure",
        "commit_unconfirmed",
        "unknown",
        "disabled",
        "issued",
    ],
)
def test_grant_diagnostics_preserve_evidence_and_hide_payload(
    service, tmp_path, monkeypatch, outcome
):
    service.profile_sha256 = "b" * 64
    monkeypatch.setenv("SUPPORTIQ_TELEMETRY_DIR", str(tmp_path))
    repo = None if outcome == "disabled" else Mock()
    if outcome == "unknown":
        repo.issue_feedback_observation.side_effect = OSError("private-provider-data")
    elif outcome not in {"issued", "disabled"}:
        repo.issue_feedback_observation.side_effect = GrantPersistenceError(outcome)
    query = "private-query DNS"
    with local_telemetry("evidence"), client_for(service, repository=repo) as client:
        response = client.post(SEARCH, json={"query": query})
        assert response.status_code == 200
        result = response.json()
        assert result["evidence"][0]["chunk_id"] == "one"
        assert ("feedback" in result) == (outcome == "issued")
        assert client.post(SEARCH, json={}).status_code == 422
        assert client.get("/private-probe?key=private-query").status_code == 404
    logs = (tmp_path / "evidence.jsonl").read_text()
    records = [json.loads(line) for line in logs.splitlines()]
    assert any(
        row.get("event") == "grant_response"
        and row["outcome"] == outcome
        and row["request_id"] == result["request_id"]
        and row["browser_receipt"] == "unobserved"
        for row in records
    )
    assert any(row.get("outcome") == "search_failed" for row in records)
    for secret in (
        "private-",
        "chunk_id",
        "evidence_found",
        "alert(1)",
        "cloudflare.com",
    ):
        assert secret not in logs
    if grant := result.get("feedback"):
        assert grant["capability"] not in logs


def test_grant_timeout_reports_late_commit_saturation_and_recovery(
    service, tmp_path, monkeypatch
):
    from supportiq import evidence_api

    service.profile_sha256 = "b" * 64
    monkeypatch.setenv("SUPPORTIQ_TELEMETRY_DIR", str(tmp_path))
    monkeypatch.setattr(evidence_api, "OBSERVATION_DEADLINE", 0.02)
    entered, release, committed = Event(), Event(), Event()

    def write(*_args):
        entered.set()
        assert release.wait(4)
        committed.set()

    repo = Mock()
    repo.issue_feedback_observation.side_effect = write
    with local_telemetry("evidence"), client_for(service, repository=repo) as client:
        try:
            first = client.post(SEARCH, json={"query": "DNS"}).json()
            assert entered.is_set()
            second = client.post(SEARCH, json={"query": "DNS"}).json()
            assert "feedback" not in first and "feedback" not in second
            assert repo.issue_feedback_observation.call_count == 1
        finally:
            release.set()
        assert committed.wait(2)
        monkeypatch.setattr(evidence_api, "OBSERVATION_DEADLINE", 0.35)
        # The completion callback and the next request share the same event loop.
        assert client.get("/health/live").status_code == 200
        assert "feedback" in client.post(SEARCH, json={"query": "DNS"}).json()
    records = [
        json.loads(line)
        for line in (tmp_path / "evidence.jsonl").read_text().splitlines()
    ]
    first_events = {
        (row["event"], row["outcome"])
        for row in records
        if row.get("request_id") == first["request_id"]
    }
    assert {
        ("grant_response", "deadline"),
        ("grant_worker", "committed"),
    } <= first_events
    assert any(
        row.get("request_id") == second["request_id"] and row["outcome"] == "busy"
        for row in records
    )


def test_unavailable_telemetry_directory_does_not_change_grant_or_feedback(
    service, tmp_path, monkeypatch
):
    service.profile_sha256 = "b" * 64
    inaccessible = tmp_path / "not-a-directory"
    inaccessible.touch()
    monkeypatch.setenv("SUPPORTIQ_TELEMETRY_DIR", str(inaccessible))
    repo = Mock()
    with local_telemetry("evidence"), client_for(service, repository=repo) as client:
        result = client.post(SEARCH, json={"query": "DNS"})
        assert result.status_code == 200
        capability = result.json()["feedback"]["capability"]
        receipt = client.post(
            FEEDBACK, json={"capability": capability, "code": "useful"}
        )
        assert receipt.json() == {"status": "saved"}
        repo.submit_capability_feedback.assert_called_once()


def test_cancelled_feedback_worker_never_emits_commit(monkeypatch):
    from supportiq import evidence_feedback

    diagnostic = Mock()
    monkeypatch.setattr(evidence_feedback, "emit", diagnostic)

    async def cancelled_work():
        loop = asyncio.get_running_loop()
        pending = loop.create_future()
        pending.cancel()
        monkeypatch.setattr(loop, "run_in_executor", Mock(return_value=pending))
        worker = FeedbackWorker(Mock(), Mock())
        with pytest.raises(asyncio.CancelledError):
            await worker.run(Mock(), deadline=1, request_id="a" * 32)

    asyncio.run(cancelled_work())
    assert [call.args for call in diagnostic.call_args_list] == [
        ("worker", "admitted"),
        ("feedback_worker", "cancelled"),
    ]
    assert diagnostic.call_args.kwargs["request_id"] == "a" * 32


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (InvalidCapability, 403, "invalid_feedback_capability"),
        (UnknownEvidence, 422, "feedback_citation_unavailable"),
        (RecordConflict, 409, "feedback_conflict"),
        (RuntimeError, 503, "feedback_unavailable"),
        (TimeoutError, 503, "feedback_unavailable"),
    ],
)
def test_feedback_failures_are_typed_and_sanitized(
    service, caplog, error, status, code
):
    secret = "synthetic database exception detail"
    repo = Mock()
    repo.submit_capability_feedback.side_effect = error(secret)
    with client_for(service, repository=repo) as client:
        response = client.post(
            FEEDBACK, json={"capability": "a" * 43, "code": "useful"}
        )
        assert (response.status_code, response.json()["code"]) == (status, code)
        assert secret not in response.text
    assert secret not in caplog.text


def test_feedback_opt_out_observation_outage_and_recovery(service):
    with client_for(service) as client:
        assert "feedback" not in client.post(SEARCH, json={"query": "DNS"}).json()
        response = client.post(
            FEEDBACK, json={"capability": "a" * 43, "code": "useful"}
        )
        assert response.status_code == 503
    service.profile_sha256 = "b" * 64
    service.retriever.search.return_value = ()
    repo = Mock()
    repo.issue_feedback_observation.side_effect = [OSError("connection refused"), None]
    with client_for(service, repository=repo) as client:
        for expected_grant in (False, True):
            result = client.post(SEARCH, json={"query": "سؤال؟"})
            assert result.status_code == 200
            assert result.json()["status"] == "no_eligible_evidence"
            assert ("feedback" in result.json()) is expected_grant
            observation = repo.issue_feedback_observation.call_args.args[1]
            assert observation.unanswered_reason == "no_eligible_evidence"
            assert observation.language == "ar"


def test_dashboard_outage_does_not_block_evidence_search_without_postgres(
    service, tmp_path
):
    root = Path.cwd()
    selected, budget = read_evidence_profile(root, DEFAULT_EVIDENCE_PROFILE)
    evidence = EvidenceService(
        selected, service.scope, service.retriever, evidence_budget=budget
    )
    now = datetime(2026, 12, 9, 12, tzinfo=UTC)
    secret = "siq-owner." + "a" * 43
    guard = CohortReleaseGuard(
        tmp_path / "release.sqlite", tmp_path / "witness", b"z" * 32, uuid4()
    )
    guard.initialize(now - timedelta(days=14))
    started, release = Event(), Event()

    def database_outage(_cohort):
        started.set()
        if not release.wait(5):
            pytest.fail("the dashboard snapshot was not released")
        raise DashboardUnavailable

    dashboard = create_dashboard_app(
        root,
        OwnerSessions(sha256(secret.encode()).digest()),
        guard=guard,
        snapshot=database_outage,
        now=lambda: now,
    )
    with (
        TestClient(dashboard, base_url="http://127.0.0.1") as owner,
        client_for(evidence) as search,
        ThreadPoolExecutor(max_workers=1) as requests,
    ):
        login = owner.post(SESSION, json={"secret": secret})
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['token']}"}
        pending = requests.submit(owner.get, OPERATIONS, headers=headers)
        try:
            assert started.wait(2)
            assert not pending.done()
            result = search.post(SEARCH, json={"query": "Cloudflare DNS"})
            assert result.status_code == 200
            body = result.json()
            assert body["status"] == "evidence_found"
            assert (
                body["evidence"][0]["canonical_url"]
                == "https://developers.cloudflare.com/dns/"
            )
            assert "feedback" not in body
            service.retriever.search.assert_called_once()
        finally:
            release.set()
        operation = pending.result(timeout=5)
        assert operation.status_code == 200
        assert operation.json()["state"] == "unavailable"
        assert "value" not in operation.json()


def test_timed_out_feedback_owns_worker_until_it_stops(service, monkeypatch):
    import supportiq.evidence_api as api

    monkeypatch.setattr(api, "FEEDBACK_DEADLINE", 0.015)
    repo = Mock()
    entered, release, completed = Event(), Event(), Event()
    accepted = {}

    def slow_commit(digest, code, citation):
        entered.set()
        assert release.wait(5)
        accepted.setdefault(digest, (code, citation))
        completed.set()

    repo.submit_capability_feedback.side_effect = slow_commit
    service.profile_sha256 = "b" * 64
    payload = {"capability": "a" * 43, "code": "useful"}
    with client_for(service, repository=repo) as client:
        try:
            first = client.post(FEEDBACK, json=payload)
            assert entered.is_set() and first.status_code == 503
            search = client.post(SEARCH, json={"query": "DNS"})
            assert search.status_code == 200 and "feedback" not in search.json()
            assert client.post(FEEDBACK, json=payload).status_code == 503
            repo.issue_feedback_observation.assert_not_called()
            assert repo.submit_capability_feedback.call_count == 1
        finally:
            release.set()
        assert completed.wait(2)
        assert client.get("/health/ready").status_code == 200
        monkeypatch.setattr(api, "FEEDBACK_DEADLINE", 0.75)
        assert client.post(FEEDBACK, json=payload).json() == {"status": "saved"}
        assert len(accepted) == 1


def test_streamlit_feedback_is_bilingual_and_reports_only_acknowledged_writes(
    service, monkeypatch
):
    import supportiq.evidence_ui as ui

    result = service.search("DNS", "local")
    grant = FeedbackGrant(
        capability="a" * 43, expires_at=datetime.now(UTC) + timedelta(minutes=2)
    )
    replies = iter([result, result.model_copy(update={"feedback": grant})])
    monkeypatch.setattr(ui, "request_evidence", lambda _query: next(replies))
    submit = Mock(side_effect=[None, FeedbackReceipt(status="saved")])
    monkeypatch.setattr(ui, "request_feedback", submit)
    app = AppTest.from_string(
        "from supportiq.evidence_ui import render\nrender()", default_timeout=10
    ).run()
    app.text_area[0].set_value("DNS")
    app.button[0].click().run()
    assert len(app.button) == 1 and not app.selectbox
    app.button[0].click().run()
    assert app.button[1].label == "Send feedback"
    app.radio[0].set_value("ar").run()
    assert app.button[1].label == "إرسال التقييم"
    assert len(app.text_area) == 1
    app.button[1].click().run()
    assert app.warning[0].value == "اختر تقييمًا لإرساله."
    submit.assert_not_called()
    app.selectbox[0].select("citation_issue")
    app.selectbox[1].select("one")
    app.button[1].click().run()
    assert not app.success and app.warning
    app.button[1].click().run()
    assert app.success[0].value == "تم حفظ التقييم."
    assert submit.call_args.args[0].citation == "one"
    assert submit.call_args.args[0].capability == grant.capability


def test_search_delivers_evidence_if_observation_exceeds_deadline(service, monkeypatch):
    import supportiq.evidence_api as api

    monkeypatch.setattr(api, "OBSERVATION_DEADLINE", 0.02)
    service.profile_sha256 = "d" * 64
    repo = Mock()
    completion = Event()
    repo.issue_feedback_observation.side_effect = lambda *_: completion.wait(4)
    with client_for(service, repository=repo) as client:
        try:
            reply = client.post(SEARCH, json={"query": "522"})
            assert reply.status_code == 200
            assert "feedback" not in reply.json()
            assert reply.json()["evidence"][0]["chunk_id"] == "one"
            assert repo.issue_feedback_observation.call_args.args[1].language == "und"
        finally:
            completion.set()


def test_feedback_http_transport_never_treats_bad_acknowledgment_as_saved(monkeypatch):
    import supportiq.evidence_ui as ui

    class Response:
        def __init__(self, status, data):
            self.status = status
            self.data = data

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self, limit):
            return self.data[:limit]

    wire = Mock()
    wire.getresponse.side_effect = [
        Response(200, b'{"status":"saved"}'),
        Response(200, b'{"status":"uncertain"}'),
        Response(503, b'{"code":"feedback_unavailable","request_id":"synthetic"}'),
        Response(200, b" " * (ui.MAX_RESPONSE_BYTES + 1)),
        OSError,
    ]
    monkeypatch.setattr(ui, "HTTPConnection", lambda *_args, **_kwargs: wire)
    body = FeedbackSubmission(capability="b" * 43, code="useful")
    assert isinstance(ui.request_feedback(body), FeedbackReceipt)
    assert ui.request_feedback(body) is None
    assert ui.request_feedback(body).code == "feedback_unavailable"
    assert ui.request_feedback(body) is None
    assert ui.request_feedback(body) is None
    assert wire.close.call_count == 5
    assert wire.request.call_args.args[:2] == ("POST", FEEDBACK)
    assert wire.request.call_args.args[2] == body.model_dump_json().encode()
