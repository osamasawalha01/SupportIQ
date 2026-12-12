"""Verified, separate Qdrant local stores for dense retrieval."""

from collections.abc import Mapping
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from supportiq.dense_encoder import VECTOR_SIZE, Device, validate_vector
from supportiq.retrieval import SearchHit
from supportiq.schemas._common import SHA256, VersionedRecord

from .chunk_models import ChunkRecord
from .dense_assets import EncoderName, ModelSpec
from .release_models import ReleaseId, record_bytes, regular_file

_COLLECTION = "chunks"
_SCORE_DECIMALS = 6


class IndexIdentity(VersionedRecord):
    release_id: ReleaseId
    release_manifest_sha256: SHA256
    model: EncoderName
    model_pin_sha256: SHA256
    encoder_sha256: SHA256
    device: Device
    cuda_build: str | None
    context_tokens: int
    query_instruction: str | None
    backends: dict[str, str]

    @property
    def fingerprint(self) -> str:
        return sha256(record_bytes(self)).hexdigest()


class DenseIndexManifest(VersionedRecord):
    identity: IndexIdentity
    chunk_count: int
    vectors_sha256: SHA256


def verify_model_pin(
    identity: IndexIdentity, model: EncoderName, spec: ModelSpec
) -> None:
    if (
        identity.model != model
        or identity.model_pin_sha256 != sha256(record_bytes(spec)).hexdigest()
    ):
        raise ValueError("model specification differs from the trusted index identity")


def _point_id(identity: IndexIdentity, chunk_id: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"{identity.release_id}/{chunk_id}"))


def _payload(identity: IndexIdentity, chunk_id: str) -> dict[str, str]:
    return {"release_id": identity.release_id, "chunk_id": chunk_id}


def _checked_chunk(
    point: Any, identity: IndexIdentity, scope: Mapping[str, ChunkRecord]
) -> ChunkRecord:
    payload = point.payload or {}
    chunk_id = payload.get("chunk_id")
    if (
        not isinstance(chunk_id, str)
        or chunk_id not in scope
        or point.id != _point_id(identity, chunk_id)
        or payload != _payload(identity, chunk_id)
    ):
        raise ValueError("Qdrant point does not match the verified release scope")
    return scope[chunk_id]


def collection_digest(
    client: Any, identity: IndexIdentity, scope: Mapping[str, ChunkRecord]
) -> str:
    from qdrant_client.models import Distance, VectorParams

    config = client.get_collection(_COLLECTION).config.params.vectors
    if (
        not isinstance(config, VectorParams)
        or config.size != VECTOR_SIZE
        or config.distance != Distance.COSINE
    ):
        raise ValueError("collection does not use the pinned cosine vector format")
    checksums = {}
    offset = None
    while True:
        points, offset = client.scroll(
            _COLLECTION, limit=128, offset=offset, with_payload=True, with_vectors=True
        )
        for point in points:
            chunk_id = _checked_chunk(point, identity, scope).chunk_id
            if chunk_id in checksums or not isinstance(point.vector, list):
                raise ValueError(
                    "collection contains duplicate chunks or missing vectors"
                )
            validate_vector(point.vector)
            checksums[chunk_id] = sha256(
                pack(f"<{VECTOR_SIZE}f", *point.vector)
            ).digest()
        if offset is None:
            break
    if checksums.keys() != scope.keys():
        raise ValueError("collection does not contain the complete verified corpus")
    return sha256(
        b"".join(checksums[chunk_id] for chunk_id in sorted(checksums))
    ).hexdigest()


def build_index(
    destination: Path,
    identity: IndexIdentity,
    scope: Mapping[str, ChunkRecord],
    encoder: Any,
) -> DenseIndexManifest:
    from qdrant_client import QdrantClient
    from qdrant_client.models import Distance, PointStruct, VectorParams

    if destination.exists():
        raise FileExistsError("dense index already exists; use the evaluate command")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".building-", dir=destination.parent) as scratch:
        stage = Path(scratch)
        with closing(QdrantClient(path=str(stage / "qdrant"))) as client:
            client.create_collection(
                _COLLECTION,
                vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
            )
            points = []
            for chunk_id, chunk in sorted(scope.items()):
                vector = encoder.encode(chunk.text, query=False)
                points.append(
                    PointStruct(
                        id=_point_id(identity, chunk_id),
                        vector=vector,
                        payload=_payload(identity, chunk_id),
                    )
                )
                if len(points) == 64:
                    client.upsert(_COLLECTION, points, wait=True)
                    points.clear()
            if points:
                client.upsert(_COLLECTION, points, wait=True)
        # Qdrant normalizes points in memory on insertion. Reopen the persisted
        # representation before computing the checksum used by future readers.
        with closing(QdrantClient(path=str(stage / "qdrant"))) as client:
            digest = collection_digest(client, identity, scope)
        manifest = DenseIndexManifest(
            schema_version=1,
            identity=identity,
            chunk_count=len(scope),
            vectors_sha256=digest,
        )
        (stage / "manifest.json").write_bytes(record_bytes(manifest))
        stage.rename(destination)
    return manifest


def verify_index(
    client: Any,
    directory: Path,
    identity: IndexIdentity,
    scope: Mapping[str, ChunkRecord],
) -> DenseIndexManifest:
    data = regular_file(directory, "manifest.json").read_bytes()
    manifest = DenseIndexManifest.model_validate_json(data)
    if (
        data != record_bytes(manifest)
        or manifest.identity != identity
        or manifest.chunk_count != len(scope)
    ):
        raise ValueError("dense index manifest differs from the expected identity")
    if collection_digest(client, identity, scope) != manifest.vectors_sha256:
        raise ValueError("dense index vector checksum mismatch")
    return manifest


@dataclass(frozen=True)
class DenseTiming:
    encode_ms: float
    vector_search_ms: float


class DenseRetriever:
    def __init__(
        self,
        client: Any,
        identity: IndexIdentity,
        scope: Mapping[str, ChunkRecord],
        encoder: Any,
    ) -> None:
        self.client = client
        self.identity = identity
        self.scope = scope
        self.encoder = encoder
        self.timings: list[DenseTiming] = []
        self.scores: list[tuple[float, ...]] = []

    def search(self, query: str, *, limit: int) -> tuple[SearchHit, ...]:
        from qdrant_client.models import (
            FieldCondition,
            Filter,
            MatchValue,
            SearchParams,
        )

        if limit < 1:
            raise ValueError("search limit must be positive")
        if not query.strip():
            self.timings.append(DenseTiming(0.0, 0.0))
            self.scores.append(())
            return ()
        self.encoder.synchronize()
        start = perf_counter_ns()
        vector = self.encoder.encode(query, query=True)
        self.encoder.synchronize()
        encoded = perf_counter_ns()
        arguments = {
            "query": vector,
            "query_filter": Filter(
                must=[
                    FieldCondition(
                        key="release_id",
                        match=MatchValue(value=self.identity.release_id),
                    )
                ]
            ),
            "search_params": SearchParams(exact=True),
            "with_payload": True,
        }
        points = self.client.query_points(
            _COLLECTION, limit=limit + 1, **arguments
        ).points
        if len(points) > limit and round(
            points[limit - 1].score, _SCORE_DECIMALS
        ) == round(points[limit].score, _SCORE_DECIMALS):
            points = self.client.query_points(
                _COLLECTION, limit=len(self.scope), **arguments
            ).points
        searched = perf_counter_ns()
        self.timings.append(
            DenseTiming((encoded - start) / 1e6, (searched - encoded) / 1e6)
        )
        hits = [
            SearchHit(_checked_chunk(point, self.identity, self.scope), point.score)
            for point in points
        ]
        hits.sort(
            key=lambda hit: (-round(hit.score, _SCORE_DECIMALS), hit.chunk.chunk_id)
        )
        result = tuple(hits[:limit])
        self.scores.append(tuple(hit.score for hit in result))
        return result
