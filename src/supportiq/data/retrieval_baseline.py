"""Run the lexical baseline against the pinned public development inputs."""

import argparse
import ctypes
import json
import platform
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from hashlib import sha256
from math import ceil
from pathlib import Path
from statistics import fmean
from time import perf_counter_ns
from typing import Annotated, Self

from pydantic import Field, model_validator

from supportiq.retrieval import BM25, Retriever
from supportiq.schemas._common import SHA256, VersionedRecord
from supportiq.schemas.benchmark import BenchmarkSplit
from supportiq.schemas.benchmark_v2 import BenchmarkPartition

from .acquisition_io import AcquisitionError, safe_path
from .benchmark_validation import load_development_partition
from .chunk_models import ChunkRecord
from .release_models import Bundle, ReleaseId, record_bytes, regular_file
from .release_store import read_active, read_release
from .retrieval_evaluation import (
    EvidencePlan,
    EvidenceScore,
    development_evidence,
    observe,
    pack_context,
)

_REGISTRY = "data/processed/releases/cloudflare"
_DEVELOPMENT = "data/benchmark/cloudflare-development-v2.0.0.json"
_ANALYZER = "english-arabic-technical-v1"
type PositiveInt = Annotated[int, Field(strict=True, gt=0)]


class BaselineConfig(VersionedRecord):
    release_id: ReleaseId
    benchmark_sha256: SHA256
    documents: PositiveInt
    chunks: PositiveInt
    gold_passages: PositiveInt
    k1: float = Field(gt=0, allow_inf_nan=False)
    b: float = Field(ge=0, le=1)
    candidate_limit: PositiveInt
    depths: tuple[PositiveInt, ...] = Field(min_length=1)
    context_budget: PositiveInt

    @model_validator(mode="after")
    def validate_depths(self) -> Self:
        if (
            tuple(sorted(set(self.depths))) != self.depths
            or self.depths[-1] > self.candidate_limit
        ):
            raise ValueError(
                "reporting depths must be unique, increasing and within the candidate limit"
            )
        return self


def load_inputs(
    root: Path, config: BaselineConfig
) -> tuple[BenchmarkPartition, Bundle]:
    registry = safe_path(root, _REGISTRY)
    active = read_active(registry)
    if active is None or active.active != config.release_id:
        raise ValueError("active corpus differs from the baseline pin")
    partition = load_development_partition(regular_file(root, _DEVELOPMENT))
    if sha256(record_bytes(partition)).hexdigest() != config.benchmark_sha256:
        raise ValueError("development benchmark differs from the baseline checksum")
    bundle = read_release(registry, config.release_id)
    if (bundle.manifest.documents, bundle.manifest.chunks) != (
        config.documents,
        config.chunks,
    ):
        raise ValueError("baseline corpus totals do not match the verified release")
    return partition, bundle


@dataclass(frozen=True)
class QueryResult:
    scenario_id: str
    language: str
    scenario_type: str
    topic: str
    status: str
    ranked_chunk_ids: tuple[str, ...]
    packed_chunk_ids: tuple[str, ...]
    packed_tokens: int
    packing_skips: int
    evidence: dict[str, EvidenceScore]


def run_queries(
    retriever: Retriever,
    partition: BenchmarkPartition,
    evidence: dict[str, EvidencePlan],
    scope: dict[str, ChunkRecord],
    config: BaselineConfig,
) -> tuple[list[QueryResult], list[float]]:
    if partition.split != BenchmarkSplit.DEVELOPMENT:
        raise ValueError("retrieval experiments require the development partition")
    rows, times = [], []
    for case in partition.scenarios:
        for language, query in case.variants.model_dump().items():
            result = observe(
                retriever, query, limit=config.candidate_limit, scope=scope
            )
            times.append(result.latency_ms)
            ranked = tuple(hit.chunk.chunk_id for hit in result.hits)
            packed, used, skipped = pack_context(
                result.hits, budget=config.context_budget
            )
            scores = {}
            if case.scenario_id in evidence:
                plan = evidence[case.scenario_id]
                scores = {
                    f"at_{k}": plan.score(ranked, cutoff=k) for k in config.depths
                }
                scores["packed"] = plan.score(packed)
            rows.append(
                QueryResult(
                    case.scenario_id,
                    language,
                    case.rubric.scenario_type,
                    case.topic or "none",
                    result.status,
                    ranked,
                    packed,
                    used,
                    skipped,
                    scores,
                )
            )
    return rows, times


def summarize(rows: Sequence[QueryResult], cutoffs: tuple[str, ...]) -> dict:
    summary = {
        "queries": len(rows),
        "status_counts": dict(sorted(Counter(row.status for row in rows).items())),
        "mean_candidates": fmean(len(row.ranked_chunk_ids) for row in rows),
        "packing_skips": sum(row.packing_skips for row in rows),
        "evidence": {},
    }
    for cutoff in cutoffs:
        scores = [row.evidence[cutoff] for row in rows if row.evidence]
        if not scores:
            continue
        ndcg = [score.ndcg for score in scores if score.ndcg is not None]
        summary["evidence"][cutoff] = {
            "queries": len(scores),
            "passage_recall": fmean(
                s.passages_found / s.passages_total for s in scores
            ),
            "passages_found": sum(s.passages_found for s in scores),
            "passages_total": sum(s.passages_total for s in scores),
            "required_fact_recall": fmean(
                s.facts_found / s.facts_total for s in scores
            ),
            "facts_found": sum(s.facts_found for s in scores),
            "facts_total": sum(s.facts_total for s in scores),
            "joint_successes": sum(s.joint_success for s in scores),
            "joint_success_rate": fmean(s.joint_success for s in scores),
            "mrr": fmean(s.reciprocal_rank for s in scores),
            "binary_gold_ndcg": fmean(ndcg) if ndcg else None,
            "ndcg_queries": len(ndcg),
        }
    return summary


def summarize_slices(rows: list[QueryResult], depths: tuple[int, ...]) -> dict:
    cutoffs = (*(f"at_{k}" for k in depths), "packed")
    summary = {"overall": summarize(rows, cutoffs)}
    for field in ("language", "topic", "scenario_type"):
        keys = sorted({getattr(row, field) for row in rows})
        summary[f"by_{field}"] = {
            key: summarize([row for row in rows if getattr(row, field) == key], cutoffs)
            for key in keys
        }
    groups = {}
    for row in rows:
        if row.evidence:
            groups.setdefault(row.scenario_id, []).append(row)
    summary["all_four_languages"] = {
        cutoff: {
            "groups": len(groups),
            "joint_successes": sum(
                len({row.language for row in group}) == 4
                and all(row.evidence[cutoff].joint_success for row in group)
                for group in groups.values()
            ),
        }
        for cutoff in cutoffs
    }
    return summary


def _peak_process_ram_bytes() -> int:
    if platform.system() != "Windows":
        import resource

        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak if platform.system() == "Darwin" else peak * 1024

    from ctypes import wintypes

    class ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.K32GetProcessMemoryInfo.argtypes = (
        wintypes.HANDLE,
        ctypes.POINTER(ProcessMemoryCounters),
        wintypes.DWORD,
    )
    kernel.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    info = ProcessMemoryCounters()
    info.cb = ctypes.sizeof(info)
    if not kernel.K32GetProcessMemoryInfo(
        kernel.GetCurrentProcess(), ctypes.byref(info), info.cb
    ):
        raise ctypes.WinError(ctypes.get_last_error())
    return info.PeakWorkingSetSize


def build_report(root: Path, config: BaselineConfig) -> dict:
    started = perf_counter_ns()
    partition, bundle = load_inputs(root, config)
    evidence = development_evidence(partition, bundle)
    if sum(len(plan.owners) for plan in evidence.values()) != config.gold_passages:
        raise ValueError("verified gold passage count differs from the baseline pin")
    verified = perf_counter_ns()
    scope = {
        chunk.chunk_id: chunk for chunks in bundle.chunks.values() for chunk in chunks
    }
    retriever = BM25(
        scope.values(), allowed_documents=bundle.prepared, k1=config.k1, b=config.b
    )
    if retriever.chunk_count != config.chunks:
        raise ValueError("lexical index does not contain the complete corpus")
    indexed = perf_counter_ns()
    first_query = partition.scenarios[0].variants.en
    cold = observe(retriever, first_query, limit=config.candidate_limit, scope=scope)
    for query in partition.scenarios[0].variants.model_dump().values():
        observe(retriever, query, limit=config.candidate_limit, scope=scope)
    rows, times = run_queries(retriever, partition, evidence, scope, config)
    elapsed = perf_counter_ns() - indexed
    results = summarize_slices(rows, config.depths)
    ordered = sorted(times)
    return {
        "schema_version": 1,
        "evaluation_split": "development",
        "method": "bm25",
        "analyzer": _ANALYZER,
        "config": config.model_dump(mode="json"),
        "manifest_sha256": sha256(record_bytes(bundle.manifest)).hexdigest(),
        "benchmark_version": partition.benchmark_version,
        "scenario_groups": len(partition.scenarios),
        "scenario_families": len({case.family_id for case in partition.scenarios}),
        "upstream_commit": bundle.manifest.upstream_commit,
        "results": results,
        "queries": [asdict(row) for row in rows],
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor(),
            "device": "cpu",
            "concurrency": 1,
            "warmup_queries": 4,
            "verified_inputs_ms": (verified - started) / 1e6,
            "index_build_ms": (indexed - verified) / 1e6,
            "cold_search_ms": cold.latency_ms,
            "warm_search_p50_ms": ordered[ceil(0.50 * len(ordered)) - 1],
            "warm_search_p95_ms": ordered[ceil(0.95 * len(ordered)) - 1],
            "query_phase_ms": elapsed / 1e6,
            "peak_process_ram_bytes": _peak_process_ram_bytes(),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        data = args.config.read_bytes()
        config = BaselineConfig.model_validate_json(data)
        report = build_report(Path.cwd(), config)
        report["config_sha256"] = sha256(data).hexdigest()
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            json.dump(report, output, indent=2, sort_keys=True, allow_nan=False)
            output.write("\n")
    except (AcquisitionError, OSError, ValueError) as error:
        parser.exit(1, f"Baseline failed: {error}\n")
    print(f"Wrote development results for {len(report['queries'])} formulations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
