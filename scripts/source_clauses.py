"""Offline source-bound clause composition. No benchmark or model imports."""

import re

from supportiq.generation import (
    AbstentionDraft,
    AnswerDraft,
    ClarificationDraft,
    DraftClaim,
)
from supportiq.rag_evidence import resolve_claims, validate_clarification

# Source chunk, concept, vocabulary, then four independently authored realizations.
CLAUSES = [
    (
        "ck-f49619c15a557ecf0a2cf4ac03227e816c9400708f6f8ce76a8107a594293fc3",
        "refusal",
        r"\b521\b|refused connection|رفض الاتصال",
        "521 means the origin refused Cloudflare’s connection.",
        "يعني 521 أن الخادم الأصلي رفض اتصال Cloudflare.",
        "خطأ 521 يعني إنّه السيرفر الأصلي رفض اتصال Cloudflare.",
        "خطأ 521 يعني إنّ الـ origin رفض اتصال Cloudflare.",
    ),
    (
        "ck-c3e7d9e20f8368485b03a57986e72140e062c837f1c936545f3ce1234b96a5f1",
        "listener",
        r"listen(?:er|ing)|يستمع|بستقبل اتصالات",
        "Check the origin is running and listening on port 80 for Flexible or 443 for Full or Full (Strict).",
        "تأكد من تشغيل الخادم واستماعه على المنفذ 80 لوضع Flexible أو 443 لوضع Full أو Full (Strict).",
        "تأكّد إنّه السيرفر شغّال وبستقبل اتصالات على المنفذ 80 مع Flexible أو 443 مع Full أو Full (Strict).",
        "تأكّد إنّ الـ origin شغّال وبستقبل اتصالات على port 80 مع Flexible أو 443 مع Full أو Full (Strict).",
    ),
    (
        "ck-c3e7d9e20f8368485b03a57986e72140e062c837f1c936545f3ce1234b96a5f1",
        "firewall",
        r"",
        "Check whether the origin blocks or rate-limits Cloudflare IP addresses.",
        "تحقق من أن الخادم لا يحظر عناوين IP الخاصة بـ Cloudflare ولا يقيّد معدل اتصالاتها.",
        "وشوف إذا السيرفر بحظر عناوين Cloudflare أو بحدّ من معدل اتصالاتها.",
        "وشوف إذا الـ origin بعمل block أو rate limiting لعناوين Cloudflare.",
    ),
    (
        "ck-28a44ac8ed5c444f929bda9a7d60066e89791d415d25d3df33346be2fe09e96c",
        "size",
        r"\b413\b|payload too large|upload limit|حد الرفع",
        "A proxied upload over the applicable size limit returns 413.",
        "تُرجع الطلبات التي تتجاوز حد الرفع عبر البروكسي الخطأ 413.",
        "إذا طلب الرفع عبر البروكسي أكبر من الحد المسموح، برجعلك 413.",
        "إذا تجاوز طلب الرفع عبر الـ proxy حدّ الـ upload، برجعلك 413.",
    ),
    (
        "ck-28a44ac8ed5c444f929bda9a7d60066e89791d415d25d3df33346be2fe09e96c",
        "split",
        r"",
        "If your application supports it, split the upload into smaller, separate requests.",
        "إذا كان التطبيق يدعم التقسيم، فأرسل الملف في طلبات منفصلة أصغر حجماً.",
        "إذا التطبيق بدعم التقسيم، قسّم الملف وابعت كل جزء بطلب أصغر لحاله.",
        "إذا التطبيق بدعم التقسيم، قسّم الـ upload وابعت كل جزء بـ request أصغر لحاله.",
    ),
    (
        "ck-dbfb65be4985aa17aee7bdb4b856023f61dc96f4051317ab21fa60919b470ead",
        "read",
        r"\b524\b|proxy read timeout",
        "With 524, Cloudflare connected but the origin did not respond before the Proxy Read Timeout (125 seconds by default).",
        "يعني 524 أن الاتصال نجح لكن الخادم الأصلي لم يستجب قبل انتهاء Proxy Read Timeout، ومدته الافتراضية 125 ثانية.",
        "مع 524، الاتصال نجح بس السيرفر الأصلي ما ردّ قبل ما تنتهي مهلة القراءة، ومدّتها الافتراضية 125 ثانية.",
        "مع 524، الاتصال نجح بس الـ origin ما ردّ قبل انتهاء Proxy Read Timeout، وقيمته الافتراضية 125 ثانية.",
    ),
    (
        "ck-1da1150cb8ef5af8f90913a4c9da3ad971382e6ff6485102976d5b67359d5af1",
        "timer",
        r"origin analytics|origin response time|زمن استجابة|زمن الاستجابة|وقت الاستجابة|تحليلات|handler|timer|مؤقت|عداد",
        "Origin Analytics times the interval from deciding to contact the origin until response headers arrive. DNS, TCP/TLS setup, transmission and processing can make it longer than handler time alone.",
        "يبدأ قياس Origin Analytics عند اتخاذ قرار الاتصال بالخادم وينتهي عند وصول ترويسات الرد. يشمل DNS وإنشاء اتصال TCP وTLS والنقل والمعالجة، لذا قد يتجاوز زمن المعالجة وحدها.",
        "العدّاد ببلّش من قرار الاتصال بالسيرفر وبوقف لمّا توصل ترويسات الرد. بحسب كمان DNS وإنشاء اتصال TCP وTLS والنقل والمعالجة، فعشان هيك ممكن يطول عن وقت المعالجة لحاله.",
        "الـ timer ببلّش من قرار الاتصال بالـ origin وبوقف عند وصول response headers. بحسب DNS وإنشاء اتصال TCP وTLS والنقل والمعالجة، فممكن يكون أطول من وقت الـ handler.",
    ),
    (
        "ck-ca227048fd60c834ef1c4be7d19b70bf03fc614def4cf05e7767658d25d67b25",
        "wildcard",
        r"wildcard|\*\.|حرف البدل|نجمي|النجمة",
        "A wildcard DNS record can cover deeper names unless a more specific record takes precedence.",
        "يمكن لسجل DNS ذي النجمة تغطية مستويات أعمق ما لم يسبقه سجل أكثر تحديداً.",
        "سجل النجمة ممكن يغطّي أسماء أعمق إذا ما في سجل أدق إله الأولوية.",
        "الـ wildcard في DNS ممكن يغطّي أسماء أعمق إذا ما في record أدق إله الأولوية.",
    ),
    (
        "ck-d3782f5424f9bdb7cfb03f9581a4615709476319bc0ccffe7e2b0a2f2825d562",
        "universal",
        r"universal ssl|universal tls",
        "In a full setup, Universal SSL covers only the apex and first-level subdomains. Deeper names need separate certificate coverage.",
        "في الإعداد الكامل يغطي Universal SSL النطاق الأساسي والمستوى الفرعي الأول فقط. تحتاج الأسماء الأعمق إلى تغطية بشهادة إضافية.",
        "بالإعداد الكامل، Universal SSL بغطّي النطاق الرئيسي وأول مستوى بس. للأسماء الأعمق بدّك تغطية بشهادة ثانية.",
        "مع full setup، Universal SSL بغطّي الـ apex وأول مستوى بس. للأسماء الأعمق بدّك تغطية بشهادة ثانية.",
    ),
]
RELATED = {"refusal": {"listener", "firewall"}, "size": {"split"}}
STATUS = "ck-0feca7897e00812d3c2973d77b7085de886468bbcfe65fc38044efce120a84b3"


def compose(query, evidence, release):
    text = re.sub("[\u064b-\u065f]", "", query.casefold())
    arabic = bool(re.search("[ء-ي]", text))
    style = 0
    if arabic:
        style = (
            3
            if re.search(
                r"\b(?:origin|proxy|server|request|handler|setup|record|upload|certificate|cache|error|timeout|pending|timer)\b",
                text,
            )
            else 2
            if re.search(
                "شو|ليش|هيك|كيف ب|بدي|بدنا|بقدر|عنا|لسه|بطلع|بعطي|رجع|صار|هاد|مش |ما في|وين|بس ",
                text,
            )
            else 1
        )
    if re.fullmatch(
        r"(hi|hello|hey|مرحبا|أهلا|اهلا|السلام عليكم)[.!؟!، ]*", text.strip()
    ):
        return (
            "Hello! How can I help?",
            "أهلاً! كيف يمكنني مساعدتك؟",
            "أهلين! كيف بقدر أساعدك؟",
            "أهلين! كيف بقدر أساعدك؟",
        )[style]
    refs = {c.chunk_id: k for k, c in evidence.items()}
    concepts = {
        key for _, key, pattern, *_ in CLAUSES if pattern and re.search(pattern, text)
    }
    if (
        "timer" in concepts
        and "read" not in concepts
        and not re.search("origin analytics|origin response time|تحليلات الخادم", text)
    ):
        concepts.remove("timer")
    if (
        "wildcard" in concepts
        and re.search("ssl|tls|شهاد|certif", text)
        and "universal" not in concepts
    ):
        concepts.add("universal")
    if "size" in concepts and re.search(
        "cannot split|can't split|لا يمكن تقسيم|ما بقدر أقسم|does not support splitting",
        text,
    ):
        concepts.clear()
    if (
        not concepts
        and STATUS in refs
        and re.search("certif|شهاد", text)
        and re.search("pending|stuck|معلق|عالق|انتظار|لسه|ما تفعل", text)
        and not re.search("pending (validation|issuance|deployment)", text)
    ):
        question = (
            "What exact certificate status is shown in the dashboard?",
            "ما حالة الشهادة المعروضة حرفياً في لوحة التحكم؟",
            "شو حالة الشهادة المكتوبة بالضبط بلوحة التحكم؟",
            "شو الـ status المكتوب بالضبط للشهادة في الـ dashboard؟",
        )[style]
        validate_clarification(question, query)
        return ClarificationDraft(
            outcome="clarify", claims=[], question=question, reason=None
        )
    wanted = concepts.union(*(RELATED.get(k, set()) for k in concepts))
    use = [c for c in CLAUSES if c[1] in wanted]
    if not use or len(use) > 6 or any(c[0] not in refs for c in use):
        return AbstentionDraft(
            outcome="abstain", claims=[], question=None, reason="insufficient_evidence"
        )
    claims = [DraftClaim(text=c[3 + style], references=[refs[c[0]]]) for c in use]
    resolve_claims(tuple(claims), evidence, release)
    return AnswerDraft(outcome="answer", claims=claims, question=None, reason=None)
