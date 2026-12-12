"""Stage verified native runtime inputs without starting a service."""

import argparse
import shutil
from hashlib import sha256
from pathlib import Path

from supportiq.data.dense_assets import model_directory, read_spec, verify_artifacts
from supportiq.data.dense_index import DenseIndexManifest, verify_model_pin
from supportiq.data.release_models import record_bytes
from supportiq.data.release_store import ActiveRelease, read_active, read_release
from supportiq.deployment import MANIFEST, inventory, ordinary, physical, verify
from supportiq.evidence_service import DEFAULT_EVIDENCE_PROFILE, read_evidence_profile
from supportiq.portfolio_assets import (
    INDEX_FILES,
    INDEXES,
    LOCAL_LOCK,
    REGISTRY,
    verify_distribution,
    verify_persisted_index,
)

ENCODER = "qwen3-0.6b"


def asset_plan(
    package: Path, assets: Path, model_assets: Path | None = None
) -> dict[Path, Path]:
    assets = assets.absolute()
    selected, _ = read_evidence_profile(package, DEFAULT_EVIDENCE_PROFILE)
    registry = assets / REGISTRY
    physical(registry.absolute())
    active_files = inventory(registry / selected.release_id)
    if model_assets is None:
        ordinary(registry / "active.json")
        active = read_active(registry)
        if active is None or active.active != selected.release_id:
            raise ValueError(
                "source asset registry does not point to the selected release"
            )
    elif verify_distribution(assets).release_id != selected.release_id:
        raise ValueError("asset distribution does not match the selected release")
    bundle = read_release(registry, selected.release_id)
    if (
        sha256(record_bytes(bundle.manifest)).hexdigest()
        != selected.release_manifest_sha256
    ):
        raise ValueError("source corpus manifest differs from the selected receipt")
    index = INDEXES / selected.index_id
    verify_persisted_index(package, assets, selected.release_id, selected.index_id)
    metadata = DenseIndexManifest.model_validate_json(
        (assets / index / "manifest.json").read_bytes()
    )
    if (
        metadata.identity.fingerprint != selected.index_id
        or metadata.identity.release_id != selected.release_id
        or metadata.vectors_sha256 != selected.index_vectors_sha256
        or metadata.chunk_count != bundle.manifest.chunks
    ):
        raise ValueError(
            "source Qdrant index manifest differs from the selected receipt"
        )
    spec = read_spec(package, ENCODER)
    verify_model_pin(metadata.identity, ENCODER, spec)
    model_root = assets if model_assets is None else model_assets.absolute()
    model = model_directory(model_root, ENCODER, spec)
    physical(model.absolute())
    for entry in model.iterdir():
        ordinary(entry)
    verify_artifacts(model, spec)
    model_relative = model.relative_to(model_root)
    paths = [REGISTRY / selected.release_id / item for item in active_files] + [
        index / item for item in INDEX_FILES
    ]
    return {path: assets / path for path in paths} | {
        model_relative / item: model / item for item in spec.files
    }


def stage(
    package: Path,
    digest: str,
    output: Path,
    assets: Path | None,
    model_assets: Path | None = None,
) -> None:
    manifest = verify(package, digest)
    output = output.absolute()
    physical(output.parent)
    if output.is_relative_to(package.absolute()):
        raise ValueError("runtime workspace must be separate from the verified package")
    copies = {Path(name): package / name for name in (*manifest.files, MANIFEST)}
    if assets is not None:
        copies.update(asset_plan(package, assets, model_assets))
    size = sum(source.stat().st_size for source in copies.values())
    # Leave room for local SQLite journals and temporary shutdown files.
    if shutil.disk_usage(output.parent).free < size + 256 * 2**20:
        raise ValueError(
            "insufficient space for the staged runtime and temporary files"
        )
    output.mkdir()
    for path, source in copies.items():
        target = output / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
    if assets is None:
        verify(output, digest)
    else:
        selected, _ = read_evidence_profile(package, DEFAULT_EVIDENCE_PROFILE)
        # The deployment deliberately activates only the independently pinned release.
        (output / REGISTRY / "active.json").write_bytes(
            record_bytes(
                ActiveRelease(
                    schema_version=1, active=selected.release_id, previous=None
                )
            )
        )
        verify_workspace(package, digest, output)


def verify_workspace(package: Path, digest: str, workspace: Path) -> None:
    manifest = verify(package, digest)
    observed = inventory(workspace)
    if (
        observed.get(MANIFEST) is None
        or observed[MANIFEST].sha256 != digest
        or any(
            observed.get(name) != artifact for name, artifact in manifest.files.items()
        )
    ):
        raise ValueError("staged application content differs from the trusted package")
    assets = asset_plan(workspace, workspace)
    expected = (
        manifest.files.keys()
        | {MANIFEST, (REGISTRY / "active.json").as_posix()}
        | {name.as_posix() for name in assets}
    )
    selected, _ = read_evidence_profile(workspace, DEFAULT_EVIDENCE_PROFILE)
    local_lock = (INDEXES / selected.index_id / LOCAL_LOCK).as_posix()
    if observed.keys() - {local_lock} != expected:
        raise ValueError("unexpected or missing staged runtime files")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("expected_manifest_sha256")
    parser.add_argument("output", type=Path)
    parser.add_argument("--retrieval-assets", type=Path)
    parser.add_argument("--model-assets", type=Path)
    args = parser.parse_args()
    if args.model_assets is not None and args.retrieval_assets is None:
        parser.error("--model-assets requires --retrieval-assets")
    stage(
        args.package,
        args.expected_manifest_sha256,
        args.output,
        args.retrieval_assets,
        args.model_assets,
    )


if __name__ == "__main__":
    main()
