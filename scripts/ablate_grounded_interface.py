"""Compare structured generation with and without decoding grammar on fixed fixtures."""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from time import monotonic
from typing import Literal

from diagnose_grounded_components import FIXTURES, REPORTS, load_scope
from profile_local_generation import gpu_samples, server

from supportiq.data.retrieval_context import SELECTED_CONFIG, SelectedRetrieval
from supportiq.generation import (
    DRAFT_ADAPTER,
    ClarificationDraft,
    ContextOverflow,
    GenerationRequest,
    InvalidModelResponse,
    ModelFailure,
    ModelTimeout,
)
from supportiq.ollama_diagnostic import INTENT, STRUCTURED, DiagnosticGenerator
from supportiq.ollama_generation import (
    ASSESSED_SCHEMA,
    PORT,
    SCHEMA,
    MinistralPin,
    OllamaPin,
    canonical_json,
    data_messages,
    identify,
    loopback,
)
from supportiq.rag_evidence import (
    EvidenceViolation,
    issue_evidence,
    passages,
    resolve_claims,
    validate_clarification,
)


class QwenControlPin(OllamaPin):
    model: Literal["qwen3:latest"]


def probe(model, request, evidence, release, *, grammar, compact=False):
    # Supply the contract explicitly to both arms. Only constrained decoding changes.
    system = (
        INTENT
        + (
            " Return only JSON. Choose one outcome: answer, clarify, or abstain. For answer, provide claims with exact"
            " evidence references. For clarify, directly ask one question for the missing user fact."
            " For abstain give the reason. Leave inapplicable fields null or empty."
        )
        if compact
        else (
            STRUCTURED
            + " Use exactly this JSON Schema: "
            + canonical_json(ASSESSED_SCHEMA)
        )
    )
    payload = model.request_payload(
        data_messages(system, request.model_dump(mode="json")),
        SCHEMA if compact else ASSESSED_SCHEMA,
    )
    if not grammar:
        del payload["format"]
    try:
        result, prompt, generated, _ = model.complete(
            payload, monotonic() + model.pin.deadline_seconds
        )
    except (ContextOverflow, InvalidModelResponse, ModelFailure, ModelTimeout) as error:
        return {"failure": type(error).__name__}
    row = {
        "text": result.get("message", {}).get("content"),
        "prompt_tokens": prompt,
        "generated_tokens": generated,
        "stop_reason": result.get("done_reason"),
    }
    try:
        draft = model._draft(result, request)
    except InvalidModelResponse as error:
        return row | {"strict_error": str(error)}
    row["draft"] = draft.model_dump(mode="json")
    try:
        if isinstance(draft, ClarificationDraft):
            validate_clarification(draft.question, request.query)
        elif draft.claims:
            resolve_claims(tuple(draft.claims), evidence, release)
    except EvidenceViolation as error:
        row["guard_error"] = str(error)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--compact", action="store_true")
    parser.add_argument("--qwen8b", action="store_true")
    args = parser.parse_args()
    if not args.name.isascii() or not args.name.replace("-", "").isalnum():
        parser.error("use ASCII letters, digits, and hyphens")
    root = Path.cwd()
    fixture_bytes = FIXTURES.read_bytes()
    fixture = json.loads(fixture_bytes)
    baseline = json.loads((REPORTS / "stage32-ministral-components.json").read_bytes())
    assert sha256(fixture_bytes).hexdigest() == baseline["fixture_sha256"]
    config = SelectedRetrieval.model_validate_json(Path(SELECTED_CONFIG).read_bytes())
    scope = load_scope(root, config)
    pin = MinistralPin.model_validate_json(
        Path("config/generation/ollama-ministral3-diagnostic.json").read_bytes()
    )
    assert (
        pin.digest == baseline["model_digest"]
        and pin.context_length == baseline["context_tokens"]
        and pin.output_reserve == baseline["output_reserve"]
    )
    # Keep the original answerable cases and the previously blocked clarifications.
    if args.qwen8b:
        if not args.compact:
            parser.error("the 8B control uses the compact contract")
        local = identify(
            lambda _, path, data, deadline: loopback(11434, path, data, deadline),
            monotonic() + 8,
            model="qwen3:latest",
        )
        if (
            local["digest"]
            != "500a1f067a9f782620b40bee6f7b0c89e17ae61f686b92c24933e4ca4b2b8b41"
        ):
            raise ModelFailure(
                "installed Qwen3 8B differs from the approved control digest"
            )
        pin = QwenControlPin.model_validate(pin.model_dump() | local)
    ids = {
        r["id"]
        for r in baseline["rows"]
        if r["category"] == "clarification"
        and r["workflow"]["type"] == "WorkflowFailure"
    }
    cases = [
        c for c in fixture["cases"] if c["category"] == "answerable" or c["id"] in ids
    ]
    rows = []
    with (
        server(REPORTS / f"{args.name}-server.log", model=pin.model),
        gpu_samples() as gpu,
    ):
        model = DiagnosticGenerator(pin, REPORTS / f"{args.name}-server.log")
        if args.compact:
            model.draft_adapter = DRAFT_ADAPTER
        for i, case in enumerate(cases):
            packed = tuple(scope[fixture["sources"][s]] for s in case["evidence"])
            evidence = issue_evidence(packed, scope)
            if (
                len(evidence) != len(packed)
                or sum(c.estimated_tokens for c in packed)
                > config.estimated_token_budget
            ):
                raise EvidenceViolation("fixture evidence is restricted or over budget")
            request = GenerationRequest(
                query=case["question"], evidence=passages(evidence)
            )
            arms = {
                "on" if flag else "off": probe(
                    model,
                    request,
                    evidence,
                    config.release_id,
                    grammar=flag,
                    compact=args.compact,
                )
                for flag in (
                    (True,)
                    if args.compact
                    else (True, False)
                    if i % 2 == 0
                    else (False, True)
                )
            }
            rows.append({"id": case["id"], "arms": arms})
            print(
                case["id"],
                {
                    k: v.get("draft", {}).get(
                        "outcome", v.get("strict_error", v.get("failure"))
                    )
                    for k, v in arms.items()
                },
                flush=True,
            )
        resident = loopback(PORT, "/api/ps", None, monotonic() + 5)["models"][0]
    data = {
        "model": pin.model,
        "compact": args.compact,
        "model_digest": pin.digest,
        "fixture_sha256": baseline["fixture_sha256"],
        "context": pin.context_length,
        "output_reserve": pin.output_reserve,
        "rows": rows,
        "peak_board_mib": max(used for used, _ in gpu),
        "cpu_offload_bytes": resident["size"] - resident["size_vram"],
    }
    with (REPORTS / f"{args.name}.json").open("x", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.write("\n")


if __name__ == "__main__":
    main()
