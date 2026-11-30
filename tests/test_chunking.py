import json
from hashlib import sha1, sha256
from pathlib import Path

import pytest
from pydantic import ValidationError

from supportiq.data.acquire import acquire
from supportiq.data.acquisition_io import AcquisitionError
from supportiq.data.chunk_input import EnrichmentManifest
from supportiq.data.chunk_models import ChunkRecord, EvidencePolicy
from supportiq.data.chunk_structure import ChunkSizing
from supportiq.data.chunking import ArticleChunker, ChunkingConfig, main, run_chunking
from supportiq.data.enrichment import EnrichmentConfig, run_enrichment
from supportiq.data.enrichment_models import EnrichedDocument
from supportiq.data.enrichment_rules import Extractor, Taxonomy
from supportiq.data.preprocess import PreprocessConfig, run_preprocessing
from supportiq.data.preprocess_models import PreparedDocument
from supportiq.data.selection import Selection

_PIN = "a" * 40
_ARTICLE = "src/content/docs/dns/example.mdx"
_PARTIAL = "src/content/partials/dns/notes.mdx"
_TAXONOMY = (
    Path(__file__).resolve().parents[1]
    / "config/enrichment/cloudflare-pilot.taxonomy.json"
)
_SIZING = ChunkSizing(
    target_tokens=40,
    soft_max_tokens=60,
    overlap_tokens=16,
    chars_per_token=1,
    small_chunk_tokens=8,
)


def _file(path: str, digest: str) -> dict:
    return {"path": path, "commit": _PIN, "sha256": digest * 64}


def _article(
    text: str, *, split_after: int = 0, reviewed: bool = True
) -> EnrichedDocument:
    primary = _file(_ARTICLE, "b")
    length = text.count("\n")
    mappings = [
        {
            "output_start_line": 1,
            "output_end_line": split_after or length,
            "source": {
                "source": primary,
                "start_line": 10,
                "end_line": 9 + (split_after or length),
            },
            "rule": "verbatim",
        }
    ]
    if split_after:
        mappings.append(
            {
                "output_start_line": split_after + 1,
                "output_end_line": length,
                "source": {
                    "source": _file(_PARTIAL, "c"),
                    "start_line": 40,
                    "end_line": 39 + length - split_after,
                },
                "rule": "verbatim",
            }
        )
    source = PreparedDocument.model_validate(
        {
            "schema_version": 1,
            "document_id": "cf-fixture",
            "title": "Fixture title",
            "content_type": "troubleshooting",
            "category": "dns",
            "canonical_url": "https://developers.cloudflare.com/dns/example/",
            "source_url": f"https://github.com/cloudflare/cloudflare-docs/blob/{_PIN}/{_ARTICLE}",
            "attribution": "Cloudflare and contributors",
            "license": "CC-BY-4.0",
            "text": text,
            "text_sha256": sha256(text.encode()).hexdigest(),
            "source_map": mappings,
            "source": primary,
            "exclusions_reviewed": reviewed,
            "evidence_restrictions": [
                {
                    "kind": "image",
                    "source": {"source": primary, "start_line": 11, "end_line": 11},
                    "reason": "Additional evidence required for the visual indicator.",
                }
            ]
            if split_after
            else [],
        }
    )
    return Extractor(Taxonomy.model_validate_json(_TAXONOMY.read_bytes())).enrich(
        source
    )


def _core(chunk: ChunkRecord) -> str:
    return chunk.text[chunk.core_range.start - chunk.prepared_range.start :]


def test_heading_tree_and_exact_local_evidence_with_partial_provenance() -> None:
    text = "\n# Root\n\nParent context covers DNS.\n\n### Child\n\nTLS handshake failed.\n\n## Peer\n\nSERVFAIL appears here.\n"
    article = _article(text, split_after=7)
    chunks = ArticleChunker(article, _SIZING).build()
    assert [tuple(h.title for h in r.heading_path) for r in chunks] == [
        ("Root",),
        ("Root", "Child"),
        ("Root", "Peer"),
    ]
    child = chunks[1]
    assert [mapping.source.source.path for mapping in child.source_map] == [
        _ARTICLE,
        _PARTIAL,
    ]
    assert child.source_map[1].source.start_line == 40
    assert {tag.label for tag in child.local_tags} >= {"tls", "tls_handshake"}
    assert "servfail" in child.inherited.document_tag_labels
    assert "servfail" not in {tag.label for tag in child.local_tags}
    for chunk in chunks:
        assert chunk.evidence.restrictions == article.document.evidence_restrictions
        assert chunk.evidence.requires_additional_evidence
    assert "".join(map(_core, chunks)) == text


@pytest.mark.parametrize(
    ("protected", "kind"),
    [
        ("```sh\n# A fake heading\n" + "echo example\n" * 11 + "```\n", "code"),
        (
            "| Name | Details |\n| --- | --- |\n" + "| DNS | Long example |\n" * 7,
            "table",
        ),
        (
            "<table>\n" + "<tr><td>Detailed value</td></tr>\n" * 6 + "</table>\n",
            "table",
        ),
        (
            ":::caution[Do not lose the context]\n\n"
            + "Keep this warning in full. " * 5
            + "\n\n:::\n",
            "callout",
        ),
        ("> [!WARNING]\n> " + "Keep the complete warning. " * 7 + "\n", "quote"),
        (
            "1. "
            + "First check. " * 8
            + "\n2. Follow the next step.\n\nScreenshot caption\n\n3. Finish the checks.\n",
            "ordered_steps",
        ),
    ],
)
def test_protected_blocks_keep_their_exact_text_even_when_oversized(
    protected: str, kind: str
) -> None:
    text = "## Procedures\n\nBefore.\n\n" + protected + "\n## Next\n\nAfter.\n"
    chunks = ArticleChunker(_article(text), _SIZING).build()
    complete = next(chunk for chunk in chunks if protected in _core(chunk))
    assert complete.oversized_reason == kind
    assert not complete.overlap_estimated_tokens
    assert all(chunk.heading_path[-1].title != "A fake heading" for chunk in chunks)
    assert "".join(map(_core, chunks)) == text


def test_recursive_prose_cuts_preserve_unicode_spaces_and_inline_code() -> None:
    quoted = "``" + ("`Resolve-DnsName` " * 10).strip() + "``"
    text = (
        "## Evidence\n\n"
        + "افحص الاستجابة. Then check DNS. " * 4
        + quoted
        + " Follow with the source.\n"
    )
    chunks = ArticleChunker(_article(text), _SIZING).build()
    assert len(chunks) > 3
    assert "".join(map(_core, chunks)) == text
    indivisible = next(chunk for chunk in chunks if quoted in chunk.text)
    assert indivisible.oversized_reason == "unbreakable_prose"
    assert all(
        chunk.estimated_tokens <= _SIZING.soft_max_tokens or chunk.oversized_reason
        for chunk in chunks
    )


def test_overlap_is_bounded_uses_whole_prose_and_does_not_change_evidence() -> None:
    text = (
        "## A\n\n"
        + "First factual paragraph. "
        + "more.\n\nDNS note.\n\n"
        + "Second long block contains a troubleshooting step.\n\n## B\n\nNew heading.\n"
    )
    sizing = _SIZING.model_copy(update={"target_tokens": 50, "soft_max_tokens": 75})
    article = _article(text, split_after=4)
    chunks = ArticleChunker(article, sizing).build()
    overlap = next(chunk for chunk in chunks if chunk.overlap_estimated_tokens)
    assert overlap.text.startswith("DNS note.\n\n")
    assert overlap.overlap_estimated_tokens == len("DNS note.\n\n")
    assert overlap.evidence.requires_additional_evidence
    assert overlap.evidence.restrictions == article.document.evidence_restrictions
    assert chunks[-1].overlap_estimated_tokens == 0


def test_ids_are_stable_when_an_unrelated_section_changes_and_distinguish_repeats() -> (
    None
):
    original = ArticleChunker(
        _article(
            "# First\n\nOriginal.\n\n# Same\n\nRepeated.\n\n# Same\n\nRepeated.\n\n"
        ),
        _SIZING,
    ).build()
    changed = ArticleChunker(
        _article(
            "# First\n\nA different length here.\n\n# Same\n\nRepeated.\n\n# Same\n\nRepeated.\n\n"
        ),
        _SIZING,
    ).build()
    assert [r.chunk_id for r in original[1:]] == [r.chunk_id for r in changed[1:]]
    assert original[1].chunk_id != original[2].chunk_id
    assert original[0].chunk_id != changed[0].chunk_id


@pytest.mark.parametrize(
    "defect", ["gap", "length", "origin", "hierarchy", "evidence", "overlap"]
)
def test_chunk_schemas_reject_inconsistent_fields(defect: str) -> None:
    row = ArticleChunker(
        _article("# Root\n\n## Child\n\nDNS diagnostic text.\n", reviewed=False),
        _SIZING,
    ).build()[1]
    payload = row.model_dump(mode="json")
    if defect == "gap":
        payload["source_map"][0]["prepared_range"]["start"] += 1
    elif defect == "length":
        payload["prepared_range"]["end"] += 1
    elif defect == "origin":
        payload["source_map"][0]["source"]["source"]["commit"] = "f" * 40
    elif defect == "hierarchy":
        payload["heading_path"].reverse()
    elif defect == "evidence":
        payload["evidence"]["requires_additional_evidence"] = False
    else:
        payload["overlap_estimated_tokens"] = 1
    with pytest.raises(ValidationError):
        ChunkRecord.model_validate(payload)


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes((json.dumps(value) + "\n").encode())


@pytest.fixture
def bundle(tmp_path: Path) -> tuple[Path, ChunkingConfig]:
    source = {
        _ARTICLE: b"---\ntitle: DNS example\npcx_content_type: troubleshooting\n---\n\n## DNS\n\nSERVFAIL details.\n",
        "LICENSE": b"Fixture docs license\n",
        "LICENSE-CODE": b"Fixture code license\n",
    }

    def entry(path: str) -> dict:
        data = source[path]
        return {
            "path": path,
            "size": len(data),
            "blob_id": sha1(
                f"blob {len(data)}\0".encode() + data, usedforsecurity=False
            ).hexdigest(),
        }

    selection = Selection.model_validate(
        {
            "schema_version": 1,
            "snapshot_id": "chunk-test",
            "upstream_commit": _PIN,
            "articles": [
                {
                    **entry(_ARTICLE),
                    "category": "dns",
                    "rationale": "Fixture.",
                    "canonical_url": "https://developers.cloudflare.com/dns/example/",
                }
            ],
            "license_files": [entry("LICENSE"), entry("LICENSE-CODE")],
        }
    )
    acquire(
        tmp_path,
        selection,
        read_blob=lambda _revision, path, _size: source[path],
        check_route=lambda _url: None,
    )
    selection_file = "data/manifests/chunk-test.selection.json"
    _write_json(tmp_path / selection_file, selection.model_dump(mode="json"))
    prepared = PreprocessConfig(
        schema_version=1,
        selection=selection_file,
        output_directory="data/processed/chunk-test",
        report_directory="reports/preprocessing/chunk-test",
    )
    run_preprocessing(tmp_path, prepared)
    config = EnrichmentConfig(
        schema_version=1,
        input_directory=prepared.output_directory,
        output_directory="data/processed/enrichment/chunk-test",
        report_directory="reports/enrichment/chunk-test",
        taxonomy="config/enrichment/chunk-test.taxonomy.json",
    )
    _write_json(tmp_path / config.taxonomy, json.loads(_TAXONOMY.read_bytes()))
    enriched = run_enrichment(tmp_path, config)
    return enriched, ChunkingConfig(
        schema_version=1,
        input_directory=config.output_directory,
        output_directory="data/processed/chunks/chunk-test",
        report_directory="reports/chunking/chunk-test",
        sizing=_SIZING,
    )


def test_pipeline_is_offline_deterministic_and_keeps_parent_bytes(
    tmp_path: Path,
    bundle: tuple[Path, ChunkingConfig],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    enriched, config = bundle
    parent_files = {path: path.read_bytes() for path in enriched.iterdir()}
    monkeypatch.chdir(tmp_path)
    config_path = tmp_path / "chunk-config.json"
    _write_json(config_path, config.model_dump(mode="json"))
    assert main(["--config", str(config_path)]) == 0
    output, reports = (
        tmp_path / config.output_directory,
        tmp_path / config.report_directory,
    )
    results = {
        path: path.read_bytes() for path in [*output.iterdir(), *reports.iterdir()]
    }
    manifest = json.loads(results[output / "manifest.json"])
    assert (
        manifest["chunks_sha256"]
        == sha256(results[output / "chunks.jsonl"]).hexdigest()
    )
    assert (
        manifest["enriched_manifest_sha256"]
        == sha256(parent_files[enriched / "manifest.json"]).hexdigest()
    )
    for name, digest in manifest["report_sha256"].items():
        assert digest == sha256(results[reports / name]).hexdigest()
    chunks = list(
        map(
            ChunkRecord.model_validate_json,
            results[output / "chunks.jsonl"].splitlines(),
        )
    )
    assert len(chunks) == manifest["chunks"]
    assert all(row.evidence.requires_additional_evidence for row in chunks)
    assert run_chunking(tmp_path, config) == output
    assert all(
        path.read_bytes() == old for path, old in (parent_files | results).items()
    )


@pytest.mark.parametrize(
    "target", ["enriched text", "report", "taxonomy", "prepared", "count", "rehashed"]
)
def test_changed_enrichment_inputs_fail_before_publish(
    tmp_path: Path,
    bundle: tuple[Path, ChunkingConfig],
    target: str,
) -> None:
    enriched, config = bundle
    input_path = enriched / "documents.jsonl"
    manifest_path = enriched / "manifest.json"
    manifest = EnrichmentManifest.model_validate_json(manifest_path.read_bytes())
    error = "checksum mismatch"
    if target == "enriched text":
        input_path.write_bytes(input_path.read_bytes() + b" ")
    elif target == "report":
        path = tmp_path / manifest.config.report_directory / "quality.json"
        path.write_bytes(b"{}\n")
    elif target == "taxonomy":
        (tmp_path / manifest.config.taxonomy).write_bytes(b"{}\n")
    elif target == "prepared":
        (tmp_path / manifest.config.input_directory / "manifest.json").write_bytes(
            b"{}\n"
        )
    elif target == "count":
        _write_json(
            manifest_path, {**manifest.model_dump(mode="json"), "documents": 99}
        )
        error = "document count"
    else:
        item = json.loads(input_path.read_bytes())
        item["document"]["exclusions_reviewed"] = True
        _write_json(input_path, item)
        _write_json(
            manifest_path,
            {
                **manifest.model_dump(mode="json"),
                "documents_sha256": sha256(input_path.read_bytes()).hexdigest(),
            },
        )
        error = "differs from its prepared parent"
    with pytest.raises(AcquisitionError, match=error):
        run_chunking(tmp_path, config)
    assert not (tmp_path / config.output_directory).exists()


def test_input_locations_sizing_and_policy_are_validated(
    bundle: tuple[Path, ChunkingConfig],
) -> None:
    _, config = bundle
    with pytest.raises(ValidationError, match="must be under data/processed/chunks"):
        ChunkingConfig.model_validate(
            {**config.model_dump(), "output_directory": config.input_directory}
        )
    with pytest.raises(ValidationError, match="smaller than the target"):
        ChunkSizing.model_validate({**_SIZING.model_dump(), "overlap_tokens": 60})
    with pytest.raises(ValidationError, match="small chunk threshold"):
        ChunkSizing.model_validate({**_SIZING.model_dump(), "small_chunk_tokens": 41})
    with pytest.raises(ValidationError, match="carry forward"):
        EvidencePolicy(
            exclusions_reviewed=False,
            restrictions=(),
            requires_additional_evidence=False,
        )


@pytest.mark.parametrize("defect", ["lost row", "reordered", "forged metadata"])
def test_article_validation_rejects_loss_reordering_and_metadata_changes(
    defect: str,
) -> None:
    chunker = ArticleChunker(
        _article("## First\n\nCheck DNS.\n\n## Second\n\nCheck TLS.\n"), _SIZING
    )
    first, second = chunker.build()
    rows, message = {
        "lost row": ([first], "chunk count"),
        "reordered": ([second, first], "cores must be contiguous"),
        "forged metadata": (
            [first, second.model_copy(update={"local_tags": ()})],
            "planned text, metadata or provenance",
        ),
    }[defect]
    with pytest.raises(AcquisitionError, match=message):
        chunker.validate(rows)


@pytest.mark.parametrize(
    ("defect", "message"),
    [
        ("missing reports", "report inventory"),
        ("wrong taxonomy version", "taxonomy version"),
        ("missing LF", "must end with LF"),
        ("wrong upstream pin", "prepared parent"),
        ("wrong identity", "document IDs differ"),
        ("missing review digest", "path and checksum"),
    ],
)
def test_rehashed_enrichment_contract_errors_are_detected(
    tmp_path: Path,
    bundle: tuple[Path, ChunkingConfig],
    defect: str,
    message: str,
) -> None:
    directory, config = bundle
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    data_path = directory / "documents.jsonl"
    if defect == "missing reports":
        del manifest["report_sha256"]["quality.json"]
    elif defect == "wrong taxonomy version":
        manifest["taxonomy_version"] = "unknown-v1"
    elif defect == "wrong upstream pin":
        manifest["upstream_commit"] = "c" * 40
    elif defect == "missing review digest":
        manifest["config"]["reference_review"] = "config/enrichment/missing.json"
    else:
        if defect == "missing LF":
            data_path.write_bytes(data_path.read_bytes().rstrip(b"\n"))
        else:
            row = json.loads(data_path.read_bytes())
            row["document"]["document_id"] = "updated-doc-id"
            _write_json(data_path, row)
        manifest["documents_sha256"] = sha256(data_path.read_bytes()).hexdigest()
    _write_json(manifest_path, manifest)
    with pytest.raises((AcquisitionError, ValidationError), match=message):
        run_chunking(tmp_path, config)
    assert not (tmp_path / config.output_directory).exists()
