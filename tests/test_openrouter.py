"""No external traffic or real credentials."""

import asyncio
import json
import sys
from hashlib import sha256
from pathlib import Path

import httpx2 as http
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import run_openrouter as r  # noqa: E402


def endpoint():
    return {
        "id": r.MODEL,
        "endpoints": [
            {
                "model_id": r.MODEL,
                "provider_name": r.PROVIDER,
                "tag": r.TAG,
                "pricing": {"prompt": "0", "completion": "0"},
                "status": 0,
                "context_length": 262144,
                "max_completion_tokens": 32768,
                "supported_parameters": list(r.PARAMS),
            }
        ],
    }


def answer():
    return {
        "model": r.MODEL,
        "provider": r.PROVIDER,
        "usage": {
            "prompt_tokens": 15,
            "completion_tokens": 6,
            "total_tokens": 21,
            "cost": 0,
        },
        "choices": [{"finish_reason": "stop", "message": {"content": '{"claims":[]}'}}],
    }


@pytest.mark.parametrize(
    "change",
    [
        {"status": 1},
        {"pricing": {"prompt": "0", "completion": "0.01"}},
        {"supported_parameters": ["max_tokens"]},
        {"provider_name": "other"},
    ],
)
def test_bad_route(change):
    data = endpoint()
    data["endpoints"][0].update(change)
    with pytest.raises(r.StudyStop):
        r.check_route(data, 9000)


@pytest.mark.parametrize(
    "change",
    [
        {"model": "other"},
        {"provider": "other"},
        {"usage": {"cost": 1}},
        {"error": {"code": 503}},
    ],
)
def test_fail_closed(change):
    with pytest.raises(r.StudyStop):
        r.decode(answer() | change, {"metrics": {}}, {}, "release")


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("{}", "schema_failure"),
        (
            '{"claims":[{"text":"Example","references":["unissued"]}]}',
            "evidence_or_question_rejection",
        ),
    ],
)
def test_contract(value, reason):
    reply = answer()
    reply["choices"][0]["message"]["content"] = value
    row = {"metrics": {}}
    r.decode(reply, row, {}, "release")
    assert row["status"] == reason and "draft" not in row


@pytest.mark.parametrize(
    ("left", "status", "count"),
    [(15, 200, 0), (16, 503, 1), (16, 429, 1), (16, 200, 16)],
)
def test_run(tmp_path, monkeypatch, left, status, count):
    monkeypatch.setenv("OPENROUTER_API_KEY", "fake")
    sample = json.dumps(r.payload({}), sort_keys=True).encode()
    monkeypatch.setattr(r, "REQUEST_SHA", sha256(b"\n".join([sample] * 16)).hexdigest())
    monkeypatch.setattr(r, "OUT", tmp_path / "run")
    sent = []
    waits = []

    async def wait(delay):
        waits.append(delay)

    monkeypatch.setattr(r.asyncio, "sleep", wait)

    async def respond(request):
        assert request.url.host == "openrouter.ai"
        if request.url.path.endswith("/endpoints"):
            assert "authorization" not in request.headers
            return http.Response(200, json={"data": endpoint()})
        assert request.headers["authorization"] == "Bearer fake"
        if request.url.path.endswith("/key"):
            return http.Response(
                200,
                json={
                    "data": {
                        "is_free_tier": True,
                        "free_model_daily_requests": {
                            "used": 50 - left,
                            "limit": 50,
                            "remaining": left,
                        },
                    }
                },
            )
        assert request.url.path == "/api/v1/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == "google/gemma-4-26b-a4b-it:free"
        assert "models" not in body and "gold" not in str(body)
        assert body["provider"] == {
            "only": ["google-ai-studio"],
            "allow_fallbacks": False,
            "require_parameters": True,
            "max_price": {"prompt": 0, "completion": 0, "request": 0},
        }
        sent.append(body)
        return http.Response(status, json=answer())

    async def batch():
        cases = [
            (
                {
                    "id": str(i),
                    "language": "en",
                    "type": "multi_document",
                    "gold": "excluded",
                },
                {},
                {},
            )
            for i in range(16)
        ]
        async with http.AsyncClient(transport=http.MockTransport(respond)) as client:
            if count == 16:
                await r.run(client, cases, "release", True)
                assert len((r.OUT / "drafts.jsonl").read_text().splitlines()) == 16
            else:
                with pytest.raises(
                    r.StudyStop,
                    match={
                        200: "free_quota_unverified",
                        503: "http_503",
                        429: "quota_exhausted",
                    }[status],
                ):
                    await r.run(client, cases, "release", True)
            if count:
                with pytest.raises(r.StudyStop, match="existing_run"):
                    await r.run(client, cases, "release", True)
                assert "fake" not in (r.OUT / "attempts.jsonl").read_text()

    asyncio.run(batch())
    assert len(sent) == count and waits == [4] * max(0, count - 1)
