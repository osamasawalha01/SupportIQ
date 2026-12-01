import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha1
from pathlib import Path
from threading import Event

import pytest
from pydantic import ValidationError

from supportiq.data import release, release_store
from supportiq.data.acquire import acquire
from supportiq.data.acquisition_io import AcquisitionError
from supportiq.data.preprocess import _json
from supportiq.data.release_inputs import (
    ReleaseConfig,
    decode_inputs,
    digest,
    load_inputs,
)
from supportiq.data.release_models import release_id, verify_bundle
from supportiq.data.selection import Selection

_DNS = "src/content/docs/dns/diagnose.mdx"
_CHANGE = "src/content/docs/dns/response.mdx"
_STATIC = "src/content/docs/dns/static.mdx"
_DELETE = "src/content/docs/dns/retired.mdx"
_ADD = "src/content/docs/dns/added.mdx"
_SHARE = "src/content/docs/dns/shared.mdx"
_PARTIAL = "src/content/partials/dns/note.mdx"
_LEAF = "src/content/partials/dns/leaf.mdx"
_CONFIG = "config/release/fixture.json"
_PIN = "a" * 40
_TAXONOMY = (
    Path(__file__).parents[1] / "config/enrichment/cloudflare-pilot.taxonomy.json"
)


def _write(root: Path, name: str, data: bytes) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def _mdx(title: str, body: str) -> bytes:
    return f"---\ntitle: {title}\n---\n\n# {title}\n\n{body}\n".encode()


def _fixture(
    root: Path,
    snapshot: str,
    *,
    edited: bool = False,
    revision: str = _PIN,
    target: int = 512,
    impact: str = "support_critical",
) -> ReleaseConfig:
    primary = {
        _DNS: _mdx(
            "Diagnose DNS",
            'import { Render } from "~/components";\n\n<Render product="dns" file="note" />',
        ),
        _SHARE: _mdx(
            "Inspect another DNS response",
            'import { Render } from "~/components";\n\n<Render product="dns" file="note" />',
        ),
        _CHANGE: _mdx(
            "Inspect a response", "Check CNAME." if edited else "Check NXDOMAIN."
        ),
        _STATIC: _mdx("Inspect a static response", "Check NODATA."),
        (_ADD if edited else _DELETE): _mdx("Check a record", "Check TXT records."),
    }
    partials = {
        _PARTIAL: b'import { Render } from "~/components";\n\n<Render product="dns" file="leaf" />\n',
        _LEAF: (b"Run a DNS trace.\n" if edited else b"Run a DNS query.\n")
        + b"\n![Diagnostic result](~/assets/result.png)\n",
    }
    notices = {
        "LICENSE": b"Fixture docs license",
        "LICENSE-CODE": b"Fixture code license",
    }
    raw = {**primary, **partials, **notices}

    def blob(path: str) -> dict:
        payload = raw[path]
        header = f"blob {len(payload)}\0".encode("ascii")
        return {
            "path": path,
            "size": len(payload),
            "blob_id": sha1(header + payload, usedforsecurity=False).hexdigest(),
        }

    selection = Selection.model_validate(
        {
            "schema_version": 1,
            "snapshot_id": snapshot,
            "upstream_commit": revision,
            "articles": [
                {
                    **blob(path),
                    "category": "dns",
                    "rationale": "Synthetic support example.",
                    "canonical_url": f"https://developers.cloudflare.com/dns/{Path(path).stem}/",
                }
                for path in primary
            ],
            "dependencies": [blob(path) for path in partials],
            "license_files": [blob(path) for path in notices],
        }
    )
    acquire(
        root,
        selection,
        read_blob=lambda _, path, __: raw[path],
        check_route=lambda _: None,
    )
    selection_path = f"data/manifests/{snapshot}.selection.json"
    review_path = f"config/preprocess/{snapshot}.review.json"
    _write(root, selection_path, selection.model_dump_json().encode())
    _write(
        root,
        review_path,
        _json(
            {
                "schema_version": 1,
                "snapshot_id": snapshot,
                "upstream_commit": revision,
                "exclusions": [
                    {
                        "path": _LEAF,
                        "start_line": 3,
                        "end_line": 3,
                        "kind": "image",
                        "impact": impact,
                        "rationale": "Review the diagnostic image before relying on its result.",
                    }
                ],
            }
        ),
    )
    preprocess = f"config/preprocess/{snapshot}.json"
    enrich = f"config/enrichment/{snapshot}.json"
    chunk = f"config/chunking/{snapshot}.json"
    _write(
        root,
        preprocess,
        _json(
            {
                "schema_version": 1,
                "selection": selection_path,
                "evidence_review": review_path,
                "output_directory": f"data/processed/{snapshot}",
                "report_directory": f"reports/preprocessing/{snapshot}",
            }
        ),
    )
    _write(
        root,
        enrich,
        _json(
            {
                "schema_version": 1,
                "input_directory": f"data/processed/{snapshot}",
                "output_directory": f"data/processed/enrichment/{snapshot}",
                "report_directory": f"reports/enrichment/{snapshot}",
                "taxonomy": "config/enrichment/taxonomy.json",
            }
        ),
    )
    _write(root, "config/enrichment/taxonomy.json", _TAXONOMY.read_bytes())
    _write(
        root,
        chunk,
        _json(
            {
                "schema_version": 1,
                "input_directory": f"data/processed/enrichment/{snapshot}",
                "output_directory": f"data/processed/chunks/{snapshot}",
                "report_directory": f"reports/chunking/{snapshot}",
                "sizing": {
                    "target_tokens": target,
                    "soft_max_tokens": 768,
                    "overlap_tokens": 64,
                    "chars_per_token": 4,
                    "small_chunk_tokens": 64,
                },
            }
        ),
    )
    config = ReleaseConfig(
        schema_version=1,
        registry="data/processed/releases/fixtures",
        preprocessing=preprocess,
        enrichment=enrich,
        chunking=chunk,
    )
    _write(root, _CONFIG, _json(config.model_dump()))
    return config


def _files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


def _by_path(result: release.BuildResult) -> dict:
    return {row["path"]: row for row in result.report["articles"].values()}


def test_incremental_changes_rebuild_affected_articles_and_match_clean_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = release.build(tmp_path, _fixture(tmp_path, "fixture-old"))
    old_bytes = _files(original.path)
    config = _fixture(tmp_path, "fixture-new", edited=True)
    clean = release.build(tmp_path, config)
    calls = []
    original_prepare = release._prepare_article

    def track_prepare(record: dict, *args: object):
        calls.append(record["path"])
        return original_prepare(record, *args)

    monkeypatch.setattr(release, "_prepare_article", track_prepare)
    alternate = config.model_copy(update={"registry": "data/processed/releases/parity"})
    registry = tmp_path / alternate.registry
    registry.mkdir(parents=True)
    for relative, data in old_bytes.items():
        _write(registry / original.identity, relative, data)
    incremental = release.build(tmp_path, alternate, base_id=original.identity)
    assert incremental.identity == clean.identity
    assert _files(incremental.path) == _files(clean.path)
    assert _files(original.path) == old_bytes
    assert incremental.report["counts"] == {
        "added": 1,
        "modified": 3,
        "deleted": 1,
        "unchanged": 1,
    }
    assert set(calls) == {_ADD, _CHANGE, _DNS, _SHARE}
    changes = _by_path(incremental)
    assert changes[_DNS]["reasons"] == ["source or recursive dependency"]
    assert changes[_SHARE]["action"] == "rebuilt"
    assert changes[_STATIC]["action"] == "reused"
    assert changes[_DELETE]["action"] == "removed"
    bundle = verify_bundle(incremental.path, incremental.identity)
    assert all(doc.source.path != _DELETE for doc in bundle.prepared.values())
    restricted = next(
        doc for doc in bundle.prepared.values() if doc.source.path == _DNS
    )
    assert restricted.evidence_restrictions[0].source.source.path == _LEAF
    assert all(
        row.evidence.restrictions == restricted.evidence_restrictions
        for row in bundle.chunks[restricted.document_id]
    )
    assert release_store.read_active(registry) is None


def test_fully_unchanged_reuses_all_transforms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = _fixture(tmp_path, "fixture")
    clean = release.build(tmp_path, config)

    def no_source_parse(*args: object):
        pytest.fail(f"unchanged release parsed sources: {args}")

    monkeypatch.setattr(release, "_load_sources", no_source_parse)
    incremental = release.build(tmp_path, config, base_id=clean.identity)
    assert incremental.identity == clean.identity
    assert incremental.report["actions"] == {"reused": 5}
    assert not list(clean.path.parent.glob(".candidate-*"))


@pytest.mark.parametrize("change", ["rules", "review", "revision", "implementation"])
def test_fingerprints_invalidate_for_non_blob_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: str
) -> None:
    first = release.build(tmp_path, _fixture(tmp_path, "fixture-old"))
    config = _fixture(
        tmp_path,
        "fixture-new",
        target=400 if change == "rules" else 512,
        revision="b" * 40 if change == "revision" else _PIN,
        impact="supplementary" if change == "review" else "support_critical",
    )
    if change == "implementation":
        code = release.implementation()
        monkeypatch.setattr(
            release, "implementation", lambda: {**code, "python": "fixture"}
        )
    result = release.build(tmp_path, config, base_id=first.identity)
    assert result.identity != first.identity
    if change == "review":
        assert result.report["actions"] == {"rebuilt": 2, "reused": 3}
        assert (
            verify_bundle(result.path, result.identity).manifest.restricted_documents
            == 0
        )
        reason = "evidence review"
    else:
        assert result.report["actions"] == {"rebuilt": 5}
        reason = (
            "pinned revision"
            if change == "revision"
            else "processing settings or implementation"
        )
    assert _by_path(result)[_DNS]["reasons"] == [reason]


def test_activate_rollback_and_failed_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = release.build(tmp_path, _fixture(tmp_path, "fixture-first"))
    second = release.build(tmp_path, _fixture(tmp_path, "fixture-second", edited=True))
    registry = first.path.parent
    original_pointer = release_store.activate(registry, first.identity, expected=None)
    assert (
        release_store.activate(registry, first.identity, expected=first.identity)
        == original_pointer
    )
    with pytest.raises(AcquisitionError, match="no previous"):
        release_store.rollback(registry, expected=first.identity)

    def fail_replace(*args: object) -> None:
        raise PermissionError("simulated failed pointer replacement")

    with monkeypatch.context() as scoped:
        scoped.setattr(release_store.os, "replace", fail_replace)
        with pytest.raises(PermissionError, match="simulated"):
            release_store.activate(registry, second.identity, expected=first.identity)
    assert release_store.read_active(registry) == original_pointer
    assert not list(registry.glob(".active-*"))
    pointer = release_store.activate(registry, second.identity, expected=first.identity)
    assert (pointer.active, pointer.previous) == (second.identity, first.identity)
    with pytest.raises(AcquisitionError, match="changed since review"):
        release_store.activate(registry, first.identity, expected=first.identity)
    restored = release_store.rollback(registry, expected=second.identity)
    assert (restored.active, restored.previous) == (first.identity, second.identity)


def test_conflicting_writers_are_excluded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = release.build(tmp_path, _fixture(tmp_path, "fixture-first"))
    second = release.build(tmp_path, _fixture(tmp_path, "fixture-second", edited=True))
    registry = first.path.parent
    began, proceed = Event(), Event()
    write = release_store._write_active

    def paused(*args: object) -> None:
        began.set()
        assert proceed.wait(5)
        write(*args)

    monkeypatch.setattr(release_store, "_write_active", paused)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first_writer = pool.submit(
            release_store.activate, registry, first.identity, expected=None
        )
        try:
            assert began.wait(5)
            with pytest.raises(AcquisitionError, match="already has a writer"):
                release_store.activate(registry, second.identity, expected=None)
        finally:
            proceed.set()
        assert first_writer.result().active == first.identity
    assert not (registry / ".writer.lock").exists()


@pytest.mark.parametrize("fault", ["raw", "baseline", "install", "input-change"])
def test_failed_candidate_leaves_active_pointer_intact(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    config = _fixture(tmp_path, "fixture")
    first = release.build(tmp_path, config)
    registry = first.path.parent
    current = release_store.activate(registry, first.identity, expected=None)
    base = None
    if fault == "raw":
        raw = load_inputs(tmp_path, config).acquisition["raw_snapshot_path"]
        (tmp_path / raw / _DNS).write_bytes(b"corrupt")
        expected = "length mismatch"
    elif fault == "baseline":
        (first.path / "chunks.jsonl").write_bytes(b"corrupt")
        base = first.identity
        expected = "checksum or size"
    elif fault == "input-change":
        assemble = release._assemble

        def change_input(*args: object):
            result = assemble(*args)
            path = tmp_path / config.chunking
            path.write_bytes(path.read_bytes() + b" ")
            return result

        monkeypatch.setattr(release, "_assemble", change_input)
        expected = "changed during"
    else:
        config = _fixture(tmp_path, "fixture-different", edited=True)

        def stop_rename(*args: object):
            raise OSError("interrupted install")

        monkeypatch.setattr(Path, "rename", stop_rename)
        expected = "interrupted install"
    with pytest.raises((OSError, AcquisitionError), match=expected):
        release.build(tmp_path, config, base_id=base)
    assert release_store.read_active(registry) == current
    assert {entry.name for entry in registry.iterdir()} == {
        first.identity,
        "active.json",
    }


def test_corrupted_candidate_and_rollback_target_fail_closed(tmp_path: Path) -> None:
    first = release.build(tmp_path, _fixture(tmp_path, "fixture-first"))
    second = release.build(tmp_path, _fixture(tmp_path, "fixture-second", edited=True))
    registry = first.path.parent
    release_store.activate(registry, first.identity, expected=None)
    current = release_store.activate(registry, second.identity, expected=first.identity)
    (first.path / "inputs/notices/LICENSE").write_bytes(b"tampered")
    with pytest.raises(AcquisitionError, match="checksum or size"):
        release_store.rollback(registry, expected=second.identity)
    with pytest.raises(AcquisitionError, match="checksum or size"):
        release_store.activate(registry, first.identity, expected=second.identity)
    assert release_store.read_active(registry) == current


def test_rollback_can_recover_from_corrupted_active_release(tmp_path: Path) -> None:
    first = release.build(tmp_path, _fixture(tmp_path, "fixture-first"))
    second = release.build(tmp_path, _fixture(tmp_path, "fixture-second", edited=True))
    registry = first.path.parent
    release_store.activate(registry, first.identity, expected=None)
    release_store.activate(registry, second.identity, expected=first.identity)
    (second.path / "prepared.jsonl").unlink()
    assert (
        release_store.rollback(registry, expected=second.identity).active
        == first.identity
    )
    with pytest.raises(AcquisitionError, match="inventory mismatch"):
        release_store.rollback(registry, expected=first.identity)
    assert release_store.read_active(registry).active == first.identity


@pytest.mark.parametrize(
    "defect", ["evidence", "ordering", "metadata", "partial_jsonl"]
)
def test_bundle_rejects_inconsistent_rows_even_when_rehashed(
    tmp_path: Path, defect: str
) -> None:
    candidate = release.build(tmp_path, _fixture(tmp_path, "fixture"))
    manifest = verify_bundle(candidate.path, candidate.identity).manifest
    fields = manifest.model_dump(mode="json", exclude={"release_id"})
    chunks = candidate.path / "chunks.jsonl"
    data = chunks.read_bytes()
    rows = [json.loads(line) for line in data.splitlines()]
    restricted = next(
        row for row in rows if row["evidence"]["requires_additional_evidence"]
    )
    if defect == "evidence":
        restricted["evidence"].update(
            restrictions=[], requires_additional_evidence=False
        )
        fields["restricted_chunks"] -= 1
    elif defect == "ordering":
        rows.reverse()
    elif defect == "metadata":
        restricted["inherited"]["title"] = "A changed title"
    data = data[:-1] if defect == "partial_jsonl" else b"".join(map(_json, rows))
    chunks.write_bytes(data)
    fields["artifacts"]["chunks.jsonl"] = {"sha256": digest(data), "size": len(data)}
    identity = release_id(fields)
    _write(candidate.path, "manifest.json", _json({"release_id": identity, **fields}))
    with pytest.raises(
        AcquisitionError,
        match={
            "evidence": "differs from its article",
            "ordering": "misordered records",
            "metadata": "differs from its article",
            "partial_jsonl": "canonical UTF-8",
        }[defect],
    ):
        verify_bundle(candidate.path, identity)


def test_manifest_paths_and_extra_artifacts_are_rejected(tmp_path: Path) -> None:
    result = release.build(tmp_path, _fixture(tmp_path, "fixture"))
    manifest = verify_bundle(result.path, result.identity).manifest
    (result.path / "extra").mkdir()
    with pytest.raises(AcquisitionError, match="unexpected directories"):
        verify_bundle(result.path, result.identity)
    (result.path / "extra").rmdir()
    (result.path / "extra.txt").touch()
    with pytest.raises(AcquisitionError, match="inventory mismatch"):
        verify_bundle(result.path, result.identity)
    fields = manifest.model_dump(mode="json", exclude={"release_id"})
    fields["artifacts"]["../escape"] = fields["artifacts"]["prepared.jsonl"]
    identity = release_id(fields)
    _write(result.path, "manifest.json", _json({"release_id": identity, **fields}))
    with pytest.raises(AcquisitionError, match="relative path"):
        verify_bundle(result.path, identity)
    with pytest.raises(ValidationError):
        release_store.read_release(result.path.parent, "../escape")


def test_malformed_inputs_and_license_changes_fail_closed(tmp_path: Path) -> None:
    config = _fixture(tmp_path, "fixture")
    inputs = load_inputs(tmp_path, config)
    artifacts = {
        **inputs.artifacts,
        "notices/LICENSE": b"x" * len(inputs.artifacts["notices/LICENSE"]),
    }
    with pytest.raises(AcquisitionError, match="Git blob ID mismatch"):
        decode_inputs(artifacts)
    (tmp_path / config.chunking).write_bytes(b"{}")
    with pytest.raises(ValidationError):
        release.build(tmp_path, config)


@pytest.mark.parametrize(
    ("defect", "message"),
    [
        ("missing_input", "lacks required pinned inputs"),
        ("extra_input", "inventory differs from configuration"),
        ("stage_chain", "do not form an input chain"),
        ("pin", "selection identities differ"),
        ("record_inventory", "file inventory differs"),
        ("file_identity", "acquisition identity mismatch"),
        ("rights", "unapproved source rights"),
        ("category", "selection metadata mismatch"),
        ("notice_checksum", "license notice checksum mismatch"),
        ("unavailable_partial", "missing or invalid recursive dependency"),
        ("orphan_partial", "unused text dependencies"),
    ],
)
def test_standalone_release_cannot_detach_inputs_from_acquisition(
    tmp_path: Path, defect: str, message: str
) -> None:
    config = _fixture(tmp_path, "fixture")
    inputs = load_inputs(tmp_path, config)
    artifacts = dict(inputs.artifacts)
    raw = json.loads(artifacts["acquisition.json"])
    records = {row["path"]: row for row in raw["files"]}
    match defect:
        case "missing_input":
            del artifacts["selection.json"]
        case "extra_input":
            artifacts["evidence-copy.json"] = artifacts["evidence-review.json"]
        case "stage_chain":
            enrich = json.loads(artifacts["enrichment.json"])
            enrich["input_directory"] = "data/processed/unrelated"
            artifacts["enrichment.json"] = _json(enrich)
        case "pin":
            raw["upstream_commit"] = "b" * 40
        case "record_inventory":
            raw["files"].append(records[_DNS])
        case "file_identity":
            records[_LEAF]["size"] += 1
        case "rights":
            records[_LEAF]["license"] = "unresolved"
        case "category":
            records[_DNS]["category"] = "ssl_tls"
        case "notice_checksum":
            records["LICENSE"]["sha256"] = "b" * 64
        case "unavailable_partial":
            records[_PARTIAL]["text_dependencies"][0]["path"] = "missing.mdx"
        case "orphan_partial":
            records[_PARTIAL]["text_dependencies"] = []
    artifacts["acquisition.json"] = _json(raw)
    with pytest.raises(AcquisitionError, match=message):
        decode_inputs(artifacts)


def test_optional_eda_and_metadata_review_are_pinned(tmp_path: Path) -> None:
    config = _fixture(tmp_path, "fixture")
    inputs = load_inputs(tmp_path, config)
    artifacts = dict(inputs.artifacts)
    preprocess = json.loads(artifacts["preprocess.json"])
    preprocess["eda_summary"] = "reports/eda/fixture/summary.json"
    artifacts["preprocess.json"] = _json(preprocess)
    enrich = json.loads(artifacts["enrichment.json"])
    enrich["reference_review"] = "config/enrichment/fixture.review.json"
    artifacts["enrichment.json"] = _json(enrich)
    eda = {"inputs": {"manifest_sha256": "b" * 64}}
    metadata = {
        "schema_version": 1,
        "snapshot_id": "unrelated",
        "upstream_commit": _PIN,
        "scope": "sample",
        "articles": {
            _DNS: {
                "document_type": "diagnostic_guide",
                "labels": {"dns": True},
                "note": "Fixture review.",
            },
        },
    }
    artifacts["eda.json"] = _json(eda)
    artifacts["reference-review.json"] = _json(metadata)
    with pytest.raises(AcquisitionError, match="EDA does not match"):
        decode_inputs(artifacts)
    eda["inputs"]["manifest_sha256"] = digest(artifacts["acquisition.json"])
    artifacts["eda.json"] = _json(eda)
    with pytest.raises(AcquisitionError, match="metadata review is for another"):
        decode_inputs(artifacts)
    metadata["snapshot_id"] = "fixture"
    artifacts["reference-review.json"] = _json(metadata)
    assert decode_inputs(artifacts).selection.snapshot_id == "fixture"


def test_pointer_rejects_noncanonical_data_and_unsafe_staging(tmp_path: Path) -> None:
    result = release.build(tmp_path, _fixture(tmp_path, "fixture"))
    registry = result.path.parent
    activation = release_store.activate(registry, result.identity, expected=None)
    pointer = registry / "active.json"
    pointer.write_bytes(pointer.read_bytes() + b" ")
    with pytest.raises(AcquisitionError, match="pointer is not canonical"):
        release_store.rollback(registry, expected=result.identity)
    with pytest.raises(AcquisitionError, match="staged inside the registry"):
        release_store.install_candidate(registry, result.path, result.identity)
    assert json.loads(pointer.read_bytes()) == activation.model_dump()


def test_registry_and_release_files_cannot_alias_unsafe_locations(
    tmp_path: Path,
) -> None:
    config = _fixture(tmp_path, "fixture")
    with pytest.raises(ValidationError, match="must be under"):
        ReleaseConfig.model_validate(
            {**config.model_dump(), "registry": "data/raw/corpus"}
        )
    result = release.build(tmp_path, config)
    alias = tmp_path / "alias.json"
    alias.hardlink_to(result.path / "manifest.json")
    with pytest.raises(AcquisitionError, match="independent regular files"):
        release_store.read_release(result.path.parent, result.identity)


def test_cli_build_verify_and_guarded_publication(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    config = _fixture(tmp_path, "fixture")
    args = ["--root", str(tmp_path), "--config", _CONFIG]
    assert release.main([*args, "build"]) == 0
    identity = json.loads(capsys.readouterr().out)["release_id"]
    assert release.main([*args, "verify", identity]) == 0
    assert json.loads(capsys.readouterr().out)["documents"] == 5
    assert release.main([*args, "activate", identity, "--expected-active", "none"]) == 0
    assert release_store.read_active(tmp_path / config.registry).active == identity
    assert release.main([*args, "rollback", "--expected-active", identity]) == 1
    assert "there is no previous release" in capsys.readouterr().err
