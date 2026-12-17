"""Bilingual, server-side Streamlit client for the local Admin dashboard."""

from dataclasses import dataclass, replace
from html import escape
from time import monotonic

import streamlit as st

from supportiq import dashboard_client as client
from supportiq.dashboard_auth import IDLE_SECONDS
from supportiq.schemas.dashboard import (
    ArtifactUnavailable,
    DashboardReceiptViews,
    DashboardStatus,
    Fraction,
    OperationalMeasurement,
)

_SESSION = "_dashboard_owner_session"
_REVALIDATE_SECONDS = 30

_STYLE = """
<style>
.stApp { background: #eef4f4; color: #153237; }
.stMainBlockContainer { max-width: 74rem; padding-top: 3.2rem; }
[data-testid="stRadio"] [role="radiogroup"] { flex-wrap: wrap; gap: .3rem 1rem; }
[data-testid="stRadio"] label { min-height: 2.3rem; }
[data-testid="stRadio"] label:has(input:focus-visible) {
    outline: 3px solid #007569; outline-offset: 3px; border-radius: .35rem;
}
.dash-head { background: #123238; color: #f8fcfc; padding: 1.7rem 2rem;
    border: 1px solid #294b50; border-radius: 1rem; }
.dash-head p { margin: 0 0 .45rem; font-size: .92rem; color: #bbdedc; }
.dash-head h1 { color: inherit; margin: 0; padding: 0; line-height: 1.14;
    font-size: clamp(1.55rem, 4.5vw, 2.65rem); }
.dash-body { color: #173337; line-height: 1.55; }
.dash-body h2, .dash-body h3 { color: #173337; padding: 0; }
.dash-body h2 { font-size: 1.6rem; margin: .85rem 0 .35rem; }
.dash-body h3 { font-size: 1.13rem; margin: .5rem 0 .65rem; }
.dash-body p { margin: 0 0 .7rem; }
.dash-body [dir="ltr"], .dash-body bdi { unicode-bidi: isolate; }
.dash-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 13rem), 1fr));
    gap: .75rem; margin: .85rem 0; }
.dash-card, .dash-panel, .dash-notice { background: #fff; border: 1px solid #cbdcdd;
    border-radius: .8rem; padding: 1rem 1.15rem; margin: 0 0 .7rem; }
.dash-card { margin: 0; }
.dash-card strong { display: block; margin: .12rem 0; font-size: 1.65rem; line-height: 1.25;
    font-variant-numeric: tabular-nums; color: #0e514b; }
.dash-card span, .dash-muted { color: #415e63; }
.dash-notice { border-inline-start: .3rem solid #738d91; }
.dash-notice strong { display: inline-block; margin-inline-end: .5rem; }
.dash-chart { margin: .7rem 0 1.05rem; display: grid; gap: .65rem; }
.dash-chart-row { display: grid; grid-template-columns: minmax(6rem, 23%) 1fr;
    align-items: center; gap: .85rem; }
.dash-bars { display: grid; gap: .23rem; }
.dash-track { background: #ebf2f2; height: .55rem; border-radius: .4rem; overflow: hidden; }
.dash-fill { display: block; height: 100%; border-radius: inherit; background: #007568; }
.dash-fill.baseline { background: repeating-linear-gradient(135deg,#48666c 0 4px,#82999d 4px 7px); }
.dash-legend { display: flex; flex-wrap: wrap; gap: .35rem 1.2rem; margin: .45rem 0; }
.dash-legend i { display: inline-block; inline-size: 1.25rem; block-size: .52rem;
    margin-inline-end: .35rem; vertical-align: middle; }
.dash-table { width: 100%; border-collapse: collapse; font-size: .91rem; }
.dash-table caption { text-align: start; font-weight: 650; padding: .3rem 0 .45rem; }
.dash-table th, .dash-table td { text-align: start; padding: .44rem .52rem;
    border-block-end: 1px solid #e2ebeb; overflow-wrap: anywhere; }
.dash-table thead { background: #eaf3f2; }
.dash-table tbody th { font-weight: 550; }
.dash-source { margin: .65rem 0; font-size: .89rem; }
.dash-source summary { cursor: pointer; font-weight: 650; padding: .25rem 0; }
.dash-source dl { margin: .55rem 0; }
.dash-source dt { font-weight: 600; }
.dash-source dd { margin-inline-start: 0; margin-block-end: .42rem; }
.dash-source code { display: inline-block; overflow-wrap: anywhere; max-width: 100%; color: #24484b; }
[data-testid="stMainBlockContainer"]:has(.dash-head[dir="rtl"]) {
    direction: rtl; text-align: start;
}
[data-testid="stMainBlockContainer"]:has(.dash-head[dir="rtl"]) .stForm input {
    direction: ltr; text-align: left;
}
@media (max-width: 550px) {
    .stMainBlockContainer { padding-top: 2.5rem; }
    .dash-head, .dash-panel { padding: 1rem; }
    .dash-chart-row { grid-template-columns: 1fr; gap: .15rem; }
    .dash-table { font-size: .83rem; }
    .dash-table th, .dash-table td { padding: .35rem .27rem; }
}
</style>
"""


@dataclass(frozen=True)
class Language:
    code: str

    @property
    def direction(self) -> str:
        return "rtl" if self.code == "ar" else "ltr"

    def __call__(self, english: str, arabic: str) -> str:
        return arabic if self.code == "ar" else english


@dataclass(frozen=True, repr=False)
class OwnerSession:
    token: str
    absolute: float
    idle: float


def _body(language: Language, content: str) -> None:
    st.html(
        f'<section class="dash-body" lang="{language.code}" dir="{language.direction}">{content}</section>'
    )


def _card(label: str, value: str, annotation: str) -> str:
    return (
        f'<div class="dash-card"><span>{escape(label)}</span>'
        f"<strong><bdi>{escape(value)}</bdi></strong><small>{escape(annotation)}</small></div>"
    )


def _notice(label: str, detail: str) -> str:
    return (
        f'<p class="dash-notice"><strong>{escape(label)}</strong>{escape(detail)}</p>'
    )


def _table(caption: str, columns: tuple[str, ...], rows: list[tuple[str, ...]]) -> str:
    table = (
        f'<table class="dash-table"><caption>{escape(caption)}</caption><thead><tr>'
        + "".join(f'<th scope="col">{escape(column)}</th>' for column in columns)
        + "</tr></thead><tbody>"
    )
    for label, *values in rows:
        table += (
            f'<tr><th scope="row"><bdi>{escape(label)}</bdi></th>'
            + "".join(f"<td><bdi>{escape(value)}</bdi></td>" for value in values)
            + "</tr>"
        )
    return table + "</tbody></table>"


def _source(language: Language, items: tuple[tuple[str, str], ...]) -> str:
    return (
        f'<details class="dash-source"><summary>{language("Provenance", "مصدر القياس")}</summary><dl>'
        + "".join(
            f'<dt>{escape(label)}</dt><dd><code dir="ltr">{escape(value)}</code></dd>'
            for label, value in items
        )
        + "</dl></details>"
    )


def _date_note(language: Language) -> str:
    return language(
        "The verified receipt has no measurement timestamp.",
        "لا يتضمن سجل القياس المتحقق منه تاريخًا للقياس.",
    )


def _ratio(value: Fraction) -> str:
    return f"{value.numerator:,} / {value.denominator:,}"


def _percent(value: Fraction) -> float:
    return 100 * value.numerator / value.denominator


def _score(value: Fraction) -> str:
    return f"{_ratio(value)} ({_percent(value):.1f}%)"


def _artifact_missing(language: Language) -> str:
    return _notice(
        language("Unavailable", "غير متاح"),
        language("This receipt could not be verified.", "تعذّر التحقق من سجل القياس."),
    )


def _overview(
    language: Language, status: DashboardStatus, metric: OperationalMeasurement
) -> None:
    title = language("Overview", "نظرة عامة")
    cohort = (
        f"{metric.cohort.week_start_utc.isoformat()} → "
        f"{metric.cohort.end_exclusive_utc.isoformat()} UTC"
    )
    content = (
        f"<h2>{title}</h2>"
        f'<p class="dash-muted">{language("Operational · Fixed weekly cohort", "تشغيلي · فترة أسبوعية ثابتة")}</p>'
        f'<p><bdi dir="ltr">{escape(cohort)}</bdi> · '
        f"{language('End date excluded', 'تاريخ النهاية غير مشمول')}</p>"
        '<div class="dash-grid">'
        + _card(
            language("Dashboard API", "واجهة لوحة المتابعة"),
            language("Ready", "جاهزة"),
            language(
                "Local Admin session verified", "تم التحقق من جلسة المسؤول المحلية"
            ),
        )
        + _card(
            language("Persistence", "تخزين البيانات"),
            language("Configured", "مهيّأ")
            if status.persistence == "configured"
            else language("Disabled", "معطّل"),
            language("Dashboard database configuration", "إعداد قاعدة بيانات اللوحة"),
        )
        + "</div>"
    )
    if metric.value is None:
        states = {
            "suppressed": (
                language("Suppressed", "محجوب"),
                language(
                    "No counts are released for this cohort.",
                    "لا تُعرض أعداد لهذه الفترة.",
                ),
            ),
            "disabled": (
                language("Disabled", "معطّل"),
                language(
                    "Operational measurement requires optional persistence.",
                    "يتطلب القياس التشغيلي تفعيل تخزين البيانات الاختياري.",
                ),
            ),
            "unavailable": (
                language("Unavailable", "غير متاح"),
                language(
                    "A current operational result could not be verified.",
                    "تعذّر التحقق من نتيجة تشغيلية حديثة.",
                ),
            ),
        }
        content += _notice(*states[metric.state])
    else:
        content += (
            '<div class="dash-grid">'
            + _card(
                language("No eligible evidence", "لا توجد أدلة مؤهلة"),
                f"{_percent(metric.value):.1f}%",
                language(
                    "Share of persisted searches", "النسبة من عمليات البحث المسجّلة"
                ),
            )
            + _card(
                language(
                    "No-evidence outcomes / recorded searches",
                    "نتائج بلا أدلة / عمليات البحث المسجّلة",
                ),
                _ratio(metric.value),
                language(
                    "Counts from the same verified cohort",
                    "أعداد من الفترة نفسها بعد التحقق",
                ),
            )
            + "</div>"
        )
    content += f'<p class="dash-muted">{language("A no-evidence outcome does not establish a knowledge gap. User-reported missing detail is a separate feedback signal.", "غياب الأدلة لا يثبت وجود فجوة معرفية. بلاغ المستخدم عن نقص التفاصيل إشارة مستقلة.")}</p>'
    _body(language, content)


def _retrieval(language: Language, view: DashboardReceiptViews) -> None:
    content = (
        f"<h2>{language('Retrieval Quality', 'جودة الاسترجاع')}</h2>"
        f'<p class="dash-muted">{language("Historical development · Verified replay", "تجربة تطوير سابقة · إعادة تقييم متحقق منها")}</p>'
    )
    receipt = view.retrieval
    if isinstance(receipt, ArtifactUnavailable):
        _body(language, content + _artifact_missing(language))
        return
    slices = {
        "overall": language("Overall", "الإجمالي"),
        "straightforward": language("Straightforward", "أسئلة مباشرة"),
        "multi_document": language("Multi-document", "متعددة المستندات"),
        "en": language("English", "الإنجليزية"),
        "msa": language("Modern Standard Arabic", "العربية الفصحى"),
        "ar_jo": language("Jordanian Arabic", "العربية الأردنية"),
        "ar_en_mixed": language(
            "Mixed Arabic–English", "العربية والإنجليزية المختلطتان"
        ),
    }
    coverage = receipt.coverage
    baseline = language(
        f"Baseline {receipt.baseline_budget:,}",
        f"خط الأساس {receipt.baseline_budget:,}",
    )
    promoted = language(
        f"Promoted {receipt.promoted_budget:,}", f"المعتمد {receipt.promoted_budget:,}"
    )
    chart_title = language("Complete evidence coverage", "تغطية الأدلة المطلوبة كاملةً")
    content += (
        '<div class="dash-grid">'
        + _card(
            slices["overall"],
            _score(coverage["overall"].promoted),
            language("Answerable formulations", "الصياغات القابلة للإجابة"),
        )
        + _card(
            slices["multi_document"],
            _score(coverage["multi_document"].promoted),
            language(
                "Answerable formulations across documents",
                "صياغات قابلة للإجابة عبر عدة مستندات",
            ),
        )
        + _card(
            language("Evidence available", "الأدلة متاحة"),
            _ratio(receipt.promoted_evidence_availability),
            language("All development formulations", "جميع صياغات مجموعة التطوير"),
        )
        + "</div>"
    )
    content += (
        f'<section class="dash-panel"><h3>{chart_title}</h3><div class="dash-legend">'
    )
    content += (
        f'<span><i class="dash-fill baseline" aria-hidden="true"></i>{baseline}</span>'
        f'<span><i class="dash-fill" aria-hidden="true"></i>{promoted}</span></div>'
        f'<div class="dash-chart" aria-hidden="true">'
    )
    for key, label in slices.items():
        scores = coverage[key]
        content += (
            f'<div class="dash-chart-row"><span>{label}</span><div class="dash-bars">'
            f'<div class="dash-track"><span class="dash-fill baseline" style="width:{_percent(scores.baseline):.2f}%"></span></div>'
            f'<div class="dash-track"><span class="dash-fill" style="width:{_percent(scores.promoted):.2f}%"></span></div>'
            "</div></div>"
        )
    content += "</div>" + _table(
        chart_title,
        (language("Slice", "الفئة"), baseline, promoted),
        [
            (label, _score(coverage[key].baseline), _score(coverage[key].promoted))
            for key, label in slices.items()
        ],
    )
    content += (
        f"<p>{language('Paired gains / losses', 'حالات التحسّن / التراجع')} "
        f'<bdi dir="ltr">{receipt.paired_gains} / {receipt.paired_losses}</bdi>. '
        f"{language('Coverage measures retrieved evidence.', 'يقيس هذا المؤشر الأدلة المسترجعة.')}</p>"
        f'<p class="dash-muted">{language(f"{receipt.scenario_groups} scenarios in {receipt.scenario_families} families with paired language formulations.", f"{receipt.scenario_groups} سيناريو ضمن {receipt.scenario_families} عائلة، بصياغات لغوية مترابطة.")}</p></section>'
    )
    content += (
        '<section class="dash-panel">'
        + _table(
            language("Historical warm HTTP p95", "المئين 95 لزمن HTTP بعد الإحماء"),
            (
                language("Profile", "الملف"),
                language("Warm / total requests", "طلبات بعد الإحماء / الإجمالي"),
                "p95 · ms",
            ),
            [
                (
                    label,
                    f"{arm.warm_requests} / {arm.requests}",
                    f"{arm.warm_http_p95_ms:.2f}",
                )
                for label, arm in (
                    (baseline, receipt.baseline_latency),
                    (promoted, receipt.promoted_latency),
                )
            ],
        )
        + "</section>"
    )
    content += f'<p class="dash-muted">{_date_note(language)}</p>'
    content += _source(
        language,
        (
            (language("Benchmark", "مجموعة الاختبار"), receipt.benchmark_version),
            (
                language("Benchmark SHA-256", "بصمة مجموعة الاختبار"),
                receipt.benchmark_sha256,
            ),
            (language("Release", "الإصدار"), receipt.release_id),
            (language("Scorer", "أداة التقييم"), receipt.scorer_version),
            (
                language("Baseline profile SHA-256", "بصمة ملف خط الأساس"),
                receipt.baseline_profile_sha256,
            ),
            (
                language("Promoted profile SHA-256", "بصمة الملف المعتمد"),
                receipt.promoted_profile_sha256,
            ),
            (
                language("Replay receipt SHA-256", "بصمة سجل إعادة التقييم"),
                receipt.receipt_sha256,
            ),
            (
                language("Comparison receipt SHA-256", "بصمة سجل المقارنة"),
                receipt.comparison_sha256,
            ),
        ),
    )
    _body(language, content)


def _knowledge(language: Language, view: DashboardReceiptViews) -> None:
    content = (
        f"<h2>{language('Knowledge Review', 'مراجعة فجوات المعرفة')}</h2>"
        f'<p class="dash-muted">{language("Synthetic evaluation · Historical results", "تقييم اصطناعي · نتائج سابقة")}</p>'
    )
    grouping = view.grouping
    if isinstance(grouping, ArtifactUnavailable):
        _body(language, content + _artifact_missing(language))
        return
    content += _notice(
        language("Automated merge rejected", "رُفض الدمج الآلي"),
        language(
            "Synthetic labels are pending independent human validation.",
            "التسميات الاصطناعية بانتظار تحقق بشري مستقل.",
        ),
    )
    content += (
        '<div class="dash-grid">'
        + _card(
            language("Merge precision", "دقة الدمج"),
            _score(grouping.precision),
            language("Correct / proposed pairs", "الأزواج الصحيحة / المقترحة"),
        )
        + _card(
            language("Eligible-pair recall", "استرجاع الأزواج المؤهلة"),
            _score(grouping.eligible_pair_recall),
            language(
                "Correct / reference true pairs",
                "الأزواج الصحيحة / الصحيحة بحسب المرجع",
            ),
        )
        + _card(
            language("False merges", "عمليات دمج خاطئة"),
            str(grouping.false_merges),
            language(
                f"{grouping.observations} synthetic observations",
                f"{grouping.observations} ملاحظة اصطناعية",
            ),
        )
        + "</div>"
    )
    content += (
        '<section class="dash-panel">'
        + _table(
            language("Offline grouping profile", "قياسات التجميع دون اتصال"),
            (language("Metric", "المقياس"), language("Result", "النتيجة")),
            [
                (
                    language("Synthetic rows", "صفوف اصطناعية"),
                    f"{grouping.benchmark_rows:,}",
                ),
                (
                    language("Elapsed time", "الزمن المنقضي"),
                    f"{grouping.grouping_seconds:.3f} s",
                ),
                (
                    language(
                        "Working-set increase, upper bound",
                        "الحد الأعلى لزيادة الذاكرة المستخدمة",
                    ),
                    f"{grouping.additional_working_set_mib_upper_bound:.2f} MiB",
                ),
            ],
        )
        + "</section>"
    )
    content += f"<p>{language('Confirm a corpus gap through Admin review and pinned evidence. This page reports no operational gap count.', 'يتطلب تأكيد فجوة في المجموعة مراجعة المسؤول وأدلة مثبّتة. لا تعرض هذه الصفحة أعداد الفجوات التشغيلية.')}</p>"
    content += f'<p class="dash-muted">{_date_note(language)}</p>'
    content += _source(
        language,
        (
            (
                language("Acceptance receipt SHA-256", "بصمة سجل التقييم"),
                grouping.acceptance_sha256,
            ),
            (
                language("Dataset freeze SHA-256", "بصمة مجموعة البيانات المثبّتة"),
                grouping.dataset_freeze_sha256,
            ),
            (
                language("Performance receipt SHA-256", "بصمة سجل الأداء"),
                grouping.performance_sha256,
            ),
        ),
    )
    _body(language, content)


def _corpus(language: Language, view: DashboardReceiptViews) -> None:
    content = (
        f"<h2>{language('Corpus &amp; Experiments', 'مجموعة المعرفة والتجارب')}</h2>"
    )
    corpus = view.corpus
    if isinstance(corpus, ArtifactUnavailable):
        content += _artifact_missing(language)
    else:
        content += (
            '<div class="dash-grid">'
            + _card(
                language("Articles", "المقالات"),
                f"{corpus.articles:,}",
                language("Pinned release manifest", "بيان الإصدار المثبّت"),
            )
            + _card(
                language("Chunks", "المقاطع"),
                f"{corpus.chunks:,}",
                language("Pinned release manifest", "بيان الإصدار المثبّت"),
            )
            + _card(
                language("Restricted chunks", "المقاطع المقيّدة"),
                _ratio(corpus.restricted_chunks),
                language(
                    f"Restricted articles {_ratio(corpus.restricted_articles)}",
                    f"المقالات المقيّدة {_ratio(corpus.restricted_articles)}",
                ),
            )
            + "</div>"
        )
        content += f'<p class="dash-muted">{language("Manifest verified. Local bundle integrity is a separate check.", "تم التحقق من بيان الإصدار. سلامة الحزمة المحلية تتطلب فحصًا مستقلًا.")}</p>'
        content += _source(
            language,
            (
                (language("Release", "الإصدار"), corpus.release_id),
                (
                    language("Upstream revision", "مراجعة المصدر"),
                    corpus.upstream_commit,
                ),
                (
                    language("Manifest SHA-256", "بصمة بيان الإصدار"),
                    corpus.manifest_sha256,
                ),
            ),
        )
    content += '<section class="dash-panel">'
    content += f"<h3>{language('Historical generator experiments', 'تجارب التوليد السابقة')}</h3>"
    for title, study in (
        (language("Local feasibility", "جدوى النماذج المحلية"), view.local_generation),
        (language("Groq feasibility", "جدوى نماذج Groq"), view.groq_generation),
    ):
        if isinstance(study, ArtifactUnavailable):
            content += _notice(
                title, language("Receipt unavailable", "سجل القياس غير متاح")
            )
        else:
            content += _table(
                title,
                (
                    language("Model", "النموذج"),
                    language("Correct / evaluated", "الصحيحة / المقيّمة"),
                    language("Arm", "مسار التجربة"),
                ),
                [
                    (
                        row.model,
                        _score(row.correctness),
                        language("Complete", "مكتمل")
                        if row.complete_arm
                        else language("Incomplete", "غير مكتمل"),
                    )
                    for row in study.drafts
                ],
            )
            content += _source(
                language,
                (
                    (
                        language("Receipt SHA-256", "بصمة سجل القياس"),
                        study.receipt_sha256,
                    ),
                ),
            )
    content += f'<p class="dash-muted">{_date_note(language)}</p></section>'
    content += _notice(
        language("Disabled", "معطّل"),
        language("Runtime generation", "التوليد في بيئة التشغيل"),
    )
    content += _notice(
        language("Unavailable", "غير متاح"),
        language("Runtime generation metrics", "مقاييس التوليد في بيئة التشغيل"),
    )
    content += _notice(
        language("Pending", "قيد الانتظار"),
        language("Independent adjudication", "التقييم المستقل"),
    )
    content += _notice(
        language("Deferred", "مؤجل"),
        language("Held-out evaluation", "التقييم على مجموعة الاختبار المعزولة"),
    )
    _body(language, content)


def _sign_out() -> None:
    session = st.session_state.pop(_SESSION, None)
    if session is not None:
        try:
            client.sign_out(session.token)
        except client.DashboardRejected:
            # Local erasure does not depend on reaching the API.
            pass


def _activity() -> None:
    session = st.session_state.get(_SESSION)
    if session is not None:
        moment = monotonic()
        if moment < min(session.idle, session.absolute):
            st.session_state[_SESSION] = replace(session, idle=moment + IDLE_SECONDS)


@st.fragment(run_every=_REVALIDATE_SECONDS)
def _authenticated(language: Language) -> None:
    session = st.session_state.get(_SESSION)
    if session is None:
        st.rerun()
    pages = {
        "overview": language("Overview", "نظرة عامة"),
        "retrieval": language("Retrieval Quality", "جودة الاسترجاع"),
        "knowledge": language("Knowledge Review", "مراجعة فجوات المعرفة"),
        "corpus": language("Corpus & Experiments", "مجموعة المعرفة والتجارب"),
    }
    page = st.radio(
        language("Dashboard page", "صفحة اللوحة"),
        list(pages),
        format_func=pages.__getitem__,
        horizontal=True,
        key="dashboard_page",
        on_change=_activity,
    )
    with st.container(horizontal=True):
        st.button(language("Refresh", "تحديث"), on_click=_activity)
        st.button(language("Sign out", "تسجيل الخروج"), on_click=_sign_out)
    if _SESSION not in st.session_state:
        st.rerun()
    if monotonic() >= min(session.absolute, session.idle):
        _sign_out()
        st.rerun()
    try:
        status = client.status(session.token)
        if page == "overview":
            metric = client.operations(session.token)
            if metric.metric != "no_eligible_evidence_rate":
                raise client.DashboardRejected(503)
        else:
            receipts = client.evaluation(session.token)
    except client.DashboardRejected:
        # Full rerun removes the protected fragment and its buttons from the page.
        _sign_out()
        st.session_state["_dashboard_verification_failed"] = True
        st.rerun()
    if monotonic() >= min(session.absolute, session.idle):
        _sign_out()
        st.rerun()
    if page == "overview":
        _overview(language, status, metric)
    else:
        {"retrieval": _retrieval, "knowledge": _knowledge, "corpus": _corpus}[page](
            language, receipts
        )


def render() -> None:
    st.set_page_config(page_title="SupportIQ · Quality & Knowledge", layout="wide")
    code = st.radio(
        "Language / اللغة",
        ("en", "ar"),
        format_func={"en": "English", "ar": "العربية"}.__getitem__,
        horizontal=True,
        key="dashboard_language",
        on_change=_activity,
    )
    language = Language(code)
    st.html(_STYLE)
    st.html(
        f'<header class="dash-head" lang="{code}" dir="{language.direction}">'
        f'<p><bdi dir="ltr">SupportIQ</bdi> · {language("Admin dashboard", "لوحة المسؤول")}</p>'
        f"<h1>{language('Quality &amp; Knowledge', 'الجودة والمعرفة')}</h1></header>"
    )
    if _SESSION in st.session_state:
        _authenticated(language)
        return
    if st.session_state.pop("_dashboard_verification_failed", False):
        st.warning(
            language(
                "The dashboard session could not be verified. Sign in again.",
                "تعذّر التحقق من جلسة لوحة المتابعة. سجّل الدخول مجددًا.",
            )
        )
    with st.form("dashboard_login", clear_on_submit=True):
        secret = st.text_input(
            language("Admin secret", "رمز المسؤول السري"), type="password", max_chars=64
        )
        submitted = st.form_submit_button(
            language("Sign in", "تسجيل الدخول"), type="primary"
        )
    if submitted:
        started = monotonic()
        try:
            grant = client.sign_in(secret)
        except client.DashboardRejected as error:
            messages = {
                401: language("The Admin secret was rejected.", "رُفض رمز المسؤول."),
                429: language(
                    "Too many attempts. Wait one minute.",
                    "محاولات كثيرة. انتظر دقيقة واحدة.",
                ),
            }
            st.error(
                messages.get(
                    error.status,
                    language(
                        "The local dashboard API is unavailable.",
                        "واجهة لوحة المتابعة المحلية غير متاحة.",
                    ),
                )
            )
        else:
            st.session_state[_SESSION] = OwnerSession(
                grant.token,
                started + grant.expires_in_seconds,
                started + IDLE_SECONDS,
            )
            st.rerun()


if __name__ == "__main__":
    render()
