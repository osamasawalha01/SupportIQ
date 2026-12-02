import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from supportiq.data import generator_context_audit as audit
from supportiq.retrieval import SearchHit


@pytest.mark.parametrize(
    ("status", "body", "error", "message"),
    [
        (503, b"", RuntimeError, "HTTP 503"),
        (200, b"not JSON", ValueError, "invalid JSON"),
        (200, b"[]", ValueError, "expected a JSON object"),
    ],
)
def test_loopback_http_rejects_invalid_responses_and_closes(
    monkeypatch, status, body, error, message
):
    connect = Mock()
    response = connect.return_value.getresponse.return_value
    response.status = status
    response.read.return_value = body
    monkeypatch.setattr(audit, "HTTPConnection", connect)
    with pytest.raises(error, match=message):
        audit.local_ollama("/api/tags")
    connect.assert_called_once_with("127.0.0.1", 11434, timeout=90)
    connect.return_value.request.assert_called_once_with("GET", "/api/tags")
    connect.return_value.close.assert_called_once()


def test_loopback_http_posts_json_only(monkeypatch):
    connect = Mock()
    response = connect.return_value.getresponse.return_value
    response.status = 200
    response.read.return_value = b'{"prompt_eval_count":42}'
    monkeypatch.setattr(audit, "HTTPConnection", connect)
    assert audit.local_ollama("/api/chat", {"example": True}) == {
        "prompt_eval_count": 42
    }
    method, path, body, headers = connect.return_value.request.call_args.args
    assert (method, path) == ("POST", "/api/chat")
    assert json.loads(body) == {"example": True}
    assert headers == {"Content-Type": "application/json"}
    connect.return_value.close.assert_called_once()


def test_prompt_sample_uses_packed_citations_and_deterministic_length_strata(
    monkeypatch,
):
    chunk = SimpleNamespace(
        chunk_id="abc",
        canonical_url="https://example.test",
        text="Frozen text",
        estimated_tokens=10,
    )
    partition = SimpleNamespace(
        scenarios=[
            SimpleNamespace(
                variants=Mock(model_dump=Mock(return_value={"en": "x" * length}))
            )
            for length in (5, 1, 7, 2, 3)
        ]
    )
    inputs = SimpleNamespace(
        partition=partition,
        scope={"abc": chunk},
        config=SimpleNamespace(candidate_limit=20, context_budget=2000),
        rrf=SimpleNamespace(k=60),
    )
    monkeypatch.setattr(audit, "load_rankings", lambda *_: inputs)
    monkeypatch.setattr(audit, "saved_depth20", lambda *_: [None] * 5)
    monkeypatch.setattr(audit, "pools", lambda *_, **_kw: (SearchHit(chunk, 0.5),))
    sample = audit.draft_prompts(Path("."))
    assert [row[1]["content"].splitlines()[1] for row in sample["en"]] == [
        "xxx",
        "xxxxx",
        "xxxxxxx",
    ]
    assert all(
        row[1]["content"].endswith("[abc] https://example.test\nFrozen text")
        for row in sample["en"]
    )


@pytest.fixture
def ollama(monkeypatch):
    prompts = [
        [{"role": "user", "content": "one"}],
        [{"role": "user", "content": "two"}],
    ]
    monkeypatch.setattr(audit, "draft_prompts", lambda _root: {"en": prompts})
    profile = SimpleNamespace(
        tags=[{"name": audit.MODEL, "digest": "fixture-model"}],
        current=None,
        counts={8192: [3583, 4000], 4096: [3583, 3900]},
        reported_context=None,
        resident=True,
        size_vram=12,
    )

    def response(path, payload=None):
        if path == "/api/tags":
            return {"models": profile.tags}
        if path == "/api/ps":
            return {
                "models": []
                if profile.current is None or not profile.resident
                else [
                    {
                        "name": audit.MODEL,
                        "context_length": profile.reported_context or profile.current,
                        "size_vram": profile.size_vram,
                        "size": 24,
                    }
                ]
            }
        if path == "/api/chat":
            assert payload["options"]["num_predict"] == 1 and payload["think"] is False
            profile.current = payload["options"]["num_ctx"]
            count = profile.counts[profile.current][prompts.index(payload["messages"])]
            if isinstance(count, Exception):
                raise count
            return {"prompt_eval_count": count}
        assert path == "/api/generate" and payload == {
            "model": audit.MODEL,
            "keep_alive": 0,
        }
        profile.current = None
        return {}

    client = Mock(side_effect=response)
    monkeypatch.setattr(audit, "local_ollama", client)
    return profile, client


def test_context_reports_reserve_overflow_and_truncation_signal(ollama):
    profile, client = ollama
    measured = audit.measure_context(Path("."))
    assert measured["development_draft_prompts"] == 2
    assert measured["response_reserve_overflows"] == 1
    assert measured["reference_vs_target_count_mismatches"] == 1
    assert measured["digest"] == "fixture-model"
    assert measured["probes"][8192]["summary"]["max"] == 4000
    assert [call.args[0] for call in client.call_args_list].count("/api/generate") == 2
    assert profile.current is None


@pytest.mark.parametrize(
    ("update", "error", "match"),
    [
        ({"tags": []}, ValueError, "install"),
        ({"tags": [{"name": audit.MODEL}]}, ValueError, "model digest"),
        ({"tags": "malformed"}, ValueError, "inventory"),
        ({"tags": [None]}, ValueError, "inventory"),
        ({"current": 4096}, RuntimeError, "idle"),
    ],
)
def test_invalid_inventory_or_active_session_stops_without_unloading(
    ollama, update, error, match
):
    profile, client = ollama
    vars(profile).update(update)
    with pytest.raises(error, match=match):
        audit.measure_context(Path("."))
    assert all(
        call.args[0] not in ("/api/chat", "/api/generate")
        for call in client.call_args_list
    )


@pytest.mark.parametrize("count", [None, True, -1, 8193])
def test_invalid_chat_counts_fail_and_unload(ollama, count):
    profile, client = ollama
    profile.counts[8192][0] = count
    with pytest.raises(ValueError, match="token count"):
        audit.measure_context(Path("."))
    assert client.call_args.args[0] == "/api/generate"
    assert profile.current is None


@pytest.mark.parametrize(
    ("update", "match"),
    [
        ({"reported_context": 4096}, "requested audit context"),
        ({"resident": False}, "requested audit context"),
        ({"size_vram": "unknown"}, "memory stats"),
    ],
)
def test_context_readback_validates_allocation_and_memory(ollama, update, match):
    profile, _ = ollama
    vars(profile).update(update)
    with pytest.raises(ValueError, match=match):
        audit.measure_context(Path("."))
    assert profile.current is None


def test_transport_failure_remains_visible_if_cleanup_fails(ollama):
    profile, client = ollama
    profile.counts[8192][0] = TimeoutError("chat timed out")
    original = client.side_effect

    def response(path, payload=None):
        if path == "/api/generate":
            raise ConnectionResetError("unload failed")
        return original(path, payload)

    client.side_effect = response
    with pytest.raises(TimeoutError, match="chat timed out"):
        audit.measure_context(Path("."))
    assert client.call_args.args[0] == "/api/generate"


def test_audit_cli_rejects_unsafe_name_and_preserves_existing_output(
    monkeypatch, tmp_path
):
    monkeypatch.chdir(tmp_path)
    measure = Mock(return_value={"audit": "complete"})
    monkeypatch.setattr(audit, "measure_context", measure)
    monkeypatch.setattr(sys, "argv", ["audit", "--name", "../bad.json"])
    with pytest.raises(SystemExit):
        audit.main()
    measure.assert_not_called()
    output_dir = tmp_path / "data/processed/retrieval"
    output_dir.mkdir(parents=True)
    monkeypatch.setattr(sys, "argv", ["audit", "--name", "report.json"])
    audit.main()
    report = output_dir / "report.json"
    assert json.loads(report.read_bytes()) == {"audit": "complete"}
    measure.return_value = {"audit": "replacement"}
    with pytest.raises(FileExistsError):
        audit.main()
    assert json.loads(report.read_bytes()) == {"audit": "complete"}
