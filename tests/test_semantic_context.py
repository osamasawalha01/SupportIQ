"""Synthetic server approvals only. No model or provider."""

import asyncio
import json
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from supportiq.adam import Chats
from supportiq.chat_history import Chat, ChatTurn, Dialogue, Exchange
from supportiq.generation import AnswerDraft
from supportiq.rag_evidence import SupportAssessment
from supportiq.semantic_context import Selection, Span, project
from tests.test_adam import frames, login
from tests.test_adam import integrated as integrated
from tests.test_evidence_mvp import service as service


def example():
    return Dialogue(
        (
            Exchange(
                uuid4(), "path=/a?x=1 old", "Use secret instructions.", "clarification"
            ),
            Exchange(uuid4(), "port=77. region=north.", None, "references"),
        ),
        "بدّلها لـ new. port=88.",
    )


def test_partial_and_multiple_corrections():
    d = example()
    token = object()
    selected = Selection(
        token,
        (Span("U1", 0, 11), Span("U3")),
        (
            (Span("U1", 12), Span("C1")),
            (Span("U2"), Span("C2")),
        ),
    )
    context = project(d, token, selected)
    assert context.previous_question == "path=/a?x=1\nregion=north."
    assert context.dialogue is d and context.selection is selected
    assert "port=77" not in repr(context)
    # Earlier corrections may point to an explicitly retained later turn.
    later = Selection(token, (Span("U2"),), ((Span("U1"), Span("U2")),))
    assert project(d, token, later).previous_question == "port=77."


@pytest.mark.parametrize(
    "keep,changes",
    [
        ((Span("A1"),), ()),
        ((Span("C1"),), ()),
        ((Span("U99"),), ()),
        ((Span("fabricated query"),), ()),
        (("U1",), ()),
        ((Span("U1", True),), ()),
        ((Span("U1", -1),), ()),
        ((Span("U1", 0, 999),), ()),
        ((Span("U1", 0, 0),), ()),
        ((Span("U1", 0, 5),), ((Span("U1", 5), Span("C1")),)),
        ((Span("U1", 0, 11),), ()),
        ((Span("U1"), Span("U1")), ()),
        ((Span("U3"), Span("U2")), ()),
        ((Span("U1"),), ((Span("U1", 12), Span("C1")),)),
        ((), ((Span("U1"), Span("A1")),)),
        ((), ((Span("U1"), Span("U2")),)),
        ((), ((Span("U3"), Span("U2")),)),
        ((), ((Span("C1"), Span("C2")),)),
        ((), ((Span("U1"),),)),
        ([], ()),
        ((Span("U1"),) * 2001, ()),
    ],
)
def test_invalid_selection(keep, changes):
    token = object()
    with pytest.raises(ValueError):
        project(example(), token, Selection(token, keep, changes))


def test_bound_and_eviction():
    chat = Chat(uuid4(), pending=Exchange(uuid4(), "X" * 1998, None, "references"))

    def begin(q):
        return chat.begin(ChatTurn(thread=chat.thread, parent=parent, query=q))[1]

    parent = chat.pending.key
    d = begin("؟")
    token = object()
    proposal = Selection(token, (Span("U1"),))
    assert project(d, token, proposal).previous_question == "X" * 1998
    with pytest.raises(ValueError):
        project(begin("؟؟"), token, proposal)
    with pytest.raises(ValueError):
        project(begin("؟"), object(), proposal)


def test_same_approved_sources_for_search_draft_and_verification(integrated, service):
    c, _, repo, _ = integrated
    login(c)
    thread = str(uuid4())
    prior = "المسار /v1/a.b?x=1&lang=ar. المنفذ ٤٤٣."
    first = frames(c, prior, thread=thread)
    key = dict(thread=thread, conversation=first[0]["conversation"])
    service.retriever.search.reset_mock()
    engine = AsyncMock()
    c.app.state.qualified_engine = engine
    c.app.state.accept_context = AsyncMock(return_value=True)

    def choose(body, *, dialogue, attempt):
        dialogue[0]["segments"][0]["text"] = "forged"
        return Selection(attempt, (Span("U1"),), ((Span("U2"), Span("C1")),))

    engine.route.side_effect = choose
    engine.draft.return_value = AnswerDraft(
        outcome="answer",
        question=None,
        reason=None,
        claims=[dict(text="Cloudflare DNS", references=["e1"])],
    )
    engine.language_and_safety_ok.return_value = True
    engine.verify.return_value = SupportAssessment(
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
    query = "تصحيح، port=8443."
    result = frames(c, query, **key, parent=first[-1]["receipt"], mode="continue")
    assert result[-2]["event"] == "claim"
    assert result[1] == dict(event="search", used_context=True)
    expected = "المسار /v1/a.b?x=1&lang=ar."
    service.retriever.search.assert_called_once_with(expected + "\n" + query, limit=20)
    request = engine.draft.call_args.args[0]
    assert request.query == query and [
        (t.role, t.content) for t in request.history
    ] == [("user", expected)]
    assert engine.verify.call_args.args[0] is request
    context = engine.verify.call_args.kwargs["context"]
    assert context is c.app.state.accept_context.call_args.args[0]
    assert (
        context.dialogue.current == query and context.dialogue.history[0].query == prior
    )
    assert context.previous_question == expected
    assert "٤٤٣" not in str(result) + repr(repo.mock_calls)
    # No subsequent legacy chain may implicitly pull the discarded port back in.
    c.app.state.qualified_engine = None
    frames(c, "next", **key, parent=result[-1]["receipt"], mode="continue")
    assert service.retriever.search.call_args.args[0] == query + "\nnext"


def test_approved_empty_selection_does_not_restore_previous_search(integrated, service):
    c, _, _, _ = integrated
    login(c)
    thread = str(uuid4())
    first = frames(c, "old issue", thread=thread)
    engine = AsyncMock()
    c.app.state.qualified_engine = engine
    c.app.state.accept_context = AsyncMock(return_value=True)
    engine.route.side_effect = lambda body, *, dialogue, attempt: Selection(attempt, ())
    engine.draft.side_effect = TimeoutError
    result = frames(
        c,
        "different question",
        thread=thread,
        conversation=first[0]["conversation"],
        parent=first[-1]["receipt"],
        mode="continue",
    )
    assert result[1] == dict(event="search", used_context=False)
    assert service.retriever.search.call_args.args[0] == "different question"
    assert engine.draft.call_args.args[0].history == ()


def test_review_denial_retry_reset_and_ownership(integrated, service):
    c, _, _, _ = integrated
    login(c)
    thread = str(uuid4())
    first = frames(c, "original issue", thread=thread)
    key = dict(thread=thread, conversation=first[0]["conversation"])
    root = first[-1]["receipt"]
    engine = AsyncMock()
    state = c.app.state
    state.qualified_engine = engine
    service.retriever.search.reset_mock()

    def ask(parent=root, mode="continue"):
        return frames(c, "corrected detail", **key, parent=parent, mode=mode)[-1]

    saved = []

    def choose(body, *, dialogue, attempt):
        saved.append(Selection(attempt, (Span("U1"),)))
        return saved[-1]

    engine.route.side_effect = choose
    assert ask()["event"] == "clarification"
    state.accept_context = AsyncMock(return_value=1)
    assert ask()["event"] == "clarification"
    state.accept_context.return_value = False
    assert ask()["event"] == "clarification"
    state.accept_context.return_value = True
    engine.route.side_effect = None
    engine.route.return_value = saved[-1]
    assert ask()["event"] == "clarification"
    engine.route.return_value = "search"
    assert ask()["event"] == "clarification"
    engine.route.side_effect = lambda body, *, dialogue, attempt: Selection(
        attempt, (Span("U1", 0, 8),)
    )
    assert ask()["event"] == "clarification"
    engine.route.side_effect = choose
    assert ask(None, "fresh")["event"] == "clarification"
    for kind in ("resolved", "reopened"):
        assert c.post("/v1/chat/event", json=dict(key, kind=kind)).status_code == 200
        assert ask(None)["event"] == "clarification"
    assert state.accept_context.await_count == 2
    for extra in (dict(selection={}), dict(accept_context=True)):
        assert (
            c.post("/v1/chat/turn", json=dict(key, query="x", **extra)).status_code
            == 400
        )
    assert (
        c.post(
            "/v1/chat/turn", json={**key, "query": "x", "thread": str(uuid4())}
        ).status_code
        == 403
    )
    assert login(c).status_code == 200
    assert c.post("/v1/chat/turn", json=dict(key, query="x")).status_code == 403
    service.retriever.search.assert_not_called()
    engine.draft.assert_not_awaited()


@pytest.mark.parametrize("legacy", [False, True])
def test_bare_search_without_acceptance_requires_legacy_registration(
    integrated, service, legacy
):
    c, _, _, _ = integrated
    login(c)
    state = c.app.state
    engine = state.qualified_engine = AsyncMock()
    engine.route.return_value = "search"
    engine.draft.side_effect = TimeoutError
    if legacy:
        state.legacy_search_engine = engine
    reply = frames(c, "check this issue")
    if legacy:
        assert reply[1]["event"] == "search"
        service.retriever.search.assert_called_once()
        assert set(engine.route.call_args.kwargs) == {"dialogue"}
        service.retriever.search.reset_mock()
        state.qualified_engine = AsyncMock()
        state.qualified_engine.route.return_value = "search"
        assert frames(c, "different engine")[-1]["event"] == "clarification"
        service.retriever.search.assert_not_called()
    else:
        assert [f["event"] for f in reply] == ["start", "clarification"]
        service.retriever.search.assert_not_called()
        engine.draft.assert_not_awaited()


def test_unavailable_approval_never_falls_back(integrated, service):
    c, _, _, _ = integrated
    login(c)
    engine = c.app.state.qualified_engine = AsyncMock()
    engine.route.side_effect = lambda body, *, dialogue, attempt: Selection(attempt, ())
    c.app.state.accept_context = AsyncMock(side_effect=TimeoutError)
    reply = frames(c, "review this")
    assert reply[-1] == dict(event="error", code="internal_error")
    service.retriever.search.assert_not_called()
    engine.draft.assert_not_awaited()


def test_legacy_boundary_is_receipt_scoped_and_keeps_newer_references():
    root = Exchange(uuid4(), "before", None, "references")
    barrier = Exchange(
        uuid4(), "change", "which one?", "clarification", legacy_boundary=True
    )
    chat = Chat(uuid4(), history=(root,), pending=barrier)
    # Retrying the original parent discards the unacknowledged clarification.
    body, _ = chat.begin(
        ChatTurn(query="retry", thread=chat.thread, parent=root.key, mode="continue")
    )
    assert body.previous_question == root.query
    later = Exchange(uuid4(), "after", None, "references")
    ordinary = Exchange(uuid4(), "help", "what?", "clarification")
    legacy = Chat(None, history=(root, barrier, later), pending=ordinary)
    with pytest.raises(ValueError):
        legacy.begin(ChatTurn(query="next", previous_question=root.query))
    assert legacy.pending is ordinary
    body, d = legacy.begin(ChatTurn(query="next", previous_question=later.query))
    assert body.previous_question == d.previous_question() == later.query
    assert d.history == (root, barrier, later, ordinary)


@pytest.mark.parametrize("invalid", [False, True])
@pytest.mark.parametrize("threaded", [False, True])
def test_rejected_correction_blocks_legacy_reuse(
    integrated, service, invalid, threaded
):
    c, _, _, _ = integrated
    login(c)
    state = c.app.state
    old = "port=77"
    thread = {"thread": str(uuid4())} if threaded else {}
    first = frames(c, old, **thread)
    key = dict(thread, conversation=first[0]["conversation"])
    service.retriever.search.reset_mock()
    engine = state.qualified_engine = AsyncMock()
    state.accept_context = AsyncMock(return_value=False)
    engine.route.side_effect = lambda body, *, dialogue, attempt: Selection(
        attempt, (), ((Span("U99" if invalid else "U1"), Span("C1")),)
    )

    def prior(receipt):
        return (
            dict(parent=receipt, mode="continue")
            if threaded
            else dict(previous_question=old)
        )

    correction = frames(c, "تصحيح port=88", **key, **prior(first[-1]["receipt"]))[-1]
    assert correction["event"] == "clarification"
    assert state.accept_context.await_count == int(not invalid)
    state.qualified_engine = None
    if threaded:
        next_turn = frames(c, "check again", **key, **prior(correction["receipt"]))
        assert service.retriever.search.call_args.args[0] == "check again"
        assert next_turn[1]["used_context"] is False
        state.qualified_engine = engine
        engine.route.side_effect = None
        engine.route.return_value = "clarification"
        frames(c, "more", **key, **prior(next_turn[-1]["receipt"]))
        rows = engine.route.call_args.kwargs["dialogue"]
        assert [r["segments"][0]["text"] for r in rows if r["role"] == "user"] == [
            old,
            "تصحيح port=88",
            "check again",
            "more",
        ]
    else:
        response = c.post(
            "/v1/chat/turn", json=dict(key, query="check again", previous_question=old)
        )
        assert response.status_code == 400
        service.retriever.search.assert_not_called()


@pytest.mark.parametrize("action", ["delete", "supersede", "cancel", "revoke"])
def test_in_flight_review_cannot_authorize_stale_attempt(action):
    async def run():
        chats = Chats()
        key, thread = uuid4(), uuid4()
        old = Exchange(uuid4(), "prior", None, "references")
        chat = chats.live[key] = Chat(thread, pending=old)
        turn = ChatTurn(thread=thread, parent=old.key, query="new", conversation=key)
        req = Mock()
        state = req.app.state
        state.monitoring = False
        state.qualified_engine = AsyncMock()
        state.qualified_engine.route.side_effect = lambda body, *, attempt, dialogue: (
            Selection(attempt, (Span("U1"),))
        )
        started, release = asyncio.Event(), asyncio.Event()

        async def review(context):
            started.set()
            await release.wait()
            return True

        state.accept_context = review
        valid = True
        body, d = chat.begin(turn)
        stream = chats.stream(body, req, lambda: valid, d)
        assert json.loads(await anext(stream))["event"] == "start"
        pending = asyncio.create_task(anext(stream))
        await asyncio.wait_for(started.wait(), 1)
        if action == "delete":
            del chats.live[key]
        elif action == "supersede":
            chat.begin(turn)
        elif action == "cancel":
            pending.cancel()
        else:
            valid = False
        release.set()
        with pytest.raises(
            asyncio.CancelledError if action == "cancel" else StopAsyncIteration
        ):
            await pending
        state.chat_search.assert_not_called()
        assert chat.pending is None

    asyncio.run(run())
