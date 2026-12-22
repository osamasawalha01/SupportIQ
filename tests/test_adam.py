import json
from contextlib import nullcontext
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

from supportiq.evidence_api import create_app
from supportiq.generation import AnswerDraft
from supportiq.owner_web import PREFIX, mount_owner_gateway
from supportiq.rag_evidence import SupportAssessment
from supportiq.schemas.dashboard import DashboardStatus, SessionGrant
from supportiq.users import Change, Create, Users
from tests.test_evidence_mvp import service as service

ORIGIN = "https://localhost:8000"
POST = {"origin": ORIGIN, "x-supportiq": "dashboard", "sec-fetch-site": "same-origin"}
TEMP = "generated test example"
NEW = "synthetic changed password"


@pytest.fixture
def integrated(service, tmp_path, monkeypatch):
    # Exercise the directory and session flow without repeating expensive production KDFs.
    from hashlib import sha256

    monkeypatch.setattr(
        "supportiq.users.derive",
        lambda password, salt: sha256(salt + password.encode()).digest(),
    )
    users = Users(tmp_path / "users.json", "root")
    repo = Mock()
    service.profile_sha256 = "b" * 64
    app = create_app(
        lambda: nullcontext(service),
        feedback_repository=repo,
        chat_writer=repo.record_chat_event,
    )
    app.state.private_workspace = True
    upstream = Mock()
    upstream.sign_in.return_value = SessionGrant(
        schema_version=1, token="siq-dashboard." + "b" * 43
    )
    upstream.status.return_value = DashboardStatus(
        schema_version=1, persistence="configured"
    )
    clock = Mock(return_value=0)
    mount_owner_gateway(app, 8000, users=users, clock=clock, client=upstream)
    with TestClient(app, base_url=ORIGIN, headers=POST) as client:
        yield client, users, repo, clock


def login(c, name="root", password=TEMP):
    r = c.post(PREFIX + "/login", json=dict(username=name, secret=password))
    if r.status_code == 200:
        c.headers["x-csrf-token"] = r.json()["csrf"]
    return r


def add(users, name):
    users.apply(Create(action="create", username=name, name="اسم كامل", password=TEMP))
    users.apply(Change(current=TEMP, password=NEW), users.login(name, TEMP))


def frames(c, query, **more):
    r = c.post("/v1/chat/turn", json=dict(query=query, **more))
    assert r.status_code == 200 and "ndjson" in r.headers["content-type"]
    assert "excerpt" not in r.text and "<script>" not in r.text
    return [json.loads(line) for line in r.text.splitlines()]


def test_accounts(integrated):
    c, users, _, clock = integrated
    assert c.get("/health/ready").json() == {"status": "ready"}
    manage = PREFIX + "/manage"
    create = dict(
        action="create", name="Test Example", username="tester", password=TEMP
    )
    assert c.post(manage, json=create).status_code == 401
    assert login(c).json()["role"] == "admin"
    assert (
        c.post(manage, json=create, headers={"origin": "https://invalid"}).status_code
        == 403
    )
    for extra in [
        dict(role="admin"),
        dict(username="ROOT"),
        dict(password="tiny"),
        dict(name=" "),
    ]:
        assert c.post(manage, json=create | extra).status_code == 400
    assert c.post(manage, json=create).status_code == 200
    rows = c.post(PREFIX + "/users").json()["users"]
    assert rows == Users(users.path, "root").public()
    assert "digest" not in str(rows) and TEMP not in users.path.read_text()
    assert c.post(manage, json=create).status_code == 400
    user = rows[0]["id"]
    c.cookies.clear()
    assert login(c, "tester").json()["temporary"]
    assert c.post("/v1/chat/turn", json=dict(query="hello")).status_code == 403
    assert (
        c.post(PREFIX + "/password", json=dict(current=TEMP, password=TEMP)).status_code
        == 400
    )
    assert (
        c.post(PREFIX + "/password", json=dict(current=TEMP, password=NEW)).status_code
        == 200
    )
    assert c.get(PREFIX + "/session").status_code == 401
    assert login(c, "tester").status_code == 401
    assert login(c, "tester", NEW).status_code == 429
    clock.return_value = 61
    assert login(c, "tester", NEW).json()["role"] == "user"
    original = dict(c.cookies)
    c.cookies.clear()
    login(c)
    for action in ("deactivate", "activate", "reset"):
        data = dict(action=action, id=user)
        if action == "reset":
            data.update(password=TEMP)
        assert c.post(manage, json=data).status_code == 200
        if action == "deactivate":
            assert login(c, "tester", NEW).status_code == 401
    c.cookies.clear()
    c.cookies.update(original)
    assert c.get(PREFIX + "/session").status_code == 401
    assert login(c, "tester").json()["temporary"]


def test_scope(integrated):
    c, users, repo, _ = integrated
    add(users, "first")
    add(users, "second")
    assert c.post("/v1/chat/turn", json={}).status_code == 401
    login(c, "first", NEW)
    assert "status" not in c.get(PREFIX + "/session").json()
    assert c.get("/ar/dashboard/settings", follow_redirects=False).status_code == 307
    for path in (
        "operations",
        "conversations",
        "providers",
        "preference",
        "users",
        "manage",
    ):
        assert c.post(PREFIX + "/" + path, json={}).status_code == 403
    assert c.get(PREFIX + "/evaluation").status_code == 403
    for path in ("/v1/evidence/search", "/v1/feedback", "/v1/conversation/events"):
        assert c.post(path, json={}).status_code == 403
    assert (
        c.post("/v1/chat/turn", json={}, headers={"x-csrf-token": "z" * 43}).status_code
        == 403
    )
    for text, expected in [
        ("hello", "greeting"),
        ("يعطيك العافية", "greeting"),
        ("?!", "clarification"),
        ("مش شغال", "clarification"),
    ]:
        assert frames(c, text)[-1]["event"] == expected
    repo.issue_feedback_observation.assert_not_called()
    result = frames(c, "ليش الـ DNS ما عم يرد؟")
    handle = result[0]["conversation"]
    key = dict(conversation=handle)
    assert handle in c.post("/v1/chat/history", json={}).json()["conversations"]
    scope = repo.issue_feedback_observation.call_args.args[0]
    assert str(scope) != handle
    assert c.post("/v1/chat/event", json=key | dict(kind="resolved")).is_success
    assert repo.record_chat_event.call_args.args[0] == scope
    grant = result[-1]["data"]["feedback"]["capability"]
    vote = dict(capability=grant, code="missing_detail")
    assert c.post("/v1/chat/feedback", json=key | vote).status_code == 200
    saved = dict(c.cookies)
    csrf = c.headers["x-csrf-token"]
    c.cookies.clear()
    login(c, "second", NEW)
    assert not c.post("/v1/chat/history", json={}).json()["conversations"]
    for op, extra in [
        ("event", dict(kind="reopened")),
        ("turn", dict(query="why?")),
        ("feedback", vote),
        ("delete", {}),
    ]:
        assert c.post("/v1/chat/" + op, json=key | extra).status_code == 403
    other = frames(c, "Hi")[0]["conversation"]
    assert (
        c.post("/v1/chat/feedback", json=vote | dict(conversation=other)).status_code
        == 403
    )
    assert c.post(PREFIX + "/logout").status_code == 204
    c.cookies.update(saved)
    c.headers["x-csrf-token"] = csrf
    assert c.post("/v1/chat/delete", json=key).status_code == 200
    assert c.post("/v1/chat/feedback", json=key | vote).status_code == 403
    assert "ليش" not in repr(repo.mock_calls)


def test_stream(integrated, service):
    c, _, _, _ = integrated
    login(c)
    query = "How do I diagnose an origin timeout and check DNS?"
    result = frames(c, query)
    assert [x["event"] for x in result] == ["start", "search", "references"]
    engine = AsyncMock()
    engine.language_and_safety_ok.return_value = True
    engine.route.return_value = "search"
    c.app.state.qualified_engine = engine
    c.app.state.legacy_search_engine = engine
    engine.draft.return_value = AnswerDraft(
        outcome="answer",
        question=None,
        reason=None,
        claims=[dict(text="Cloudflare DNS", references=["e1"])],
    )
    support = SupportAssessment(
        relevance="responsive",
        completeness="complete",
        verdicts=[
            dict(
                claim_id="c1",
                outcome="entailed",
                supporting_excerpts=[dict(reference="e1", excerpt="Cloudflare DNS")],
            )
        ],
    )
    engine.verify.return_value = support

    def follow():
        return frames(
            c,
            "طيب وشو عن DNS؟",
            previous_question=query,
            conversation=result[0]["conversation"],
        )

    assert follow()[-2]["event"] == "claim"
    assert engine.draft.call_args.args[0].history[0].content == query
    engine.verify.return_value = support.model_copy(
        update=dict(completeness="missing_part")
    )
    assert not any(f["event"] == "claim" for f in follow())
    engine.language_and_safety_ok.return_value = False
    assert not any(f["event"] == "claim" for f in follow())
    engine.language_and_safety_ok.return_value = True
    engine.route.return_value = "escalate"
    assert follow()[-1]["event"] == "clarification"
    engine.route.return_value = "search"
    engine.route.return_value = "bad route"
    assert follow()[-1]["code"] == "internal_error"
    engine.route.return_value = "search"
    engine.draft.side_effect = TimeoutError
    assert follow()[-2]["event"] == "unavailable"
    service.retriever.search.side_effect = ValueError
    assert follow()[-1]["code"] == "integrity_error"


def test_existing_clarification_asks_for_error_and_preserves_search(
    integrated, service
):
    c, _, _, _ = integrated
    login(c)
    for query, detail in (("help me", "What error"), ("مش شغال", "رسالة الخطأ")):
        result = frames(c, query)
        assert result[-1]["event"] == "clarification"
        assert detail in result[-1]["text"]
    service.retriever.search.assert_not_called()
    for query in ("522", "٥٢٢", "DNS"):
        assert frames(c, query)[-1]["event"] == "references"


def test_invalid_actions_and_rate_limits(integrated):
    c, users, _, clock = integrated
    assert login(c, "").status_code == 400
    login(c)
    assert c.post(PREFIX + "/password", json={}).status_code == 403
    assert (
        c.post(PREFIX + "/manage", json=dict(action="activate", id="bad")).status_code
        == 400
    )
    add(users, "demo")
    login(c, "demo", NEW)
    for action in ("event", "guess", "turn"):
        assert c.post("/v1/chat/" + action, json=[]).status_code == 400
    assert (
        c.post(
            "/v1/chat/turn", headers={"origin": "https://example.com"}, json={}
        ).status_code
        == 403
    )
    key = dict(conversation=frames(c, "help me")[0]["conversation"])
    for action in ("event", "guess", "feedback"):
        assert c.post("/v1/chat/" + action, json=key).status_code == 400
    for status in (400, 400, 400, 429):
        assert (
            c.post(
                PREFIX + "/password", json=dict(current="bad", password=TEMP)
            ).status_code
            == status
        )
    clock.return_value = 301
    assert c.post("/v1/chat/delete", json=key).status_code == 401


def test_revoked_stream_does_not_deliver():
    import asyncio
    from uuid import uuid4

    from supportiq.adam import Chats
    from supportiq.chat_history import Chat, ChatTurn

    async def check():
        chats = Chats()
        key = uuid4()
        chats.live[key] = Chat(None)
        request = Mock()
        request.app.state.monitoring = False
        request.app.state.qualified_engine = None
        body, dialogue = chats.live[key].begin(
            ChatTurn(query="origin failure", conversation=key)
        )
        stream = chats.stream(body, request, lambda: True, dialogue)
        assert json.loads(await anext(stream))["event"] == "start"
        assert json.loads(await anext(stream))["event"] == "search"
        del chats.live[key]
        assert not [s async for s in stream]
        assert not [
            s async for s in chats.stream(body, request, lambda: False, dialogue)
        ]
        request.app.state.chat_search.assert_not_called()

    asyncio.run(check())
