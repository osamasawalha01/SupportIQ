"""Session-private chat. Stream progress and only whole-answer approved claims."""

import asyncio
import json
import re
from hashlib import sha256
from uuid import uuid4

from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse

from supportiq.chat_history import Chat, ChatTurn, Exchange
from supportiq.evidence_contracts import ChatEvent, EvidenceQuery, FeedbackSubmission
from supportiq.evidence_feedback import query_language
from supportiq.generation import (
    AnswerDraft,
    ClarificationDraft,
    GenerationRequest,
    HistoryTurn,
)
from supportiq.rag_evidence import (
    assess_support,
    passages,
    resolve_claims,
    validate_clarification,
)
from supportiq.semantic_context import ContextualClarification, Selection, project


def protect(app, lookup):
    @app.middleware("http")
    async def protect_routes(request, call_next):
        path = request.url.path
        if path in ("/v1/evidence/search", "/v1/conversation/events", "/v1/feedback"):
            return JSONResponse({"error": "forbidden"}, 403)
        if path.startswith(("/ar/dashboard", "/en/dashboard")):
            _, session = lookup(request)
            if session and session.user:
                return RedirectResponse(path[:3], headers={"Cache-Control": "no-store"})
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response


def event(kind, **values):
    return json.dumps({"event": kind, **values}, ensure_ascii=False) + "\n"


def intent(body):
    # Bounded social/clarification fallback only. No technical answer rules.
    text = re.sub("[\u064b-\u065fـ]", "", body.query.lower())
    text = re.sub("[أإآ]", "ا", " ".join(text.split()).rstrip("?!؟.,،"))
    if re.fullmatch(
        r"hi(?: there)?|hey|hello|good (?:morning|evening|afternoon)|مرحبا+|اهلا(?: وسهلا)?|هلا+|السلام عليكم(?: ورحمة الله(?: وبركاته)?)?|صباح الخير|مساء الخير|يعطيك العافية",
        text,
    ):
        return "greeting"
    if (
        not any(c.isalnum() for c in text)
        or re.fullmatch(
            r"help(?: me)?|i need help|it (?:doesn't|does not) work|مساعدة|ساعدني|بدي مساعدة|مش شغال|لا يعمل",
            text,
        )
        or (
            not body.previous_question
            and re.fullmatch("why|how|ليش|لماذا|وبعدين|شو اعمل|كيف احلها", text)
        )
    ):
        return "clarification"
    return "search"


async def select_context(body, dialogue, selection, attempt, accept):
    """Never fall back to the search chain after a rejected selection."""
    try:
        preview = project(dialogue, attempt, selection)
        candidate = EvidenceQuery(
            query=dialogue.current,
            conversation=body.conversation,
            previous_question=preview.previous_question,
        )
    except ValueError:
        return None
    if accept is None or await accept(preview) is not True:
        return None
    return preview, candidate


def customer_history(previous_question):
    return (
        (HistoryTurn(role="user", content=previous_question),)
        if previous_question
        else ()
    )


async def review_question(engine, proposal, dialogue, attempt, accept, live):
    """Never give a question approval search authority or use legacy context."""
    question = proposal.question
    if (
        accept is None
        or type(proposal.selection) is not Selection
        or type(question) is not str
    ):
        return None
    preview = project(dialogue, attempt, proposal.selection)
    draft = ClarificationDraft(
        outcome="clarify", claims=[], question=question, reason=None
    )
    EvidenceQuery.validate_query(question)
    validate_clarification(question, dialogue.current)
    request = GenerationRequest(
        query=dialogue.current, history=customer_history(preview.previous_question)
    )
    if await engine.language_and_safety_ok(request, draft) is not True or not live():
        return None
    if draft.question != question or await accept(preview, question) is not True:
        return None
    return question


async def approved(engine, body, result, scope, live, context):
    """Only a server-injected qualified engine may draft AND verify. None shipped."""
    evidence = {
        item["evidence_id"]: scope[item["chunk_id"]] for item in result["evidence"]
    }
    request = GenerationRequest(
        query=body.query,
        history=customer_history(body.previous_question),
        evidence=passages(evidence),
    )
    async with asyncio.timeout(25):
        draft = await engine.draft(request)
        if (
            not live()
            or await engine.language_and_safety_ok(request, draft) is not True
        ):
            return []
        if isinstance(draft, ClarificationDraft):
            validate_clarification(draft.question, body.query)
            return [event("clarify", text=draft.question)]
        if not isinstance(draft, AnswerDraft):
            return []
        claims = tuple(draft.claims)
        resolved = resolve_claims(claims, evidence, result["release_id"])
        if not live():
            return []
        review = {"context": context} if context is not None else {}
        if assess_support(
            await engine.verify(request, claims, **review), claims, evidence
        ):
            return []
        return [
            event("claim", text=c.text, refs=[ref.evidence_id for ref in c.citations])
            for c in resolved
        ]


class Chats:
    def __init__(self):
        self.live = {}

    async def handle(self, action, data, request, valid):
        state = request.app.state
        if action == "turn":
            turn = ChatTurn.model_validate_json(data)
            key = turn.conversation
            if key is None:
                key = uuid4()
                chat = Chat(turn.thread)
                body, dialogue = chat.begin(
                    turn.model_copy(update={"conversation": key})
                )
                if len(self.live) >= 32:
                    del self.live[next(iter(self.live))]
                self.live[key] = chat
            elif key in self.live:
                chat = self.live[key]
                body, dialogue = chat.begin(turn)
            else:
                raise PermissionError
            return StreamingResponse(
                self.stream(body, request, valid, dialogue),
                media_type="application/x-ndjson",
                headers={"Cache-Control": "no-store"},
            )
        if action == "history":
            return JSONResponse({"conversations": [str(k) for k in self.live]})
        payload = json.loads(data)
        if not isinstance(payload, dict):
            raise ValueError
        handle = payload.pop("conversation", None)
        key = next((k for k in self.live if str(k) == handle), None)
        if not key:
            raise PermissionError
        chat = self.live[key]
        if action != "feedback" and payload.pop("thread", None) != (
            str(chat.thread) if chat.thread else None
        ):
            raise PermissionError
        if action == "delete":
            if payload:
                raise ValueError
            del self.live[key]
            return JSONResponse({"deleted": True})
        if action == "feedback":
            vote = FeedbackSubmission.model_validate(payload)
            if sha256(vote.capability.encode()).digest() not in chat.grants:
                raise PermissionError
            return await state.chat_feedback(vote, request)
        if action != "event" or payload.get("kind") not in ("resolved", "reopened"):
            raise ValueError
        update = ChatEvent(conversation=key, **payload)
        chat.clear()
        response = await state.chat_event(update, request) if state.monitoring else None
        return response or JSONResponse({"updated": True})

    async def stream(self, body, request, valid, dialogue):
        key = body.conversation
        state = request.app.state
        context = None
        legacy_boundary = False

        def live():
            # A callback can swallow CancelledError while leaving cancellation pending.
            # Inside the routing timeout, asyncio still owns its deadline cancellation.
            task = asyncio.current_task()
            if task is not None and task.cancelling():
                raise asyncio.CancelledError
            return (
                valid() and key in self.live and self.live[key].active == dialogue.key
            )

        def complete(kind, reply, **values):
            self.live[key].pending = Exchange(
                dialogue.key,
                body.query,
                reply,
                kind,
                linked=not legacy_boundary and bool(body.previous_question),
                legacy_boundary=legacy_boundary,
            )
            return event(kind, receipt=str(dialogue.key), **values)

        if not live():
            return
        yield event("start", conversation=str(key), monitoring=state.monitoring)
        if not live():
            return
        lang = query_language(body.query)
        ar = lang in ("ar", "mixed")
        engine = getattr(state, "qualified_engine", None)
        kind = intent(body)
        proposal = question = None
        if engine:
            try:
                async with asyncio.timeout(3) as budget:
                    attempt = object()
                    legacy = getattr(state, "legacy_search_engine", None) is engine
                    rows = dialogue.sources()[0]
                    if legacy:
                        kind = await engine.route(body, dialogue=rows)
                    else:
                        kind = await engine.route(body, dialogue=rows, attempt=attempt)
                    if not live():
                        return
                    accept = getattr(state, "accept_context", None)
                    if type(kind) is ContextualClarification:
                        legacy_boundary = True
                        proposal, kind = kind, "clarification"
                        question = await review_question(
                            engine,
                            proposal,
                            dialogue,
                            attempt,
                            getattr(state, "accept_clarification", None),
                            live,
                        )
                        if (
                            budget.expired()
                            or asyncio.get_running_loop().time() >= budget.when()
                        ):
                            question = None
                    elif type(kind) is Selection:
                        legacy_boundary = True
                        accepted = await select_context(
                            body, dialogue, kind, attempt, accept
                        )
                        if accepted is None:
                            kind = "clarification"
                        else:
                            context, body = accepted
                            kind = "search"
                    elif kind == "search" and (not legacy or accept is not None):
                        legacy_boundary = True
                        kind = "clarification"
                if type(kind) is not str or kind not in (
                    "greeting",
                    "clarification",
                    "search",
                    "escalate",
                    "unsupported",
                ):
                    raise ValueError
            except Exception:
                if proposal is None:
                    if live():
                        yield event("error", code="internal_error")
                    return
                question = None
            if not live():
                return
            if kind in ("unsupported", "escalate"):
                text = (
                    "لا أستطيع تأكيد حل. تواصل مع فريق الدعم مع وصف المشكلة دون معلومات حساسة."
                    if ar
                    else "I can’t verify a solution. Contact support with a description of the issue, leaving out sensitive information."
                )
                yield complete("clarification", text, text=text)
                return
        if kind != "search":
            failed = state.monitoring and bool(
                await state.chat_event(
                    ChatEvent(conversation=key, language=lang, kind=kind), request
                )
            )
            if live():
                text = (
                    (
                        "أهلًا! أنا آدم، مساعد ذكاء اصطناعي. كيف أقدر أساعدك اليوم؟"
                        if ar
                        else "Hi, I’m Adam, an AI assistant. What can I help you troubleshoot?"
                    )
                    if kind == "greeting"
                    else (
                        "ما الخدمة التي تستخدمها؟ ما رسالة الخطأ التي تظهر لك، أو ماذا يحدث عندما تحاول؟"
                        if ar
                        else "Which service are you using? What error do you see, or what happens when you try?"
                    )
                )
                if question is not None and proposal.question is question:
                    text = question
                yield complete(kind, text, text=text, unsynced=failed)
            return
        request.state.chat_live = live
        yield event("search", used_context=bool(body.previous_question))
        if not live():
            return
        response = await state.chat_search(body, request)
        if not live():
            return
        result = json.loads(response.body)
        if response.status_code != 200:
            yield event("error", code=result["code"])
            return
        replies = []
        if engine and result["evidence"]:
            yield event("verify")
            if not live():
                return
            try:
                frames = await approved(
                    engine, body, result, state.worker.service.scope, live, context
                )
            except Exception:
                frames = [event("unavailable")]
            for frame in frames:
                if not live():
                    return
                if text := json.loads(frame).get("text"):
                    replies.append(text)
                yield frame
        if not live():
            return
        if grant := result.get("feedback"):
            self.live[key].grants.append(sha256(grant["capability"].encode()).digest())
        for item in result["evidence"]:
            del item["excerpt"]
        yield complete("references", "\n".join(replies) or None, data=result)
