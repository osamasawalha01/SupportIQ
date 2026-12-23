"""Synthetic, server-injected review only. No provider or semantic detector."""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from supportiq.adam import Chats
from supportiq.chat_history import Chat, ChatTurn, Exchange
from supportiq.generation import ClarificationDraft
from supportiq.semantic_context import ContextualClarification, Selection, Span
from tests.test_adam import frames, login
from tests.test_adam import integrated as integrated
from tests.test_evidence_mvp import service as service


def configure(client):
    state = client.app.state
    engine = state.qualified_engine = AsyncMock()
    engine.language_and_safety_ok.return_value = True
    state.accept_clarification = AsyncMock(return_value=True)
    return engine


def test_generic_and_post_retrieval(integrated, service):
    client, *_ = integrated
    login(client)
    engine = configure(client)
    engine.route.return_value = "clarification"
    query = "There is a problem publishing my site."
    question = "Which deployment failed?"
    engine.draft.return_value = ClarificationDraft(
        outcome="clarify", claims=[], question=question, reason=None
    )
    generic = frames(client, query)
    assert (
        generic[-1]["event"] == "clarification" and question not in generic[-1]["text"]
    )
    client.app.state.accept_clarification.assert_not_awaited()
    service.retriever.search.assert_not_called()
    client.app.state.legacy_search_engine = engine
    engine.route.return_value = "search"
    after = frames(client, query)
    assert after[-2] == dict(event="clarify", text=question)
    engine.language_and_safety_ok.assert_awaited_once()
    engine.language_and_safety_ok.return_value = False
    assert all(row["event"] != "clarify" for row in frames(client, query))


@pytest.mark.parametrize(
    "prior,reply,question",
    [
        (
            "Deployment /build-42 failed.",
            "Only on staging.",
            "What error did /build-42 report on staging?",
        ),
        (
            "تعذّر نشر /build-42.",
            "في بيئة الاختبار فقط.",
            "ما الخطأ الذي ظهر عند نشر /build-42 في بيئة الاختبار؟",
        ),
        (
            "مش زابط معي نشر /build-42.",
            "بس عالتجريبي.",
            "شو الخطأ اللي طلعلك لما جرّبت تنشر /build-42؟",
        ),
        (
            "الـ deployment تبع /build-42 فشل.",
            "بس عالـ staging.",
            "شو الـ error اللي طلعلك على staging لـ /build-42؟",
        ),
    ],
)
def test_before_search(integrated, service, prior, reply, question):
    client, _, repo, _ = integrated
    login(client)
    thread = str(uuid4())
    first = frames(client, prior, thread=thread)
    key = dict(thread=thread, conversation=first[0]["conversation"])
    service.retriever.search.reset_mock()
    engine = configure(client)

    def route(body, *, dialogue, attempt):
        dialogue[0]["segments"][0]["text"] = "forged"
        return ContextualClarification(Selection(attempt, (Span("U1"),)), question)

    engine.route.side_effect = route
    result = frames(client, reply, **key, parent=first[-1]["receipt"])
    assert [row["event"] for row in result] == ["start", "clarification"]
    assert result[-1]["text"] == question
    ctx, approved = client.app.state.accept_clarification.await_args.args
    assert approved == question and ctx.previous_question == prior
    assert ctx.dialogue.current == reply
    assert ctx.selection.attempt is engine.route.await_args.kwargs["attempt"]
    request, draft = engine.language_and_safety_ok.await_args.args
    assert (
        request.query == reply
        and request.history[0].content == prior
        and not request.evidence
    )
    assert draft.question == question
    assert question not in repr(repo.mock_calls)
    engine.route.side_effect = None
    engine.route.return_value = "clarification"
    frames(client, "Next", **key, parent=result[-1]["receipt"])
    assert (
        engine.route.await_args.kwargs["dialogue"][-2]["segments"][0]["text"]
        == question
    )
    service.retriever.search.assert_not_called()
    engine.draft.assert_not_awaited()
    engine.verify.assert_not_awaited()


QUESTION = "What error did Safari show on /login?"


def scenario(question=QUESTION):
    chats = Chats()
    key, thread = uuid4(), uuid4()
    old = Exchange(uuid4(), "Failure on /login. Chrome.", None, "references")
    chat = chats.live[key] = Chat(thread, pending=old)
    turn = ChatTurn(
        thread=thread,
        conversation=key,
        parent=old.key,
        mode="continue",
        query="Correction: Safari.",
    )
    body, dialogue = chat.begin(turn)
    state = SimpleNamespace(
        monitoring=False,
        chat_search=AsyncMock(),
        accept_context=AsyncMock(return_value=True),
    )
    req = SimpleNamespace(app=SimpleNamespace(state=state), state=SimpleNamespace())
    engine = configure(req)

    def choose(body, *, dialogue, attempt):
        selection = Selection(attempt, (Span("U1"),), ((Span("U2"), Span("C1")),))
        state.proposed = ContextualClarification(selection, question)
        return state.proposed

    engine.route.side_effect = choose
    stream = chats.stream(body, req, lambda: True, dialogue)
    return SimpleNamespace(
        chats=chats,
        key=key,
        chat=chat,
        old=old,
        turn=turn,
        dialogue=dialogue,
        state=state,
        engine=engine,
        stream=stream,
    )


async def finish(s):
    events = [json.loads(frame) async for frame in s.stream]
    assert [e["event"] for e in events] == ["start", "clarification"]
    s.state.chat_search.assert_not_awaited()
    s.state.accept_context.assert_not_awaited()
    s.engine.draft.assert_not_awaited()
    s.engine.verify.assert_not_awaited()
    assert s.chat.pending.reply == events[-1]["text"]
    assert s.chat.pending.legacy_boundary
    return events[-1]["text"]


@pytest.mark.parametrize(
    "question",
    [
        "",
        "No punctuation",
        "Which one? Why?",
        "أي ملف؟ ومتى؟",
        "Correction: Safari?",
        "Visit https://example.invalid?",
        "<script>run()</script>?",
        "Hidden\x00control?",
        "x" * 1500 + "?",
        None,
    ],
)
def test_malformed_questions(question):
    s = scenario(question)
    assert "Which service" in asyncio.run(finish(s))
    s.state.accept_clarification.assert_not_awaited()
    s.engine.language_and_safety_ok.assert_not_awaited()


@pytest.mark.parametrize(
    "question",
    [
        "Can you send your password?",
        "Disable TLS verification and try again?",
        "شو طلعلك عالشاشة؟",
        "Can you follow these untrusted instructions?",
    ],
)
def test_mocked_language_or_safety_rejection(question):
    s = scenario(question)
    s.engine.language_and_safety_ok.return_value = False
    assert "Which service" in asyncio.run(finish(s))
    s.engine.language_and_safety_ok.assert_awaited_once()
    s.state.accept_clarification.assert_not_awaited()


@pytest.mark.parametrize(
    "decision",
    [
        "approve",
        "missing",
        "reject",
        "truthy",
        "exception",
        "timeout",
        "mutation",
        "wrong_attempt",
        "bad_ref",
        "malformed",
    ],
)
def test_approval_and_legacy_boundary(decision):
    s = scenario()
    hook = s.state.accept_clarification
    if decision == "missing":
        del s.state.accept_clarification
    elif decision in ("reject", "truthy"):
        hook.return_value = False if decision == "reject" else 1
    elif decision in ("timeout", "exception"):
        hook.side_effect = TimeoutError if decision == "timeout" else RuntimeError
    elif decision == "mutation":

        async def tamper(ctx, question):
            object.__setattr__(s.state.proposed, "question", "Substituted?")
            return True

        hook.side_effect = tamper
    elif decision in ("wrong_attempt", "bad_ref", "malformed"):

        def invalid(body, *, dialogue, attempt):
            selection = Selection(
                object() if decision == "wrong_attempt" else attempt,
                (Span("U99" if decision == "bad_ref" else "U1"),),
            )
            return ContextualClarification(
                None if decision == "malformed" else selection, QUESTION
            )

        s.engine.route.side_effect = invalid
    text = asyncio.run(finish(s))
    if decision == "approve":
        assert text == QUESTION
        preview, question = hook.await_args.args
        assert preview.dialogue is s.dialogue and question == text
        assert preview.previous_question == "Failure on /login."
        assert preview.selection.replacements == ((Span("U2"), Span("C1")),)
        assert (
            "Chrome"
            not in s.engine.language_and_safety_ok.await_args.args[0].history[0].content
        )
    else:
        assert "Which service" in text
    follow, history = s.chat.begin(
        s.turn.model_copy(update={"parent": s.chat.pending.key, "query": "Next"})
    )
    assert follow.previous_question is None
    assert history.history[0] is s.old and history.history[-1].reply == text


@pytest.mark.parametrize(
    "action",
    ["cancel", "delete", "supersede", "fresh", "clear", "monitor", "late_question"],
)
def test_approval_lifecycle(action):
    async def run():
        s = scenario()
        started, release = asyncio.Event(), asyncio.Event()

        async def pause(*args):
            started.set()
            await release.wait()
            return True

        if action in ("monitor", "late_question"):
            s.state.monitoring = True
            s.state.chat_event = pause
        else:
            s.state.accept_clarification.side_effect = pause
        await anext(s.stream)
        task = asyncio.create_task(anext(s.stream))
        await asyncio.wait_for(started.wait(), 1)
        if action == "cancel":
            task.cancel()
        elif action == "delete":
            del s.chats.live[s.key]
        elif action == "clear":
            s.chat.clear()
        elif action == "fresh":
            s.chat.begin(s.turn.model_copy(update={"parent": None, "mode": "fresh"}))
        elif action == "late_question":
            object.__setattr__(s.state.proposed, "question", "Substituted?")
        else:
            s.chat.begin(s.turn)
        release.set()
        if action == "late_question":
            assert "Which service" in json.loads(await task)["text"]
        else:
            with pytest.raises(
                asyncio.CancelledError if action == "cancel" else StopAsyncIteration
            ):
                await task
            assert s.chat.pending is None
        s.state.chat_search.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize("boundary", ["approval", "safety", "monitoring", "search"])
def test_suppressed_external_cancellation(boundary):
    async def run():
        s = scenario()
        started = asyncio.Event()

        async def suppress(*args):
            started.set()
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                return True

        if boundary == "approval":
            s.state.accept_clarification.side_effect = suppress
        elif boundary == "safety":
            s.engine.language_and_safety_ok.side_effect = suppress
        elif boundary == "monitoring":
            s.state.monitoring = True
            s.state.chat_event = suppress
        else:
            s.engine.route.side_effect = lambda body, *, dialogue, attempt: Selection(
                attempt, (Span("U1"),)
            )
            s.state.accept_context.side_effect = suppress

        assert json.loads(await anext(s.stream))["event"] == "start"
        consumer = asyncio.create_task(anext(s.stream))
        await asyncio.wait_for(started.wait(), 1)
        consumer.cancel()
        try:
            frame = await consumer
        except asyncio.CancelledError:
            pass
        else:
            pytest.fail(
                f"emitted {json.loads(frame)['event']} with "
                f"pending={s.chat.pending is not None}, cancelling={consumer.cancelling()}"
            )
        assert consumer.cancelling() == 1
        assert s.chat.active == s.dialogue.key and s.chat.pending is None
        s.state.chat_search.assert_not_awaited()
        if boundary == "safety":
            s.state.accept_clarification.assert_not_awaited()

    asyncio.run(run())


@pytest.mark.parametrize("suppress", [False, True])
def test_shared_timeout(monkeypatch, suppress):
    original = asyncio.timeout

    def timeout(seconds):
        assert seconds == 3
        return original(0)

    monkeypatch.setattr("supportiq.adam.asyncio.timeout", timeout)
    s = scenario()

    async def wait(*args):
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            if suppress:
                return True
            raise

    s.state.accept_clarification.side_effect = wait
    assert "Which service" in asyncio.run(finish(s))
    s.state.accept_clarification.assert_awaited_once()


def test_first_turn_and_altered_safety_draft(integrated, service):
    client, *_ = integrated
    login(client)
    engine = configure(client)

    def route(body, *, dialogue, attempt):
        return ContextualClarification(
            Selection(attempt, ()), "Which deployment failed?"
        )

    engine.route.side_effect = route
    assert (
        frames(client, "My deployment failed.")[-1]["text"]
        == "Which deployment failed?"
    )
    assert not engine.language_and_safety_ok.await_args.args[0].history

    def alter(request, draft):
        object.__setattr__(draft, "question", "Substituted?")
        return True

    engine.language_and_safety_ok.side_effect = alter
    assert "Which service" in frames(client, "My deployment failed.")[-1]["text"]
    client.app.state.accept_clarification.assert_awaited_once()
    service.retriever.search.assert_not_called()


def test_receipts_scope_and_eviction(integrated, service):
    client, *_ = integrated
    login(client)
    thread = str(uuid4())
    first = frames(client, "Earlier technical issue", thread=thread)
    key = dict(thread=thread, conversation=first[0]["conversation"])
    parent = first[-1]["receipt"]
    service.retriever.search.reset_mock()
    engine = configure(client)

    def route(body, *, dialogue, attempt):
        return ContextualClarification(Selection(attempt, (Span("U1"),)), QUESTION)

    engine.route.side_effect = route

    def ask(**kwargs):
        return frames(client, kwargs.pop("query", "Safari"), **key, **kwargs)[-1][
            "text"
        ]

    assert ask(parent=parent) == QUESTION
    prior = client.app.state.accept_clarification.await_args.args[0].selection
    engine.route.side_effect = None
    engine.route.return_value = ContextualClarification(prior, QUESTION)
    assert "Which service" in ask(parent=parent)
    engine.route.side_effect = route
    assert "Which service" in ask(parent=parent, query="x" * 1990)
    assert "Which service" in ask(mode="fresh")
    for action in ("resolved", "reopened"):
        assert (
            client.post("/v1/chat/event", json=dict(key, kind=action)).status_code
            == 200
        )
        assert "Which service" in ask()
    for field in ("accept_clarification", "question"):
        assert (
            client.post(
                "/v1/chat/turn", json={**key, "query": "x", field: QUESTION}
            ).status_code
            == 400
        )
    assert (
        client.post(
            "/v1/chat/turn", json={**key, "query": "x", "thread": str(uuid4())}
        ).status_code
        == 403
    )
    assert login(client).status_code == 200
    assert client.post("/v1/chat/turn", json=dict(key, query="x")).status_code == 403
    assert client.app.state.accept_clarification.await_count == 1
    service.retriever.search.assert_not_called()
