import json
from pathlib import Path

from supportiq.data.preprocess_report import write_review

_COMMIT = "a" * 40
_DNS = "src/content/docs/dns/a.mdx"
_SSL = "src/content/docs/ssl/b.mdx"
_PARTIAL = "src/content/partials/dns/note.mdx"
_NESTED = "src/content/partials/dns/nested.mdx"
_REPORT_FILES = {
    "quality.md",
    "quality.json",
    "dependencies.json",
    "unresolved-content.json",
    "content-preservation.jsonl",
}


def _source(path: str) -> dict:
    return {"path": path, "commit": _COMMIT, "sha256": "b" * 64}


def _span(path: str, line: int) -> dict:
    return {"source": _source(path), "start_line": line, "end_line": line}


def _counts(size: int) -> dict:
    return {
        "bytes": size,
        "lines": 20,
        "headings": 2,
        "code_blocks": 1,
        "tables": 1,
        "warnings": 1,
        "links": 2,
        "list_items": 3,
    }


def _review(path: str, category: str, size: int) -> dict:
    return {
        "path": path,
        "category": category,
        "document_id": category,
        "before": _counts(size),
        "after": _counts(size - 50),
        "code_preserved": True,
        "markdown_preserved": True,
        "source_map_verified": True,
        "retained": True,
        "outlier": category == "dns",
        "transformations": {"strip_frontmatter": 1, "expand_partial": 1},
        "issues": 1,
    }


def _read_json(root: Path, name: str) -> dict:
    return json.loads((root / name).read_text(encoding="utf-8"))


def test_review_reconciles_quality_counts_and_pinned_dependency_paths(
    tmp_path: Path,
) -> None:
    documents = [_review(_SSL, "ssl_tls", 300), _review(_DNS, "dns", 1_600)]
    edges = [
        {
            "article_id": "ssl_tls",
            "location": _span(_SSL, 3),
            "target": _source(_PARTIAL),
            "depth": 1,
        },
        {
            "article_id": "dns",
            "location": _span(_PARTIAL, 2),
            "target": _source(_NESTED),
            "depth": 2,
        },
        {
            "article_id": "dns",
            "location": _span(_DNS, 4),
            "target": _source(_PARTIAL),
            "depth": 1,
        },
    ]
    issues = [
        {
            "article_id": "ssl_tls",
            "source": _span(_SSL, 8),
            "kind": "media",
            "reason": "External image reference.",
            "disposition": "review",
        },
        {
            "article_id": "dns",
            "source": _span(_NESTED, 6),
            "kind": "dynamic",
            "reason": "Fixture rationale to keep only in the structured review.",
            "disposition": "blocked",
        },
    ]
    duplicates = {
        "raw_exact_groups": [],
        "normalized_exact_groups": [],
        "near_matches": [],
    }
    parameters = {
        "snapshot_id": "fixture",
        "commit": _COMMIT,
        "license": "CC-BY-4.0",
        "eda_before": {"snapshot": {"primary_articles": 2, "primary_bytes": 1_900}},
        "duplicates": duplicates,
    }
    first = tmp_path / "first"
    second = tmp_path / "second"

    write_review(
        first,
        documents=documents,
        dependency_edges=edges,
        unresolved=issues,
        **parameters,
    )
    write_review(
        second,
        documents=documents[::-1],
        dependency_edges=edges[::-1],
        unresolved=issues[::-1],
        **parameters,
    )

    assert {path.name for path in first.iterdir()} == _REPORT_FILES
    for name in _REPORT_FILES:
        assert (first / name).read_bytes() == (second / name).read_bytes()

    quality = _read_json(first, "quality.json")
    assert quality["snapshot"] == {
        "id": "fixture",
        "commit": _COMMIT,
        "license": "CC-BY-4.0",
    }
    assert quality["articles"] == {
        "reviewed": 2,
        "retained": 2,
        "outliers": 1,
        "outliers_retained": 1,
        "recorded_issues": 2,
    }
    assert quality["counts"]["before"]["bytes"] == 1_900
    assert quality["counts"]["after"]["bytes"] == 1_800
    assert quality["counts"]["delta"]["bytes"] == -100
    assert quality["counts"]["delta"]["code_blocks"] == 0
    assert quality["evidence_checks"] == {
        "code_preserved": 2,
        "markdown_preserved": 2,
        "source_map_verified": 2,
    }
    assert quality["transformations"] == {"strip_frontmatter": 2, "expand_partial": 2}
    assert quality["duplicates"] == duplicates
    assert quality["eda_before"] == {"primary_articles": 2, "primary_bytes": 1_900}

    dependencies = _read_json(first, "dependencies.json")
    assert dependencies["summary"] == {
        "references": 3,
        "unique_targets": 2,
        "affected_articles": 2,
        "max_depth": 2,
        "shared_targets": [{"path": _PARTIAL, "article_ids": ["dns", "ssl_tls"]}],
    }
    assert dependencies["edges"] == [edges[2], edges[1], edges[0]]
    unresolved = _read_json(first, "unresolved-content.json")
    assert unresolved["issues"] == [issues[1], issues[0]]
    assert unresolved["summary"]["by_disposition"] == {"blocked": 1, "review": 1}

    ledger = [
        json.loads(line)
        for line in (first / "content-preservation.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    assert ledger == [{"schema_version": 1, **document} for document in documents[::-1]]
    review = (first / "quality.md").read_text(encoding="utf-8")
    assert "1 of 1 size outliers retained" in review
    assert "| UTF-8 bytes | 1,900 | 1,800 | -100 |" in review
    assert "frozen EDA baseline records 2 primary articles" in review
    assert "Resolve any support-critical omission" in review
    assert issues[1]["reason"] not in review


def test_review_can_report_no_partial_edges_or_unresolved_issues(
    tmp_path: Path,
) -> None:
    document = _review(_DNS, "dns", 300)
    document.update(issues=0, outlier=False, transformations={})
    write_review(
        tmp_path,
        snapshot_id="fixture",
        commit=_COMMIT,
        license="CC-BY-4.0",
        documents=[document],
        dependency_edges=[],
        unresolved=[],
        eda_before=None,
        duplicates={},
    )

    assert _read_json(tmp_path, "quality.json")["eda_before"] is None
    assert _read_json(tmp_path, "dependencies.json")["summary"]["references"] == 0
    assert _read_json(tmp_path, "unresolved-content.json")["issues"] == []
