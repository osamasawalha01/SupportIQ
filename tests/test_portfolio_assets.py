import json
import os
import stat
import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from zipfile import ZipFile

import pytest

from supportiq import portfolio_assets as assets
from supportiq.data import hybrid_baseline
from supportiq.data.dense_assets import ArtifactPin, model_directory, read_spec
from supportiq.data.dense_index import DenseIndexManifest, IndexIdentity
from supportiq.data.hybrid_baseline import open_pinned_live
from supportiq.data.release_models import record_bytes


@pytest.fixture
def distribution(tmp_path, monkeypatch):
    release = "cf-" + "a" * 64
    index = "b" * 64
    index_path = assets.INDEXES / index
    paths = {
        **{
            (index_path / name).as_posix(): name.encode() for name in assets.INDEX_FILES
        },
        (assets.REGISTRY / release / "manifest.json").as_posix(): b"corpus",
        assets.ATTRIBUTION: b"notices",
    }
    for name, content in paths.items():
        file = tmp_path / (
            "docs/PORTFOLIO_ASSET_ATTRIBUTION.md"
            if name == assets.ATTRIBUTION
            else name
        )
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(content)
    manifest = {
        "schema_version": 1,
        "release_id": release,
        "index_id": index,
        "upstream_commit": "c" * 40,
        "files": {
            name: {
                "schema_version": 1,
                "sha256": sha256(content).hexdigest(),
                "size": len(content),
            }
            for name, content in paths.items()
        },
    }
    data = json.dumps(manifest).encode()
    path = tmp_path / assets.TRUSTED_MANIFEST
    path.parent.mkdir(parents=True)
    path.write_bytes(data)
    monkeypatch.setattr(assets, "TRUSTED_SHA256", sha256(data).hexdigest())
    return SimpleNamespace(
        root=tmp_path, index=index, release=release, folder=tmp_path / index_path
    )


@pytest.mark.parametrize(
    "change", ["bytes", "size", "missing", "sidecar", "manifest", "linked", "identity"]
)
def test_persisted_index_rejects_unsafe_input_before_qdrant(
    distribution, monkeypatch, change
):
    root, folder = distribution.root, distribution.folder
    sqlite = folder / "qdrant/collection/chunks/storage.sqlite"
    if change == "bytes":
        sqlite.write_bytes(b"!" * sqlite.stat().st_size)
    elif change == "size":
        sqlite.write_bytes(b"size")
    elif change == "missing":
        sqlite.unlink()
    elif change == "sidecar":
        sqlite.with_suffix(".sqlite-wal").touch()
    elif change == "manifest":
        (root / assets.TRUSTED_MANIFEST).write_bytes(b"{}")
    elif change == "linked":
        original = sqlite.rename(root / "other-storage.sqlite")
        os.link(original, sqlite)
    elif change == "identity":
        distribution.index = "f" * 64
    client = Mock()
    monkeypatch.setitem(
        sys.modules, "qdrant_client", SimpleNamespace(QdrantClient=client)
    )
    with pytest.raises(ValueError):
        with open_pinned_live(
            root,
            SimpleNamespace(manifest=SimpleNamespace(release_id=distribution.release)),
            {},
            None,
            {"index_id": distribution.index},
            "qwen3-0.6b",
        ):
            pytest.fail("unverified index opened")
    client.assert_not_called()


def test_local_lock_is_optional_but_cannot_be_linked(distribution):
    args = (
        distribution.root,
        distribution.root,
        distribution.release,
        distribution.index,
    )
    assets.verify_persisted_index(*args)
    lock = distribution.folder / assets.LOCAL_LOCK
    lock.write_bytes(b"local lock")
    assets.verify_persisted_index(*args)
    os.link(lock, distribution.root / "linked-lock")
    with pytest.raises(ValueError, match="invalid local Qdrant lock"):
        assets.verify_persisted_index(*args)


@pytest.mark.parametrize("repin", [False, True])
def test_model_tampering_stops_before_encoder_or_qdrant(tmp_path, monkeypatch, repin):
    pinned_spec = read_spec(Path.cwd(), "qwen3-0.6b")
    original = b"fixture"
    pin = ArtifactPin(size=len(original), sha256=sha256(original).hexdigest())
    pinned_spec = pinned_spec.model_copy(
        update={"files": dict.fromkeys(pinned_spec.files, pin)}
    )
    release_id = "cf-" + "a" * 64
    identity = IndexIdentity(
        schema_version=1,
        release_id=release_id,
        release_manifest_sha256="a" * 64,
        model="qwen3-0.6b",
        model_pin_sha256=sha256(record_bytes(pinned_spec)).hexdigest(),
        encoder_sha256="b" * 64,
        device="cpu",
        cuda_build=None,
        context_tokens=32768,
        query_instruction=None,
        backends={},
    )
    index = tmp_path / assets.INDEXES / identity.fingerprint
    index.mkdir(parents=True)
    (index / "manifest.json").write_bytes(
        record_bytes(
            DenseIndexManifest(
                schema_version=1,
                identity=identity,
                chunk_count=1,
                vectors_sha256="d" * 64,
            )
        )
    )
    model = model_directory(tmp_path, "qwen3-0.6b", pinned_spec)
    model.mkdir(parents=True)
    for name in pinned_spec.files:
        (model / name).write_bytes(original)
    edited = b"changed"
    (model / "config.json").write_bytes(edited)
    files = dict(pinned_spec.files)
    files["config.json"] = ArtifactPin(
        size=len(edited), sha256=sha256(edited).hexdigest()
    )
    observed_spec = (
        pinned_spec.model_copy(update={"files": files}) if repin else pinned_spec
    )
    monkeypatch.setattr(hybrid_baseline, "verify_persisted_index", Mock())
    monkeypatch.setattr(hybrid_baseline, "read_spec", Mock(return_value=observed_spec))
    encoder, client = Mock(), Mock()
    monkeypatch.setattr(hybrid_baseline, "TorchEncoder", encoder)
    monkeypatch.setitem(
        sys.modules, "qdrant_client", SimpleNamespace(QdrantClient=client)
    )
    match = "trusted index identity" if repin else "artifact digest mismatch"
    with pytest.raises(ValueError, match=match):
        with open_pinned_live(
            tmp_path,
            SimpleNamespace(manifest=SimpleNamespace(release_id=release_id)),
            {},
            None,
            {"index_id": identity.fingerprint},
            "qwen3-0.6b",
        ):
            pytest.fail("unverified model opened")
    encoder.assert_not_called()
    client.assert_not_called()


def test_asset_distribution_reproducible_and_model_free(distribution):
    root = distribution.root
    first, second, extracted = root / "one.zip", root / "two.zip", root / "out"
    lock = distribution.folder / assets.LOCAL_LOCK
    lock.write_bytes(b"lock")
    assets.pack(root, root, first)
    lock.unlink()
    assets.pack(root, root, second)
    assert first.read_bytes() == second.read_bytes()
    manifest = assets.unpack(first, extracted)
    assert assets.verify_distribution(extracted) == manifest
    assert not any(name.endswith((".lock", ".safetensors")) for name in manifest.files)
    assert {Path(name).name for name in manifest.files} >= {
        "storage.sqlite",
        assets.ATTRIBUTION,
    }


@pytest.mark.parametrize(
    "change", ["manifest", "payload", "unexpected", "missing", "link", "traversal"]
)
def test_asset_archive_rejects_tampering_before_extraction(distribution, change):
    root = distribution.root
    clean, edited, output = root / "clean.zip", root / "edited.zip", root / "out"
    assets.pack(root, root, clean)
    with ZipFile(clean) as source, ZipFile(edited, "w") as target:
        for info in source.infolist():
            data = source.read(info)
            if info.filename == assets.ARCHIVE_MANIFEST and change == "manifest":
                data = b"{}"
            if info.filename == assets.ATTRIBUTION and change == "payload":
                data = b"!" * len(data)
            if info.filename == assets.ATTRIBUTION and change == "missing":
                continue
            if info.filename == assets.ATTRIBUTION and change == "link":
                info.external_attr = (stat.S_IFLNK | 0o777) << 16
            if info.filename == assets.ATTRIBUTION and change == "traversal":
                info.filename = "../ATTRIBUTION.md"
            target.writestr(info, data)
        if change == "unexpected":
            info.filename = "other.dat"
            target.writestr(info, b"extra")
    with pytest.raises(ValueError):
        assets.unpack(edited, output)
    assert not output.exists()
