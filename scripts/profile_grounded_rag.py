"""Profile the pinned standalone RAG on public development queries only."""

import argparse
import json
import os
from collections import Counter
from contextlib import suppress
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from time import monotonic

from profile_local_generation import PIN, gpu_memory, gpu_samples, server, stats

from supportiq.data.hybrid_baseline import open_pinned_live
from supportiq.data.hybrid_retrieval import HybridRetriever
from supportiq.data.release_models import record_bytes, regular_file
from supportiq.data.retrieval_baseline import BaselineConfig, load_inputs
from supportiq.data.retrieval_context import SELECTED_CONFIG, SelectedRetrieval
from supportiq.ollama_generation import (
    ASSESSED_SCHEMA,
    ASSESSED_SYSTEM,
    PORT,
    RETRY,
    OllamaAssessedGenerator,
    OllamaPin,
    canonical_json,
    digest,
    loopback,
)
from supportiq.ollama_support import SCHEMA, SYSTEM, OllamaClaimVerifier
from supportiq.rag_workflow import Answer, Clarification, GroundedRAG, WorkflowFailure

REPORTS = Path("data/processed/stage3.2")
LANGUAGES = ("en", "msa", "ar_jo", "ar_en_mixed")
SAMPLE = {
    "straightforward": 8,
    "multi_document": 7,
    "clarification": 6,
    "unsupported_in_domain": 6,
    "out_of_domain": 3,
}


def public_cases(partition):
    serial = 0
    for category, count in SAMPLE.items():
        group = [
            case
            for case in partition.scenarios
            if case.rubric.scenario_type == category
        ]
        if len(group) < count:
            raise ValueError("development case quotas are unavailable")
        for index in range(count):
            case = group[index * (len(group) - 1) // (count - 1)]
            language = LANGUAGES[serial % len(LANGUAGES)]
            yield case, language, getattr(case.variants, language)
            serial += 1


class ProfileEmbedding:
    """Control residency without changing the fingerprinted dense encoder."""

    def __init__(self, retriever, encoder, generator, *, sequential):
        self.retriever = retriever
        self.encoder = encoder
        self.generator = generator
        self.sequential = sequential
        self.ooms = 0
        self.switch_seconds = 0.0
        if sequential:
            self.to_cpu()

    def to_cpu(self):
        self.encoder._model.to("cpu")
        self.encoder.synchronize()
        self.encoder.torch.cuda.empty_cache()

    def search(self, query, *, limit):
        self.switch_seconds = 0.0
        cuda = self.encoder.torch.cuda
        try:
            if not self.sequential:
                return self.retriever.search(query, limit=limit)
            started = monotonic()
            self.generator.unload()
            if loopback(PORT, "/api/ps", None, monotonic() + 5).get("models") != []:
                raise RuntimeError(
                    "Ollama did not release the generator before embedding"
                )
            self.encoder._model.to("cuda")
            self.encoder.synchronize()
            self.switch_seconds = monotonic() - started
            try:
                return self.retriever.search(query, limit=limit)
            finally:
                started = monotonic()
                self.to_cpu()
                self.switch_seconds += monotonic() - started
        except cuda.OutOfMemoryError:
            self.ooms += 1
            raise


class ProfileGenerator(OllamaAssessedGenerator):
    last_draft = None

    def generate(self, request):
        result = super().generate(request)
        self.last_draft = result.draft.model_dump(mode="json")
        return result


def profile(cases, workflow, generator, verifier, dense):
    rows = []
    with gpu_samples() as gpu:
        for case, language, query in cases:
            verifier.last_prompt_tokens = None
            verifier.last_generated_tokens = None
            verifier.last_assessment = None
            generator.last_draft = None
            started = monotonic()
            run = workflow.run(query)
            wall_seconds = monotonic() - started
            response = run.response
            action = {
                "Answer": "answer",
                "Clarification": "clarify",
                "Abstention": "abstain",
            }.get(type(response).__name__, "failure")
            if isinstance(response, Answer):
                output = [
                    {
                        "text": claim.text,
                        "chunks": [c.chunk_id for c in claim.citations],
                    }
                    for claim in response.claims
                ]
            elif isinstance(response, Clarification):
                output = response.question
            else:
                output = asdict(response)
            resident = loopback(PORT, "/api/ps", None, monotonic() + 5)["models"]
            rows.append(
                {
                    "scenario_id": case.scenario_id,
                    "language": language,
                    "scenario_type": case.rubric.scenario_type,
                    "expected": case.rubric.expected_action,
                    "action": action,
                    "output": output,
                    "wall_seconds": wall_seconds,
                    "retrieval_ms": run.retrieval.latency_ms if run.retrieval else None,
                    "estimated_evidence_tokens": run.retrieval.estimated_tokens
                    if run.retrieval
                    else None,
                    "generation": asdict(run.generation) if run.generation else None,
                    "verification_prompt_tokens": verifier.last_prompt_tokens,
                    "verification_generated_tokens": verifier.last_generated_tokens,
                    "draft": generator.last_draft,
                    "verification": verifier.last_assessment.model_dump(mode="json")
                    if verifier.last_assessment
                    else None,
                    "retrieval_switch_seconds": dense.switch_seconds,
                    "embedding_cuda_bytes_after_request": dense.encoder.torch.cuda.memory_allocated(),
                    "generator_cpu_bytes_after_request": sum(
                        model["size"] - model["size_vram"] for model in resident
                    ),
                    "failure": response.reason
                    if isinstance(response, WorkflowFailure)
                    else None,
                }
            )
            status = (
                f"{response.stage}/{response.reason}"
                if isinstance(response, WorkflowFailure)
                else action
            )
            print(f"{len(rows)}/{len(cases)} {language} {status}", flush=True)
    return {
        "requests": len(rows),
        "routes_correct": sum(row["expected"] == row["action"] for row in rows),
        "routing_by_expected_action": {
            action: dict(
                Counter(row["action"] for row in rows if row["expected"] == action)
            )
            for action in ("answer", "clarify", "abstain")
        },
        "failures": dict(Counter(row["failure"] for row in rows if row["failure"])),
        "embedding_ooms": dense.ooms,
        "cold_wall_seconds": rows[0]["wall_seconds"],
        "warm_wall_seconds": stats([row["wall_seconds"] for row in rows[1:]]),
        "embedding_switch_seconds": stats(
            [row["retrieval_switch_seconds"] for row in rows]
        ),
        "sampled_peak_board_mib": max(used for used, _ in gpu),
        "total_board_mib": gpu_memory()[1],
        "max_generator_cpu_bytes": max(
            row["generator_cpu_bytes_after_request"] for row in rows
        ),
        "max_embedding_cuda_bytes_after_request": max(
            row["embedding_cuda_bytes_after_request"] for row in rows
        ),
        "max_generation_prompt_tokens": max(
            (row["generation"]["prompt_tokens"] for row in rows if row["generation"]),
            default=0,
        ),
        "max_verification_prompt_tokens": max(
            (row["verification_prompt_tokens"] or 0 for row in rows), default=0
        ),
        "rows": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--mode", choices=("simultaneous", "sequential"), required=True)
    parser.add_argument("--context", type=int, choices=(4096, 8192), default=8192)
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if not args.name.isascii() or not args.name.replace("-", "").isalnum():
        parser.error("use an ASCII report stem with only letters, digits, or hyphens")
    os.environ.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        LANGSMITH_TRACING="false",
        LANGCHAIN_TRACING_V2="false",
    )
    root = Path.cwd()
    baseline_bytes = regular_file(
        root, "config/retrieval/cloudflare-bm25.json"
    ).read_bytes()
    baseline = BaselineConfig.model_validate_json(baseline_bytes)
    partition, bundle = load_inputs(root, baseline)
    selected = SelectedRetrieval.model_validate_json(
        regular_file(root, SELECTED_CONFIG).read_bytes()
    )
    dense_report = json.loads(
        regular_file(
            root, "reports/retrieval/cloudflare-dense/summary.json"
        ).read_bytes()
    )
    receipt = dense_report["method_results"]["qwen3-0.6b"]
    selected.verify_pins(dense_report["evaluation"], receipt)
    if (
        sha256(baseline_bytes).hexdigest() != selected.lexical_config_sha256
        or sha256(record_bytes(bundle.manifest)).hexdigest()
        != selected.release_manifest_sha256
    ):
        raise ValueError(
            "live release or lexical configuration differs from the selected pins"
        )
    scope = {
        chunk.chunk_id: chunk for chunks in bundle.chunks.values() for chunk in chunks
    }
    cases = list(public_cases(partition))
    if args.smoke:
        cases = cases[:2]
    pin = OllamaPin.model_validate_json(PIN.read_bytes())
    pin = OllamaPin.model_validate(pin.model_dump() | {"context_length": args.context})
    REPORTS.mkdir(parents=True, exist_ok=True)
    log = REPORTS / f"{args.name}-server.log"
    with (
        server(log),
        open_pinned_live(root, bundle, scope, baseline, receipt, "qwen3-0.6b") as (
            lexical,
            dense,
            encoder,
        ),
    ):
        generator = ProfileGenerator(pin, log)
        verifier = OllamaClaimVerifier(generator)
        embedding = ProfileEmbedding(
            dense, encoder, generator, sequential=args.mode == "sequential"
        )
        hybrid = HybridRetriever(
            lexical,
            embedding,
            scope,
            k=selected.fusion_k,
            branch_limit=selected.branch_limit,
        )
        workflow = GroundedRAG(selected, scope, hybrid, generator, verifier)
        report = profile(cases, workflow, generator, verifier, embedding)
        with suppress(RuntimeError):
            embedding.to_cpu()
    report.update(
        mode=args.mode,
        context_tokens=args.context,
        split="development",
        model_digest=pin.digest,
        release_id=selected.release_id,
        benchmark_sha256=baseline.benchmark_sha256,
        verifier_sha256=digest(SYSTEM + canonical_json(SCHEMA)),
        draft_sha256=digest(ASSESSED_SYSTEM + RETRY + canonical_json(ASSESSED_SCHEMA)),
    )
    with (REPORTS / f"{args.name}.json").open(
        "x", encoding="utf-8", newline="\n"
    ) as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write("\n")


if __name__ == "__main__":
    main()
