"""Profile Stage 3.1 with the pinned model and existing public retrieval rankings."""

import argparse
import json
import os
import socket
import subprocess
from collections import Counter, defaultdict
from contextlib import contextmanager, suppress
from dataclasses import asdict
from pathlib import Path
from threading import Event, Thread
from time import monotonic, sleep

from supportiq.data.hybrid_baseline import _DEFAULT_ARCHIVES, load_rankings
from supportiq.data.reranker_candidates import pools, saved_depth20
from supportiq.data.retrieval_context import (
    SELECTED_CONFIG,
    SelectedRetrieval,
    pack_context,
)
from supportiq.generation import (
    ContextOverflow,
    ContextPassage,
    GenerationRequest,
    HistoryTurn,
    InvalidModelResponse,
    ModelFailure,
    ModelOutOfMemory,
    ModelTimeout,
    PromptIntegrityError,
)
from supportiq.ollama_generation import (
    MODEL,
    PORT,
    OllamaGenerator,
    OllamaPin,
    loopback,
)

PIN = Path("config/generation/ollama-qwen35.json")
REPORTS = Path("data/processed/stage3.1")
LANGUAGES = {"en": 8, "msa": 8, "ar_jo": 7, "ar_en_mixed": 7}
HISTORY = (
    HistoryTurn(role="user", content="Please keep the troubleshooting steps concise."),
    HistoryTurn(
        role="assistant",
        content="I will focus on evidence from the supplied documentation.",
    ),
)


@contextmanager
def server(log: Path, *, model: str = MODEL):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", PORT))
    env = os.environ | {
        "OLLAMA_HOST": f"127.0.0.1:{PORT}",
        "OLLAMA_NO_CLOUD": "1",
        "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_MAX_LOADED_MODELS": "1",
        "OLLAMA_DEBUG": "false",
        "OLLAMA_DEBUG_LOG_REQUESTS": "false",
        "OLLAMA_NOPRUNE": "true",
        "OLLAMA_VULKAN": "false",
        "HTTP_PROXY": "http://127.0.0.1:1",
        "HTTPS_PROXY": "http://127.0.0.1:1",
        "NO_PROXY": "127.0.0.1,localhost",
    }
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    with (
        log.open("xb") as output,
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=output,
            stderr=subprocess.STDOUT,
            env=env,
            creationflags=flags,
        ) as process,
    ):
        try:
            deadline = monotonic() + 60
            while True:
                if process.poll() is not None:
                    raise ModelFailure("dedicated Ollama server exited during startup")
                try:
                    loopback(PORT, "/api/version", None, min(deadline, monotonic() + 2))
                    break
                except (ModelFailure, ModelTimeout):
                    if monotonic() >= deadline:
                        raise
                    sleep(0.2)
            if b"Ollama cloud disabled: true" not in log.read_bytes():
                raise ModelFailure(
                    "dedicated Ollama server did not confirm cloud features are disabled"
                )
            yield
        finally:
            if process.poll() is None:
                with suppress(ModelFailure, ModelTimeout, InvalidModelResponse):
                    loopback(
                        PORT,
                        "/api/generate",
                        {"model": model, "keep_alive": 0},
                        monotonic() + 8,
                    )
                process.terminate()
            process.wait(timeout=10)


def sample() -> list[tuple[str, GenerationRequest]]:
    root = Path.cwd()
    inputs = load_rankings(root, list(_DEFAULT_ARCHIVES))
    selected = SelectedRetrieval.model_validate_json(
        (root / SELECTED_CONFIG).read_bytes()
    )
    selected.verify_pins(
        inputs.reference["evaluation"], inputs.reference["method_results"]["qwen3-0.6b"]
    )
    groups = defaultdict(list)
    variants = (
        item
        for case in inputs.partition.scenarios
        for item in case.variants.model_dump().items()
    )
    for (language, query), trace in zip(
        variants, saved_depth20(root, inputs), strict=True
    ):
        hits = pools(trace, depth=selected.branch_limit, k=selected.fusion_k)[
            : selected.candidate_limit
        ]
        ids, _, _ = pack_context(hits, budget=selected.estimated_token_budget)
        groups[language].append(
            GenerationRequest(
                query=query,
                evidence=tuple(
                    ContextPassage(
                        reference=f"e{index + 1}",
                        text=inputs.scope[ident].text,
                        answer_eligible=not inputs.scope[
                            ident
                        ].evidence.requires_additional_evidence,
                    )
                    for index, ident in enumerate(ids)
                ),
            )
        )
    result = []
    for language, quota in LANGUAGES.items():
        ordered = sorted(
            groups[language],
            key=lambda item: len(item.query) + sum(len(p.text) for p in item.evidence),
        )
        if len(ordered) < quota:
            raise RuntimeError("development scenario sample is incomplete")
        for index in range(quota):
            choice = ordered[index * (len(ordered) - 1) // (quota - 1)]
            if index % 2:
                choice = choice.model_copy(update={"history": HISTORY})
            result.append((language, choice))
    return result


def gpu_memory() -> tuple[int, int]:
    output = subprocess.check_output(
        [
            "nvidia-smi",
            "--query-gpu=memory.used,memory.total",
            "--format=csv,noheader,nounits",
        ],
        text=True,
        timeout=5,
    )
    used, total = output.splitlines()[0].split(",")
    return int(used), int(total)


@contextmanager
def gpu_samples():
    samples = [gpu_memory()]
    stop = Event()

    def monitor() -> None:
        while not stop.wait(0.2):
            with suppress(OSError, ValueError, subprocess.SubprocessError):
                samples.append(gpu_memory())

    thread = Thread(target=monitor, daemon=True)
    thread.start()
    try:
        yield samples
    finally:
        stop.set()
        thread.join(timeout=6)


def stats(values: list[float]) -> dict:
    ordered = sorted(values)
    if not ordered:
        return {}

    def percentile(ratio):
        return ordered[(len(ordered) * ratio + 99) // 100 - 1]

    return {
        "p50": round(percentile(50), 3),
        "p95": round(percentile(95), 3),
        "max": round(ordered[-1], 3),
    }


def profile(
    generator: OllamaGenerator, cases: list[tuple[str, GenerationRequest]]
) -> dict:
    records = []
    outcomes = Counter()
    before, total = gpu_memory()
    with gpu_samples() as memory:
        for language, request in cases:
            start = monotonic()
            try:
                outcome = generator.generate(request)
                record = {
                    "status": "valid",
                    "outcome": outcome.draft.outcome,
                    **asdict(outcome.metrics),
                }
            except (
                ContextOverflow,
                ModelTimeout,
                ModelOutOfMemory,
                PromptIntegrityError,
                ModelFailure,
                InvalidModelResponse,
            ) as error:
                record = {
                    "status": type(error).__name__,
                    "total_seconds": monotonic() - start,
                }
                if isinstance(error, ContextOverflow):
                    record["prompt_tokens"] = error.prompt_tokens
                elif isinstance(error, InvalidModelResponse):
                    record["validation_failure"] = str(error)
            records.append({"language": language, **record})
            outcomes[record.get("outcome", record["status"])] += 1
            print(
                f"{generator.pin.context_length}: {len(records)}/{len(cases)} {language} {record['status']}",
                flush=True,
            )
    active = loopback(PORT, "/api/ps", None, monotonic() + 5)["models"]
    runtime = active[0] if len(active) == 1 else {}
    valid = [row for row in records if row["status"] == "valid"]
    warm = [row for row in records[1:] if row["status"] == "valid"]
    return {
        "context_length": generator.pin.context_length,
        "allocated_context": runtime.get("context_length"),
        "requests": len(records),
        "language_counts": dict(Counter(row["language"] for row in records)),
        "outcomes": dict(outcomes),
        "valid_drafts": len(valid),
        "cold_latency_seconds": records[0]["total_seconds"],
        "warm_latency_seconds": stats([row["total_seconds"] for row in records[1:]]),
        "warm_success_latency_seconds": stats([row["total_seconds"] for row in warm]),
        "prompt_tokens": stats([row["prompt_tokens"] for row in valid]),
        "generated_tokens": stats([row["generated_tokens"] for row in valid]),
        "generation_tokens_per_second": stats(
            [row["generation_tokens_per_second"] for row in valid]
        ),
        "preflight_seconds_warm": stats([row["preflight_seconds"] for row in warm]),
        "additional_attempts": sum(row["attempts"] - 1 for row in valid),
        "thinking_detected": sum(row["thinking_detected"] for row in valid),
        "device_vram_before_mib": before,
        "device_vram_sampled_peak_mib": max(used for used, _ in memory),
        "device_vram_total_mib": total,
        "ollama_resident_bytes": runtime.get("size"),
        "ollama_vram_bytes": runtime.get("size_vram"),
        "requests_metrics": records,
    }


def audit_boundary(generator: OllamaGenerator, request: GenerationRequest) -> dict:
    payload = generator._request(request)
    deadline = monotonic() + generator.pin.deadline_seconds
    with_schema = loopback(
        PORT, "/api/chat", payload | {"_debug_render_only": True}, deadline
    )
    without_schema = loopback(
        PORT,
        "/api/chat",
        {key: value for key, value in payload.items() if key != "format"}
        | {"_debug_render_only": True},
        deadline,
    )
    if with_schema["_debug_info"] != without_schema["_debug_info"]:
        raise PromptIntegrityError("schema unexpectedly changes the rendered prompt")
    oversized = GenerationRequest(
        query="Synthetic boundary check",
        evidence=tuple(
            ContextPassage(
                reference=f"check{index}", text=" x" * 4200, answer_eligible=True
            )
            for index in range(2)
        ),
    )
    try:
        generator.generate(oversized)
    except ContextOverflow as error:
        return {
            "schema_changes_render": False,
            "overflow_preflight_tokens": error.prompt_tokens,
        }
    raise PromptIntegrityError("oversized control was accepted")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, help="new local report stem")
    parser.add_argument(
        "--contexts", nargs="+", type=int, choices=(4096, 8192), default=[4096, 8192]
    )
    args = parser.parse_args()
    if not args.name.isascii() or not args.name.replace("-", "").isalnum():
        parser.error("use an ASCII report stem with only letters, digits, or hyphens")
    pin = OllamaPin.model_validate_json(PIN.read_bytes())
    cases = sample()
    REPORTS.mkdir(parents=True, exist_ok=True)
    results = {}
    with server(REPORTS / f"{args.name}-server.log"):
        for size in args.contexts:
            settings = OllamaPin.model_validate(
                pin.model_dump() | {"context_length": size}
            )
            generator = OllamaGenerator(settings, REPORTS / f"{args.name}-server.log")
            try:
                results[str(size)] = profile(generator, cases)
                results[str(size)]["boundary_audit"] = audit_boundary(
                    generator, cases[-1][1]
                )
            finally:
                generator.unload()
    with (REPORTS / f"{args.name}.json").open(
        "x", encoding="utf-8", newline="\n"
    ) as report:
        json.dump(results, report, indent=2, ensure_ascii=False)
        report.write("\n")


if __name__ == "__main__":
    main()
