"""Build and evaluate one pinned dense model on the public development partition."""

import argparse
import json
import os
import platform
from collections import defaultdict
from contextlib import closing
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from math import ceil
from pathlib import Path
from time import perf_counter_ns

from supportiq import dense_encoder
from supportiq.dense_encoder import (
    QWEN_INSTRUCTION,
    Device,
    TorchEncoder,
    validate_vector,
)
from supportiq.schemas.benchmark_v2 import BenchmarkPartition

from .acquisition_io import AcquisitionError, safe_path
from .chunk_models import ChunkRecord
from .dense_assets import (
    EncoderName,
    ModelSpec,
    model_directory,
    read_spec,
    verify_artifacts,
)
from .dense_index import DenseRetriever, IndexIdentity, build_index, verify_index
from .release_models import Bundle, record_bytes, regular_file
from .retrieval_baseline import (
    BaselineConfig,
    _peak_process_ram_bytes,
    load_inputs,
    run_queries,
    summarize_slices,
)
from .retrieval_evaluation import development_evidence, observe

_BASE_CONFIG = "config/retrieval/cloudflare-bm25.json"


def distribution(samples: list[int] | list[float]) -> dict:
    ordered = sorted(samples)
    return {
        "count": len(ordered),
        "p50": ordered[ceil(0.50 * len(ordered)) - 1],
        "p95": ordered[ceil(0.95 * len(ordered)) - 1],
        "max": ordered[-1],
    }


def profile_lengths(
    encoder: TorchEncoder, scope: dict[str, ChunkRecord], partition: BenchmarkPartition
) -> tuple[dict, tuple[str, str]]:
    chunk_lengths = {
        ident: encoder.token_length(chunk.text, query=False)
        for ident, chunk in scope.items()
    }
    query_lengths = defaultdict(list)
    longest_query, longest_length = "", 0
    for case in partition.scenarios:
        for language, query in case.variants.model_dump().items():
            length = encoder.token_length(query, query=True)
            query_lengths[language].append(length)
            if length > longest_length:
                longest_query, longest_length = query, length
    longest_chunk = max(chunk_lengths, key=chunk_lengths.__getitem__)
    profile = {
        "effective_context_tokens": encoder.context_tokens,
        "chunks": distribution(list(chunk_lengths.values())),
        "longest_chunk_id": longest_chunk,
        "query_lengths_by_language": {
            key: distribution(lengths) for key, lengths in query_lengths.items()
        },
    }
    return profile, (scope[longest_chunk].text, longest_query)


def _runtime(encoder: TorchEncoder) -> dict:
    runtime = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor(),
        "device": encoder.device,
        "precision": "float16" if encoder.device == "cuda" else "float32",
        "batch_size": 1,
        "concurrency": 1,
        "peak_process_ram_bytes": _peak_process_ram_bytes(),
    }
    if encoder.device == "cuda":
        cuda = encoder.torch.cuda
        runtime.update(
            gpu=cuda.get_device_name(0),
            cuda_build=encoder.torch.version.cuda,
            gpu_peak_allocated_bytes=cuda.max_memory_allocated(),
            gpu_peak_reserved_bytes=cuda.max_memory_reserved(),
        )
    return runtime


def index_identity(
    bundle: Bundle, model: EncoderName, spec: ModelSpec, encoder: TorchEncoder
) -> IndexIdentity:
    return IndexIdentity(
        schema_version=1,
        release_id=bundle.manifest.release_id,
        release_manifest_sha256=sha256(record_bytes(bundle.manifest)).hexdigest(),
        model=model,
        model_pin_sha256=sha256(record_bytes(spec)).hexdigest(),
        encoder_sha256=sha256(Path(dense_encoder.__file__).read_bytes()).hexdigest(),
        device=encoder.device,
        cuda_build=encoder.torch.version.cuda if encoder.device == "cuda" else None,
        context_tokens=encoder.context_tokens,
        query_instruction=QWEN_INSTRUCTION if model == "qwen3-0.6b" else None,
        backends={
            package: version(package)
            for package in ("torch", "transformers", "flagembedding", "qdrant-client")
        },
    )


def execute(root: Path, model: EncoderName, *, device: Device, action: str) -> dict:
    from qdrant_client import QdrantClient

    config_data = regular_file(root, _BASE_CONFIG).read_bytes()
    config = BaselineConfig.model_validate_json(config_data)
    partition, bundle = load_inputs(root, config)
    evidence = development_evidence(partition, bundle)
    if sum(len(plan.owners) for plan in evidence.values()) != config.gold_passages:
        raise ValueError("verified gold passage count differs from the baseline pin")
    scope = {
        chunk.chunk_id: chunk for chunks in bundle.chunks.values() for chunk in chunks
    }
    if len(scope) != config.chunks:
        raise ValueError("dense retrieval requires every unique verified corpus chunk")
    spec = read_spec(root, model)
    directory = model_directory(root, model, spec)
    started = perf_counter_ns()
    verify_artifacts(directory, spec)
    verified = perf_counter_ns()
    encoder = TorchEncoder(model, directory, spec, device=device)
    tokenizer_ready = perf_counter_ns()
    identity = index_identity(bundle, model, spec, encoder)
    index_path = safe_path(
        root, f"data/processed/retrieval/dense-indexes/{identity.fingerprint}"
    )
    report = {
        "schema_version": 1,
        "evaluation_split": "development",
        "config": config.model_dump(mode="json"),
        "config_sha256": sha256(config_data).hexdigest(),
        "model_revision": spec.revision,
        "benchmark_version": partition.benchmark_version,
        "scenario_groups": len(partition.scenarios),
        "scenario_families": len({case.family_id for case in partition.scenarios}),
    }
    if device == "cuda":
        encoder.torch.cuda.reset_peak_memory_stats()
    if action == "build":
        profile, (longest_chunk, longest_query) = profile_lengths(
            encoder, scope, partition
        )
        profiled = perf_counter_ns()
        encoder.load()
        for text, is_query in ((longest_chunk, False), (longest_query, True)):
            validate_vector(encoder.encode(text, query=is_query))
        encoder.synchronize()
        build_started = perf_counter_ns()
        manifest = build_index(index_path, identity, scope, encoder)
        encoder.synchronize()
        report["token_lengths"] = profile
        timings = {
            "tokenize_profile_ms": (profiled - tokenizer_ready) / 1e6,
            "model_load_and_longest_smoke_ms": (build_started - profiled) / 1e6,
            "index_build_and_verify_ms": (perf_counter_ns() - build_started) / 1e6,
            "index_bytes": sum(
                file.stat().st_size for file in index_path.rglob("*") if file.is_file()
            ),
        }
    else:
        encoder.load()
        loaded = perf_counter_ns()
        # Require a published manifest before Qdrant can open or create local files.
        regular_file(index_path, "manifest.json")
        with closing(QdrantClient(path=str(safe_path(index_path, "qdrant")))) as client:
            manifest = verify_index(client, index_path, identity, scope)
            ready = perf_counter_ns()
            retriever = DenseRetriever(client, identity, scope, encoder)
            variants = partition.scenarios[0].variants
            first = observe(
                retriever, variants.en, limit=config.candidate_limit, scope=scope
            )
            cold = retriever.timings[0]
            for query in variants.model_dump().values():
                observe(retriever, query, limit=config.candidate_limit, scope=scope)
            retriever.timings.clear()
            retriever.scores.clear()
            rows, end_to_end = run_queries(
                retriever, partition, evidence, scope, config
            )
        report["results"] = summarize_slices(rows, config.depths)
        report["queries"] = [asdict(row) for row in rows]
        report["query_scores"] = retriever.scores
        timings = {
            "model_load_ms": (loaded - tokenizer_ready) / 1e6,
            "index_open_verify_ms": (ready - loaded) / 1e6,
            "cold_retrieval_ms": first.latency_ms,
            "cold_query_encode_ms": cold.encode_ms,
            "cold_vector_search_ms": cold.vector_search_ms,
            "warmup_queries": 4,
            "warm_retrieval_ms": distribution(end_to_end),
            "warm_query_encode_ms": distribution(
                [item.encode_ms for item in retriever.timings]
            ),
            "warm_vector_search_ms": distribution(
                [item.vector_search_ms for item in retriever.timings]
            ),
        }
    report["index"] = manifest.model_dump(mode="json")
    report["index_id"] = identity.fingerprint
    report["runtime"] = {
        **_runtime(encoder),
        "asset_verify_ms": (verified - started) / 1e6,
        "tokenizer_init_ms": (tokenizer_ready - verified) / 1e6,
        **timings,
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "evaluate"))
    parser.add_argument("model", choices=("bge-m3", "qwen3-0.6b"))
    parser.add_argument("--device", choices=("cuda", "cpu"), default="cuda")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    try:
        report = execute(Path.cwd(), args.model, device=args.device, action=args.action)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            json.dump(report, output, indent=2, sort_keys=True, allow_nan=False)
            output.write("\n")
    except (AcquisitionError, OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"Dense baseline failed: {error}\n")
    print(f"Wrote {args.model} {args.action} report.")


if __name__ == "__main__":
    main()
