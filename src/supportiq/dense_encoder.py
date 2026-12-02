"""Local BGE-M3 and Qwen3 dense encoders with an explicit token boundary."""

from collections.abc import Sequence
from math import fsum, isfinite
from pathlib import Path
from typing import Literal

from supportiq.data.dense_assets import EncoderName, ModelSpec

type Device = Literal["cuda", "cpu"]
VECTOR_SIZE = 1024
QWEN_INSTRUCTION = (
    "Given a Cloudflare support question, retrieve relevant documentation passages "
    "that help answer the question."
)


def format_input(name: EncoderName, text: str, *, query: bool) -> str:
    if query and name == "qwen3-0.6b":
        return f"Instruct: {QWEN_INSTRUCTION}\nQuery:{text}"
    return text


def validate_vector(vector: Sequence[float]) -> None:
    if len(vector) != VECTOR_SIZE or not all(isfinite(value) for value in vector):
        raise ValueError("embedding must contain 1,024 finite scores")
    if abs(fsum(value * value for value in vector) - 1.0) > 1e-4:
        raise ValueError("embedding must have unit norm")


class TorchEncoder:
    """Tokenize without truncation and encode one input at a time."""

    def __init__(
        self, name: EncoderName, directory: Path, spec: ModelSpec, *, device: Device
    ) -> None:
        import torch
        from transformers import AutoConfig, AutoTokenizer

        self.name = name
        self.directory = directory
        self.device = device
        self.torch = torch
        if device == "cuda" and not torch.cuda.is_available():
            raise RuntimeError("CUDA is unavailable for the requested dense run")
        self.tokenizer = AutoTokenizer.from_pretrained(
            directory, local_files_only=True, trust_remote_code=False, use_fast=True
        )
        config = AutoConfig.from_pretrained(
            directory, local_files_only=True, trust_remote_code=False
        )
        self.model_config = config
        positions = config.max_position_embeddings
        if name == "bge-m3":
            # XLM-R position IDs start after its padding index.
            positions -= config.pad_token_id + 1
        self.context_tokens = min(
            spec.context_tokens, self.tokenizer.model_max_length, positions
        )
        self._model = None

    def verify_length(self, tokens: int) -> None:
        if not 1 <= tokens <= self.context_tokens:
            raise ValueError(
                f"input has {tokens} tokens outside the supported "
                f"1–{self.context_tokens} range for {self.name}"
            )

    def token_length(self, text: str, *, query: bool) -> int:
        encoded = self.tokenizer(
            format_input(self.name, text, query=query), truncation=False, verbose=False
        )
        length = len(encoded["input_ids"])
        self.verify_length(length)
        return length

    def load(self) -> None:
        from transformers import AutoModel

        dtype = self.torch.float16 if self.device == "cuda" else self.torch.float32
        base = AutoModel.from_pretrained(
            self.directory,
            config=self.model_config,
            dtype=dtype,
            local_files_only=True,
            trust_remote_code=False,
            weights_only=True,
            use_safetensors=self.name == "qwen3-0.6b",
        )
        if self.name == "bge-m3":
            from FlagEmbedding.finetune.embedder.encoder_only.m3 import (
                EncoderOnlyEmbedderM3ModelForInference,
            )

            # Use FlagEmbedding's CLS pooling without loading sparse or ColBERT heads.
            base = EncoderOnlyEmbedderM3ModelForInference(
                {"model": base}, sentence_pooling_method="cls", unified_finetuning=False
            )
        self._model = base.to(self.device).eval()
        self.synchronize()

    def synchronize(self) -> None:
        if self.device == "cuda":
            self.torch.cuda.synchronize()

    def encode(self, text: str, *, query: bool) -> list[float]:
        if self._model is None:
            raise RuntimeError("load the encoder before embedding inputs")
        encoded = self.tokenizer(
            format_input(self.name, text, query=query),
            truncation=False,
            padding=False,
            return_tensors="pt",
            verbose=False,
        )
        self.verify_length(encoded["input_ids"].shape[1])
        with self.torch.inference_mode():
            encoded = encoded.to(self.device)
            if self.name == "bge-m3":
                pooled = self._model(text_input=encoded)["dense_vecs"]
            else:
                # A single unpadded input ends at the last real token.
                pooled = self._model(**encoded, use_cache=False).last_hidden_state[
                    :, -1
                ]
            vector = self.torch.nn.functional.normalize(pooled.float(), dim=-1)[
                0
            ].tolist()
        validate_vector(vector)
        return vector
