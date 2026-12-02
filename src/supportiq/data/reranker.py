"""Local cross-encoder scoring for the optional development experiment."""

from collections.abc import Mapping, Sequence
from math import isfinite
from pathlib import Path
from typing import Literal

from pydantic import model_validator

from supportiq.retrieval import SearchHit
from supportiq.schemas._common import GitCommit, VersionedRecord

from .acquisition_io import safe_path
from .dense_assets import ArtifactPin, verify_artifacts
from .release_models import regular_file

MODEL_PIN = "config/retrieval/bge-reranker-v2-m3.json"
FILES = {
    "config.json",
    "model.safetensors",
    "sentencepiece.bpe.model",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
}


class RerankerSpec(VersionedRecord):
    repository: Literal["BAAI/bge-reranker-v2-m3"]
    revision: GitCommit
    files: dict[str, ArtifactPin]

    @model_validator(mode="after")
    def require_inference_files(self):
        if self.files.keys() != FILES:
            raise ValueError("reranker pin must contain the inference allowlist")
        return self


def model_files(root: Path) -> tuple[RerankerSpec, Path]:
    spec = RerankerSpec.model_validate_json(regular_file(root, MODEL_PIN).read_bytes())
    directory = safe_path(
        root, f"data/processed/retrieval/models/bge-reranker-v2-m3/{spec.revision}"
    )
    return spec, directory


def rank_passages(
    candidates: Sequence[SearchHit], scores: Mapping[str, float], *, limit: int
) -> tuple[SearchHit, ...]:
    """Use cross-encoder logits, breaking equal-score ties by original RRF order."""
    if limit < 1:
        raise ValueError("reranker result limit must be positive")
    seen = set()
    scored = []
    for hit in candidates:
        ident = hit.chunk.chunk_id
        score = scores.get(ident)
        if ident in seen or type(score) not in (int, float) or not isfinite(score):
            raise ValueError("reranker received duplicate candidates or invalid scores")
        seen.add(ident)
        scored.append(SearchHit(hit.chunk, score))
    return tuple(sorted(scored, key=lambda hit: -hit.score)[:limit])


class TorchReranker:
    """Load the official sequence classifier and score whole query–chunk pairs."""

    def __init__(self, spec: RerankerSpec, directory: Path) -> None:
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        verify_artifacts(directory, spec)
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(
            directory, local_files_only=True, trust_remote_code=False
        )
        self.model = (
            AutoModelForSequenceClassification.from_pretrained(
                directory,
                torch_dtype=torch.float16,
                local_files_only=True,
                trust_remote_code=False,
                use_safetensors=True,
            )
            .eval()
            .to("cuda")
        )
        config = self.model.config
        if config.model_type != "xlm-roberta" or config.num_labels != 1:
            raise ValueError("unexpected cross-encoder architecture")
        # XLM-R positions start after its padding token. Hugging Face tokenization
        # includes all pair separators in the measured sequence length.
        self.max_tokens = min(
            self.tokenizer.model_max_length,
            config.max_position_embeddings - config.pad_token_id - 1,
        )

    def encode(self, query: str, hits: Sequence[SearchHit]) -> list[dict]:
        if not hits:
            return []
        tokens = self.tokenizer(
            [query] * len(hits),
            [hit.chunk.text for hit in hits],
            truncation=False,
        )
        pairs = [
            dict(zip(tokens.keys(), values, strict=True))
            for values in zip(*tokens.values(), strict=True)
        ]
        if any(len(pair["input_ids"]) > self.max_tokens for pair in pairs):
            raise ValueError("a query–chunk pair exceeds the reranker context length")
        return pairs

    def logits(self, pairs: Sequence[dict], *, batch_size: int) -> list[float]:
        if type(batch_size) is not int or batch_size < 1:
            raise ValueError("reranker batch size must be positive")
        results = []
        padding_side = self.tokenizer.padding_side
        if padding_side != "right":
            raise ValueError("reranker requires right padding")
        # Adjacent lengths reduce wasted padding while output order stays fixed.
        order = sorted(range(len(pairs)), key=lambda i: len(pairs[i]["input_ids"]))
        with self.torch.inference_mode():
            for start in range(0, len(order), batch_size):
                indices = order[start : start + batch_size]
                batch = self.tokenizer.pad(
                    [pairs[index] for index in indices], return_tensors="pt"
                ).to("cuda")
                values = self.model(**batch).logits.flatten().float().tolist()
                if len(values) != len(indices) or any(
                    not isfinite(value) for value in values
                ):
                    raise ValueError("reranker returned invalid batch logits")
                results.extend(zip(indices, values, strict=True))
        return [score for _, score in sorted(results)]
