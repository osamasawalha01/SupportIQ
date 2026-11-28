import json
from hashlib import sha1
from pathlib import Path

import pytest
from pydantic import ValidationError

from supportiq.data.acquire import acquire
from supportiq.data.acquisition_io import AcquisitionError
from supportiq.data.eda import EdaConfig, main, run_eda
from supportiq.data.selection import Selection

_ARTICLE = "src/content/docs/dns/example.mdx"
_SECOND = "src/content/docs/cache/example.mdx"
_PARTIAL = "src/content/partials/dns/shared.mdx"
_CONFIG = {
    "schema_version": 1,
    "selection": "data/manifests/eda-fixture.selection.json",
    "output_directory": "reports/eda/fixture",
    "chars_per_token": 4,
    "near_duplicate_threshold": 0.3,
    "shingle_words": 2,
    "minimum_similarity_words": 3,
    "iqr_multiplier": 1.5,
    "commands": ["dig", "curl"],
    "signals": {"dnssec": r"\bDNSSEC\b", "unseen": r"\bAXFR\b"},
}


@pytest.fixture
def acquired_fixture(tmp_path: Path) -> tuple[Path, EdaConfig]:
    include = b'\n<Render product="dns" file="shared" />\n'
    raw = {
        _ARTICLE: b"---\ntitle: DNS\n---\n# DNSSEC troubleshooting\n\nUse DNS queries."
        + include,
        _SECOND: b"---\ntitle: Cache\n---\n# Cache\n\nCheck headers." + include,
        _PARTIAL: b"Read shared notes with DNSSEC background.\n",
        "LICENSE": b"Fixture documentation license.\n",
        "LICENSE-CODE": b"Fixture code license.\n",
    }

    def descriptor(path: str) -> dict:
        data = raw[path]
        git_blob = sha1(f"blob {len(data)}\0".encode() + data, usedforsecurity=False)
        return {"path": path, "size": len(data), "blob_id": git_blob.hexdigest()}

    selection = Selection.model_validate(
        {
            "schema_version": 1,
            "snapshot_id": "eda-fixture",
            "upstream_commit": "a" * 40,
            "articles": [
                {
                    **descriptor(path),
                    "category": category,
                    "canonical_url": f"https://developers.cloudflare.com/{slug}/example/",
                    "rationale": "Synthetic EDA fixture.",
                }
                for path, slug, category in (
                    (_ARTICLE, "dns", "dns"),
                    (_SECOND, "cache", "cdn_caching"),
                )
            ],
            "dependencies": [descriptor(_PARTIAL)],
            "license_files": [descriptor("LICENSE"), descriptor("LICENSE-CODE")],
        }
    )
    snapshot = acquire(
        tmp_path,
        selection,
        read_blob=lambda _, path, size: raw[path],
        check_route=lambda url: None,
    )
    config = EdaConfig.model_validate(_CONFIG)
    (tmp_path / config.selection).write_text(
        selection.model_dump_json(), encoding="utf-8"
    )
    return snapshot, config


def test_eda_is_repeatable_and_keeps_primary_and_shared_partial_counts_separate(
    tmp_path: Path, acquired_fixture: tuple[Path, EdaConfig]
) -> None:
    snapshot, config = acquired_fixture
    originals = {
        path: path.read_bytes() for path in snapshot.rglob("*") if path.is_file()
    }

    output = run_eda(tmp_path, config)
    first_run = {path.name: path.read_bytes() for path in output.iterdir()}
    assert {"documents.jsonl", "summary.json", "report.md"} <= first_run.keys()
    assert sum(name.endswith(".png") for name in first_run) == 3
    summary = json.loads(first_run["summary.json"])
    rows = [json.loads(line) for line in first_run["documents.jsonl"].splitlines()]
    assert len(rows) == 3
    assert summary["snapshot"]["primary_articles"] == 2
    assert summary["snapshot"]["supporting_partials"] == 1
    assert summary["snapshot"]["license_files"] == 2
    assert summary["dependencies"]["shared_partials"] == [
        {"path": _PARTIAL, "articles": sorted([_ARTICLE, _SECOND])}
    ]
    assert summary["dependencies"]["unresolved_literal"] == []
    assert summary["coverage_signals"]["dnssec"]["documents"] == 1
    assert summary["coverage_signals"]["unseen"]["documents"] == 0
    assert not any(
        str(tmp_path) in line
        for line in first_run["summary.json"].decode().splitlines()
    )

    assert run_eda(tmp_path, config) == output
    assert {path.name: path.read_bytes() for path in output.iterdir()} == first_run
    assert {path: path.read_bytes() for path in originals} == originals


@pytest.mark.parametrize(
    "override, message",
    [
        (
            {"output_directory": "data/raw/example"},
            "EDA outputs must be under reports/eda/",
        ),
        ({"shingle_words": 4}, "minimum similarity words must fit"),
        ({"signals": {"broken": "("}}, "invalid coverage signal broken"),
    ],
)
def test_config_rejects_unsafe_or_inconsistent_settings(
    override: dict, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        EdaConfig.model_validate({**_CONFIG, **override})


def test_cli_handles_valid_settings_and_acquisition_integrity_failure(
    tmp_path: Path,
    acquired_fixture: tuple[Path, EdaConfig],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    snapshot, config = acquired_fixture
    monkeypatch.chdir(tmp_path)
    config_path = tmp_path / "eda.json"
    config_path.write_text(config.model_dump_json(), encoding="utf-8")
    assert main(["--config", str(config_path)]) == 0
    assert "EDA artifacts written" in capsys.readouterr().out
    summary = (tmp_path / config.output_directory / "summary.json").read_bytes()

    original = (snapshot / _PARTIAL).read_bytes()
    (snapshot / _PARTIAL).write_bytes(original[:-1] + b"!")
    assert main(["--config", str(config_path)]) == 1
    assert "Git blob ID mismatch" in capsys.readouterr().err
    assert (tmp_path / config.output_directory / "summary.json").read_bytes() == summary
    with pytest.raises(AcquisitionError, match="Git blob ID mismatch"):
        run_eda(tmp_path, config)


def test_eda_detects_a_raw_change_before_replacing_existing_artifacts(
    tmp_path: Path,
    acquired_fixture: tuple[Path, EdaConfig],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    snapshot, config = acquired_fixture
    output = run_eda(tmp_path, config)
    original = (output / "summary.json").read_bytes()

    def mutate_source(*args: object) -> None:
        partial = snapshot / _PARTIAL
        partial.write_bytes(partial.read_bytes()[:-1] + b"!")

    monkeypatch.setattr("supportiq.data.eda.write_report", mutate_source)
    with pytest.raises(AcquisitionError, match="Git blob ID mismatch"):
        run_eda(tmp_path, config)
    assert (output / "summary.json").read_bytes() == original
    assert not list(output.glob(".eda-*"))


def test_eda_preflights_conflicting_export_before_replacing_other_files(
    tmp_path: Path, acquired_fixture: tuple[Path, EdaConfig]
) -> None:
    _, config = acquired_fixture
    output = tmp_path / config.output_directory
    (output / "summary.json").mkdir(parents=True)
    report = output / "report.md"
    report.write_bytes(b"Previous report.\n")

    with pytest.raises(AcquisitionError, match="EDA export is not a regular file"):
        run_eda(tmp_path, config)
    assert report.read_bytes() == b"Previous report.\n"
    assert not (output / "documents.jsonl").exists()
