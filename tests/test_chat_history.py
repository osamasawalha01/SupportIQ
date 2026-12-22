"""Offline conversation lifecycle and role/source ownership controls."""

import asyncio
import json
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest

from supportiq.adam import Chats
from supportiq.chat_history import Chat, ChatTurn, Dialogue, Exchange
from tests.test_adam import frames, login
from tests.test_adam import integrated as integrated
from tests.test_evidence_mvp import service as service


def test_role_history_is_private_and_matches_understanding_input(integrated, service):
    c, _, repo, _ = integrated
    login(c)
    thread = str(uuid4())
    first = frames(c, "مش شغال", thread=thread)
    key = dict(thread=thread, conversation=first[0]["conversation"])
    question = first[-1]["text"]
    assert first[-1]["event"] == "clarification"
    engine = AsyncMock()
    engine.route.return_value = "clarification"
    c.app.state.qualified_engine = engine
    second = frames(
        c, "الـ dashboard عالق. Chrome.", **key, parent=first[-1]["receipt"]
    )
    answer = second[-1]["text"]
    last = frames(
        c, "شيّكت، طلع Safari.", **key, parent=second[-1]["receipt"], mode="continue"
    )
    assert engine.route.call_args.kwargs["dialogue"] == [
        {"role": "user", "segments": [{"id": "U1", "text": "مش شغال"}]},
        {
            "role": "assistant",
            "segments": [
                {"id": "A1", "text": question.split("؟ ")[0] + "؟"},
                {"id": "A2", "text": question.split("؟ ")[1]},
            ],
        },
        {
            "role": "user",
            "segments": [
                {"id": "U2", "text": "الـ dashboard عالق."},
                {"id": "U3", "text": "Chrome."},
            ],
        },
        {
            "role": "assistant",
            "segments": [
                {"id": "A3", "text": answer.split("؟ ")[0] + "؟"},
                {"id": "A4", "text": answer.split("؟ ")[1]},
            ],
        },
        {"role": "user", "segments": [{"id": "C1", "text": "شيّكت، طلع Safari."}]},
    ]
    service.retriever.search.assert_not_called()
    assert "Chrome" not in repr(repo.mock_calls) + str(last)
    assert c.post("/v1/chat/history", json={}).json() == {
        "conversations": [key["conversation"]]
    }
    for extra in (
        dict(history=[]),
        dict(role="assistant"),
        dict(previous_question="fake"),
        dict(dialogue=[]),
        dict(mode="fresh", parent=last[-1]["receipt"]),
        dict(authorized=True),
    ):
        assert (
            c.post("/v1/chat/turn", json=dict(key, query="test", **extra)).status_code
            == 400
        )
    for action, values in (
        ("turn", dict(query="new")),
        ("event", dict(kind="resolved")),
        ("delete", {}),
    ):
        assert (
            c.post(
                "/v1/chat/" + action, json={**key, **values, "thread": str(uuid4())}
            ).status_code
            == 403
        )
    assert engine.route.await_count == 2
    assert (
        c.post(
            "/v1/chat/turn", json={"query": "new", "previous_question": "fake"}
        ).status_code
        == 400
    )


def test_server_retrieval_retry_and_reset(integrated, service):
    c, _, _, _ = integrated
    login(c)
    thread = str(uuid4())
    first = frames(c, "Error 522", thread=thread)
    key = dict(thread=thread, conversation=first[0]["conversation"])
    root = first[-1]["receipt"]

    def ask(q, parent, mode="continue"):
        return frames(c, q, **key, parent=parent, mode=mode)[-1]["receipt"]

    detail = ask("Origin port 443", root)
    retry = ask("Origin port 443", root)
    assert detail != retry

    def deny(token):
        assert (
            c.post(
                "/v1/chat/turn", json=dict(key, query="stale", parent=token)
            ).status_code
            == 403
        )

    deny(detail)
    third = ask("Why?", retry)
    assert "Error 522\\nOrigin port 443\\nWhy?" in repr(
        service.retriever.search.call_args
    )
    fresh = ask("help me", None, "fresh")
    deny(third)
    follow = ask("TLS certificate", fresh)
    assert "Error 522" not in repr(service.retriever.search.call_args)
    assert "help me" not in repr(service.retriever.search.call_args)
    for kind in ("resolved", "reopened"):
        assert c.post("/v1/chat/event", json=dict(key, kind=kind)).status_code == 200
        deny(follow)
    other = frames(c, "hello", thread=thread)
    deny(other[-1]["receipt"])
    latest = ask("New issue", None)
    assert c.post("/v1/chat/delete", json=key).status_code == 200
    deny(latest)


def test_stable_spans_and_bounded_window():
    compact = Dialogue((), "DNS TTL. راجع /shop؟ Safari.")
    rows, refs = compact.sources()
    first = Exchange(compact.key, compact.current, "What changed?", "clarification")
    follow = Dialogue((first,), "Now Chrome.")
    newer, bindings = follow.sources()
    assert refs["C2"] == bindings["U2"]
    assert newer[0]["segments"][1]["text"] == "راجع /shop؟"
    assert rows[0]["segments"][-1]["text"] == "Safari."
    assert "Safari" not in repr(follow) + repr(first)
    chat = Chat(uuid4())

    def begin(query, parent=None, mode="auto"):
        return chat.begin(
            ChatTurn(query=query, parent=parent, thread=chat.thread, mode=mode)
        )

    chat.pending = first
    body, snapshot = begin("x" * 2000, first.key, "continue")
    assert not snapshot.history and body.previous_question is None
    for j in range(35):
        chat.pending = Exchange(uuid4(), str(j), None, "references")
        body, snapshot = begin("new", chat.pending.key)
    assert len(snapshot.history) == 30
    assert snapshot.history[0].query == "5"
    assert (
        begin("other", snapshot.history[-1].key, "continue")[0].previous_question
        == "34"
    )
    chat.pending = Exchange(uuid4(), "z" * 1999, "long reply", "clarification")
    assert not begin("why", chat.pending.key)[1].history
    chat.pending = Exchange(uuid4(), "z" * 1999, None, "references")
    assert begin("a", chat.pending.key, "continue")[0].previous_question is None
    with pytest.raises(ValueError):
        Chat(None).begin(ChatTurn(query="new", parent=uuid4()))


@pytest.mark.parametrize(
    ("length", "expected"),
    [(1963, "Error 522"), (1964, None), (1970, None), (2000, None)],
)
def test_continuation_uses_only_complete_visible_exchanges(length, expected):
    root = Exchange(uuid4(), "Error 522", None, "references")
    question = Exchange(uuid4(), "help me", "What is the error?", "clarification")
    chat = Chat(uuid4(), history=(root,), pending=question)
    turn = ChatTurn(
        thread=chat.thread, parent=question.key, mode="continue", query="x" * length
    )
    # Same parent on retry, including an empty interpretation window.
    for _ in range(2):
        body, dialogue = chat.begin(turn)
        visible = (root, question) if expected else (question,) if length < 2000 else ()
        assert dialogue.history == visible
        assert body.previous_question == expected
        assert (
            body.retrieval_query == (expected + "\n" if expected else "") + turn.query
        )
        chat.pending = Exchange(dialogue.key, turn.query, None, "references")


def test_evicted_context_stays_out_of_routing_retrieval_and_drafting(
    integrated, service
):
    c, _, _, _ = integrated
    login(c)
    thread = str(uuid4())
    first = frames(c, "Error 522", thread=thread)
    key = dict(thread=thread, conversation=first[0]["conversation"])
    reply = frames(c, "help me", **key, parent=first[-1]["receipt"])[-1]
    # Fill the window exactly with the clarification and current message.
    query = "x" * (2000 - len("help me") - len(reply["text"]) - 2)
    engine = AsyncMock()
    engine.route.return_value = "search"
    engine.draft.side_effect = TimeoutError
    c.app.state.qualified_engine = engine
    c.app.state.legacy_search_engine = engine
    result = frames(c, query, **key, parent=reply["receipt"], mode="continue")
    rows = engine.route.call_args.kwargs["dialogue"]
    assert [row["role"] for row in rows] == ["user", "assistant", "user"]
    assert rows[0]["segments"][0]["text"] == "help me"
    assert engine.route.call_args.args[0].retrieval_query == query
    assert result[1] == {"event": "search", "used_context": False}
    assert "Error 522" not in repr(service.retriever.search.call_args)
    assert engine.draft.call_args.args[0].history == ()


def test_chain_trims_before_filtering_assistant_and_clarification_text():
    history = (
        Exchange(uuid4(), "Old issue", None, "references"),
        Exchange(uuid4(), "DNS", "Approved reply", "references", linked=True),
        Exchange(uuid4(), "TLS", None, "references", linked=True),
        Exchange(uuid4(), "help", "أي خدمة؟", "clarification"),
        Exchange(uuid4(), "مساعدة", "What happened?", "clarification"),
    )
    size = sum(entry.size + 1 for entry in history[1:])
    chat = Chat(uuid4(), history=history)
    turn = ChatTurn(
        thread=chat.thread,
        parent=history[-1].key,
        mode="continue",
        query="أ" * (2000 - size),
    )
    body, dialogue = chat.begin(turn)
    assert dialogue.history == history[1:]
    assert body.previous_question == "DNS\nTLS"
    body, dialogue = chat.begin(turn.model_copy(update={"query": turn.query + "أ"}))
    assert dialogue.history == history[2:]
    assert body.previous_question == "TLS"


def test_legacy_cannot_select_an_evicted_source_or_bypass_the_window():
    first = Exchange(uuid4(), "Error 522", "More details", "references")
    second = Exchange(uuid4(), "DNS", None, "references", linked=True)
    chat = Chat(None, history=(first,), pending=second)
    for previous in ("Error 522", "Error 522\nDNS"):
        with pytest.raises(ValueError):
            chat.begin(ChatTurn(query="x" * 1980, previous_question=previous))
        assert chat.pending is second and chat.history == (first,)
    body, dialogue = chat.begin(ChatTurn(query="x" * 1980, previous_question="DNS"))
    assert dialogue.history == (second,)
    assert body.previous_question == "DNS"
    body, dialogue = chat.begin(
        ChatTurn(query="short", previous_question="Error 522\nDNS")
    )
    assert body.previous_question == "Error 522\nDNS"
    assert dialogue.history == (first, second)


def test_interrupted_and_superseded_streams_do_not_commit():
    async def check():
        req = Mock()
        state = req.app.state
        state.qualified_engine = None
        state.monitoring = False
        chats = Chats()
        thread = str(uuid4())

        async def start(q, **kw):
            response = await chats.handle(
                "turn",
                json.dumps(dict(query=q, thread=thread, **kw)),
                req,
                lambda: True,
            )
            return response.body_iterator

        old = await start("DNS")
        handle = json.loads(await anext(old))["conversation"]
        key = dict(conversation=handle)
        assert json.loads(await anext(old))["event"] == "search"
        fresh = await start("hello", mode="fresh", **key)
        assert not [item async for item in old]
        state.chat_search.assert_not_called()
        await anext(fresh)
        await fresh.aclose()
        chat = next(iter(chats.live.values()))
        assert not chat.pending and not chat.history
        # Terminal reply generated but never acknowledged by the browser.
        abandoned = await start("help me", **key)
        async for _ in abandoned:
            pass
        assert chat.pending
        engine = AsyncMock()
        engine.route.return_value = "greeting"
        state.qualified_engine = engine
        next_stream = await start("hello", **key)
        async for _ in next_stream:
            pass
        assert len(engine.route.call_args.kwargs["dialogue"]) == 1

    asyncio.run(check())
