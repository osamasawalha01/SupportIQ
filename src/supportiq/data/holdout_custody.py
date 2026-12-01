"""Run privately from the Windows custody account on a mounted VeraCrypt drive."""

import argparse
import ctypes
import json
import os
import re
import subprocess
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from secrets import token_bytes
from tempfile import NamedTemporaryFile, TemporaryDirectory

from supportiq.schemas._common import SHA256, Contract, NonBlankText
from supportiq.schemas.benchmark_v2 import BenchmarkPartition

from .acquisition_io import AcquisitionError, safe_path
from .benchmark_validation import load_development_partition, map_partition_evidence
from .holdout_authoring import (
    LocalInferenceError,
    LocalOllama,
    Verdict,
    check_allocation,
    generate_holdout,
    validate_with_local_ai,
)
from .portfolio_holdout import (
    PortfolioAcceptance,
    PortfolioChecksums,
    PortfolioHoldoutSeal,
    PortfolioPackage,
    seal_portfolio_holdout,
    verify_portfolio_holdout_seal,
)
from .preprocess import _json
from .release_models import Bundle, record_bytes, regular_file
from .release_store import _writer, read_active, read_release

_ACCOUNT = "supportiqcustody"
_DIRECTORY = "SupportIQHoldout"
_DEVELOPMENT = "data/benchmark/cloudflare-development-v2.0.0.json"
_REGISTRY = "data/processed/releases/cloudflare"
_DRAFT = "holdout-draft.json"
_CHECKS = "private-validation.json"
_PROGRESS = "validation-progress.json"
_GENERATION = "generation.json"
_KEY = "portfolio-key.bin"
_ARCHIVE = "sealed-portfolio"


class CustodyError(ValueError):
    """A public-safe failure message."""


class OwnerReview(Contract):
    validation_sha256: SHA256
    notes: NonBlankText
    flag_resolutions: dict[str, NonBlankText]


def _identity() -> str:
    windows = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    result = subprocess.run(
        [str(windows / "System32" / "whoami.exe")],
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    return result.stdout.strip().rsplit("\\", 1)[-1].casefold()


def _device(drive: str) -> str:
    buffer = ctypes.create_unicode_buffer(4096)
    if not ctypes.windll.kernel32.QueryDosDeviceW(drive, buffer, len(buffer)):
        raise CustodyError("cannot identify the mounted drive")
    return buffer.value.casefold()


def require_custody(vault: Path, checkout: Path, *, offline_confirmed: bool) -> Path:
    if os.name != "nt" or _identity() != _ACCOUNT:
        raise CustodyError(
            "run this command under the dedicated Windows custody account"
        )
    if not offline_confirmed or os.environ.get("OLLAMA_NO_CLOUD") != "1":
        raise CustodyError("confirm disconnected networking and set OLLAMA_NO_CLOUD=1")
    if (
        not re.fullmatch(r"[A-Za-z]:", vault.drive)
        or vault != Path(vault.anchor)
        or vault.drive.casefold() == checkout.resolve().drive.casefold()
    ):
        raise CustodyError(
            "select the VeraCrypt drive root on a different drive from the checkout"
        )
    if not _device(vault.drive).startswith(r"\device\veracryptvolume"):
        raise CustodyError("the selected drive is not a mounted VeraCrypt volume")
    return safe_path(vault, _DIRECTORY)


def _read(root: Path, name: str) -> bytes:
    return regular_file(root, name).read_bytes()


def _save(root: Path, name: str, payload: bytes) -> None:
    target = safe_path(root, name)
    if target.exists():
        regular_file(root, name)
    stage = None
    try:
        with NamedTemporaryFile(dir=root, prefix=".writing-", delete=False) as stream:
            stage = Path(stream.name)
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        stage.replace(target)
    finally:
        if stage is not None:
            stage.unlink(missing_ok=True)


@dataclass(frozen=True)
class Inputs:
    development: BenchmarkPartition
    registry: Path

    def corpus(self) -> Bundle:
        return read_release(self.registry, self.development.corpus_release_id)


def _inputs(checkout: Path) -> Inputs:
    development = load_development_partition(safe_path(checkout, _DEVELOPMENT))
    registry = safe_path(checkout, _REGISTRY)
    active = read_active(registry)
    if active is None or active.active != development.corpus_release_id:
        raise CustodyError("development version and active corpus differ")
    return Inputs(development, registry)


def _sha(partition: BenchmarkPartition) -> str:
    return sha256(record_bytes(partition)).hexdigest()


def _pins(development: BenchmarkPartition, draft: BenchmarkPartition) -> dict[str, str]:
    return {
        "development_sha256": _sha(development),
        "held_out_sha256": _sha(draft),
        "benchmark_version": development.benchmark_version,
        "corpus_release_id": development.corpus_release_id,
    }


def _preflight(model: LocalOllama) -> str:
    checksum = model.model_digest()
    result = model.ask(
        "This is a harmless local smoke test. Return passed true and reason 'synthetic smoke test'.",
        {},
        Verdict,
    )
    if not result.passed:
        raise CustodyError("local structured inference smoke test failed")
    return checksum


def _generation_record(inputs: Inputs, model_digest: str) -> bytes:
    return _json(
        {
            "development_sha256": _sha(inputs.development),
            "model_digest": model_digest,
            "corpus_release_id": inputs.development.corpus_release_id,
        }
    )


def _save_validation(
    root: Path, inputs: Inputs, draft: BenchmarkPartition, model: LocalOllama
) -> int:
    checksum = model.model_digest()
    if _read(root, _GENERATION) != _generation_record(inputs, checksum):
        raise CustodyError(
            "generation inputs changed; use the original inputs or a fresh vault"
        )
    corpus = inputs.corpus()
    header = {
        "schema_version": 1,
        **_pins(inputs.development, draft),
        "model_digest": checksum,
    }
    previous = None
    if safe_path(root, _PROGRESS).exists():
        progress = json.loads(_read(root, _PROGRESS))
        if progress["inputs"] == header:
            previous = progress["cases"]
    review = validate_with_local_ai(
        inputs.development,
        draft,
        corpus,
        model,
        previous=previous,
        checkpoint=lambda cases: _save(
            root, _PROGRESS, _json({"inputs": header, "cases": cases})
        ),
    )
    mapped = map_partition_evidence(draft, corpus)
    report = {
        **header,
        "independent_human_validation": "pending",
        "gold_mapping_count": sum(map(len, mapped.values())),
        **review,
    }
    findings = _open_findings(inputs.development, draft, report)
    review_bytes = _json(report)
    _save(root, _CHECKS, review_bytes)
    _save(
        root,
        "acceptance-template.json",
        _json(
            {
                "schema_version": 1,
                "accepted_on": None,
                "development_sha256": report["development_sha256"],
                "held_out_sha256": report["held_out_sha256"],
                "review_method": "ai_assisted_owner_acceptance",
                "independent_human_validation": "pending",
                "technical_evidence_checked": False,
                "multilingual_equivalence_checked": False,
                "unsupported_labels_checked": False,
                "cross_split_semantic_screen_complete": False,
                "unresolved_cross_split_conflicts": None,
                "lexical_decisions": [
                    {**row, "rationale": ""} for row in review["lexical_candidates"]
                ],
            }
        ),
    )
    _save(
        root,
        "owner-review-template.json",
        _json(
            {
                "validation_sha256": sha256(review_bytes).hexdigest(),
                "notes": "",
                "flag_resolutions": {finding: "" for finding in findings},
            }
        ),
    )
    return len(findings)


def _open_findings(
    development: BenchmarkPartition, draft: BenchmarkPartition, report: dict
) -> set[str]:
    if any(
        report.get(field) != value for field, value in _pins(development, draft).items()
    ):
        raise CustodyError("the draft or development partition changed; validate again")
    if report["cases"].keys() != {row.scenario_id for row in draft.scenarios}:
        raise CustodyError("the private review is incomplete")
    issues = set()
    for index, case in enumerate(draft.scenarios):
        review = report["cases"][case.scenario_id]
        for name in ("evidence_and_action", "multilingual_equivalence"):
            if not Verdict.model_validate(review[name]).passed:
                issues.add(f"{case.scenario_id}/{name}")
        reviewed = []
        for number, batch in enumerate(review["semantic_batches"], 1):
            reviewed.extend(batch["compared_ids"])
            if batch["passed"] is not True:
                issues.add(f"{case.scenario_id}/semantic-{number}")
        expected = [
            row.scenario_id
            for row in (*development.scenarios, *draft.scenarios[:index])
        ]
        if reviewed != expected:
            raise CustodyError("the private cross-split review is incomplete")
    return issues


def _private_key(root: Path) -> bytes:
    path = safe_path(root, _KEY)
    if not path.exists():
        with path.open("xb") as stream:
            stream.write(token_bytes(32))
            stream.flush()
            os.fsync(stream.fileno())
    key = _read(root, _KEY)
    if len(key) != 32:
        raise CustodyError("the private key file is incomplete")
    return key


def _seal(
    root: Path, inputs: Inputs, draft: BenchmarkPartition
) -> PortfolioHoldoutSeal:
    check_allocation(draft, complete=True)
    review_bytes = _read(root, _CHECKS)
    report = json.loads(review_bytes)
    findings = _open_findings(inputs.development, draft, report)
    approval = PortfolioAcceptance.model_validate_json(
        _read(root, "owner-acceptance.json")
    )
    owner_review = OwnerReview.model_validate_json(_read(root, "owner-review.json"))
    if owner_review.validation_sha256 != sha256(review_bytes).hexdigest():
        raise CustodyError("owner review refers to a different validation record")
    if owner_review.flag_resolutions.keys() != findings:
        raise CustodyError(
            "owner review must resolve each flagged finding for this validation"
        )
    validation_bytes = _json(
        {
            "local_review": report,
            "owner_review": owner_review.model_dump(mode="json"),
            "generation": json.loads(_read(root, _GENERATION)),
        }
    )
    corpus = inputs.corpus()
    key = _private_key(root)
    package = seal_portfolio_holdout(
        inputs.development, draft, corpus, approval, validation_bytes, key
    )
    verify_portfolio_holdout_seal(
        inputs.development, draft, corpus, approval, validation_bytes, key, package
    )
    destination = safe_path(root, _ARCHIVE)
    with TemporaryDirectory(dir=root, prefix=".seal-") as stage:
        folder = Path(stage)
        for name, payload in {
            "held-out.json": record_bytes(draft),
            "development.json": record_bytes(inputs.development),
            "owner-acceptance.json": record_bytes(approval),
            "validation.json": validation_bytes,
            "gold-mapping.json": package.evidence_mapping,
            "checksums.json": record_bytes(package.checksums),
            "seal.json": record_bytes(package.seal),
        }.items():
            _save(folder, name, payload)
        folder.rename(destination)
    return package.seal


def _verify(root: Path, inputs: Inputs) -> PortfolioHoldoutSeal:
    archive = safe_path(root, _ARCHIVE)
    draft = BenchmarkPartition.model_validate_json(_read(archive, "held-out.json"))
    accepted_dev = BenchmarkPartition.model_validate_json(
        _read(archive, "development.json")
    )
    if accepted_dev != inputs.development:
        raise CustodyError(
            "archived development partition differs from the current reference"
        )
    package = PortfolioPackage(
        PortfolioHoldoutSeal.model_validate_json(_read(archive, "seal.json")),
        PortfolioChecksums.model_validate_json(_read(archive, "checksums.json")),
        _read(archive, "gold-mapping.json"),
    )
    verify_portfolio_holdout_seal(
        accepted_dev,
        draft,
        inputs.corpus(),
        PortfolioAcceptance.model_validate_json(
            _read(archive, "owner-acceptance.json")
        ),
        _read(archive, "validation.json"),
        _read(root, _KEY),
        package,
    )
    return package.seal


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command", choices=("preflight", "generate", "validate", "seal", "verify")
    )
    parser.add_argument("--vault", type=Path, required=True)
    parser.add_argument("--offline-confirmed", action="store_true")
    args = parser.parse_args(argv)
    try:
        checkout = Path.cwd()
        root = require_custody(
            args.vault, checkout, offline_confirmed=args.offline_confirmed
        )
        inputs = _inputs(checkout)
        model = LocalOllama()
        if args.command == "preflight":
            _preflight(model)
            print(
                "Custody identity, encrypted drive, corpus pin, and local inference checked."
            )
            return 0
        root.mkdir(exist_ok=True)
        with _writer(root):
            if args.command == "verify":
                seal = _verify(root, inputs)
                print(f"Verified portfolio commitment {seal.commitment}")
                return 0
            if safe_path(root, _ARCHIVE).exists():
                raise CustodyError("a sealed portfolio already exists in this vault")
            draft_path = safe_path(root, _DRAFT)
            draft = (
                BenchmarkPartition.model_validate_json(_read(root, _DRAFT))
                if draft_path.exists()
                else None
            )
            if args.command == "generate":
                checksum = _preflight(model)
                provenance = _generation_record(inputs, checksum)
                if (root / _GENERATION).exists():
                    if _read(root, _GENERATION) != provenance:
                        raise CustodyError(
                            "generation inputs changed; use a fresh custody workspace"
                        )
                elif draft is None:
                    _save(root, _GENERATION, provenance)
                else:
                    raise CustodyError("the draft has no generation record")
                completed = generate_holdout(
                    inputs.development,
                    inputs.corpus(),
                    model,
                    draft,
                    lambda checkpoint: _save(root, _DRAFT, record_bytes(checkpoint)),
                )
                print(
                    f"Prepared {len(completed.scenarios)} groups and {4 * len(completed.scenarios)} formulations."
                )
            elif draft is None:
                raise CustodyError("generate the private draft first")
            elif args.command == "validate":
                result = _save_validation(root, inputs, draft, model)
                print(
                    f"Private validation completed. Flagged findings: {result}. Owner acceptance pending."
                )
                return int(result > 0)
            else:
                seal = _seal(root, inputs, draft)
                print(f"Sealed portfolio commitment {seal.commitment}")
    except (CustodyError, LocalInferenceError) as error:
        print(str(error))
        return 1
    except (
        AcquisitionError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ):
        print(
            "Custody operation failed. Check the private inputs or resume the saved checkpoint."
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
