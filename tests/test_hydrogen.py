"""Offline tests for the opt-in Gemini runner."""

import asyncio
import json
import sys
from pathlib import Path

import httpx2 as http
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_hydrogen as h  # noqa: E402


def reply():
    return {
        "model": h.MODEL,
        "status": "completed",
        "steps": [
            {"type": "thought"},
            {
                "type": "model_output",
                "content": [{"type": "text", "text": '{"claims":[]}'}],
            },
        ],
        "usage": {
            "total_input_tokens": 10,
            "total_output_tokens": 7,
            "total_thought_tokens": 3,
            "total_tokens": 20,
        },
    }


def test_contract():
    data = {"query": "<|test|>", "evidence": []}
    cases = [({"gold": "excluded"}, data, {})] * 16
    bodies, digest = h.freeze(cases)
    assert h.freeze(cases)[1] == digest
    assert len(bodies) == 16 and "excluded" not in json.dumps(bodies)
    body = bodies[0]
    assert json.loads(body["input"]) == data
    assert not body["store"] and not body["stream"] and "tools" not in body
    assert body["response_format"]["schema"] == h.DRAFT_ADAPTER.json_schema()
    with pytest.raises(h.StudyStop):
        h.freeze(cases * 2)
    row = {"metrics": {}}
    h.decode(reply(), row, {}, "release")
    assert row["metrics"]["total_tokens"] == 20
    assert row["draft"] == {"claims": []}


@pytest.mark.parametrize(
    "change",
    [
        {"model": "wrong"},
        {"status": "incomplete"},
        {"steps": [{"type": "function_call"}]},
        {"usage": reply()["usage"] | {"total_input_tokens": True}},
        {"usage": reply()["usage"] | {"total_thought_tokens": 2049}},
    ],
)
def test_refuse(change):
    with pytest.raises(h.StudyStop):
        h.decode(reply() | change, {"metrics": {}}, {}, "release")


def test_unissued():
    response = reply()
    response["steps"][-1]["content"][0]["text"] = (
        '{"claims":[{"text":"Test","references":["unknown"]}]}'
    )
    with pytest.raises(h.StudyStop, match="evidence_or_question_rejection"):
        h.decode(response, {"metrics": {}}, {}, "release")


@pytest.mark.parametrize(
    ("code", "reason"),
    [
        (429, "quota_exhausted"),
        (302, "http_302"),
        (200, "oversized_response"),
        (0, "cancelled"),
    ],
)
def test_stop(tmp_path, monkeypatch, code, reason):
    monkeypatch.setattr(h, "OUT", tmp_path / "test")
    calls = []

    async def respond(request):
        calls.append(request)
        if not code:
            raise asyncio.CancelledError
        return http.Response(code, content=b"x" * (h.MAX_BODY + 1))

    async def run():
        cases = [
            ({"id": "sample", "language": "en", "type": "multi_document"}, {}, {})
        ] * 16
        bodies, digest = h.freeze(cases)
        async with http.AsyncClient(transport=http.MockTransport(respond)) as client:
            with pytest.raises(h.StudyStop, match="daily_quota"):
                await h.run(client, cases, bodies, "release", digest, 15)
            assert not calls
            with pytest.raises(h.StudyStop, match=reason):
                await h.run(client, cases, bodies, "release", digest, 20)
            with pytest.raises(FileExistsError):
                await h.run(client, cases, bodies, "release", digest, 20)

    asyncio.run(run())
    assert len(calls) == 1 and str(calls[0].url) == h.URL
    assert reason in (h.OUT / "attempts.jsonl").read_text()
    assert not (h.OUT / "drafts.jsonl").exists()


def test_paced_batch(tmp_path, monkeypatch):
    monkeypatch.setattr(h, "OUT", tmp_path / "batch")
    waits = []

    async def wait(seconds):
        waits.append(seconds)

    async def respond(request):
        assert request.method == "POST" and str(request.url) == h.URL
        assert json.loads(request.content)["model"] == h.MODEL
        return http.Response(200, json=reply())

    async def batch():
        cases = [
            ({"id": str(i), "language": "en", "type": "multi_document"}, {}, {})
            for i in range(16)
        ]
        bodies, digest = h.freeze(cases)
        async with http.AsyncClient(transport=http.MockTransport(respond)) as client:
            await h.run(client, cases, bodies, "release", digest, 16)

    monkeypatch.setattr(h.asyncio, "sleep", wait)
    asyncio.run(batch())
    assert waits == [13] * 15
    rows = (h.OUT / "drafts.jsonl").read_text().splitlines()
    assert len(rows) == 16
    assert all(json.loads(row)["status"] == "valid" for row in rows)
