"""Project allowlisted, immutable receipts into dashboard read models."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Literal

from supportiq.schemas.dashboard import (
    ArtifactUnavailable,
    CorpusManifestView,
    DashboardReceiptViews,
    EvidenceComparison,
    EvidenceSlice,
    Fraction,
    GenerationDiagnosticsView,
    HistoricalDraftScore,
    HistoricalLatency,
    RetrievalReceiptView,
    SyntheticGroupingView,
)

from .acquisition_io import AcquisitionError
from .release_models import ReleaseManifest, regular_file, release_id

type Failure = Literal[
    "missing", "malformed", "identity_mismatch", "unsupported_version"
]


@dataclass(frozen=True)
class _Pin:
    path: str
    sha256: str
    version: int | None = 1


# These hashes identify reviewed artifacts, independent of the checkout root.
# None identifies a frozen legacy receipt without a schema_version field.
_RETRIEVAL = _Pin(
    "reports/evaluation/stage-4-2/retrieval-receipt.json",
    "2d2d4fb25c758e6f65db151088c729873d5c23fa32cdc69b3dd61b692a5b2493",
)
_COMPARISON = _Pin(
    "reports/mvp/evidence-budget-candidate/summary.json",
    "47ea6dd7fbf4f188c9b5b6d9dc5d5cc96ff089fc87b7be7f09703cac10adea13",
)
_MANIFEST = _Pin(
    "data/manifests/cloudflare-expanded.release.json",
    "9a69a13cf1553bb7784476f8b442ba764c389aa202a8330698c2b3f44048606c",
)
_BASELINE_PROFILE = _Pin(
    "config/retrieval/cloudflare-selected.json",
    "b266bc47e9f2bd745d3eb52015747f9e6a3830683e4a7f007c9d5a5e86c53346",
)
_PROMOTED_PROFILE = _Pin(
    "config/retrieval/cloudflare-stage41-budget3000.json",
    "89a02f07e53ee56acbb34ea62feb072b8498bc77b4f48acd0fa6430beb259908",
)
_ACCEPTANCE = _Pin(
    "reports/knowledge-gap/stage44/acceptance.json",
    "b1771986b632471f57f4f9f177437fddaafc1e88e7bf33658c2577a41cc4e85d",
    None,
)
_GROUPING_PERFORMANCE = _Pin(
    "reports/knowledge-gap/stage44/performance.json",
    "de796501478eb5a570614b5fdef1f377fee6adb3c5fd83cf85530a733cc7812d",
    None,
)
_ALGORITHM_FREEZE = _Pin(
    "reports/knowledge-gap/stage44/algorithm-freeze.json",
    "103109f7209b328123201963ee9b17ec3bc2e51fea5ad33ff408a67d787fad58",
    None,
)
_LOCAL_GENERATION = _Pin(
    "reports/generation/stage-3-5-1/summary.json",
    "e3b92a565ce47cb25fe07a1a10852fe83411fea5a8d95c5532ad0561d7466d2f",
)
_GROQ_GENERATION = _Pin(
    "reports/generation/groq-feasibility/summary.json",
    "1260bc170bda2b71f9b4b6453e00113395f4db0a17d007d68f1e79f43cf4092b",
    None,
)
_MAX_BYTES = 256 * 1024


class _ReceiptError(ValueError):
    def __init__(self, reason: Failure):
        self.reason = reason
        super().__init__(reason)


def _read(root: Path, pin: _Pin) -> dict:
    try:
        with regular_file(root, pin.path).open("rb") as source:
            payload = source.read(_MAX_BYTES + 1)
    except FileNotFoundError:
        raise _ReceiptError("missing") from None
    except (AcquisitionError, OSError):
        raise _ReceiptError("malformed") from None
    if len(payload) > _MAX_BYTES:
        raise _ReceiptError("malformed")
    try:
        data = json.loads(payload.decode("utf-8"))
    except (ValueError, RecursionError):
        raise _ReceiptError("malformed") from None
    if not isinstance(data, dict):
        raise _ReceiptError("malformed")
    version = data.get("schema_version")
    if pin.version is not None and type(version) is not int:
        raise _ReceiptError("malformed")
    if version != pin.version or (pin.version is None and "schema_version" in data):
        raise _ReceiptError("unsupported_version")
    # The exact byte pin rejects content edits, including ambiguous JSON encodings,
    # even when a changed artifact parses and declares the expected version.
    if sha256(payload).hexdigest() != pin.sha256:
        raise _ReceiptError("identity_mismatch")
    return data


def _require_identity(condition: bool) -> None:
    if not condition:
        raise _ReceiptError("identity_mismatch")


def _fraction(numerator: int, denominator: int) -> Fraction:
    return Fraction(numerator=numerator, denominator=denominator)


def _latency(arm: dict) -> HistoricalLatency:
    warm = arm["warm_http_ms"]
    return HistoricalLatency(
        requests=arm["requests"],
        warm_requests=warm["count"],
        warm_http_p95_ms=warm["p95"],
    )


def _retrieval(root: Path) -> RetrievalReceiptView:
    receipt = _read(root, _RETRIEVAL)
    evaluation, result = receipt["evaluation"], receipt["result"]
    comparison = _read(root, _COMPARISON)
    baseline_profile = _read(root, _BASELINE_PROFILE)
    promoted_profile = _read(root, _PROMOTED_PROFILE)
    replay, live = comparison["replay"], comparison["live"]
    release = evaluation["release_id"]
    baseline_budget = baseline_profile["estimated_token_budget"]
    promoted_budget = promoted_profile["estimated_token_budget"]
    _require_identity(
        release == replay["release_id"] == baseline_profile["release_id"]
        and evaluation["release_manifest_sha256"] == _MANIFEST.sha256
        and evaluation["benchmark_sha256"] == replay["benchmark_sha256"]
        and evaluation["baseline_config_sha256"]
        == promoted_profile["baseline_sha256"]
        == comparison["baseline_config_sha256"]
        == _BASELINE_PROFILE.sha256
        and evaluation["retrieval_config_sha256"]
        == replay["candidate_sha256"]
        == _PROMOTED_PROFILE.sha256
        and evaluation["promotion_receipt_sha256"] == _COMPARISON.sha256
        and evaluation["retrieval_profile"] == promoted_profile["profile"]
        and evaluation["estimated_token_budget"]
        == promoted_budget
        == replay["candidate"]["budget"]
        and baseline_budget == replay["baseline"]["budget"]
        and live["baseline"]["release_id"] == live["candidate"]["release_id"] == release
        and live["baseline"]["budget"] == baseline_budget
        and live["candidate"]["budget"] == promoted_budget
    )
    baseline, promoted = (replay[arm]["coverage"] for arm in ("baseline", "candidate"))
    overall = result["overall"]
    by_type = result["by_scenario_type"]
    baseline_straightforward = baseline["overall"] - baseline["multi_document"]
    promoted_straightforward = promoted["overall"] - promoted["multi_document"]
    baseline_counts = {
        "overall": baseline["overall"],
        "straightforward": baseline_straightforward,
        "multi_document": baseline["multi_document"],
        **baseline["languages"],
    }
    promoted_counts = {
        "overall": promoted["overall"],
        "straightforward": promoted_straightforward,
        "multi_document": promoted["multi_document"],
        **promoted["languages"],
    }
    coverage: dict[EvidenceSlice, EvidenceComparison] = {}
    for label, row in (
        ("overall", overall),
        ("straightforward", by_type["straightforward"]),
        ("multi_document", by_type["multi_document"]),
        *result["by_language"].items(),
    ):
        measured = Fraction.model_validate(row["complete_evidence"])
        _require_identity(measured.numerator == promoted_counts[label])
        coverage[label] = EvidenceComparison(
            baseline=_fraction(baseline_counts[label], measured.denominator),
            promoted=measured,
        )
    return RetrievalReceiptView(
        receipt_sha256=_RETRIEVAL.sha256,
        comparison_sha256=_COMPARISON.sha256,
        release_id=release,
        benchmark_version=evaluation["benchmark_version"],
        benchmark_sha256=evaluation["benchmark_sha256"],
        scorer_version=evaluation["scorer_version"],
        promoted_profile_sha256=_PROMOTED_PROFILE.sha256,
        baseline_profile_sha256=_BASELINE_PROFILE.sha256,
        baseline_budget=baseline_budget,
        promoted_budget=promoted_budget,
        scenario_groups=evaluation["scenario_groups"],
        scenario_families=evaluation["scenario_families"],
        coverage=coverage,
        promoted_evidence_availability=_fraction(
            overall["evidence_found"], overall["formulations"]
        ),
        paired_gains=len(replay["paired_gains"]),
        paired_losses=len(replay["paired_losses"]),
        baseline_latency=_latency(live["baseline"]),
        promoted_latency=_latency(live["candidate"]),
    )


def _corpus(root: Path) -> CorpusManifestView:
    manifest = ReleaseManifest.model_validate(_read(root, _MANIFEST))
    _require_identity(
        release_id(manifest.model_dump(mode="json", exclude={"release_id"}))
        == manifest.release_id
        and manifest.documents == len(manifest.articles)
    )
    return CorpusManifestView(
        manifest_sha256=_MANIFEST.sha256,
        release_id=manifest.release_id,
        upstream_commit=manifest.upstream_commit,
        articles=manifest.documents,
        chunks=manifest.chunks,
        restricted_articles=_fraction(
            manifest.restricted_documents, manifest.documents
        ),
        restricted_chunks=_fraction(manifest.restricted_chunks, manifest.chunks),
    )


def _grouping(root: Path) -> SyntheticGroupingView:
    acceptance = _read(root, _ACCEPTANCE)
    performance = _read(root, _GROUPING_PERFORMANCE)
    freeze = _read(root, _ALGORITHM_FREEZE)
    for field in ("dataset_freeze_sha256", "grouping_sha256"):
        _require_identity(acceptance[field] == performance[field] == freeze[field])
    _require_identity(
        acceptance["evaluator_sha256"] == freeze["evaluator_sha256"]
        and acceptance["candidate_version"] == freeze["candidate_version"]
    )
    comparison = acceptance["metadata_candidate"]
    _require_identity(
        comparison["all_gates_passed"] is False
        and acceptance["label_provenance"]
        == {"ai_assisted_pending_human_review": acceptance["observations"]}
    )
    return SyntheticGroupingView(
        acceptance_sha256=_ACCEPTANCE.sha256,
        performance_sha256=_GROUPING_PERFORMANCE.sha256,
        dataset_freeze_sha256=freeze["dataset_freeze_sha256"],
        partition=acceptance["split"],
        observations=acceptance["observations"],
        precision=_fraction(comparison["correct"], comparison["proposed"]),
        eligible_pair_recall=_fraction(
            comparison["correct"], comparison["reference_eligible_true_pairs"]
        ),
        false_merges=comparison["false"],
        benchmark_rows=performance["fixture_rows"],
        grouping_seconds=performance["seconds"],
        additional_working_set_mib_upper_bound=performance[
            "additional_working_set_mib_upper_bound"
        ],
    )


def _local_generation(root: Path) -> GenerationDiagnosticsView:
    models = _read(root, _LOCAL_GENERATION)["models"]
    return GenerationDiagnosticsView(
        receipt_sha256=_LOCAL_GENERATION.sha256,
        study="local_generator_feasibility",
        drafts=tuple(
            HistoricalDraftScore(
                model=row["model"],
                correctness=_fraction(row["correct"], row["drafts"]),
                complete_arm=True,
            )
            for row in (models["challenger"], models["control"])
        ),
    )


def _groq_generation(root: Path) -> GenerationDiagnosticsView:
    report = _read(root, _GROQ_GENERATION)
    return GenerationDiagnosticsView(
        receipt_sha256=_GROQ_GENERATION.sha256,
        study="groq_feasibility",
        drafts=tuple(
            HistoricalDraftScore(
                model=row["model"],
                correctness=_fraction(row["correct"], row["review_denominator"]),
                complete_arm=row["complete_phase"],
            )
            for row in report["results"]
        ),
    )


def _view[T](project: Callable[[Path], T], root: Path) -> T | ArtifactUnavailable:
    try:
        return project(root)
    except _ReceiptError as error:
        return ArtifactUnavailable(reason=error.reason)
    except (KeyError, TypeError, ValueError):
        return ArtifactUnavailable(reason="malformed")


def read_dashboard_receipts(root: Path) -> DashboardReceiptViews:
    """Return independent aggregate panels from an operator-selected checkout."""
    return DashboardReceiptViews(
        schema_version=1,
        retrieval=_view(_retrieval, root),
        corpus=_view(_corpus, root),
        grouping=_view(_grouping, root),
        local_generation=_view(_local_generation, root),
        groq_generation=_view(_groq_generation, root),
    )
