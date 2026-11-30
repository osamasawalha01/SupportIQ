from pathlib import Path

from PIL import Image

from supportiq.data.eda_report import _markdown, write_report


def _summary() -> dict:
    article = "src/content/docs/dns/fixture.mdx"
    second = "src/content/docs/ssl/fixture.mdx"
    partial = "src/content/partials/dns/note.mdx"
    return {
        "snapshot": {
            "id": "fixture",
            "commit": "a" * 40,
            "raw_sha256_verified": True,
            "source_files": 6,
            "primary_articles": 2,
            "supporting_partials": 1,
            "license_files": 3,
            "source_bytes": 3_456,
            "primary_bytes": 3_072,
            "partial_bytes": 128,
            "license_bytes": 256,
        },
        "settings": {
            "chars_per_token": 4,
            "near_duplicate_threshold": 0.8,
            "shingle_words": 3,
            "minimum_similarity_words": 30,
            "iqr_multiplier": 1.5,
        },
        "statistics": {
            key: dict(
                zip(
                    (
                        "n",
                        "min",
                        "q1",
                        "median",
                        "mean",
                        "q3",
                        "p95",
                        "max",
                        "std",
                        "total",
                    ),
                    values,
                    strict=True,
                )
            )
            for key, values in {
                "bytes": (2, 1024, 1280, 1536, 1536, 1792, 1996.8, 2048, 512, 3072),
                "estimated_tokens": (2, 200, 250, 300, 300, 350, 390, 400, 100, 600),
            }.items()
        },
        "categories": [
            {
                "category": "dns",
                "articles": 1,
                "bytes": 1024,
                "words": 100,
                "estimated_tokens": 200,
            },
            {
                "category": "ssl_tls",
                "articles": 1,
                "bytes": 2048,
                "words": 190,
                "estimated_tokens": 400,
            },
        ],
        "outliers": {},
        "coverage_signals": {
            "dns_records": {"documents": 1, "by_category": {"dns": 1}}
        },
        "completeness": {
            "primary_articles": 2,
            "missing_by_field": {"metadata.description": [article]},
        },
        "encoding": {
            "line_endings": {"LF": 1, "CRLF": 1},
            "bom": 1,
            "replacement_characters": 0,
            "control_characters": 0,
        },
        "structure": {
            "headings": {"documents": 2, "total": 4},
            "code_blocks": {"documents": 1, "total": 1},
        },
        "technical": {
            "error_codes": {"NXDOMAIN": 2},
            "commands": {"dig": 1},
            "configuration_examples": 1,
        },
        "partial_structure": {"headings": {"documents": 1, "total": 1}},
        "dependencies": {
            "literal_references": 2,
            "unique_referenced": 1,
            "articles_with_partials": 2,
            "shared_partials": [{"path": partial, "articles": 2}],
            "unresolved_literal": [],
            "review_notes": [{"kind": "generated content", "count": 1, "files": 1}],
            "review_examples": [{"path": partial, "note": "line 3: generated content"}],
        },
        "duplicates": {
            "exact_groups": [],
            "exact_group_count": 0,
            "eligible_documents": 2,
            "compared_pairs": 1,
            "near_matches": [],
            "near_match_count": 0,
            "highest_pairs": [{"left": article, "right": second, "similarity": 0.6}],
        },
    }


def test_expanded_report_labels_the_snapshot_and_bounds_manual_review_examples() -> (
    None
):
    summary = _summary()
    summary["snapshot"]["id"] = "cloudflare-expanded"
    summary["dependencies"]["review_examples"] = [
        {"path": "fixture.mdx", "note": f"line {index}: generated content"}
        for index in range(1, 42)
    ]
    report = _markdown(summary)
    assert report.startswith("# cloudflare-expanded exploratory data analysis")
    assert "first 40 locations" in report
    assert "line 40: generated content" in report
    assert "line 41: generated content" not in report


def test_report_links_reproducible_charts_and_prioritizes_observed_issues(
    tmp_path: Path,
) -> None:
    summary = _summary()
    documents = [
        {
            "role": "primary_article",
            "bytes": row["bytes"],
            "estimated_tokens": row["estimated_tokens"],
        }
        for row in summary["categories"]
    ]
    documents.append({"role": "text_dependency", "bytes": 128, "estimated_tokens": 32})
    output = tmp_path / "first"
    repeated = tmp_path / "second"

    write_report(output, summary, documents)
    write_report(repeated, summary, documents)

    report = (output / "report.md").read_text(encoding="utf-8")
    assert "| Total | 6 | 3,456 |" in report
    assert "| SSL/TLS | 1 | 2,048 |" in report
    assert "| `metadata.description` | 1 |" in report
    assert "| Error code | `NXDOMAIN` | 2 |" in report
    assert "0.600" in report
    assert "Unresolved literal paths: 0" in report
    assert "1. **Resolve inline evidence" in report
    assert "2. **Preserve semantic blocks" in report
    assert "300 tokens and p95 is 390" in report
    assert "<br>" not in report

    for filename in ("category-volume.png", "document-sizes.png", "mdx-structure.png"):
        chart = output / filename
        assert f"]({filename})" in report
        with Image.open(chart) as rendered:
            assert rendered.format == "PNG"
            assert rendered.width >= 1_000 and rendered.height >= 400
            assert rendered.info["Software"] == "SupportIQ Stage 1.3 EDA"
        assert chart.read_bytes() == (repeated / filename).read_bytes()
    assert (output / "report.md").read_bytes() == (repeated / "report.md").read_bytes()


def test_report_handles_empty_primary_samples_and_lists_unresolved_paths(
    tmp_path: Path,
) -> None:
    summary = _summary()
    summary["categories"] = []
    summary["structure"] = {}
    for row in summary["statistics"].values():
        row.update(
            n=0,
            min=None,
            q1=None,
            median=None,
            mean=None,
            q3=None,
            p95=None,
            max=None,
            std=None,
            total=0,
        )
    summary["dependencies"]["unresolved_literal"] = [
        "src/content/partials/dns/missing.mdx"
    ]

    write_report(tmp_path, summary, [])

    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "| Bytes | 0 | — |" in report
    assert "Unresolved literal paths: 1" in report
    assert "`src/content/partials/dns/missing.mdx`" in report
    assert (tmp_path / "document-sizes.png").is_file()
