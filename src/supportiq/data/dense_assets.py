"""Pin and verify the inference-only artifacts used by the dense baseline."""

import argparse
from hashlib import file_digest, sha1
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, model_validator

from supportiq.schemas._common import SHA256, Contract, GitCommit, VersionedRecord

from .acquisition_io import safe_path
from .release_models import regular_file

type EncoderName = Literal["bge-m3", "qwen3-0.6b"]
_BGE = "BAAI/bge-m3"
_QWEN = "Qwen/Qwen3-Embedding-0.6B"
_BASE_FILES = {"config.json", "tokenizer.json", "tokenizer_config.json"}
_MODEL_FILES = {
    _BGE: _BASE_FILES | {"pytorch_model.bin", "special_tokens_map.json"},
    _QWEN: _BASE_FILES | {"model.safetensors"},
}
_REPOSITORIES = {"bge-m3": _BGE, "qwen3-0.6b": _QWEN}


class ArtifactPin(Contract):
    size: int = Field(strict=True, gt=0)
    git_blob: GitCommit | None = None
    sha256: SHA256 | None = None

    @model_validator(mode="after")
    def one_digest(self) -> Self:
        if (self.git_blob is None) == (self.sha256 is None):
            raise ValueError("artifact needs one upstream digest")
        return self


class ModelSpec(Contract):
    repository: Literal["BAAI/bge-m3", "Qwen/Qwen3-Embedding-0.6B"]
    revision: GitCommit
    context_tokens: int = Field(strict=True, gt=0)
    files: dict[str, ArtifactPin]

    @model_validator(mode="after")
    def require_inference_files(self) -> Self:
        if self.files.keys() != _MODEL_FILES[self.repository]:
            raise ValueError("model pin must contain only the required inference files")
        return self


class ModelLock(VersionedRecord):
    models: dict[EncoderName, ModelSpec]

    @model_validator(mode="after")
    def require_repository_identities(self) -> Self:
        if {
            name: spec.repository for name, spec in self.models.items()
        } != _REPOSITORIES:
            raise ValueError("model aliases must match the official repositories")
        return self


def read_spec(root: Path, name: EncoderName) -> ModelSpec:
    lock = ModelLock.model_validate_json(
        regular_file(root, "config/retrieval/dense-models.json").read_bytes()
    )
    return lock.models[name]


def model_directory(root: Path, name: EncoderName, spec: ModelSpec) -> Path:
    return safe_path(root, f"data/processed/retrieval/models/{name}/{spec.revision}")


def verify_artifacts(directory: Path, spec: ModelSpec) -> None:
    contents = {entry.name for entry in directory.iterdir()} - {".cache"}
    if contents != spec.files.keys():
        raise ValueError("local model directory does not match the inference allowlist")
    for name, pin in spec.files.items():
        source = regular_file(directory, name)
        if source.stat().st_size != pin.size:
            raise ValueError(f"model artifact size mismatch: {name}")
        with source.open("rb") as stream:
            if pin.sha256 is not None:
                digest = file_digest(stream, "sha256").hexdigest()
                expected = pin.sha256
            else:
                git = sha1(f"blob {pin.size}\0".encode(), usedforsecurity=False)
                digest = file_digest(stream, lambda: git).hexdigest()
                expected = pin.git_blob
        if digest != expected:
            raise ValueError(f"model artifact digest mismatch: {name}")


def main() -> None:
    """Download explicitly selected assets. Evaluation uses local files only."""
    from huggingface_hub import hf_hub_download

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("model", choices=tuple(_REPOSITORIES))
    args = parser.parse_args()
    root = Path.cwd()
    spec = read_spec(root, args.model)
    destination = model_directory(root, args.model, spec)
    for name in spec.files:
        hf_hub_download(
            spec.repository,
            name,
            revision=spec.revision,
            local_dir=destination,
            token=False,
        )
    verify_artifacts(destination, spec)
    print(
        f"Verified {args.model} at {spec.revision} ({len(spec.files)} inference files)."
    )


if __name__ == "__main__":
    main()
