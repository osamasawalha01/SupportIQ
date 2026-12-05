"""Verify both evidence budget profiles through FastAPI and Streamlit offline."""

import json
import re
from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
from html import escape
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from replay_stage35_budget import coverage
from streamlit.testing.v1 import AppTest

from supportiq import evidence_ui
from supportiq.data.dense_baseline import distribution
from supportiq.data.hybrid_baseline import _DEFAULT_ARCHIVES, load_rankings
from supportiq.data.hybrid_retrieval import fuse
from supportiq.data.reranker_candidates import saved_depth20
from supportiq.data.retrieval_context import pack_context, result_digest
from supportiq.data.retrieval_evaluation import development_evidence
from supportiq.evidence_api import SEARCH, create_app
from supportiq.evidence_contracts import EvidenceResult, pinned_source_url
from supportiq.evidence_service import (
    CANDIDATE_CONFIG,
    CANDIDATE_PROFILE,
    EvidenceService,
    read_evidence_profile,
)
from supportiq.rag_evidence import issue_evidence


def smoke_ui(raw, language):
    # Feed a captured API response through the real bounded UI response reader.
    with patch.object(evidence_ui, "HTTPConnection") as connection:
        body = BytesIO(raw)
        body.status = 200
        connection.return_value.getresponse.return_value = body
        app = AppTest.from_string(
            "from supportiq.evidence_ui import render\nrender()", default_timeout=20
        ).run()
        app.radio[0].set_value(language).run()
        app.text_area[0].set_value(
            "كيف أتحقق من DNS 1016؟" if language == "ar" else "Cloudflare DNS"
        )
        app.button[0].click().run()
    result = EvidenceResult.model_validate_json(raw)
    cards = [
        element.value
        for element in app.get("html")
        if 'class="supportiq-passage"' in element.value
    ]
    if app.exception or len(cards) != len(result.evidence):
        raise ValueError("UI did not render every returned excerpt")
    if any(
        escape(re.sub(r"(?m)^[ \t]+$", "", item.excerpt)) not in card
        for item, card in zip(result.evidence, cards, strict=True)
    ):
        raise ValueError("UI altered or truncated evidence text")
    direction = "rtl" if language == "ar" else "ltr"
    if not any(
        f'class="supportiq-head" dir="{direction}"' in item.value
        for item in app.get("html")
    ):
        raise ValueError("UI did not apply the requested direction")
    links = [item.proto.url for item in app.get("link_button")]
    for item in result.evidence:
        if str(item.canonical_url) not in links or any(
            pinned_source_url(span) not in links for span in item.source_spans
        ):
            raise ValueError("UI omitted a verified source link")
    return {
        "language": language,
        "payload_bytes": len(raw),
        "rendered_excerpts": len(cards),
    }


def compare_api(service, rows, plans):
    @contextmanager
    def loader():
        yield service

    complete, statuses, response_sizes, counts, receipts = set(), Counter(), [], [], []
    largest, fullest = b"", b""
    with TestClient(create_app(loader), base_url="http://127.0.0.1") as client:
        for ranked, ident, kind, language, query in rows:
            service.retriever.search.return_value = ranked
            response = client.post(SEARCH, json={"query": query})
            if (
                response.status_code != 200
                or response.headers.get("cache-control") != "no-store"
            ):
                raise ValueError("unexpected API status or cache policy")
            result = EvidenceResult.model_validate_json(response.content)
            budget = service.evidence_budget
            packed, _, _ = pack_context(ranked, budget=budget)
            scope = service.scope
            issued = issue_evidence(tuple(scope[i] for i in packed), scope)
            if result.release_id != service.selected.release_id or len(
                result.evidence
            ) != len(issued):
                raise ValueError(
                    "API omitted eligible evidence or returned the wrong release"
                )
            ranks = {hit.chunk.chunk_id: i for i, hit in enumerate(ranked, 1)}
            for item, (ref, chunk) in zip(result.evidence, issued.items(), strict=True):
                if (
                    item.evidence_id != ref
                    or item.rank != ranks[chunk.chunk_id]
                    or item.chunk_id != chunk.chunk_id
                    or item.document_id != chunk.document_id
                    or item.excerpt != chunk.text
                    or item.title != chunk.inherited.title
                    or item.headings != tuple(h.title for h in chunk.heading_path)
                    or item.canonical_url != chunk.canonical_url
                    or item.source_spans
                    != tuple(dict.fromkeys(m.source for m in chunk.source_map))
                    or item.attribution != chunk.attribution
                    or item.license != chunk.license
                    or chunk.evidence.requires_additional_evidence
                ):
                    raise ValueError(
                        "API response lost text, provenance, or eligibility"
                    )
            ids = tuple(item.chunk_id for item in result.evidence)
            if sum(scope[i].estimated_tokens for i in ids) > budget:
                raise ValueError("issued evidence exceeds budget")
            if ident in plans and plans[ident].score(ids).joint_success:
                complete.add((ident, language, kind))
            receipts.append(result_digest(ids))
            statuses[result.status] += 1
            response_sizes.append(len(response.content))
            counts.append(len(ids))
            if len(response.content) > evidence_ui.MAX_RESPONSE_BYTES:
                raise ValueError("API response exceeds the UI read limit")
            if len(response.content) > len(largest):
                largest = response.content
            if len(ids) == max(counts):
                fullest = response.content
    return (
        complete,
        receipts,
        {
            "budget": service.evidence_budget,
            "coverage": coverage(complete),
            "statuses": dict(statuses),
            "payload_bytes": distribution(response_sizes),
            "evidence_count": distribution(counts),
            "ui": [smoke_ui(largest, "en"), smoke_ui(fullest, "ar")],
        },
    )


def main():
    root = Path.cwd()
    baseline, budget = read_evidence_profile(root, "selected")
    candidate, candidate_budget = read_evidence_profile(root, CANDIDATE_PROFILE)
    if candidate != baseline:
        raise ValueError("candidate altered the selected retrieval inputs")
    inputs = load_rankings(root, _DEFAULT_ARCHIVES)
    baseline.verify_pins(
        inputs.reference["evaluation"], inputs.reference["method_results"]["qwen3-0.6b"]
    )
    descriptors = [
        (case.scenario_id, case.rubric.scenario_type, language, query)
        for case in inputs.partition.scenarios
        for language, query in case.variants.model_dump().items()
    ]
    rows = [
        (
            fuse(
                trace.lexical.hits,
                trace.dense.hits,
                k=baseline.fusion_k,
                limit=baseline.candidate_limit,
            ),
            *descriptor,
        )
        for trace, descriptor in zip(
            saved_depth20(root, inputs), descriptors, strict=True
        )
    ]
    if len(rows) != 240:
        raise ValueError("expected the complete development workload")
    plans = development_evidence(inputs.partition, inputs.bundle)
    left, old_ids, selected_result = compare_api(
        EvidenceService(baseline, inputs.scope, Mock(), evidence_budget=budget),
        rows,
        plans,
    )
    right, new_ids, candidate_result = compare_api(
        EvidenceService(
            candidate, inputs.scope, Mock(), evidence_budget=candidate_budget
        ),
        rows,
        plans,
    )
    expected = json.loads(
        Path("reports/generation/groq-feasibility/budget-replay.json").read_bytes()
    )
    expected_arms = {arm["budget"]: arm for arm in expected["results"]}
    gains, losses = sorted(right - left), sorted(left - right)
    for result in (selected_result, candidate_result):
        arm = expected_arms[result["budget"]]
        if result["coverage"] != arm["issued"]:
            raise ValueError("API coverage differs from the verified budget replay")
    if [list(row) for row in gains] != expected_arms[candidate_budget][
        "gains"
    ] or losses:
        raise ValueError("paired changes differ from the verified budget replay")
    print(
        json.dumps(
            {
                "split": "development",
                "release_id": baseline.release_id,
                "benchmark_sha256": inputs.config.benchmark_sha256,
                "candidate_sha256": sha256(
                    Path(CANDIDATE_CONFIG).read_bytes()
                ).hexdigest(),
                "formulations_per_arm": len(rows),
                "baseline": selected_result,
                "candidate": candidate_result,
                "paired_gains": gains,
                "paired_losses": losses,
                "paired_evidence_lists_changed": sum(
                    old != new for old, new in zip(old_ids, new_ids, strict=True)
                ),
                "ui_byte_limit": evidence_ui.MAX_RESPONSE_BYTES,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
