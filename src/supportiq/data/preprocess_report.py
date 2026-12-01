"""Write deterministic review artifacts for a prepared Cloudflare snapshot."""

import json
from collections import Counter, defaultdict
from collections.abc import Iterable
from pathlib import Path

_METRICS = {
    "bytes": "UTF-8 bytes",
    "lines": "Physical lines",
    "headings": "Headings",
    "code_blocks": "Markdown code blocks",
    "tables": "Tables",
    "warnings": "Warnings and callouts",
    "links": "Links",
    "list_items": "List items",
}
_CATEGORY_NAMES = {
    "dns": "DNS",
    "ssl_tls": "SSL/TLS",
    "http_origin": "HTTP and origin",
    "cdn_caching": "CDN and caching",
    "security_waf": "Security and WAF",
    "general_diagnostics": "General diagnostics",
}


def _write_json(path: Path, data: object) -> None:
    data_json = json.dumps(
        data, indent=2, ensure_ascii=False, sort_keys=True, allow_nan=False
    )
    path.write_text(data_json + "\n", encoding="utf-8", newline="\n")


def _span_key(span: dict) -> tuple[str, int, int]:
    return (span["source"]["path"], span["start_line"], span["end_line"])


def _dependency_summary(edges: list[dict]) -> dict:
    usage: dict[str, set[str]] = defaultdict(set)
    for edge in edges:
        usage[edge["target"]["path"]].add(edge["article_id"])
    return {
        "references": len(edges),
        "unique_targets": len(usage),
        "affected_articles": len({edge["article_id"] for edge in edges}),
        "max_depth": max((edge["depth"] for edge in edges), default=0),
        "shared_targets": [
            {"path": path, "article_ids": sorted(articles)}
            for path, articles in sorted(usage.items())
            if len(articles) > 1
        ],
    }


def _unresolved_summary(issues: list[dict]) -> dict:
    return {
        "total": len(issues),
        "affected_articles": len({issue["article_id"] for issue in issues}),
        "by_kind": dict(sorted(Counter(issue["kind"] for issue in issues).items())),
        "by_disposition": dict(
            sorted(Counter(issue["disposition"] for issue in issues).items())
        ),
        "by_evidence_impact": dict(
            sorted(
                Counter(
                    issue["evidence_impact"]
                    for issue in issues
                    if "evidence_impact" in issue
                ).items()
            )
        ),
    }


def _quality_summary(
    snapshot: dict,
    documents: list[dict],
    dependencies: dict,
    unresolved: dict,
    eda_before: dict | None,
    duplicates: dict,
) -> dict:
    transformations: Counter[str] = Counter()
    categories: dict[str, Counter[str]] = defaultdict(Counter)
    for document in documents:
        transformations.update(document["transformations"])
        category = categories[document["category"]]
        category.update(
            reviewed=1,
            retained=int(document["retained"]),
            before_bytes=document["before"]["bytes"],
            after_bytes=document["after"]["bytes"],
            recorded_issues=document["issues"],
        )

    totals = {
        phase: {
            metric: sum(document[phase][metric] for document in documents)
            for metric in _METRICS
        }
        for phase in ("before", "after")
    }
    totals["delta"] = {
        metric: totals["after"][metric] - totals["before"][metric]
        for metric in _METRICS
    }
    articles = {
        "reviewed": len(documents),
        "retained": sum(bool(document["retained"]) for document in documents),
        "outliers": sum(bool(document["outlier"]) for document in documents),
        "outliers_retained": sum(
            bool(document["outlier"] and document["retained"]) for document in documents
        ),
        "recorded_issues": sum(document["issues"] for document in documents),
    }
    checks = {
        name: sum(bool(document[name]) for document in documents)
        for name in ("code_preserved", "markdown_preserved", "source_map_verified")
    }
    if eda_before is not None:
        eda_snapshot = eda_before.get("snapshot", {})
        eda_before = {
            "primary_articles": eda_snapshot.get("primary_articles"),
            "primary_bytes": eda_snapshot.get("primary_bytes"),
        }
    return {
        "schema_version": 1,
        "snapshot": snapshot,
        "articles": articles,
        "counts": totals,
        "categories": {key: dict(value) for key, value in sorted(categories.items())},
        "transformations": dict(sorted(transformations.items())),
        "dependencies": dependencies,
        "unresolved": unresolved,
        "duplicates": duplicates,
        "eda_before": eda_before,
        "evidence_checks": checks,
        "missing_optional_metadata": dict(
            sorted(
                Counter(
                    field
                    for document in documents
                    for field in document.get("missing_optional_metadata", [])
                ).items()
            )
        ),
    }


def _table(columns: tuple[str, ...], rows: Iterable[Iterable[object]]) -> list[str]:
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    for row in rows:
        cells = [str(value).replace("|", r"\|").replace("\n", " ") for value in row]
        lines.append("| " + " | ".join(cells) + " |")
    if len(lines) == 2:
        lines.append("| " + " | ".join("—" for _ in columns) + " |")
    return [*lines, ""]


def _markdown(quality: dict, documents: list[dict]) -> str:
    snapshot = quality["snapshot"]
    articles = quality["articles"]
    counts = quality["counts"]
    checks = quality["evidence_checks"]
    dependencies = quality["dependencies"]
    unresolved = quality["unresolved"]
    eda = quality["eda_before"]
    reviewed = articles["reviewed"]
    lines = [
        "# Cloudflare expanded preprocessing quality review"
        if snapshot["id"] == "cloudflare-expanded"
        else "# Cloudflare pilot preprocessing quality review",
        "",
        f"Snapshot `{snapshot['id']}` uses Cloudflare commit `{snapshot['commit']}`. "
        f"The source documentation license is `{snapshot['license']}`. Prepared material carries Cloudflare and contributors attribution. "
        f"[Pinned license notice](https://github.com/cloudflare/cloudflare-docs/blob/{snapshot['commit']}/README.md#license-and-legal-notices)",
        "",
        f"The preservation ledger accounts for {reviewed} primary articles. "
        f"It records {articles['retained']} retained articles, {articles['outliers_retained']} of {articles['outliers']} size outliers retained, and {articles['recorded_issues']} recorded issues.",
        "These figures come from automated preprocessing checks and serve as the input for project review.",
        "",
        "## Before and after",
        "",
        "Before counts use original byte sizes and parse primary article bodies. After counts describe prepared Markdown, including the contribution of resolved partials. "
        "Normalization can remove authoring markup and add text from pinned partials. Structural counts help focus review. Per-article preservation checks verify protected content and provenance.",
        "",
        *_table(
            ("Measure", "Before", "After", "Change"),
            (
                (
                    label,
                    f"{counts['before'][key]:,}",
                    f"{counts['after'][key]:,}",
                    f"{counts['delta'][key]:+,}",
                )
                for key, label in _METRICS.items()
            ),
        ),
        *_table(
            (
                "Category",
                "Reviewed",
                "Retained",
                "Before bytes",
                "After bytes",
                "Issues",
            ),
            (
                (
                    _CATEGORY_NAMES.get(key, key),
                    category["reviewed"],
                    category["retained"],
                    f"{category['before_bytes']:,}",
                    f"{category['after_bytes']:,}",
                    category["recorded_issues"],
                )
                for key, category in quality["categories"].items()
            ),
        ),
    ]
    if eda and eda["primary_articles"] is not None and eda["primary_bytes"] is not None:
        lines.extend(
            [
                f"The frozen EDA baseline records {eda['primary_articles']} primary articles and {eda['primary_bytes']:,} raw bytes. "
                "EDA structural counts use lexical profiling. The preservation ledger uses the preprocessing checks.",
                "",
            ]
        )

    missing = quality["missing_optional_metadata"]
    lines.extend(
        [
            "Titles and citation metadata are required for every prepared article. The following optional fields remain absent where the source omits them.",
            "",
            *_table(
                ("Optional field", "Missing in prepared articles"),
                (
                    (field, missing.get(field, 0))
                    for field in ("description", "content_type")
                ),
            ),
        ]
    )
    lines.extend(
        [
            "## Preservation and transformations",
            "",
            *_table(
                ("Check", "Articles passing", "Articles reviewed"),
                (
                    ("Protected code preserved", checks["code_preserved"], reviewed),
                    (
                        "Markdown structure preserved",
                        checks["markdown_preserved"],
                        reviewed,
                    ),
                    ("Source map verified", checks["source_map_verified"], reviewed),
                ),
            ),
            "Conservative normalization preserves technical literals and Markdown structures. "
            "The ledger records transformations for each source so reviewers can inspect the relevant original lines and prepared output.",
            "",
            *_table(
                ("Transformation", "Emitted lines"), quality["transformations"].items()
            ),
            "### Size outliers",
            "",
            *_table(
                ("Primary source", "Before bytes", "After bytes", "Retained"),
                (
                    (
                        f"`{row['path']}`",
                        f"{row['before']['bytes']:,}",
                        f"{row['after']['bytes']:,}",
                        "Yes" if row["retained"] else "No",
                    )
                    for row in documents
                    if row["outlier"]
                ),
            ),
            "### Duplicate dispositions",
            "",
            "Raw and prepared duplicate checks retain their distinct provenance. Review candidate groups before merging any evidence. The structured quality file carries the measured duplicate results.",
            "",
            "## Dependencies and unresolved content",
            "",
            f"The dependency ledger records {dependencies['references']} references to {dependencies['unique_targets']} pinned partials "
            f"across {dependencies['affected_articles']} primary articles. Maximum reference depth is {dependencies['max_depth']}.",
            "",
            f"The unresolved-content ledger records {unresolved['total']} occurrences across {unresolved['affected_articles']} primary articles.",
            "",
            *_table(("Unresolved kind", "Occurrences"), unresolved["by_kind"].items()),
            *_table(
                ("Disposition", "Occurrences"), unresolved["by_disposition"].items()
            ),
            *_table(
                ("Evidence impact", "Occurrences"),
                unresolved["by_evidence_impact"].items(),
            ),
            "Review flagged content according to its recorded disposition. Resolve any support-critical omission before allowing its affected material into a later evidence release. Verify citation support against the original text and any contributing partials.",
            "",
            "## Review files",
            "",
            "- [Structured quality checks and duplicate results](quality.json)",
            "- [Per-article content preservation](content-preservation.jsonl)",
            "- [Pinned dependency edges and source locations](dependencies.json)",
            "- [Unresolved-content dispositions and locations](unresolved-content.json)",
            "",
        ]
    )
    return "\n".join(lines)


def write_review(
    output: Path,
    *,
    snapshot_id: str,
    commit: str,
    license: str,
    documents: list[dict],
    dependency_edges: list[dict],
    unresolved: list[dict],
    eda_before: dict | None,
    duplicates: dict,
) -> None:
    """Write document-level preservation, source edges, and review-only quality totals."""
    snapshot = {"id": snapshot_id, "commit": commit, "license": license}
    documents = sorted(documents, key=lambda row: row["path"])
    edges = sorted(
        dependency_edges,
        key=lambda edge: (
            edge["article_id"],
            edge["depth"],
            _span_key(edge["location"]),
            edge["target"]["path"],
        ),
    )
    issues = sorted(
        unresolved,
        key=lambda issue: (
            issue["article_id"],
            _span_key(issue["source"]),
            issue["kind"],
            issue["disposition"],
            issue["reason"],
        ),
    )
    dependencies = _dependency_summary(edges)
    unresolved_counts = _unresolved_summary(issues)
    quality = _quality_summary(
        snapshot, documents, dependencies, unresolved_counts, eda_before, duplicates
    )
    context = {"schema_version": 1, "snapshot": snapshot}
    output.mkdir(parents=True, exist_ok=True)
    _write_json(output / "quality.json", quality)
    _write_json(
        output / "dependencies.json",
        {**context, "summary": dependencies, "edges": edges},
    )
    _write_json(
        output / "unresolved-content.json",
        {**context, "summary": unresolved_counts, "issues": issues},
    )
    rows = (
        json.dumps(
            {"schema_version": 1, **document},
            ensure_ascii=False,
            sort_keys=True,
            allow_nan=False,
        )
        + "\n"
        for document in documents
    )
    (output / "content-preservation.jsonl").write_text(
        "".join(rows), encoding="utf-8", newline="\n"
    )
    (output / "quality.md").write_text(
        _markdown(quality, documents), encoding="utf-8", newline="\n"
    )
