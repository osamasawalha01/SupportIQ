"""Capture and verify the two development candidate windows without gold input."""

import json
from collections.abc import Sequence
from pathlib import Path

from supportiq.retrieval import SearchHit

from .hybrid_baseline import Inputs, open_live
from .hybrid_retrieval import HybridRetriever, HybridTrace, fuse
from .release_models import regular_file
from .retrieval_context import RetrievalObservation, result_digest
from .retrieval_selection import require_prefix
from .retrieval_tracking import REPORT

DENSE = "qwen3-0.6b"
DEPTHS = (20, 30)


def pools(trace: HybridTrace, *, depth: int, k: int) -> tuple[SearchHit, ...]:
    return fuse(
        trace.lexical.hits[:depth], trace.dense.hits[:depth], k=k, limit=2 * depth
    )


def branch_ids(traces: Sequence[HybridTrace]) -> list[list[list[str]]]:
    return [
        [
            [hit.chunk.chunk_id for hit in branch.hits]
            for branch in (trace.lexical, trace.dense)
        ]
        for trace in traces
    ]


def candidate_pin(root: Path, inputs: Inputs, depth: int) -> str:
    reference = json.loads(regular_file(root, REPORT).read_bytes())
    if reference["evaluation"] != inputs.reference["evaluation"]:
        raise ValueError("candidate receipt mismatch")
    receipt = (
        reference["reproducibility"]
        if depth == 20
        else reference["trials"]["depth30-full"]
    )
    return receipt["branch_ids_sha256"]


def read_candidates(
    rows: list, inputs: Inputs, *, depth: int, receipt: str
) -> list[HybridTrace]:
    if result_digest(rows) != receipt:
        raise ValueError("candidate rankings differ from the stage receipt")
    if len(rows) != len(inputs.rankings["bm25"]) or len(rows) != len(
        inputs.rankings[DENSE]
    ):
        raise ValueError("candidate archive must cover every development formulation")
    traces = []
    for row, lexical, dense in zip(
        rows, inputs.rankings["bm25"], inputs.rankings[DENSE], strict=True
    ):
        left, right = row
        for ids in row:
            if (
                len(ids) > depth
                or len(set(ids)) != len(ids)
                or any(ident not in inputs.scope for ident in ids)
            ):
                raise ValueError("candidate row contains duplicate or out-of-scope IDs")
        trace = HybridTrace(
            *(
                RetrievalObservation(
                    tuple(SearchHit(inputs.scope[ident], 0.0) for ident in ids),
                    0.0,
                    "ok" if ids else "empty",
                )
                for ids in (left, right)
            ),
            fusion_ms=None,
        )
        require_prefix(trace, lexical, dense, inputs.rrf.branch_limit)
        traces.append(trace)
    return traces


def saved_depth20(root: Path, inputs: Inputs) -> list[HybridTrace]:
    rows = [
        [[hit.chunk.chunk_id for hit in row.hits] for row in (left, right)]
        for left, right in zip(
            inputs.rankings["bm25"], inputs.rankings[DENSE], strict=True
        )
    ]
    return read_candidates(
        rows, inputs, depth=20, receipt=candidate_pin(root, inputs, 20)
    )


def capture_depth30(root: Path, inputs: Inputs) -> list[list[list[str]]]:
    traces: list[HybridTrace] = []
    with open_live(root, inputs, DENSE) as (lexical, dense, _):
        search = HybridRetriever(
            lexical,
            dense,
            inputs.scope,
            k=inputs.rrf.k,
            branch_limit=30,
            record=traces.append,
        )
        for saved in inputs.rankings[DENSE]:
            search.search(saved.query, limit=60)
    rows = branch_ids(traces)
    read_candidates(rows, inputs, depth=30, receipt=candidate_pin(root, inputs, 30))
    return rows
