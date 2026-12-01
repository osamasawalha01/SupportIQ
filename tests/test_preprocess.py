import json
import stat
from dataclasses import replace
from hashlib import sha1, sha256
from pathlib import Path
from types import SimpleNamespace
from typing import NoReturn

import pytest
from pydantic import ValidationError

from supportiq.data import preprocess
from supportiq.data.acquire import acquire
from supportiq.data.acquisition_io import AcquisitionError
from supportiq.data.preprocess import PreprocessConfig, main, run_preprocessing
from supportiq.data.preprocess_models import PreparedDocument
from supportiq.data.preprocess_report import write_review
from supportiq.data.selection import Selection
from supportiq.data.source_parse import parse_source

_COMMIT = "a" * 40
_ARTICLE = "src/content/docs/dns/fixture.mdx"
_CACHE_ARTICLE = "src/content/docs/cache/fixture.mdx"
_PARTIAL = "src/content/partials/dns/fixture-note.mdx"
_NESTED = "src/content/partials/dns/fixture-leaf.mdx"
_CODE_LINE = "    dig +trace example.test  "
_CONFIG = {
    "schema_version": 1,
    "selection": "data/manifests/preprocess-fixture.selection.json",
    "output_directory": "data/processed/preprocess-fixture",
    "report_directory": "reports/preprocessing/preprocess-fixture",
    "eda_summary": None,
    "max_dependency_depth": 2,
    "max_expanded_lines": 200,
    "max_expanded_bytes": 4096,
}


@pytest.fixture(autouse=True)
def no_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny_transport(*args: object, **options: object) -> NoReturn:
        pytest.fail(f"preprocessing attempted transport: {args}, {options}")

    monkeypatch.setattr("supportiq.data.acquisition_io._OPENER.open", deny_transport)


def _fixture_sources() -> dict[str, bytes]:
    return {
        _ARTICLE: (
            "\ufeff---\r\ntitle: Diagnose DNS\r\n"
            "description: A fixture article.\r\npcx_content_type: troubleshooting\r\n---\r\n"
            'import { Render } from "~/components";\r\n\r\n# Diagnose DNS\r\n\r\n'
            "تحقق من DNS.\r\n\r\n"
            '<Render\r\n  product="dns"\r\n  file="fixture-note"\r\n/>\r\n'
        ).encode("utf-8"),
        _CACHE_ARTICLE: (
            b"---\ntitle: Inspect a cache response\ndescription: A fixture.\n"
            b"pcx_content_type: troubleshooting\n---\n# Inspect a cache response\n\n"
            b"- Check Cache-Control.\n"
        ),
        _PARTIAL: (
            b'import { Render as Include } from "~/components";\n\n'
            b'Read the source note.\n\n<Include product="dns" file="fixture-leaf" /><br />\n'
        ),
        _NESTED: (
            f"Nested guidance for `NXDOMAIN`.\n\n```bash\n{_CODE_LINE}\n```\n"
            "\nKeep the original DNS response and record the time of observation.\n"
        ).encode("utf-8"),
        "LICENSE": b"Fixture documentation license.\n",
        "LICENSE-CODE": b"Fixture code license.\n",
    }


def _acquire_fixture(
    root: Path, sources: dict[str, bytes]
) -> tuple[Path, PreprocessConfig]:
    def descriptor(path: str) -> dict:
        content = sources[path]
        header = f"blob {len(content)}\0".encode("ascii")
        return {
            "path": path,
            "size": len(content),
            "blob_id": sha1(header + content, usedforsecurity=False).hexdigest(),
        }

    selection = Selection.model_validate(
        {
            "schema_version": 1,
            "snapshot_id": "preprocess-fixture",
            "upstream_commit": _COMMIT,
            "articles": [
                {
                    **descriptor(path),
                    "category": category,
                    "canonical_url": f"https://developers.cloudflare.com/{folder}/fixture/",
                    "rationale": "Synthetic preprocessing fixture.",
                }
                for path, folder, category in (
                    (_ARTICLE, "dns", "dns"),
                    (_CACHE_ARTICLE, "cache", "cdn_caching"),
                )
            ],
            "dependencies": [
                descriptor(path)
                for path in sources
                if path.startswith("src/content/partials/")
            ],
            "license_files": [descriptor("LICENSE"), descriptor("LICENSE-CODE")],
        }
    )
    snapshot = acquire(
        root,
        selection,
        read_blob=lambda _commit, path, _size: sources[path],
        check_route=lambda _url: None,
    )
    config = PreprocessConfig.model_validate(_CONFIG)
    (root / config.selection).write_text(selection.model_dump_json(), encoding="utf-8")
    return snapshot, config


@pytest.fixture
def acquired_fixture(tmp_path: Path) -> tuple[Path, PreprocessConfig]:
    return _acquire_fixture(tmp_path, _fixture_sources())


def _artifacts(directory: Path) -> dict[str, bytes]:
    return {
        path.name: path.read_bytes() for path in directory.iterdir() if path.is_file()
    }


def test_preprocessing_preserves_transitive_origins_and_repeats_offline(
    tmp_path: Path, acquired_fixture: tuple[Path, PreprocessConfig]
) -> None:
    snapshot, config = acquired_fixture
    original_sources = {
        path: path.read_bytes() for path in snapshot.rglob("*") if path.is_file()
    }
    output = run_preprocessing(tmp_path, config)
    assert output == tmp_path / config.output_directory
    first = _artifacts(output)
    first_reports = _artifacts(tmp_path / config.report_directory)
    assert {"documents.jsonl", "manifest.json"} <= first.keys()
    assert {
        "quality.md",
        "quality.json",
        "dependencies.json",
        "unresolved-content.json",
        "content-preservation.jsonl",
    } <= first_reports.keys()

    rows = [json.loads(line) for line in first["documents.jsonl"].splitlines()]
    assert len(rows) == 2
    manifest = json.loads(first["manifest.json"])
    assert manifest["documents"] == len(rows)
    assert manifest["documents_sha256"] == sha256(first["documents.jsonl"]).hexdigest()
    pin = tmp_path / manifest["acquisition_manifest"]
    assert (
        manifest["acquisition_manifest_sha256"] == sha256(pin.read_bytes()).hexdigest()
    )
    prepared = next(row for row in rows if "تحقق من DNS." in row["text"])
    output_lines = prepared["text"].splitlines()
    assert "Nested guidance for `NXDOMAIN`." in output_lines
    assert _CODE_LINE in output_lines
    assert "\r" not in prepared["text"]
    assert "<Render" not in prepared["text"]
    assert "<br" not in prepared["text"]
    assert (
        prepared["text_sha256"] == sha256(prepared["text"].encode("utf-8")).hexdigest()
    )

    output_line = output_lines.index(_CODE_LINE) + 1
    source_map = next(
        entry
        for entry in prepared["source_map"]
        if entry["output_start_line"] <= output_line <= entry["output_end_line"]
    )
    source = source_map["source"]
    assert source["source"]["path"] == _NESTED
    assert source["source"]["commit"] == _COMMIT
    assert (
        source["source"]["sha256"]
        == sha256(original_sources[snapshot / _NESTED]).hexdigest()
    )
    assert source["start_line"] + output_line - source_map["output_start_line"] == 4

    quality = json.loads(first_reports["quality.json"])
    assert quality["articles"]["retained"] == 2
    assert quality["evidence_checks"]["source_map_verified"] == 2
    dependencies = json.loads(first_reports["dependencies.json"])["edges"]
    assert [(edge["depth"], edge["target"]["path"]) for edge in dependencies] == [
        (1, _PARTIAL),
        (2, _NESTED),
    ]
    assert dependencies[0]["location"]["start_line"] == 12
    assert dependencies[0]["location"]["end_line"] == 15
    assert dependencies[-1]["location"]["source"]["path"] == _PARTIAL
    assert dependencies[-1]["location"]["start_line"] == 5

    assert run_preprocessing(tmp_path, config) == output
    assert _artifacts(output) == first
    assert _artifacts(tmp_path / config.report_directory) == first_reports

    exact_limits = PreprocessConfig.model_validate(
        {
            **config.model_dump(),
            "max_render_references": 2,
            "max_expanded_lines": max(len(row["text"].splitlines()) for row in rows),
            "max_expanded_bytes": max(len(row["text"].encode("utf-8")) for row in rows),
        }
    )
    assert run_preprocessing(tmp_path, exact_limits) == output
    assert (output / "documents.jsonl").read_bytes() == first["documents.jsonl"]
    assert {path: path.read_bytes() for path in original_sources} == original_sources


@pytest.mark.parametrize(
    ("limit", "value", "message"),
    [
        ("max_dependency_depth", 1, "depth"),
        ("max_expanded_lines", 3, "exceeds configured bounds"),
        ("max_expanded_bytes", 80, "exceeds configured bounds"),
        ("max_render_references", 1, "maximum Render references exceeded"),
    ],
)
def test_expansion_limit_failure_publishes_no_artifacts(
    tmp_path: Path,
    acquired_fixture: tuple[Path, PreprocessConfig],
    limit: str,
    value: int,
    message: str,
) -> None:
    _, config = acquired_fixture
    limited = PreprocessConfig.model_validate({**config.model_dump(), limit: value})

    with pytest.raises(AcquisitionError, match=message):
        run_preprocessing(tmp_path, limited)

    assert not (tmp_path / config.output_directory / "documents.jsonl").exists()
    assert not (tmp_path / config.output_directory / "manifest.json").exists()
    assert not (tmp_path / config.report_directory / "quality.json").exists()


@pytest.mark.parametrize(
    ("field", "allowed"),
    [
        ("output_directory", "data/processed/"),
        ("report_directory", "reports/preprocessing/"),
    ],
)
def test_configuration_protects_raw_snapshot_paths(field: str, allowed: str) -> None:
    with pytest.raises(ValidationError, match=allowed):
        PreprocessConfig.model_validate({**_CONFIG, field: "data/raw/cloudflare"})


def test_cli_rejects_tampered_partial_and_keeps_prior_artifacts(
    tmp_path: Path,
    acquired_fixture: tuple[Path, PreprocessConfig],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    snapshot, config = acquired_fixture
    output = run_preprocessing(tmp_path, config)
    published = _artifacts(output)
    report_path = tmp_path / config.report_directory
    reports = _artifacts(report_path)
    partial = snapshot / _NESTED
    original = partial.read_bytes()
    partial.write_bytes(original[:-1] + b"!")
    monkeypatch.chdir(tmp_path)
    config_path = tmp_path / "preprocess-fixture.json"
    config_path.write_text(config.model_dump_json(), encoding="utf-8")

    assert main(["--config", str(config_path)]) != 0
    assert "Git blob ID mismatch" in capsys.readouterr().err
    assert _artifacts(output) == published
    assert _artifacts(report_path) == reports


def test_preprocessing_rejects_eda_from_a_different_acquisition(
    tmp_path: Path, acquired_fixture: tuple[Path, PreprocessConfig]
) -> None:
    _, config = acquired_fixture
    baseline = tmp_path / "reports" / "eda" / "fixture" / "summary.json"
    baseline.parent.mkdir(parents=True)
    baseline.write_text(
        json.dumps({"inputs": {"manifest_sha256": "0" * 64}}), encoding="utf-8"
    )
    with_baseline = PreprocessConfig.model_validate(
        {
            **config.model_dump(),
            "eda_summary": baseline.relative_to(tmp_path).as_posix(),
        }
    )

    with pytest.raises(AcquisitionError, match="EDA summary does not match"):
        run_preprocessing(tmp_path, with_baseline)

    assert not (tmp_path / config.output_directory).exists()
    assert not (tmp_path / config.report_directory).exists()


def test_preprocessing_rechecks_raw_bytes_before_publishing(
    tmp_path: Path,
    acquired_fixture: tuple[Path, PreprocessConfig],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot, config = acquired_fixture

    def mutate_after_report(*args, **kwargs) -> None:
        write_review(*args, **kwargs)
        source = snapshot / _NESTED
        source.write_bytes(source.read_bytes()[:-1] + b"!")

    monkeypatch.setattr("supportiq.data.preprocess.write_review", mutate_after_report)
    with pytest.raises(AcquisitionError, match="Git blob ID mismatch"):
        run_preprocessing(tmp_path, config)

    assert not (tmp_path / config.output_directory).exists()
    assert not (tmp_path / config.report_directory).exists()


def test_preprocessing_rejects_bytes_changed_after_initial_verification(
    tmp_path: Path,
    acquired_fixture: tuple[Path, PreprocessConfig],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot, config = acquired_fixture
    verify = preprocess.verify

    def verify_then_mutate(root: Path, selection: Selection) -> bytes:
        manifest = verify(root, selection)
        source = snapshot / _NESTED
        source.write_bytes(source.read_bytes()[:-1] + b"!")
        return manifest

    monkeypatch.setattr(preprocess, "verify", verify_then_mutate)
    with pytest.raises(
        AcquisitionError, match="source bytes changed during preprocessing"
    ):
        run_preprocessing(tmp_path, config)

    assert not (tmp_path / config.output_directory).exists()


@pytest.mark.parametrize(
    ("frontmatter", "message"),
    [
        (b"title: Test\ntitle: Other", "duplicate frontmatter YAML key"),
        (b"title: [Unexpected, collection]", "frontmatter title must be nonblank text"),
    ],
)
def test_unsafe_or_malformed_pinned_metadata_prevents_export(
    tmp_path: Path,
    frontmatter: bytes,
    message: str,
) -> None:
    sources = _fixture_sources()
    sources[_CACHE_ARTICLE] = b"---\n" + frontmatter + b"\n---\n\n# Cache status\n"
    _, config = _acquire_fixture(tmp_path, sources)
    with pytest.raises(AcquisitionError, match=message):
        run_preprocessing(tmp_path, config)

    assert not (tmp_path / config.output_directory).exists()


def test_markdown_preservation_gate_detects_a_lost_link(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sources = _fixture_sources()
    sources[_CACHE_ARTICLE] += b"\n[Cache documentation](/cache/)\n"
    _, config = _acquire_fixture(tmp_path, sources)
    normalize = preprocess.normalize_lines

    def drop_link(*args, **kwargs):
        lines, issues = normalize(*args, **kwargs)
        return (
            tuple(
                replace(line, text="Cache documentation", rule="fixture_regression")
                if line.text == "[Cache documentation](/cache/)"
                else line
                for line in lines
            ),
            issues,
        )

    monkeypatch.setattr(preprocess, "normalize_lines", drop_link)
    with pytest.raises(AcquisitionError, match="Markdown evidence.*links"):
        run_preprocessing(tmp_path, config)

    assert not (tmp_path / config.report_directory).exists()


def _write_exclusion_review(
    root: Path, config: PreprocessConfig, entries: list[dict], commit: str = _COMMIT
) -> PreprocessConfig:
    review = "config/preprocess/fixture.evidence-review.json"
    path = root / review
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "snapshot_id": "preprocess-fixture",
                "upstream_commit": commit,
                "exclusions": entries,
            }
        ),
        encoding="utf-8",
    )
    return PreprocessConfig.model_validate(
        {**config.model_dump(), "evidence_review": review}
    )


@pytest.mark.parametrize("defect", [None, "missing", "stale", "duplicate", "pin"])
def test_pinned_exclusions_gate_and_preserve_restrictions(
    tmp_path: Path, defect: str | None
) -> None:
    sources = _fixture_sources()
    image_line = len(sources[_CACHE_ARTICLE].splitlines()) + 2
    sources[_CACHE_ARTICLE] += b"\n![Diagnostic indicator](~/assets/example.png)\n"
    _, config = _acquire_fixture(tmp_path, sources)
    entry = {
        "path": _CACHE_ARTICLE,
        "start_line": image_line,
        "end_line": image_line,
        "kind": "image",
        "impact": "support_critical",
        "rationale": "Verify the indicator in the original figure.",
    }
    entries = {
        "missing": [],
        "stale": [entry, {**entry, "kind": "Stream"}],
        "duplicate": [entry, entry],
    }.get(defect, [entry])
    config = _write_exclusion_review(
        tmp_path, config, entries, "b" * 40 if defect == "pin" else _COMMIT
    )
    if defect:
        message = {
            "missing": "unreviewed exclusion",
            "stale": "unused exclusion",
            "duplicate": "duplicate evidence",
            "pin": "does not match",
        }
        with pytest.raises(AcquisitionError, match=message[defect]):
            run_preprocessing(tmp_path, config)
        assert not (tmp_path / config.output_directory).exists()
        return

    output = run_preprocessing(tmp_path, config)
    dataset = (output / "documents.jsonl").read_bytes()
    docs = {
        doc.source.path: doc
        for doc in map(PreparedDocument.model_validate_json, dataset.splitlines())
    }
    restricted = docs[_CACHE_ARTICLE]
    assert restricted.exclusions_reviewed and restricted.requires_additional_evidence
    assert restricted.evidence_restrictions[0].source.start_line == image_line
    assert restricted.evidence_restrictions[0].source.source == restricted.source
    assert not docs[_ARTICLE].requires_additional_evidence
    reports = _artifacts(tmp_path / config.report_directory)
    manifest = json.loads((output / "manifest.json").read_bytes())
    assert manifest["report_sha256"] == {
        name: sha256(payload).hexdigest() for name, payload in reports.items()
    }
    assert (
        manifest["evidence_review_sha256"]
        == sha256((tmp_path / config.evidence_review).read_bytes()).hexdigest()
    )
    issue = json.loads(reports["unresolved-content.json"])["issues"][0]
    assert (
        issue["evidence_impact"] == "support_critical"
        and issue["requires_additional_evidence"]
    )


@pytest.mark.parametrize(
    "defect",
    [
        "altered prose",
        "altered code",
        "omitted code",
        "source bounds",
        "source identity",
    ],
)
def test_integrity_gate_detects_changed_source_mapping(
    tmp_path: Path,
    acquired_fixture: tuple[Path, PreprocessConfig],
    monkeypatch: pytest.MonkeyPatch,
    defect: str,
) -> None:
    _, config = acquired_fixture
    normalize = preprocess.normalize_lines

    def tampered_normalization(*args, **kwargs):
        lines, issues = normalize(*args, **kwargs)
        changed = []
        for line in lines:
            if defect == "altered prose" and "تحقق" in line.text:
                line = replace(line, text="Changed prose.")
            if line.text == _CODE_LINE:
                if defect == "omitted code":
                    continue
                if defect == "altered code":
                    line = replace(
                        line, text="    dig different.test", rule="test_edit"
                    )
                if defect == "source bounds":
                    line = replace(
                        line, source=line.source.model_copy(update={"end_line": 5000})
                    )
            if defect == "source identity" and line.source.source.path == _NESTED:
                wrong = line.source.source.model_copy(update={"sha256": "a" * 64})
                line = replace(
                    line, source=line.source.model_copy(update={"source": wrong})
                )
            changed.append(line)
        return tuple(changed), issues

    monkeypatch.setattr(preprocess, "normalize_lines", tampered_normalization)
    expected = {
        "source bounds": "outside body lines",
        "source identity": "unverified provenance",
    }.get(defect, "protected source text changed")
    with pytest.raises(AcquisitionError, match=expected):
        run_preprocessing(tmp_path, config)
    assert not (tmp_path / config.output_directory).exists()


def test_interrupted_replacement_leaves_prior_manifest_for_detection(
    tmp_path: Path,
    acquired_fixture: tuple[Path, PreprocessConfig],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, config = acquired_fixture
    output = run_preprocessing(tmp_path, config)
    previous = (output / "manifest.json").read_bytes()
    reviewed = _write_exclusion_review(tmp_path, config, [])
    replace_path = Path.replace

    def fail_on_report(self: Path, destination: Path) -> Path:
        if destination.name == "quality.json":
            raise PermissionError("fixture locked report")
        return replace_path(self, destination)

    monkeypatch.setattr(Path, "replace", fail_on_report)
    with pytest.raises(PermissionError, match="fixture locked report"):
        run_preprocessing(tmp_path, reviewed)
    assert (output / "manifest.json").read_bytes() == previous
    assert (
        sha256((output / "documents.jsonl").read_bytes()).hexdigest()
        != json.loads(previous)["documents_sha256"]
    )
    assert not list(output.glob(".preprocess-*.tmp"))
    assert not list((tmp_path / config.report_directory).glob(".preprocess-*.tmp"))


@pytest.mark.parametrize(
    ("defect", "error"),
    [
        ("cycle", "circular Render dependency"),
        ("undeclared", "outside verified partials"),
    ],
)
def test_invalid_expansion_graph_prevents_publication(
    tmp_path: Path,
    acquired_fixture: tuple[Path, PreprocessConfig],
    monkeypatch: pytest.MonkeyPatch,
    defect: str,
    error: str,
) -> None:
    _, config = acquired_fixture
    load_sources = preprocess._load_sources

    def defective_graph(snapshot: Path, manifest: dict) -> dict:
        sources = load_sources(snapshot, manifest)
        if defect == "cycle":
            # Inject an invalid graph after acquisition validation to reach the
            # second check during expansion itself.
            sources[_NESTED] = replace(
                sources[_NESTED],
                parsed=parse_source(b'<Render product="dns" file="fixture-note" />\n'),
                dependencies=({"path": _PARTIAL, "line": 1},),
            )
        else:
            sources[_PARTIAL] = replace(
                sources[_PARTIAL],
                dependencies=(
                    {"path": "src/content/partials/dns/unlisted.mdx", "line": 5},
                ),
            )
        return sources

    monkeypatch.setattr(preprocess, "_load_sources", defective_graph)
    with pytest.raises(AcquisitionError, match=error):
        run_preprocessing(tmp_path, config)

    assert not (tmp_path / config.output_directory).exists()
    assert not (tmp_path / config.report_directory).exists()


@pytest.mark.parametrize(
    ("replacement", "expected"),
    [
        (
            b'<Render file="fixture-leaf" product="dns" variant="other" />',
            "unexpected Render target or properties",
        ),
        (
            b'<Render file="fixture-leaf" product="dns" /> Keep this text.',
            "unexpected text after Render",
        ),
    ],
)
def test_render_rejects_unsupported_parameters_or_trailing_text(
    tmp_path: Path,
    replacement: bytes,
    expected: str,
) -> None:
    sources = _fixture_sources()
    sources[_PARTIAL] = sources[_PARTIAL].split(b"<Include")[0] + replacement + b"\n"
    _, config = _acquire_fixture(tmp_path, sources)
    with pytest.raises(AcquisitionError, match=expected):
        run_preprocessing(tmp_path, config)
    assert not (tmp_path / config.output_directory).exists()


def test_extended_inline_and_nested_render_preserve_context_and_caller_provenance(
    tmp_path: Path,
) -> None:
    sources = _fixture_sources()
    sources[_ARTICLE] = (
        b"---\ntitle: Fixture\n---\n# Procedures\n\n"
        b'- Start with [the reference](/dns/). <Render product="dns" file="fixture-note" />- Continue.\n'
    )
    sources[_PARTIAL] = (
        b'Additional DNS context.\n\n<Render file="fixture-leaf" product="dns" params={{code:"ERR_EXACT"}} />\n'
    )
    sources[_NESTED] = b"Use <code>{props.code}</code> for this step.\n"
    _, config = _acquire_fixture(tmp_path, sources)
    result = run_preprocessing(
        tmp_path, config.model_copy(update={"extended_mdx": True})
    )
    rows = [
        json.loads(line)
        for line in (result / "documents.jsonl").read_bytes().splitlines()
    ]
    article = next(row for row in rows if row["source"]["path"] == _ARTICLE)
    assert "Start with [the reference](/dns/)." in article["text"]
    assert "  Use `ERR_EXACT` for this step." in article["text"]
    assert "- Continue." in article["text"]
    report = json.loads(
        (tmp_path / config.report_directory / "dependencies.json").read_bytes()
    )
    edge = next(row for row in report["edges"] if row["target"]["path"] == _NESTED)
    assert edge["literal_parameters"] == {"code": "ERR_EXACT"}
    assert edge["location"]["source"]["path"] == _PARTIAL
    assert any(
        row["source"]["source"]["path"] == _NESTED for row in article["source_map"]
    )


def test_extended_render_aborts_instead_of_running_a_dynamic_parameter(
    tmp_path: Path,
) -> None:
    sources = _fixture_sources()
    sources[_PARTIAL] = (
        b'<Render file="fixture-leaf" product="dns" params={{code:getValue()}} />\n'
    )
    _, config = _acquire_fixture(tmp_path, sources)
    with pytest.raises(AcquisitionError, match="unique, unescaped string literals"):
        run_preprocessing(tmp_path, config.model_copy(update={"extended_mdx": True}))
    assert not (tmp_path / config.output_directory).exists()


def test_identical_prepared_text_reports_duplicates_without_discarding_sources(
    tmp_path: Path,
) -> None:
    sources = _fixture_sources()
    del sources[_PARTIAL]
    del sources[_NESTED]
    body = b"# Shared troubleshooting evidence\n\nRecord the relevant symptoms.\n"
    for path, title in ((_ARTICLE, "Fixture DNS"), (_CACHE_ARTICLE, "Fixture CDN")):
        sources[path] = (
            f"---\ntitle: {title}\ndescription: Source-specific metadata.\n"
            "pcx_content_type: troubleshooting\n---\n"
        ).encode("utf-8") + body
    _, config = _acquire_fixture(tmp_path, sources)

    output = run_preprocessing(tmp_path, config)

    lines = (output / "documents.jsonl").read_text(encoding="utf-8").splitlines()
    documents = [json.loads(line) for line in lines]
    assert (
        len(documents) == len({document["document_id"] for document in documents}) == 2
    )
    assert {document["source"]["path"] for document in documents} == {
        _ARTICLE,
        _CACHE_ARTICLE,
    }
    assert {document["title"] for document in documents} == {
        "Fixture DNS",
        "Fixture CDN",
    }
    assert {document["text_sha256"] for document in documents} == {
        sha256(body).hexdigest()
    }

    quality_path = tmp_path / config.report_directory / "quality.json"
    quality = json.loads(quality_path.read_text(encoding="utf-8"))
    assert quality["articles"]["retained"] == 2
    assert quality["duplicates"]["raw_exact_groups"] == []
    assert quality["duplicates"]["normalized_exact_groups"] == [
        [_CACHE_ARTICLE, _ARTICLE]
    ]


@pytest.mark.parametrize(
    ("conflict", "error"),
    [("directory", "not a regular file"), ("symlink", "symlink or reparse point")],
)
def test_export_preflight_leaves_previous_files_unchanged(
    tmp_path: Path,
    acquired_fixture: tuple[Path, PreprocessConfig],
    monkeypatch: pytest.MonkeyPatch,
    conflict: str,
    error: str,
) -> None:
    _, config = acquired_fixture
    output = run_preprocessing(tmp_path, config)
    report_path = tmp_path / config.report_directory
    conflicting_export = report_path / "quality.md"
    conflicting_export.unlink()
    sentinel = tmp_path / "untouched.txt"
    sentinel_bytes = b"existing data beyond the failed export"
    sentinel.write_bytes(sentinel_bytes)
    if conflict == "directory":
        conflicting_export.mkdir()
    else:
        try:
            conflicting_export.symlink_to(sentinel)
        except OSError:
            # Windows hosts without symlink privileges can still test how the
            # export preflight handles a link reported by lstat.
            lstat = Path.lstat

            def report_link(path: Path, *args, **kwargs):
                if path == conflicting_export:
                    return SimpleNamespace(st_mode=stat.S_IFLNK, st_file_attributes=0)
                return lstat(path, *args, **kwargs)

            monkeypatch.setattr(Path, "lstat", report_link)

    before = _artifacts(output)
    other_reports = {
        name: content
        for name, content in _artifacts(report_path).items()
        if name != conflicting_export.name
    }
    new_config = PreprocessConfig.model_validate(
        {**config.model_dump(), "max_expanded_bytes": config.max_expanded_bytes + 1}
    )
    with pytest.raises(AcquisitionError, match=error):
        run_preprocessing(tmp_path, new_config)

    assert _artifacts(output) == before
    assert {
        name: content
        for name, content in _artifacts(report_path).items()
        if name != conflicting_export.name
    } == other_reports
    assert sentinel.read_bytes() == sentinel_bytes
