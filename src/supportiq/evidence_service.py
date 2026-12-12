"""Load the selected retrieval stack once and expose verified evidence."""

from collections.abc import Mapping
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from typing import Literal

from supportiq.compute_device import ComputeMode
from supportiq.data.chunk_models import ChunkRecord
from supportiq.data.hybrid_baseline import open_pinned_live
from supportiq.data.hybrid_retrieval import HybridRetriever
from supportiq.data.release_models import record_bytes, regular_file
from supportiq.data.release_store import read_active, read_release
from supportiq.data.retrieval_baseline import BaselineConfig
from supportiq.data.retrieval_context import (
    SELECTED_CONFIG,
    RetrievalExecutionError,
    SelectedRetrieval,
    retrieve_context,
)
from supportiq.dense_encoder import Device
from supportiq.evidence_contracts import EvidenceItem, EvidenceResult
from supportiq.rag_evidence import issue_evidence
from supportiq.retrieval import Retriever
from supportiq.schemas._common import SHA256, VersionedRecord

type EvidenceProfile = Literal["selected", "stage41-budget3000"]
CANDIDATE_PROFILE = "stage41-budget3000"
DEFAULT_EVIDENCE_PROFILE: EvidenceProfile = CANDIDATE_PROFILE
CANDIDATE_CONFIG = "config/retrieval/cloudflare-stage41-budget3000.json"


class EvidenceBudgetCandidate(VersionedRecord):
    profile: Literal["stage41-budget3000"]
    baseline_sha256: SHA256
    estimated_token_budget: Literal[3000]


def read_evidence_profile(
    root: Path, profile: EvidenceProfile
) -> tuple[SelectedRetrieval, Literal[2000, 3000]]:
    selected, budget, _ = _verified_profile(root, profile)
    return selected, budget


def _verified_profile(
    root: Path, profile: EvidenceProfile
) -> tuple[SelectedRetrieval, Literal[2000, 3000], str]:
    baseline = regular_file(root, SELECTED_CONFIG).read_bytes()
    selected = SelectedRetrieval.model_validate_json(baseline)
    if profile == "selected":
        return selected, selected.estimated_token_budget, sha256(baseline).hexdigest()
    if profile != CANDIDATE_PROFILE:
        raise ValueError("unknown evidence profile")
    candidate_bytes = regular_file(root, CANDIDATE_CONFIG).read_bytes()
    candidate = EvidenceBudgetCandidate.model_validate_json(candidate_bytes)
    if sha256(baseline).hexdigest() != candidate.baseline_sha256:
        raise ValueError("candidate baseline checksum mismatch")
    return (
        selected,
        candidate.estimated_token_budget,
        sha256(candidate_bytes).hexdigest(),
    )


class EvidenceService:
    def __init__(
        self,
        selected: SelectedRetrieval,
        scope: Mapping[str, ChunkRecord],
        retriever: Retriever,
        *,
        evidence_budget: Literal[2000, 3000] | None = None,
        profile_sha256: str | None = None,
        compute_device: Device | None = None,
    ) -> None:
        self.selected = selected
        self.scope = scope
        self.retriever = retriever
        self.profile_sha256 = profile_sha256
        self.compute_device = compute_device
        self.evidence_budget = (
            selected.estimated_token_budget
            if evidence_budget is None
            else evidence_budget
        )

    def search(self, query: str, request_id: str) -> EvidenceResult:
        context = retrieve_context(
            self.retriever,
            query,
            release_id=self.selected.release_id,
            scope=self.scope,
            candidate_limit=self.selected.candidate_limit,
            context_budget=self.evidence_budget,
        )
        if context.status == "timeout":
            raise TimeoutError
        if context.status == "error":
            raise RetrievalExecutionError
        ranks = {hit.chunk.chunk_id: rank for rank, hit in enumerate(context.ranked, 1)}
        items = tuple(
            EvidenceItem(
                evidence_id=ident,
                rank=ranks[chunk.chunk_id],
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                title=chunk.inherited.title,
                headings=tuple(heading.title for heading in chunk.heading_path),
                excerpt=chunk.text,
                canonical_url=chunk.canonical_url,
                source_spans=tuple(
                    dict.fromkeys(mapping.source for mapping in chunk.source_map)
                ),
                attribution=chunk.attribution,
                license=chunk.license,
            )
            for ident, chunk in issue_evidence(context.packed, self.scope).items()
        )
        return EvidenceResult(
            status="evidence_found" if items else "no_eligible_evidence",
            request_id=request_id,
            release_id=self.selected.release_id,
            retrieval_ms=context.latency_ms,
            evidence=items,
        )


@contextmanager
def open_evidence_service(
    root: Path,
    *,
    profile: EvidenceProfile = DEFAULT_EVIDENCE_PROFILE,
    compute_mode: ComputeMode = "auto",
):
    selected, evidence_budget, profile_sha256 = _verified_profile(root, profile)
    lexical_bytes = regular_file(
        root, "config/retrieval/cloudflare-bm25.json"
    ).read_bytes()
    lexical_config = BaselineConfig.model_validate_json(lexical_bytes)
    registry = root / "data/processed/releases/cloudflare"
    active = read_active(registry)
    if active is None or active.active != selected.release_id:
        raise ValueError(
            "active release differs from the selected retrieval configuration"
        )
    bundle = read_release(registry, selected.release_id)
    if (
        sha256(lexical_bytes).hexdigest() != selected.lexical_config_sha256
        or sha256(record_bytes(bundle.manifest)).hexdigest()
        != selected.release_manifest_sha256
    ):
        raise ValueError("retrieval input integrity check failed")
    scope = {
        chunk.chunk_id: chunk for article in bundle.chunks.values() for chunk in article
    }
    receipt = {
        "index_id": selected.index_id,
        "index_vectors_sha256": selected.index_vectors_sha256,
    }
    with open_pinned_live(
        root,
        bundle,
        scope,
        lexical_config,
        receipt,
        "qwen3-0.6b",
        compute_mode=compute_mode,
    ) as (lexical, dense, encoder):
        retriever = HybridRetriever(
            lexical,
            dense,
            scope,
            k=selected.fusion_k,
            branch_limit=selected.branch_limit,
        )
        service = EvidenceService(
            selected,
            scope,
            retriever,
            evidence_budget=evidence_budget,
            profile_sha256=profile_sha256,
            compute_device=encoder.device,
        )
        service.search("Cloudflare DNS records", "startup")
        yield service
