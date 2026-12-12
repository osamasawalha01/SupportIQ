"""Replay and measure BM25 plus one dense model on the public development set."""

import argparse
import json
import os
from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns
from typing import Literal

from supportiq.compute_device import ComputeMode, resolve_device
from supportiq.dense_encoder import TorchEncoder
from supportiq.portfolio_assets import verify_persisted_index
from supportiq.retrieval import BM25, Retriever
from supportiq.schemas._common import VersionedRecord
from supportiq.schemas.benchmark_v2 import BenchmarkPartition

from .acquisition_io import AcquisitionError, safe_path
from .chunk_models import ChunkRecord
from .dense_assets import EncoderName, model_directory, read_spec, verify_artifacts
from .dense_baseline import _runtime, distribution, index_identity
from .dense_index import (
    DenseIndexManifest,
    DenseRetriever,
    IndexIdentity,
    verify_index,
    verify_model_pin,
)
from .hybrid_evaluation import (
    ReplayRetriever,
    SavedRanking,
    diagnose,
    matches_saved,
    paired_changes,
    verify_rankings,
)
from .hybrid_retrieval import HybridRetriever, HybridTrace
from .release_models import Bundle, record_bytes, regular_file
from .retrieval_baseline import (
    BaselineConfig,
    load_inputs,
    run_queries,
    summarize_slices,
)
from .retrieval_evaluation import development_evidence, observe

_METHODS = ("bm25", "bge-m3", "qwen3-0.6b")
_DEFAULT_ARCHIVES = (
    "bm25-final-a.json",
    "dense-bge-m3-eval-a.json",
    "dense-qwen3-0.6b-eval-a.json",
)


class RRFConfig(VersionedRecord):
    k: Literal[60]
    branch_limit: Literal[20]


@dataclass(frozen=True)
class Inputs:
    config: BaselineConfig
    rrf: RRFConfig
    partition: BenchmarkPartition
    bundle: Bundle
    scope: dict[str, ChunkRecord]
    reference: dict
    rankings: dict[str, tuple[SavedRanking, ...]]


def load_rankings(root: Path, filenames: list[str]) -> Inputs:
    config_bytes = regular_file(
        root, "config/retrieval/cloudflare-bm25.json"
    ).read_bytes()
    config = BaselineConfig.model_validate_json(config_bytes)
    rrf = RRFConfig.model_validate_json(
        regular_file(root, "config/retrieval/cloudflare-rrf.json").read_bytes()
    )
    partition, bundle = load_inputs(root, config)
    scope = {
        chunk.chunk_id: chunk for chunks in bundle.chunks.values() for chunk in chunks
    }
    reference = json.loads(
        regular_file(
            root, "reports/retrieval/cloudflare-dense/summary.json"
        ).read_bytes()
    )
    pin = reference["evaluation"]
    if (
        rrf.branch_limit != config.candidate_limit
        or len(scope) != config.chunks
        or pin["release_id"] != config.release_id
        or pin["benchmark_sha256"] != config.benchmark_sha256
        or pin["config_sha256"] != sha256(config_bytes).hexdigest()
        or pin["release_manifest_sha256"]
        != sha256(record_bytes(bundle.manifest)).hexdigest()
    ):
        raise ValueError("committed retrieval reference differs from verified inputs")
    rankings = {}
    for method, filename in zip(_METHODS, filenames, strict=True):
        if Path(filename).name != filename or not filename.endswith(".json"):
            raise ValueError(
                "saved archives must be JSON filenames inside the local retrieval directory"
            )
        report = regular_file(root, f"data/processed/retrieval/{filename}")
        rankings[method] = verify_rankings(
            json.loads(report.read_bytes()), reference, method, partition, config, scope
        )
    return Inputs(config, rrf, partition, bundle, scope, reference, rankings)


@contextmanager
def open_live(root: Path, inputs: Inputs, model: EncoderName):
    with open_pinned_live(
        root,
        inputs.bundle,
        inputs.scope,
        inputs.config,
        inputs.reference["method_results"][model],
        model,
    ) as components:
        yield components


@contextmanager
def open_pinned_live(
    root: Path,
    bundle: Bundle,
    scope: dict[str, ChunkRecord],
    config: BaselineConfig,
    receipt: dict,
    model: EncoderName,
    *,
    compute_mode: ComputeMode = "cuda",
):
    """Open the committed retrieval components without a benchmark partition."""
    fingerprint = receipt["index_id"]
    if model == "qwen3-0.6b":
        verify_persisted_index(root, root, bundle.manifest.release_id, fingerprint)
    index_path = safe_path(
        root, f"data/processed/retrieval/dense-indexes/{fingerprint}"
    )
    pinned = DenseIndexManifest.model_validate_json(
        regular_file(index_path, "manifest.json").read_bytes()
    ).identity
    if (
        pinned.fingerprint != fingerprint
        or pinned.release_id != bundle.manifest.release_id
    ):
        raise ValueError("index identity differs from the selected release or receipt")
    spec = read_spec(root, model)
    verify_model_pin(pinned, model, spec)
    directory = model_directory(root, model, spec)
    verify_artifacts(directory, spec)
    device = resolve_device(compute_mode)
    encoder = TorchEncoder(model, directory, spec, device=device)
    if device == "cuda":
        encoder.torch.cuda.reset_peak_memory_stats()
    current = index_identity(bundle, model, spec, encoder)
    identity = _verified_query_identity(current, pinned, fingerprint)
    from qdrant_client import QdrantClient

    with closing(QdrantClient(path=str(safe_path(index_path, "qdrant")))) as client:
        manifest = verify_index(client, index_path, identity, scope)
        if manifest.vectors_sha256 != receipt["index_vectors_sha256"]:
            raise ValueError("live index vectors differ from the committed receipt")
        lexical = BM25(
            scope.values(),
            allowed_documents=bundle.prepared,
            k1=config.k1,
            b=config.b,
        )
        encoder.load()
        yield lexical, DenseRetriever(client, identity, scope, encoder), encoder


def _verified_query_identity(
    current: IndexIdentity, pinned: IndexIdentity, fingerprint: str
) -> IndexIdentity:
    if (
        current.device == "cpu"
        and pinned.device == "cuda"
        and current.model == "qwen3-0.6b"
    ):
        # The existing index records how its *documents* were encoded. CPU
        # queries use the same model and encoder in FP32 against those vectors.
        torch = current.backends["torch"].split("+", 1)[0]
        pinned_torch = pinned.backends["torch"]
        if torch == pinned_torch.split("+", 1)[0]:
            current = current.model_copy(
                update={
                    "device": "cuda",
                    "cuda_build": pinned.cuda_build,
                    "backends": {**current.backends, "torch": pinned_torch},
                }
            )
    if pinned != current or pinned.fingerprint != fingerprint:
        raise ValueError("live encoder does not match the committed index identity")
    return pinned


def compare(
    inputs: Inputs,
    model: EncoderName,
    lexical: Retriever,
    dense: Retriever,
    *,
    live: bool,
) -> tuple[dict, dict]:
    config, scope, partition = inputs.config, inputs.scope, inputs.partition
    evidence = development_evidence(partition, inputs.bundle)
    if sum(len(plan.owners) for plan in evidence.values()) != config.gold_passages:
        raise ValueError("verified gold passage count differs from the baseline pin")
    traces: list[HybridTrace] = []
    retriever = HybridRetriever(
        lexical,
        dense,
        scope,
        k=inputs.rrf.k,
        branch_limit=inputs.rrf.branch_limit,
        record=traces.append,
    )
    runtime = {}
    if live:
        variants = partition.scenarios[0].variants
        cold = observe(
            retriever, variants.en, limit=config.candidate_limit, scope=scope
        )
        runtime["cold_retrieval_ms"] = cold.latency_ms
        runtime["cold_status"] = cold.status
        warmups = [
            observe(retriever, query, limit=config.candidate_limit, scope=scope)
            for query in variants.model_dump().values()
        ]
        runtime["warmup_status_counts"] = dict(
            Counter(result.status for result in warmups)
        )
        traces.clear()
        dense.timings.clear()
        dense.scores.clear()
    rows, times = run_queries(retriever, partition, evidence, scope, config)
    diagnostics = [
        diagnose(row, trace, evidence.get(row.scenario_id), scope)
        for row, trace in zip(rows, traces, strict=True)
    ]
    results = {
        "evaluation_split": "development",
        "model": model,
        "evaluation": inputs.reference["evaluation"],
        "rrf": inputs.rrf.model_dump(mode="json"),
        "results": summarize_slices(rows, config.depths),
        "paired_vs_baselines": {
            name: paired_changes(rows, saved) for name, saved in inputs.rankings.items()
        },
        "failure_attribution": dict(
            Counter(item.outcome for item in diagnostics if item.outcome is not None)
        ),
        "duplicate_and_complement_diagnostics": {
            "shared_branch_candidates": sum(
                item.shared_branch_candidates for item in diagnostics
            ),
            "duplicate_packed_texts": sum(
                item.duplicate_packed_texts for item in diagnostics
            ),
            "overlapping_packed_pairs": sum(
                item.overlapping_packed_pairs for item in diagnostics
            ),
            "partial_joint_options": sum(
                item.partial_joint_option for item in diagnostics
            ),
            "missing_restriction_complements": sum(
                item.missing_restriction_complement for item in diagnostics
            ),
            "partially_covered_multi_document": sum(
                item.partially_covered_multi_document for item in diagnostics
            ),
        },
        "branch_status_counts": {
            name: dict(Counter(getattr(trace, name).status for trace in traces))
            for name in ("lexical", "dense")
        },
        "ranked_and_packed": [asdict(row) for row in rows],
        "diagnostics": [asdict(item) for item in diagnostics],
    }
    if live:
        results["live_branch_mismatches"] = sum(
            not matches_saved(trace, lexical_saved, dense_saved)
            for trace, lexical_saved, dense_saved in zip(
                traces, inputs.rankings["bm25"], inputs.rankings[model], strict=True
            )
        )
        runtime.update(
            warm_retrieval_ms=distribution(times),
            warm_lexical_ms=distribution(
                [trace.lexical.latency_ms for trace in traces]
            ),
            warm_dense_ms=distribution([trace.dense.latency_ms for trace in traces]),
            warm_fusion_ms=distribution(
                [trace.fusion_ms for trace in traces if trace.fusion_ms is not None]
            )
            if any(trace.fusion_ms is not None for trace in traces)
            else None,
        )
        if dense.timings:
            runtime["warm_dense_encoding_ms"] = distribution(
                [timing.encode_ms for timing in dense.timings]
            )
            runtime["warm_dense_vector_search_ms"] = distribution(
                [timing.vector_search_ms for timing in dense.timings]
            )
    return results, runtime


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("replay", "live"))
    parser.add_argument("model", choices=("bge-m3", "qwen3-0.6b"))
    parser.add_argument(
        "--archives",
        nargs=3,
        default=_DEFAULT_ARCHIVES,
        metavar=("BM25", "BGE", "QWEN"),
    )
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    try:
        root = Path.cwd()
        started = perf_counter_ns()
        inputs = load_rankings(root, args.archives)
        if args.mode == "replay":
            lexical, dense = (
                ReplayRetriever(
                    inputs.rankings[method], branch_limit=inputs.rrf.branch_limit
                )
                for method in ("bm25", args.model)
            )
            report, _ = compare(inputs, args.model, lexical, dense, live=False)
        else:
            with open_live(root, inputs, args.model) as (lexical, dense, encoder):
                setup_ms = (perf_counter_ns() - started) / 1e6
                report, runtime = compare(inputs, args.model, lexical, dense, live=True)
                report["runtime"] = {
                    **_runtime(encoder),
                    "setup_ms": setup_ms,
                    **runtime,
                }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            json.dump(report, output, indent=2, sort_keys=True, allow_nan=False)
            output.write("\n")
    except (
        AcquisitionError,
        OSError,
        ValueError,
        RuntimeError,
        KeyError,
        TypeError,
    ) as error:
        parser.exit(1, f"Hybrid baseline failed: {error}\n")
    print(f"Wrote development {args.mode} report for BM25 + {args.model}.")


if __name__ == "__main__":
    main()
