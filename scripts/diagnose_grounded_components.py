"""Compare plain text, a structured draft, and the verified workflow on synthetic cases."""

import argparse
import json
from collections import Counter
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import monotonic

from profile_local_generation import PIN, gpu_samples, server

from supportiq.data.release_models import record_bytes, regular_file
from supportiq.data.release_store import read_active, read_release
from supportiq.data.retrieval_context import SELECTED_CONFIG, SelectedRetrieval
from supportiq.generation import (
    ContextOverflow,
    DraftClaim,
    GenerationRequest,
    InvalidModelResponse,
    ModelFailure,
    ModelTimeout,
)
from supportiq.ollama_diagnostic import (
    DIRECT,
    SELECTION_SCHEMA,
    STRUCTURED,
    VERIFY,
    DiagnosticGenerator,
    DiagnosticVerifier,
)
from supportiq.ollama_generation import (
    ASSESSED_SCHEMA,
    PORT,
    RETRY,
    MinistralPin,
    OllamaPin,
    canonical_json,
    data_messages,
    digest,
    loopback,
    response_content,
)
from supportiq.rag_evidence import (
    EvidenceViolation,
    assess_support,
    issue_evidence,
    passages,
    resolve_claims,
)
from supportiq.rag_workflow import Answer, GroundedRAG
from supportiq.retrieval import SearchHit

FIXTURES = Path("tests/fixtures/stage_3_2_components.json")
CONTROLS = Path("tests/fixtures/stage_3_2_verifier_controls.json")
REPORTS = Path("data/processed/stage3.2")


class FixtureRetriever:
    def __init__(self, chunks):
        self.hits = tuple(SearchHit(chunk, 1.0) for chunk in chunks)

    def search(self, query, *, limit):
        return self.hits[:limit]


class CaptureGenerator(DiagnosticGenerator):
    last = None

    def complete(self, payload, deadline):
        started = monotonic()
        result = super().complete(payload, deadline)
        if hasattr(self, "calls"):
            _, prompt, output_tokens, _ = result
            schema = payload.get("format")
            lane = (
                "plain"
                if schema is None
                else "draft"
                if schema is ASSESSED_SCHEMA
                else "verify"
            )
            self.calls.append(
                {
                    "lane": lane,
                    "prompt_tokens": prompt,
                    "generated_tokens": output_tokens,
                    "wall_seconds": monotonic() - started,
                    "stop_reason": result[0].get("done_reason"),
                }
            )
        return result

    def generate(self, request):
        self.last = super().generate(request)
        return self.last


class CaptureVerifier(DiagnosticVerifier):
    last = None
    failure = None

    def verify(self, query, claims, evidence):
        try:
            self.last = super().verify(query, claims, evidence)
        except (
            ContextOverflow,
            InvalidModelResponse,
            ModelFailure,
            ModelTimeout,
            EvidenceViolation,
        ) as error:
            self.failure = str(error)
            raise
        return self.last


def direct(model, request):
    payload = model.request_payload(
        data_messages(DIRECT, request.model_dump(mode="json")), {}
    )
    del payload["format"]
    try:
        reply, prompt_tokens, generated_tokens, _ = model.complete(
            payload, monotonic() + model.pin.deadline_seconds
        )
        return {
            "text": response_content(reply),
            "prompt_tokens": prompt_tokens,
            "generated_tokens": generated_tokens,
        }
    except (ContextOverflow, InvalidModelResponse, ModelFailure, ModelTimeout) as error:
        return {"failure": type(error).__name__}


def output(response):
    if not isinstance(response, Answer):
        return asdict(response)
    return {
        "claims": [
            {
                "text": claim.text,
                "citations": [
                    {
                        "reference": entry.evidence_id,
                        "chunk": entry.chunk_id,
                        "url": entry.canonical_url,
                    }
                    for entry in claim.citations
                ],
            }
            for claim in response.claims
        ]
    }


def load_scope(root, selected):
    registry = root / "data/processed/releases/cloudflare"
    active = read_active(registry)
    if active is None or active.active != selected.release_id:
        raise ValueError("active release differs from the selected retrieval pin")
    bundle = read_release(registry, selected.release_id)
    if (
        sha256(record_bytes(bundle.manifest)).hexdigest()
        != selected.release_manifest_sha256
    ):
        raise ValueError("verified release differs from the selected manifest checksum")
    return {
        chunk.chunk_id: chunk for values in bundle.chunks.values() for chunk in values
    }


def verifier_control(model, case, control, issued, release_id):
    verifier = CaptureVerifier(model)
    claims = (DraftClaim(text=control["claim"], references=[control["reference"]]),)
    try:
        resolve_claims(claims, issued, release_id)
        assessment = verifier.verify(case["question"], claims, issued)
        decision = assess_support(assessment, claims, issued) or "answer"
    except (
        ContextOverflow,
        InvalidModelResponse,
        ModelFailure,
        ModelTimeout,
        EvidenceViolation,
    ) as error:
        decision = type(error).__name__
    return {
        "id": case["id"],
        "control": control["type"],
        "decision": decision,
        "assessment": verifier.last.model_dump(mode="json") if verifier.last else None,
        "verification_failure": verifier.failure,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--verifier-controls", action="store_true")
    parser.add_argument("--ministral", action="store_true")
    parser.add_argument(
        "--preflight",
        action="store_true",
        help="Run only the certificate fixture and its verifier control",
    )
    args = parser.parse_args()
    if not args.name.isascii() or not args.name.replace("-", "").isalnum():
        parser.error("use an ASCII name with only letters, digits, or hyphens")
    root = Path.cwd()
    fixture_bytes = regular_file(root, FIXTURES.as_posix()).read_bytes()
    fixture = json.loads(fixture_bytes)
    config = SelectedRetrieval.model_validate_json(
        regular_file(root, SELECTED_CONFIG).read_bytes()
    )
    cases = fixture["cases"]
    categories = {
        "answerable",
        "clarification",
        "unsupported_in_domain",
        "out_of_domain",
    }
    if (
        Counter(case["category"] for case in cases) != dict.fromkeys(categories, 4)
        or len({case["id"] for case in cases}) != 16
        or fixture["release_id"] != config.release_id
    ):
        raise ValueError("diagnostic fixtures differ from the approved scope or quotas")
    scope = load_scope(root, config)
    prepared = []
    for case in cases:
        selected = tuple(scope[fixture["sources"][name]] for name in case["evidence"])
        issued = issue_evidence(selected, scope)
        if (
            len(issued) != len(selected)
            or sum(chunk.estimated_tokens for chunk in selected)
            > config.estimated_token_budget
        ):
            raise ValueError(
                f"fixture {case['id']} has restricted or over-budget evidence"
            )
        prepared.append((case, selected, issued))
    pin = (
        MinistralPin.model_validate_json(
            (root / "config/generation/ollama-ministral3-diagnostic.json").read_bytes()
        )
        if args.ministral
        else OllamaPin.model_validate_json((root / PIN).read_bytes())
    )
    if pin.context_length != 8192:
        raise ValueError("the component comparison requires the pinned 8K context")
    controls_bytes = (
        regular_file(root, CONTROLS.as_posix()).read_bytes()
        if args.verifier_controls or args.preflight
        else None
    )
    controls = (
        {control["case"]: control for control in json.loads(controls_bytes)}
        if controls_bytes
        else {}
    )
    if args.verifier_controls and set(controls) != {
        case["id"] for case in cases if case["category"] == "answerable"
    }:
        raise ValueError("provide one fixed verifier draft for each answerable case")
    REPORTS.mkdir(parents=True, exist_ok=True)
    log = REPORTS / f"{args.name}-server.log"
    with server(log, model=pin.model), gpu_samples() as memory:
        model = CaptureGenerator(pin, log)
        model.calls = []
        rows = []
        for case, selected, issued in prepared:
            if args.preflight and case["id"] != "answer-strict-expiry":
                continue
            first_call = len(model.calls)
            if args.verifier_controls:
                if case["id"] in controls:
                    row = verifier_control(
                        model, case, controls[case["id"]], issued, config.release_id
                    )
                    rows.append(row)
                    row["calls"] = model.calls[first_call:]
                    print(f"{case['id']} {row['decision']}", flush=True)
                continue
            question = case["question"]
            plain = direct(
                model, GenerationRequest(query=question, evidence=passages(issued))
            )
            model.last = None
            verifier = CaptureVerifier(model)
            workflow = GroundedRAG(
                config, scope, FixtureRetriever(selected), model, verifier
            )
            run = workflow.run(question)
            rows.append(
                {
                    "id": case["id"],
                    "category": case["category"],
                    "language": case["language"],
                    "direct": plain,
                    "structured": model.last.draft.model_dump(mode="json")
                    if model.last
                    else None,
                    "workflow": {
                        "type": type(run.response).__name__,
                        "output": output(run.response),
                    },
                    "verification": verifier.last.model_dump(mode="json")
                    if verifier.last
                    else None,
                    "verification_failure": verifier.failure,
                    "calls": model.calls[first_call:],
                }
            )
            print(
                f"{len(rows)}/{len(cases)} {case['id']} {type(run.response).__name__}",
                flush=True,
            )
            if args.preflight:
                rows.append(
                    verifier_control(
                        model, case, controls[case["id"]], issued, config.release_id
                    )
                )
        resident = loopback(PORT, "/api/ps", None, monotonic() + 5)["models"]
    report = {
        "fixture_sha256": sha256(fixture_bytes).hexdigest(),
        "release_id": config.release_id,
        "model_digest": pin.digest,
        "context_tokens": pin.context_length,
        "direct_sha256": digest(DIRECT),
        "structured_sha256": digest(
            STRUCTURED + RETRY + canonical_json(ASSESSED_SCHEMA)
        ),
        "verification_sha256": digest(VERIFY + canonical_json(SELECTION_SCHEMA)),
        "rows": rows,
        "calls": model.calls,
        "model": pin.model,
        "runtime_version": pin.runtime_version,
        "output_reserve": pin.output_reserve,
        "peak_board_mib": max(used for used, _ in memory),
        "board_total_mib": memory[0][1],
        "resident_bytes": resident[0]["size"] if resident else None,
        "resident_vram_bytes": resident[0]["size_vram"] if resident else None,
    }
    if controls_bytes:
        report["controls_sha256"] = sha256(controls_bytes).hexdigest()
    with (REPORTS / f"{args.name}.json").open(
        "x", encoding="utf-8", newline="\n"
    ) as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


if __name__ == "__main__":
    main()
