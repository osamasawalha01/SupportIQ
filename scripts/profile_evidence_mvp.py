"""Measure 30 serial requests against a running local evidence API."""

import argparse
import json
from collections import Counter
from http.client import HTTPConnection
from pathlib import Path
from time import perf_counter

from profile_local_generation import gpu_samples

from supportiq.data.dense_baseline import distribution
from supportiq.evidence_contracts import EvidenceQuery, EvidenceResult

QUERIES = {
    "en": (
        "What does Cloudflare Error 522 mean?",
        "How can I check whether my DNS record is proxied?",
        "What does Full (strict) require from my origin certificate?",
        "What is the meaning of CF-Cache-Status: HIT?",
        "Which port does an Origin Rule destination port override change?",
        "How do I interpret a Cloudflare Ray ID?",
        "Why does an apex CNAME get flattened?",
        "What makes a WAF Skip rule apply?",
    ),
    "msa": (
        "ماذا يعني خطأ Cloudflare 524؟",
        "أين أتحقق من خوادم أسماء النطاق؟",
        "ما شروط شهادة TLS على خادم الأصل؟",
        "كيف أفرّق بين HIT و MISS في التخزين المؤقت؟",
        "ماذا يعني TTL لسجل DNS؟",
        "كيف أعرف سبب عدم تفعيل النطاق؟",
        "متى يستخدم Cloudflare إعادة التحقق من المحتوى؟",
        "كيف تُقيّم قواعد WAF المخصصة؟",
    ),
    "ar_jo": (
        "شو يعني لما تطلعلي صفحة خطأ 1016؟",
        "كيف بعرف إذا سجل DNS عندي عليه بروكسي؟",
        "ليش الشهادة عالأصل بترفضها Cloudflare؟",
        "شو الفرق بين كاش HIT وكاش MISS؟",
        "من وين بقدر أشوف نيم سيرفر الدومين؟",
        "الكاش عندي قديم، كيف بعرف إذا رجع من الأصل؟",
        "كيف بدي أطلع رقم Ray ID من الصفحة؟",
    ),
    "mixed": (
        "عندي Error 525، كيف أفحص الـ TLS handshake مع origin؟",
        "كيف أعرف إذا الـ A record هو DNS only؟",
        "شو الفرق بين Flexible و Full (strict) في SSL mode؟",
        "هل CF-Cache-Status: REVALIDATED يعني origin رجّع 304؟",
        "ليش WAF Skip rule ما اشتغلت بعد URL rewrite؟",
        "كيف أتحقق من destination port في Origin Rules؟",
        "شو يعني NXDOMAIN لما أستخدم dig على hostname؟",
    ),
}


def call(client, method, route, body=None):
    client.request(
        method, route, body, {"Content-Type": "application/json"} if body else {}
    )
    with client.getresponse() as response:
        payload = response.read()
        if response.status != 200:
            raise RuntimeError(f"{route} returned HTTP {response.status}")
    return payload


def profile():
    client = HTTPConnection("127.0.0.1", 8000, timeout=12)
    rows = []
    try:
        ready = json.loads(call(client, "GET", "/health/ready"))
        with gpu_samples() as gpu:
            for language, queries in QUERIES.items():
                for query in queries:
                    body = EvidenceQuery(query=query).model_dump_json().encode()
                    started = perf_counter()
                    payload = call(client, "POST", "/v1/evidence/search", body)
                    wall_ms = (perf_counter() - started) * 1000
                    result = EvidenceResult.model_validate_json(payload)
                    if result.release_id != ready["release_id"]:
                        raise ValueError("active release changed during profile")
                    rows.append(
                        {
                            "language": language,
                            "status": result.status,
                            "wall_ms": wall_ms,
                            "retrieval_ms": result.retrieval_ms,
                            "evidence_count": len(result.evidence),
                        }
                    )
    finally:
        client.close()
    return {
        "release_id": ready["release_id"],
        "requests": len(rows),
        "language_counts": dict(Counter(row["language"] for row in rows)),
        "outcomes": dict(Counter(row["status"] for row in rows)),
        "first_request_ms": rows[0]["wall_ms"],
        "warm_http_ms": distribution([row["wall_ms"] for row in rows[1:]]),
        "warm_retrieval_ms": distribution([row["retrieval_ms"] for row in rows[1:]]),
        "sampled_peak_board_mib": max(value for value, _total in gpu),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output
    if output.exists():
        parser.error("output already exists")
    with output.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(profile(), indent=2) + "\n")


if __name__ == "__main__":
    main()
