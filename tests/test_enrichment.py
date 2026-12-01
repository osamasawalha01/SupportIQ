import json
from hashlib import sha1, sha256
from pathlib import Path

import pytest
from pydantic import ValidationError

from supportiq.data.acquire import acquire
from supportiq.data.acquisition_io import AcquisitionError
from supportiq.data.enrichment import (
    EnrichmentConfig,
    PreparedManifest,
    main,
    run_enrichment,
)
from supportiq.data.enrichment_models import EnrichedDocument, TypeDecision
from supportiq.data.enrichment_report import ReferenceReview, report_metrics
from supportiq.data.enrichment_rules import Extractor, Taxonomy
from supportiq.data.preprocess import PreprocessConfig, run_preprocessing
from supportiq.data.preprocess_models import PreparedDocument
from supportiq.data.selection import Selection

_PIN = "a" * 40
_ARTICLE = "src/content/docs/dns/fixture.mdx"
_PILOT_TAXONOMY = (
    Path(__file__).resolve().parents[1]
    / "config/enrichment/cloudflare-pilot.taxonomy.json"
)


def _write_json(path: Path, value: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value) + "\n", encoding="utf-8", newline="\n")
    return path


@pytest.fixture
def taxonomy() -> Taxonomy:
    return Taxonomy.model_validate_json(_PILOT_TAXONOMY.read_bytes())


@pytest.fixture
def prepared(tmp_path: Path) -> tuple[Path, EnrichmentConfig]:
    body = (
        b"---\ntitle: Fixture\n"
        b"description: Synthetic support text\npcx_content_type: troubleshooting\n---\n\n"
        b"Use DNS if needed.\n\n## TLS handshake failed\n\n"
        b"Cloudflare Error 525 differs from 1500 and [a link](/errors/error-521/).\n"
        b"Rate limiting can occur on validation.\n"
        b"`curl -v https://example.test` shows the response.\n"
        b"![Indicator](~/assets/fixture.png)\n\n"
        b"```sh\n$ dig example.test\n```\n\n"
        b"```sh output\nnslookup is not an invocation here\n```\n"
    )
    content = {
        _ARTICLE: body,
        "LICENSE": b"Fixture docs\n",
        "LICENSE-CODE": b"Fixture code\n",
    }

    def item(path: str) -> dict:
        data = content[path]
        header = f"blob {len(data)}\0".encode("ascii")
        return {
            "path": path,
            "size": len(data),
            "blob_id": sha1(header + data, usedforsecurity=False).hexdigest(),
        }

    selection = Selection.model_validate(
        {
            "schema_version": 1,
            "snapshot_id": "fixture",
            "upstream_commit": _PIN,
            "articles": [
                {
                    **item(_ARTICLE),
                    "category": "dns",
                    "canonical_url": "https://developers.cloudflare.com/dns/fixture/",
                    "rationale": "Fixture.",
                }
            ],
            "license_files": [item("LICENSE"), item("LICENSE-CODE")],
        }
    )
    acquire(
        tmp_path,
        selection,
        read_blob=lambda _pin, path, _size: content[path],
        check_route=lambda _url: None,
    )
    selection_path = "data/manifests/fixture.selection.json"
    _write_json(tmp_path / selection_path, selection.model_dump(mode="json"))
    review_path = "config/preprocess/fixture.review.json"
    image_line = next(
        number
        for number, line in enumerate(body.splitlines(), 1)
        if b"![Indicator]" in line
    )
    _write_json(
        tmp_path / review_path,
        {
            "schema_version": 1,
            "snapshot_id": "fixture",
            "upstream_commit": _PIN,
            "exclusions": [
                {
                    "path": _ARTICLE,
                    "start_line": image_line,
                    "end_line": image_line,
                    "kind": "image",
                    "impact": "support_critical",
                    "rationale": "Obtain the diagnostic indicator.",
                }
            ],
        },
    )
    preprocess = PreprocessConfig(
        schema_version=1,
        selection=selection_path,
        output_directory="data/processed/fixture",
        report_directory="reports/preprocessing/fixture",
        evidence_review=review_path,
    )
    input_dir = run_preprocessing(tmp_path, preprocess)
    taxonomy_path = "config/enrichment/fixture.taxonomy.json"
    (tmp_path / taxonomy_path).parent.mkdir(parents=True)
    (tmp_path / taxonomy_path).write_bytes(_PILOT_TAXONOMY.read_bytes())
    article_review = "config/enrichment/fixture.reference.json"
    _write_json(
        tmp_path / article_review,
        {
            "schema_version": 1,
            "snapshot_id": "fixture",
            "upstream_commit": _PIN,
            "articles": {
                _ARTICLE: {
                    "document_type": "troubleshooting",
                    "labels": {"dig": True, "status_521": False, "status_525": True},
                    "note": "Reviewed the shell and status evidence.",
                }
            },
        },
    )
    return input_dir, EnrichmentConfig(
        schema_version=1,
        input_directory=preprocess.output_directory,
        output_directory="data/processed/enrichment/fixture",
        report_directory="reports/enrichment/fixture",
        taxonomy=taxonomy_path,
        reference_review=article_review,
    )


def test_enrichment_preserves_source_and_reproduces_outputs(
    tmp_path: Path,
    prepared: tuple[Path, EnrichmentConfig],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    input_dir, config = prepared
    sources = {path: path.read_bytes() for path in input_dir.iterdir()}
    monkeypatch.chdir(tmp_path)
    path = _write_json(tmp_path / "config.json", config.model_dump(mode="json"))
    assert main(["--config", str(path)]) == 0
    destination = tmp_path / config.output_directory
    reports = tmp_path / config.report_directory
    first = {
        item: item.read_bytes() for item in [*destination.iterdir(), *reports.iterdir()]
    }
    row = EnrichedDocument.model_validate_json(first[destination / "documents.jsonl"])
    assert row.document == PreparedDocument.model_validate_json(
        sources[input_dir / "documents.jsonl"]
    )
    assert row.document.category == "dns" and row.document.requires_additional_evidence
    assert [
        (link.category, link.evidence.text) for link in row.secondary_categories
    ] == [("ssl_tls", "TLS handshake")]
    tags = {tag.label: tag.evidence for tag in row.tags}
    assert tags["status_525"].text == "525"
    assert tags["tls"].text == "TLS"
    assert tags["curl"].text == "curl -v https://example.test"
    assert tags["curl"].context == "inline_code"
    assert (
        tags["dig"].text == "dig example.test"
        and tags["dig"].source.source == row.document.source
    )
    assert {"status_521", "nslookup"}.isdisjoint(tags.keys())
    assert run_enrichment(tmp_path, config) == destination
    assert all(
        path.read_bytes() == value for path, value in sources.items() | first.items()
    )
    manifest = json.loads(first[destination / "manifest.json"])
    assert (
        manifest["prepared_manifest_sha256"]
        == sha256(sources[input_dir / "manifest.json"]).hexdigest()
    )
    for name, digest in manifest["report_sha256"].items():
        assert sha256(first[reports / name]).hexdigest() == digest


@pytest.mark.parametrize("target", ["documents", "report", "acquisition", "review"])
def test_checksum_failure_leaves_enrichment_unpublished(
    tmp_path: Path,
    prepared: tuple[Path, EnrichmentConfig],
    target: str,
) -> None:
    input_dir, config = prepared
    parent = PreparedManifest.model_validate_json(
        (input_dir / "manifest.json").read_bytes()
    )
    corrupt = {
        "documents": input_dir / "documents.jsonl",
        "report": tmp_path / parent.config.report_directory / "unresolved-content.json",
        "acquisition": tmp_path / parent.acquisition_manifest,
        "review": tmp_path / parent.config.evidence_review,
    }[target]
    corrupt.write_bytes(corrupt.read_bytes() + b" ")
    with pytest.raises(AcquisitionError, match="checksum mismatch"):
        run_enrichment(tmp_path, config)
    assert not (tmp_path / config.output_directory).exists()


@pytest.mark.parametrize(
    "defect",
    ["wrong_count", "category", "provenance", "restriction", "id", "malformed"],
)
def test_rehashed_but_inconsistent_prepared_input_is_rejected(
    tmp_path: Path,
    prepared: tuple[Path, EnrichmentConfig],
    defect: str,
) -> None:
    input_dir, config = prepared
    manifest_path = input_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    dataset_path = input_dir / "documents.jsonl"
    document = json.loads(dataset_path.read_bytes())
    if defect == "wrong_count":
        manifest["documents"] = 2
    elif defect == "category":
        document["category"] = "ssl_tls"
    elif defect == "provenance":
        document["source"]["sha256"] = "b" * 64
        for span in document["source_map"]:
            span["source"]["source"]["sha256"] = "b" * 64
        for restriction in document["evidence_restrictions"]:
            restriction["source"]["source"]["sha256"] = "b" * 64
    elif defect == "restriction":
        document["evidence_restrictions"] = []
    elif defect == "id":
        document["document_id"] = "changed"
    elif defect == "malformed":
        document["text_sha256"] = "not-a-checksum"
    _write_json(dataset_path, document)
    manifest["documents_sha256"] = sha256(dataset_path.read_bytes()).hexdigest()
    _write_json(manifest_path, manifest)
    messages = {
        "wrong_count": "document count",
        "category": "metadata differs",
        "provenance": "unverified source",
        "restriction": "restrictions differ",
        "id": "IDs differ",
        "malformed": "text_sha256",
    }
    with pytest.raises((AcquisitionError, ValidationError), match=messages[defect]):
        run_enrichment(tmp_path, config)


def _with_body(
    document: PreparedDocument, body: str, content_type: str | None = None
) -> PreparedDocument:
    # Give transformed lines explicit provenance within a synthetic fixture.
    last = body.count("\n")
    file = document.source.model_dump(mode="json")
    return PreparedDocument.model_validate(
        {
            **document.model_dump(mode="json"),
            "text": body,
            "text_sha256": sha256(body.encode()).hexdigest(),
            "content_type": content_type,
            "evidence_restrictions": [],
            "source_map": [
                {
                    "output_start_line": 1,
                    "output_end_line": last,
                    "rule": "verbatim",
                    "source": {"source": file, "start_line": 10, "end_line": 9 + last},
                }
            ],
        }
    )


def test_extractor_masks_destinations_output_and_mutating_curl(
    prepared: tuple[Path, EnrichmentConfig],
    taxonomy: Taxonomy,
) -> None:
    source = PreparedDocument.model_validate_json(
        (prepared[0] / "documents.jsonl").read_bytes()
    )
    document = _with_body(
        source,
        "500 ms and 52500 bytes. Rate limiting. [link](/TLS/error-525/).\n\n"
        "```bash OUTPUT\ndig nope.test\n```\n\n"
        "```bash\ncurl -v --request PATCH https://example.test\n```\n\n"
        "Text about ping. `curl` is a name. Error `521` and `SERVFAIL`.\n",
    )
    enriched = Extractor(taxonomy).enrich(document)
    assert enriched.classification.document_type is None
    assert enriched.secondary_categories == ()
    tags = {tag.label: tag.evidence.text for tag in enriched.tags}
    assert tags == {
        "rate_limit": "Rate limiting",
        "servfail": "SERVFAIL",
        "status_521": "521",
    }


@pytest.mark.parametrize(
    "defect",
    ["column", "origin", "category", "topic_signal", "basis", "duplicate", "context"],
)
def test_enriched_contract_rejects_forged_metadata(
    prepared: tuple[Path, EnrichmentConfig],
    taxonomy: Taxonomy,
    defect: str,
) -> None:
    source = PreparedDocument.model_validate_json(
        (prepared[0] / "documents.jsonl").read_bytes()
    )
    row = Extractor(taxonomy).enrich(source).model_dump(mode="json")
    evidence = row["tags"][0]["evidence"]
    if defect == "column":
        evidence["column"] += 1
    elif defect == "origin":
        evidence["source"]["start_line"] = 1
    elif defect == "category":
        row["secondary_categories"][0]["category"] = source.category
    elif defect == "topic_signal":
        row["secondary_categories"][0]["signal"] = "missing"
    elif defect == "basis":
        row["classification"]["source_value"] = "wrong"
    elif defect == "duplicate":
        row["tags"].append(row["tags"][0])
    elif defect == "context":
        evidence["context"] = "prose"
    with pytest.raises(ValidationError):
        EnrichedDocument.model_validate(row)


def test_scoring_only_counts_judged_pairs(
    prepared: tuple[Path, EnrichmentConfig],
    taxonomy: Taxonomy,
) -> None:
    source = PreparedDocument.model_validate_json(
        (prepared[0] / "documents.jsonl").read_bytes()
    )
    row = Extractor(taxonomy).enrich(source)
    reference = ReferenceReview.model_validate(
        {
            "schema_version": 1,
            "snapshot_id": "fixture",
            "upstream_commit": _PIN,
            "articles": {
                _ARTICLE: {
                    "document_type": "reference",
                    "labels": {
                        "dig": True,
                        "curl": False,
                        "nslookup": True,
                        "har": False,
                    },
                    "note": "Synthetic gold.",
                }
            },
        }
    )
    stats = report_metrics([row], taxonomy, reference)
    counts = stats["tag_evaluation"]["overall"]
    assert (
        counts["true_positive"],
        counts["false_positive"],
        counts["false_negative"],
        counts["true_negative"],
    ) == (1, 1, 1, 1)
    assert (counts["precision"], counts["recall"]) == (0.5, 0.5)
    assert stats["document_type_evaluation"]["accuracy"] == 0
    assert len(stats["articles"][0]["deviations"]) == 3
    assert (
        report_metrics([row], taxonomy, None)["tag_evaluation"]["overall"]["precision"]
        is None
    )


def test_reference_sample_scores_only_members_and_rejects_outside_paths(
    prepared: tuple[Path, EnrichmentConfig], taxonomy: Taxonomy
) -> None:
    source = PreparedDocument.model_validate_json(
        (prepared[0] / "documents.jsonl").read_bytes()
    )
    row = Extractor(taxonomy).enrich(source)
    other_payload = source.model_dump(mode="json")
    other_path = _ARTICLE.replace("fixture.mdx", "another.mdx")
    other_payload.update(
        document_id="cf-other",
        source_url=source.source_url.replace("fixture.mdx", "another.mdx"),
        canonical_url="https://developers.cloudflare.com/dns/another/",
        evidence_restrictions=[],
    )
    other_payload["source"]["path"] = other_path
    for span in other_payload["source_map"]:
        span["source"]["source"]["path"] = other_path
    another = Extractor(taxonomy).enrich(PreparedDocument.model_validate(other_payload))
    reviewed = {
        "document_type": "troubleshooting",
        "labels": {"dig": True},
        "note": "One reviewed item.",
    }
    reference = ReferenceReview.model_validate(
        {
            "schema_version": 1,
            "snapshot_id": "fixture",
            "upstream_commit": _PIN,
            "scope": "sample",
            "articles": {_ARTICLE: reviewed},
        }
    )
    result = report_metrics([row, another], taxonomy, reference)
    assert result["document_type_evaluation"]["reviewed"] == 1
    assert result["documents"] == 2
    assert result["tag_evaluation"]["overall"]["true_positive"] == 1
    with pytest.raises(AcquisitionError, match="reference review"):
        report_metrics([another], taxonomy, reference)


@pytest.mark.parametrize(
    "defect", ["duplicate", "category", "bad_regex", "empty_match"]
)
def test_taxonomy_rejects_ambiguous_controls(taxonomy: Taxonomy, defect: str) -> None:
    payload = taxonomy.model_dump(mode="json")
    if defect == "duplicate":
        payload["terms"].append(payload["terms"][0])
    elif defect == "category":
        payload["secondary_signals"]["ssl_tls"] = ["undefined"]
    else:
        payload["terms"][0]["pattern"] = "(" if defect == "bad_regex" else ".*"
    with pytest.raises(ValidationError):
        Taxonomy.model_validate(payload)


def test_invalid_stage_paths_and_type_basis(
    prepared: tuple[Path, EnrichmentConfig],
) -> None:
    _, config = prepared
    with pytest.raises(ValidationError, match="disjoint"):
        EnrichmentConfig.model_validate(
            {**config.model_dump(), "input_directory": config.output_directory}
        )
    with pytest.raises(ValidationError, match="under data/processed/enrichment"):
        EnrichmentConfig.model_validate(
            {**config.model_dump(), "output_directory": "data/raw/replaced"}
        )
    with pytest.raises(ValidationError, match="basis disagree"):
        TypeDecision(document_type=None, basis="title", source_value="Example")
    with pytest.raises(ValidationError, match="front matter"):
        TypeDecision(document_type="concept", basis="title", source_value=None)


def test_title_override_and_exact_power_shell_evidence(
    prepared: tuple[Path, EnrichmentConfig], taxonomy: Taxonomy
) -> None:
    original = PreparedDocument.model_validate_json(
        (prepared[0] / "documents.jsonl").read_bytes()
    )
    document = _with_body(
        original,
        "Check DNS first.\n\n## TLS analysis\n\n"
        "```powershell\nPS C:\\> Resolve-DnsName example.test\n```\n",
        content_type="troubleshooting",
    ).model_copy(update={"title": "Gathering information for troubleshooting sites"})
    enriched = Extractor(taxonomy).enrich(document)
    assert enriched.classification.document_type == "diagnostic_guide"
    assert enriched.classification.basis == "title"
    command = next(
        tag.evidence for tag in enriched.tags if tag.kind == "diagnostic_command"
    )
    assert command.text == "Resolve-DnsName example.test"
    assert (
        command.source.start_line
        == document.source_map[0].source.start_line + command.line - 1
    )


@pytest.mark.parametrize(
    "defect", ["wrong_pin", "missing_labels", "unknown_label", "missing_report"]
)
def test_inconsistent_reference_or_report_inventory_stops_publish(
    tmp_path: Path,
    prepared: tuple[Path, EnrichmentConfig],
    defect: str,
) -> None:
    directory, config = prepared
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_bytes())
    reference_path = tmp_path / config.reference_review
    review = json.loads(reference_path.read_bytes())
    if defect == "wrong_pin":
        review["upstream_commit"] = "b" * 40
    elif defect == "missing_labels":
        review["articles"] = {"other.mdx": review["articles"][_ARTICLE]}
    elif defect == "unknown_label":
        review["articles"][_ARTICLE]["labels"]["unknown"] = True
    else:
        del manifest["report_sha256"]["dependencies.json"]
    _write_json(reference_path, review)
    _write_json(manifest_path, manifest)
    with pytest.raises((ValidationError, AcquisitionError)):
        run_enrichment(tmp_path, config)
    assert not (tmp_path / config.output_directory).exists()
