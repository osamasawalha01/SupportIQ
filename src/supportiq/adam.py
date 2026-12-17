"""Session-private chat. Stream progress and only whole-answer approved claims."""

import asyncio
import json
import re
from collections import deque
from hashlib import sha256
from uuid import uuid4

from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse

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


async def approved(engine, body, result, scope):
    """Only a server-injected qualified engine may draft AND verify. None shipped."""
    evidence = {
        item["evidence_id"]: scope[item["chunk_id"]] for item in result["evidence"]
    }
    history = (
        (HistoryTurn(role="user", content=body.previous_question),)
        if body.previous_question
        else ()
    )
    request = GenerationRequest(
        query=body.query, history=history, evidence=passages(evidence)
    )
    async with asyncio.timeout(25):
        draft = await engine.draft(request)
        if await engine.language_and_safety_ok(request, draft) is not True:
            return []
        if isinstance(draft, ClarificationDraft):
            validate_clarification(draft.question, body.query)
            return [event("clarify", text=draft.question)]
        if not isinstance(draft, AnswerDraft):
            return []
        claims = tuple(draft.claims)
        resolved = resolve_claims(claims, evidence, result["release_id"])
        if assess_support(await engine.verify(request, claims), claims, evidence):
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
            body = EvidenceQuery.model_validate_json(data)
            key = body.conversation
            if key is None:
                key = uuid4()
                if len(self.live) >= 32:
                    del self.live[next(iter(self.live))]
                self.live[key] = deque(maxlen=30)
                body = body.model_copy(update={"conversation": key})
            if key not in self.live:
                raise PermissionError
            return StreamingResponse(
                self.stream(body, request, valid),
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
        if action == "delete":
            del self.live[key]
            return JSONResponse({"deleted": True})
        if action == "feedback":
            vote = FeedbackSubmission.model_validate(payload)
            if sha256(vote.capability.encode()).digest() not in self.live[key]:
                raise PermissionError
            return await state.chat_feedback(vote, request)
        if action != "event" or payload.get("kind") not in ("resolved", "reopened"):
            raise ValueError
        update = ChatEvent(conversation=key, **payload)
        response = await state.chat_event(update, request) if state.monitoring else None
        return response or JSONResponse({"updated": True})

    async def stream(self, body, request, valid):
        key = body.conversation
        state = request.app.state

        def live():
            return valid() and key in self.live

        if not live():
            return
        yield event("start", conversation=str(key), monitoring=state.monitoring)
        lang = query_language(body.query)
        ar = lang in ("ar", "mixed")
        engine = getattr(state, "qualified_engine", None)
        kind = intent(body)
        if engine:
            try:
                async with asyncio.timeout(3):
                    kind = await engine.route(body)
                if kind not in (
                    "greeting",
                    "clarification",
                    "search",
                    "escalate",
                    "unsupported",
                ):
                    raise ValueError
            except Exception:
                if live():
                    yield event("error", code="internal_error")
                return
            if not live():
                return
            if kind in ("unsupported", "escalate"):
                yield event(
                    "clarification",
                    text=(
                        "لا أستطيع تأكيد حل. تواصل مع فريق الدعم مع وصف المشكلة دون معلومات حساسة."
                        if ar
                        else "I can’t verify a solution. Contact support with a description of the issue, leaving out sensitive information."
                    ),
                )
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
                yield event(kind, text=text, unsynced=failed)
            return
        request.state.chat_live = live
        yield event("search")
        if not live():
            return
        response = await state.chat_search(body, request)
        if not live():
            return
        result = json.loads(response.body)
        if response.status_code != 200:
            yield event("error", code=result["code"])
            return
        if engine and result["evidence"]:
            yield event("verify")
            try:
                frames = await approved(
                    engine, body, result, state.worker.service.scope
                )
            except Exception:
                frames = [event("unavailable")]
            for frame in frames:
                if not live():
                    return
                yield frame
        if not live():
            return
        if grant := result.get("feedback"):
            self.live[key].append(sha256(grant["capability"].encode()).digest())
        for item in result["evidence"]:
            del item["excerpt"]
        yield event("references", data=result)
