"""Local Streamlit client for the evidence API."""

from datetime import UTC, datetime
from html import escape
from http.client import HTTPConnection, HTTPException

import streamlit as st
from pydantic import ValidationError

from supportiq.evidence_contracts import (
    EvidenceError,
    EvidenceItem,
    EvidenceQuery,
    EvidenceResult,
    FeedbackReceipt,
    FeedbackSubmission,
    pinned_source_url,
)

MAX_RESPONSE_BYTES = 256 * 1024
COPY = {
    "en": {
        "subtitle": "Search official Cloudflare troubleshooting documentation.",
        "query": "Describe the issue",
        "search": "Find evidence",
        "placeholder": "What does Cloudflare Error 522 mean?",
        "empty": "No eligible evidence was found for this query. Try a specific error code or symptom.",
        "unavailable": "The local retrieval service is unavailable. Check its readiness and try again.",
        "invalid": "Enter a query of 1–2,000 characters.",
        "busy": "The local retriever is busy. Try again in a moment.",
        "timeout": "The search deadline expired. Try again in a moment.",
        "results": "Ranked evidence",
        "official": "Cloudflare documentation",
        "source": "Pinned source and attribution",
        "feedback": "Feedback",
        "feedback_code": "How useful was this search?",
        "feedback_citation": "Evidence item (optional)",
        "feedback_general": "Overall search",
        "feedback_submit": "Send feedback",
        "feedback_required": "Choose a feedback option.",
        "feedback_saved": "Feedback saved.",
        "feedback_expired": "This feedback link is no longer available. Search again to leave feedback.",
        "feedback_unknown": "Could not confirm feedback. Retry with the same choices.",
        "feedback_conflict": "Different feedback was already saved for this search.",
        "feedback_invalid_citation": "Select an evidence item from this search.",
        "useful": "Useful",
        "irrelevant_evidence": "Evidence was irrelevant",
        "missing_detail": "Missing detail",
        "wrong_language": "Language mismatch",
        "citation_issue": "Citation issue",
    },
    "ar": {
        "subtitle": "ابحث في وثائق Cloudflare الرسمية لاستكشاف المشكلات وإصلاحها.",
        "query": "صِف المشكلة",
        "search": "ابحث عن الأدلة",
        "placeholder": "ماذا يعني خطأ Cloudflare 522؟",
        "empty": "لم يُعثر على أدلة مؤهلة لهذا البحث. جرّب رمز الخطأ أو وصف العَرَض.",
        "unavailable": "خدمة البحث المحلية غير متاحة. تحقّق من جاهزيتها ثم أعد المحاولة.",
        "invalid": "أدخل عبارة بحث من حرف واحد إلى ٢٠٠٠ حرف.",
        "busy": "خدمة البحث المحلية مشغولة. أعد المحاولة بعد قليل.",
        "timeout": "انتهت مهلة البحث. أعد المحاولة بعد قليل.",
        "results": "الأدلة بالترتيب",
        "official": "وثائق Cloudflare",
        "source": "المصدر المثبّت وحقوق النشر",
        "feedback": "تقييم البحث",
        "feedback_code": "ما مدى فائدة هذا البحث؟",
        "feedback_citation": "الدليل المعني (اختياري)",
        "feedback_general": "البحث بشكل عام",
        "feedback_submit": "إرسال التقييم",
        "feedback_required": "اختر تقييمًا لإرساله.",
        "feedback_saved": "تم حفظ التقييم.",
        "feedback_expired": "انتهت صلاحية التقييم لهذا البحث. أعد البحث لإرسال تقييم.",
        "feedback_unknown": "تعذّر تأكيد حفظ التقييم. أعد المحاولة بالخيارات نفسها.",
        "feedback_conflict": "تم حفظ تقييم مختلف لهذا البحث مسبقًا.",
        "feedback_invalid_citation": "اختر دليلًا من نتائج هذا البحث.",
        "useful": "مفيد",
        "irrelevant_evidence": "الأدلة غير مرتبطة بالسؤال",
        "missing_detail": "تفاصيل ناقصة",
        "wrong_language": "اللغة غير مناسبة",
        "citation_issue": "مشكلة في الإحالة إلى المصدر",
    },
}


def request_evidence(query: EvidenceQuery) -> EvidenceResult | EvidenceError | None:
    return _post("/v1/evidence/search", query, EvidenceResult, timeout=12)


def request_feedback(
    body: FeedbackSubmission,
) -> FeedbackReceipt | EvidenceError | None:
    return _post("/v1/feedback", body, FeedbackReceipt, timeout=3)


def _post(path, body, response_type, *, timeout):
    client = HTTPConnection("127.0.0.1", 8000, timeout=timeout)
    try:
        client.request(
            "POST",
            path,
            body.model_dump_json().encode(),
            {"Content-Type": "application/json"},
        )
        with client.getresponse() as response:
            content = response.read(MAX_RESPONSE_BYTES + 1)
            if len(content) <= MAX_RESPONSE_BYTES:
                if response.status == 200:
                    return response_type.model_validate_json(content)
                return EvidenceError.model_validate_json(content)
    except (HTTPException, OSError, ValidationError):
        return None
    finally:
        client.close()
    return None


def evidence_html(item: EvidenceItem) -> str:
    headings = " / ".join(escape(heading) for heading in item.headings)
    return (
        '<article class="supportiq-passage" dir="auto">'
        f'<header><bdi class="supportiq-rank">#{item.rank}</bdi>'
        f"<strong>{escape(item.title)}</strong></header>"
        f'<div class="supportiq-headings">{headings}</div>'
        f'<pre dir="auto">{escape(item.excerpt)}</pre>'
        "</article>"
    )


def render_feedback(result: EvidenceResult, copy: dict[str, str]) -> None:
    grant = result.feedback
    if grant is None:
        return
    status = st.session_state.get("feedback_outcome")
    if status == "saved":
        st.success(copy["feedback_saved"])
        return
    if status == "invalid_feedback_capability" or grant.expires_at <= datetime.now(UTC):
        st.info(copy["feedback_expired"])
        return
    if status == "feedback_conflict":
        st.info(copy["feedback_conflict"])
        return
    ranks = {item.chunk_id: item.rank for item in result.evidence}
    with st.form(f"feedback-{result.request_id}"):
        st.caption(copy["feedback"])
        code = st.selectbox(
            copy["feedback_code"],
            [
                "useful",
                "irrelevant_evidence",
                "missing_detail",
                "wrong_language",
                "citation_issue",
            ],
            index=None,
            format_func=copy.__getitem__,
        )
        citation = (
            st.selectbox(
                copy["feedback_citation"],
                ["", *ranks],
                format_func=lambda key: (
                    f"#{ranks[key]}" if key else copy["feedback_general"]
                ),
            )
            if ranks
            else None
        )
        submitted = st.form_submit_button(copy["feedback_submit"])
    if submitted:
        if code is None:
            st.warning(copy["feedback_required"])
            return
        reply = request_feedback(
            FeedbackSubmission(
                capability=grant.capability, code=code, citation=citation or None
            )
        )
        status = (
            "saved"
            if isinstance(reply, FeedbackReceipt)
            else (reply.code if isinstance(reply, EvidenceError) else "unavailable")
        )
        st.session_state["feedback_outcome"] = status
        if status in {"saved", "invalid_feedback_capability", "feedback_conflict"}:
            st.rerun()
    if status is not None:
        st.warning(
            copy[
                "feedback_invalid_citation"
                if status == "feedback_citation_unavailable"
                else "feedback_unknown"
            ]
        )


def render():
    st.set_page_config(page_title="SupportIQ", page_icon="🔎", layout="centered")
    language = (
        st.radio(
            "Language / اللغة",
            ["en", "ar"],
            horizontal=True,
            format_func={"en": "English", "ar": "العربية"}.get,
        )
        or "en"
    )
    copy = COPY[language]
    direction = "rtl" if language == "ar" else "ltr"
    # All CSS and plain interface text below are controlled by the application.
    st.html(
        """
        <style>
        .stMainBlockContainer { max-width: 54rem; padding-top: 2.6rem; }
        .supportiq-head { border-inline-start: 4px solid #129e93; padding-inline-start: 1rem; }
        .supportiq-head h1 { font-size: 2.45rem; padding: 0; line-height: 1.2; }
        .supportiq-head p { opacity: .78; margin: .55rem 0 1.15rem; }
        .supportiq-passage { border: 1px solid rgba(120,150,150,.35); border-radius: .75rem;
            padding: 1rem 1.2rem; margin-top: .5rem; }
        .supportiq-passage header { display: flex; gap: .65rem; align-items: baseline; }
        .supportiq-rank { color: #08786f; font: bold .9rem monospace; }
        .supportiq-headings { opacity: .73; margin: .35rem 0 .8rem; }
        .supportiq-passage pre { white-space: pre-wrap; overflow-wrap: anywhere;
            unicode-bidi: plaintext; max-height: 21rem; overflow: auto;
            background: rgba(125,145,145,.12); padding: .8rem; border-radius: .45rem; }
        </style>
        """
        + f"<style>.stForm {{ direction: {direction}; }} .stForm textarea {{ unicode-bidi: plaintext; }}</style>"
        + f'<div class="supportiq-head" dir="{direction}"><h1>SupportIQ</h1>'
        + f"<p>{copy['subtitle']}</p></div>"
    )
    with st.form("evidence-search"):
        query = st.text_area(
            copy["query"], placeholder=copy["placeholder"], max_chars=2000
        )
        submitted = st.form_submit_button(copy["search"], type="primary")
    if submitted:
        st.session_state.pop("feedback_outcome", None)
        try:
            validated = EvidenceQuery(query=query)
        except ValidationError:
            st.session_state["last_search"] = EvidenceError(
                code="invalid_request", request_id=""
            )
        else:
            st.session_state["last_search"] = request_evidence(validated)
    if "last_search" not in st.session_state:
        return
    result = st.session_state["last_search"]
    if isinstance(result, EvidenceResult):
        if result.status == "no_eligible_evidence":
            st.info(copy["empty"])
            render_feedback(result, copy)
            return
        st.html(f'<h2 dir="{direction}">{copy["results"]}</h2>')
        st.caption(f"{len(result.evidence)} · {result.retrieval_ms:.0f} ms")
        for item in result.evidence:
            st.html(evidence_html(item))
            st.link_button(copy["official"], str(item.canonical_url))
            with st.expander(copy["source"]):
                st.text(f"{item.attribution} · {item.license}")
                for span in item.source_spans:
                    st.text(f"{span.source.path} · {span.start_line}–{span.end_line}")
                    st.link_button(
                        copy["source"],
                        pinned_source_url(span),
                    )
        render_feedback(result, copy)
        return
    message = {
        "invalid_request": "invalid",
        "busy": "busy",
        "deadline_exceeded": "timeout",
    }.get(result.code if isinstance(result, EvidenceError) else "", "unavailable")
    st.error(copy[message])


if __name__ == "__main__":
    render()
