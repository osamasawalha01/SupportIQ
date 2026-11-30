"""Render the offline corpus profile as Markdown and static PNG charts."""

from collections.abc import Iterable
from math import ceil, sqrt
from pathlib import Path

from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

_INK = "#172b38"
_TEAL = "#147d77"
_BLUE = "#336c99"
_CATEGORY_NAMES = {
    "dns": "DNS",
    "ssl_tls": "SSL/TLS",
    "http_origin": "HTTP and origin",
    "cdn_caching": "CDN and caching",
    "security_waf": "Security and WAF",
    "general_diagnostics": "General diagnostics",
    "components": "Component types",
}
_ENCODING_NAMES = {"lf": "LF", "crlf": "CRLF", "cr": "CR", "none": "No newline"}


def _label(key: str) -> str:
    return _CATEGORY_NAMES.get(key, key.replace("_", " ").capitalize())


def _number(value: int | float | None) -> str:
    if value is None:
        return "—"
    if isinstance(value, int):
        return f"{value:,}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def _cell(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _table(headers: tuple[str, ...], rows: Iterable[Iterable[object]]) -> list[str]:
    entries = ["| " + " | ".join(map(_cell, row)) + " |" for row in rows]
    return [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
        *(entries or ["| " + " | ".join("—" for _ in headers) + " |"]),
        "",
    ]


def _render(figure: Figure, path: Path) -> None:
    FigureCanvasAgg(figure).print_png(
        path,
        metadata={
            "Software": "SupportIQ Stage 1.3 EDA",
            "Source": "Cloudflare and contributors, https://github.com/cloudflare/cloudflare-docs",
            "Source license": "CC BY 4.0, https://creativecommons.org/licenses/by/4.0/",
        },
    )


def _style(axis: Axes, *, grid: str) -> None:
    axis.set_axisbelow(True)
    axis.grid(axis=grid, color="#dde6ec", linewidth=0.8)
    axis.spines[["top", "right", "left", "bottom"]].set_visible(False)
    axis.tick_params(axis="both", colors=_INK, length=0, pad=6)


def _empty(axis: Axes, message: str) -> None:
    axis.set_axis_off()
    axis.text(0.5, 0.5, message, ha="center", va="center", color=_INK)


def _category_chart(output: Path, categories: list[dict]) -> None:
    figure = Figure(figsize=(10, 4.2), dpi=140, layout="constrained")
    figure.suptitle("Pilot coverage by category", x=0.02, ha="left", color=_INK)
    articles, sizes = figure.subplots(1, 2, sharey=True)
    if not categories:
        for axis in (articles, sizes):
            _empty(axis, "No primary articles")
    else:
        rows = sorted(
            categories, key=lambda item: (-item["articles"], item["category"])
        )
        positions = range(len(rows))
        articles.set_yticks(list(positions), [_label(row["category"]) for row in rows])
        articles.invert_yaxis()
        articles.xaxis.set_major_locator(MaxNLocator(integer=True))
        for axis, values, label, color, fmt in (
            (
                articles,
                [row["articles"] for row in rows],
                "Primary articles",
                _TEAL,
                "%d",
            ),
            (
                sizes,
                [row["bytes"] / 1024 for row in rows],
                "Source size (KiB)",
                _BLUE,
                "%.1f",
            ),
        ):
            _style(axis, grid="x")
            axis.set_xlabel(label, color=_INK)
            axis.set_xlim(0, max(values) * 1.22 or 1)
            bars = axis.barh(list(positions), values, height=0.55, color=color)
            axis.bar_label(bars, padding=4, fmt=fmt, color=_INK)
    _render(figure, output / "category-volume.png")


def _size_chart(output: Path, documents: list[dict], statistics: dict) -> None:
    articles = [
        document for document in documents if document["role"] == "primary_article"
    ]
    figure = Figure(figsize=(10, 4.2), dpi=140, layout="constrained")
    figure.suptitle("Primary article size distributions", x=0.02, ha="left", color=_INK)
    raw, tokens = figure.subplots(1, 2)
    for axis, key, scale, label, color in (
        (raw, "bytes", 1024, "Source size (KiB)", _TEAL),
        (
            tokens,
            "estimated_tokens",
            1,
            "Estimated tokens (character heuristic)",
            _BLUE,
        ),
    ):
        if not articles:
            _empty(axis, "No primary articles")
            continue
        values = [article[key] / scale for article in articles]
        _style(axis, grid="y")
        axis.hist(
            values,
            bins=min(10, ceil(sqrt(len(values)))),
            color=color,
            edgecolor="white",
        )
        axis.margins(y=0.15)
        axis.set_xlabel(label, color=_INK)
        axis.set_ylabel("Articles", color=_INK)
        axis.yaxis.set_major_locator(MaxNLocator(integer=True))
        median = statistics[key]["median"]
        if median is not None:
            axis.axvline(median / scale, color=_INK, linestyle="--", label="Median")
            axis.legend(
                loc="upper right", facecolor="white", edgecolor="none", labelcolor=_INK
            )
    _render(figure, output / "document-sizes.png")


def _structure_chart(output: Path, structure: dict) -> None:
    rows = [(key, counts) for key, counts in structure.items() if counts["documents"]]
    rows.sort(key=lambda item: (-item[1]["documents"], item[0]))
    figure = Figure(
        figsize=(10, max(3.5, 0.36 * len(rows) + 1.4)), dpi=140, layout="constrained"
    )
    figure.suptitle(
        "MDX structure and technical content", x=0.02, ha="left", color=_INK
    )
    presence, occurrences = figure.subplots(1, 2, sharey=True)
    if not rows:
        for axis in (presence, occurrences):
            _empty(axis, "No observed structure")
    else:
        positions = list(range(len(rows)))
        presence.set_yticks(positions, [_label(key) for key, _ in rows])
        presence.invert_yaxis()
        for axis, key, label, color in (
            (presence, "documents", "Files containing the feature", _TEAL),
            (occurrences, "total", "Total occurrences", _BLUE),
        ):
            values = [counts[key] for _, counts in rows]
            _style(axis, grid="x")
            axis.set_xlabel(label, color=_INK)
            axis.set_xlim(0, max(values) * 1.24 or 1)
            axis.xaxis.set_major_locator(MaxNLocator(integer=True))
            bars = axis.barh(positions, values, height=0.55, color=color)
            axis.bar_label(bars, padding=4, fmt="%d", color=_INK)
    _render(figure, output / "mdx-structure.png")


def _ranked(counter: dict[str, int], limit: int = 12) -> list[tuple[str, int]]:
    return sorted(counter.items(), key=lambda item: (-item[1], item[0]))[:limit]


def _recommendations(summary: dict) -> list[str]:
    dependencies = summary["dependencies"]
    structure = summary["structure"]
    technical = summary["technical"]
    completeness = summary["completeness"]["missing_by_field"]
    duplicates = summary["duplicates"]
    estimates = summary["statistics"]["estimated_tokens"]
    encoding = summary["encoding"]
    categories = summary["categories"]
    unresolved = len(dependencies["unresolved_literal"])
    smallest = min((item["articles"] for item in categories), default=0)
    sparse = ", ".join(
        _label(row["category"]) for row in categories if row["articles"] == smallest
    )
    affected = ", ".join(
        f"{field} ({len(paths)})" for field, paths in completeness.items() if paths
    )
    observed = (
        ", ".join(
            f"{counts['total']:,} {_label(key).lower()}"
            for key, counts in structure.items()
            if counts["total"]
            and key
            in {
                "headings",
                "code_blocks",
                "tables",
                "callouts",
                "warnings",
                "tab_items",
                "list_items",
            }
        )
        or "the structural features inventoried above"
    )
    size_evidence = (
        f"The primary article median estimate is {_number(estimates['median'])} tokens "
        f"and p95 is {_number(estimates['p95'])}. "
        if estimates["n"]
        else ""
    )
    lines = [
        "## Prioritized preprocessing recommendations",
        "",
        "1. **Resolve inline evidence before publishing derived text.** "
        f"The snapshot records {dependencies['literal_references']} literal references, "
        f"used by {dependencies['articles_with_partials']} primary articles, with {unresolved} unresolved paths. "
        "Resolve approved text partials transitively and preserve their origin files and line ranges. "
        "Inspect generated, dynamic, and asset-related review items for evidence that needs a documented representation or exclusion.",
        "2. **Preserve semantic blocks and technical literals.** "
        f"Base extraction fixtures on {observed}. Verify heading order, intact fenced code, and table semantics against the source. "
        f"Check exact spelling against {len(technical['error_codes'])} distinct error-code strings "
        f"and {len(technical['commands'])} distinct command names in the inventory.",
        "3. **Validate metadata and carry source identity through parsing.** "
        f"Missing fields: {affected or 'none among the selected checks'}. "
        "Preserve the pinned source path, commit, digest, and canonical URL alongside extracted text. "
        "Record whether a field came from upstream or an explicit rule. "
        f"Check source-to-output line mapping when normalizing text. The primary sources contain {encoding['bom']} BOMs, "
        f"{encoding['replacement_characters']} replacement characters, and {encoding['control_characters']} control characters outside standard line and tab controls.",
        f"4. **Tune block packing on the size tail.** {size_evidence}"
        "Inspect the largest articles and any IQR flags before choosing chunk limits. "
        "Pack within headings, review oversized atomic blocks, and measure actual tokenizer lengths when a tokenizer is selected.",
        "5. **Review potential overlap before deduplicating.** "
        f"The profile found {duplicates['exact_group_count']} exact groups and "
        f"{duplicates['near_match_count']} near pairs at the configured text threshold. "
        "Retain distinct troubleshooting decisions and their provenance, even where pages use similar terminology.",
    ]
    if sparse:
        lines.append(
            "6. **Use the expanded corpus to test coverage.** "
            f"The smallest category count is {smallest} ({sparse}). "
            "Use the recorded coverage signals and approved expansion plan to guide selection and verify coverage with scenario-level evidence."
        )
    return [*lines, ""]


def _markdown(summary: dict) -> str:
    snapshot = summary["snapshot"]
    settings = summary["settings"]
    dependencies = summary["dependencies"]
    duplicates = summary["duplicates"]
    encoding = summary["encoding"]
    technical = summary["technical"]
    supporting = summary.get("partial_technical", {})
    nearest_pairs = duplicates["near_matches"] or duplicates["highest_pairs"]
    review_examples = dependencies["review_examples"]
    lines = [
        "# Cloudflare pilot exploratory data analysis"
        if snapshot["id"] == "cloudflare-pilot"
        else f"# {snapshot['id']} exploratory data analysis",
        "",
        f"Snapshot `{snapshot['id']}` at commit `{snapshot['commit']}`. Raw SHA-256 verification: **{'passed' if snapshot['raw_sha256_verified'] else 'unconfirmed'}**.",
        "This report and its figures summarize Cloudflare Developer Documentation by Cloudflare and contributors under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). "
        f"[Pinned source and notices](https://github.com/cloudflare/cloudflare-docs/blob/{snapshot['commit']}/README.md#license-and-legal-notices).",
        "",
        "## Snapshot reconciliation",
        "",
        *_table(
            ("Source role", "Files", "Bytes"),
            (
                (
                    "Primary articles",
                    snapshot["primary_articles"],
                    _number(snapshot["primary_bytes"]),
                ),
                (
                    "Supporting MDX partials",
                    snapshot["supporting_partials"],
                    _number(snapshot["partial_bytes"]),
                ),
                (
                    "License and attribution files",
                    snapshot["license_files"],
                    _number(snapshot["license_bytes"]),
                ),
                ("Total", snapshot["source_files"], _number(snapshot["source_bytes"])),
            ),
        ),
        "## Corpus coverage and size",
        "",
        "Article counts and length distributions describe primary sources. Byte counts use the original files. "
        "Character counts use decoded Unicode, including a BOM when present. Lines are physical source lines. "
        r"Words are Unicode `\w+` matches. Word counts and token estimates include MDX markup and metadata.",
        "",
        "![Article count and source size per acquisition category](category-volume.png)",
        "",
        *_table(
            ("Category", "Articles", "Bytes", "Words", "Estimated tokens"),
            (
                (
                    _label(row["category"]),
                    row["articles"],
                    _number(row["bytes"]),
                    _number(row["words"]),
                    _number(row["estimated_tokens"]),
                )
                for row in summary["categories"]
            ),
        ),
        "![Histograms of primary article sizes and token estimates](document-sizes.png)",
        "",
        *_table(
            (
                "Metric",
                "n",
                "Min",
                "Q1",
                "Median",
                "Mean",
                "Q3",
                "P95",
                "Max",
                "Std dev",
                "Total",
            ),
            (
                (
                    _label(key),
                    *(
                        _number(row[field])
                        for field in (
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
                        )
                    ),
                )
                for key, row in summary["statistics"].items()
            ),
        ),
        f"Estimated tokens round up at {settings['chars_per_token']} characters per token. Confirm actual token lengths once a tokenizer is selected. "
        f"Standard deviations are sample estimates. Quartile fences flag candidates for review using {settings['iqr_multiplier']}× the interquartile range.",
        "",
        "### Size outliers",
        "",
        *_table(
            ("Metric", "Lower fence", "Upper fence", "Article", "Value"),
            (
                (
                    _label(metric),
                    _number(row["lower"]),
                    _number(row["upper"]),
                    f"`{item['path']}`",
                    _number(item["value"]),
                )
                for metric, row in summary["outliers"].items()
                for item in row["documents"]
            ),
        ),
        "### Coverage signals",
        "",
        "These lexical signals identify places to inspect for technical evidence. Verify candidate support by reading the relevant source sections.",
        "",
        *_table(
            ("Signal", "Documents", "Nonzero category counts"),
            (
                (
                    _label(key),
                    signal["documents"],
                    ", ".join(
                        f"{_label(category)} ({count})"
                        for category, count in signal["by_category"].items()
                        if count
                    )
                    or "—",
                )
                for key, signal in summary["coverage_signals"].items()
            ),
        ),
        "## Metadata and encoding",
        "",
        *_table(
            ("Field", "Missing article count", "Affected paths"),
            (
                (
                    f"`{field}`",
                    len(paths),
                    ", ".join(f"`{path}`" for path in paths) or "—",
                )
                for field, paths in summary["completeness"]["missing_by_field"].items()
            ),
        ),
        *_table(
            ("Encoding or newline signal", "Count"),
            (
                *(
                    (_ENCODING_NAMES.get(label, label), count)
                    for label, count in encoding["line_endings"].items()
                ),
                ("Files with a UTF-8 BOM", encoding["bom"]),
                (
                    "Replacement character occurrences",
                    encoding["replacement_characters"],
                ),
                ("Control character occurrences", encoding["control_characters"]),
            ),
        ),
        "## MDX structure and technical literals",
        "",
        "The primary article inventory uses lexical matches on inert MDX. Features can overlap, such as a command inside a fenced code block. Inspect examples before using the counts to define parser behavior.",
        "Error codes can come from titles or the source body. Component totals sum distinct names per file, including imported names. Configuration examples count only recognized fenced language tags.",
        "",
        "![Observed MDX features by files containing them and total occurrences](mdx-structure.png)",
        "",
        *_table(
            ("Structure", "Files containing it", "Occurrences"),
            (
                (_label(key), row["documents"], row["total"])
                for key, row in summary["structure"].items()
            ),
        ),
        f"Configuration example matches: **{technical['configuration_examples']}**. The table shows up to 12 of the most frequent distinct strings in each group. Inspect individual occurrences before treating them as actionable instructions.",
        "",
        *_table(
            ("Signal", "Literal", "Occurrences"),
            (
                (label, f"`{literal}`", count)
                for label, counts in (
                    ("Error code", technical["error_codes"]),
                    ("Command", technical["commands"]),
                )
                for literal, count in _ranked(counts)
            ),
        ),
        "## Partial dependencies and review items",
        "",
        f"The static inventory records {dependencies['literal_references']} literal references to {dependencies['unique_referenced']} distinct partials. {dependencies['articles_with_partials']} primary articles use partials. Unresolved literal paths: {len(dependencies['unresolved_literal'])}.",
        "",
        *(
            _table(
                ("Unresolved literal path",),
                ((f"`{path}`",) for path in dependencies["unresolved_literal"]),
            )
            if dependencies["unresolved_literal"]
            else []
        ),
        *_table(
            ("Shared partial", "Primary articles"),
            (
                (f"`{row['path']}`", row["articles"])
                for row in dependencies["shared_partials"]
            ),
        ),
        "### Supporting MDX profile",
        "",
        "Each supporting file is counted once in the following profile, independent of how many files reference it.",
        "",
        (
            f"The supporting files include {len(supporting['error_codes'])} distinct error-code strings, "
            f"{len(supporting['commands'])} distinct command names, and "
            f"{supporting['configuration_examples']} configuration example matches."
            if supporting
            else ""
        ),
        "",
        *_table(
            ("Structure in partials", "Files containing it", "Occurrences"),
            (
                (_label(key), row["documents"], row["total"])
                for key, row in summary.get("partial_structure", {}).items()
                if row["total"]
            ),
        ),
        "### Manual review inventory",
        "",
        *_table(
            ("Review signal", "Occurrences", "Affected MDX files"),
            (
                (row["kind"], row["count"], row["files"])
                for row in dependencies["review_notes"]
            ),
        ),
        *(
            [
                "The table shows the first 40 locations. The full inventory is in [summary.json](summary.json) and [documents.jsonl](documents.jsonl).",
                "",
            ]
            if snapshot["id"] != "cloudflare-pilot" and len(review_examples) > 40
            else []
        ),
        *_table(
            ("Source", "Review example"),
            (
                (f"`{row['path']}`", row["note"])
                for row in (
                    review_examples
                    if snapshot["id"] == "cloudflare-pilot"
                    else review_examples[:40]
                )
            ),
        ),
        "## Duplicate and overlap screening",
        "",
        f"Raw SHA-256 exact groups: **{duplicates['exact_group_count']}**. Near-duplicate screening compared "
        f"{duplicates['compared_pairs']:,} pairs across {duplicates['eligible_documents']} eligible articles. "
        f"It used Jaccard similarity of {settings['shingle_words']}-word shingles over case-folded body prose, "
        f"with at least {settings['minimum_similarity_words']} words per article and a match threshold of "
        f"{settings['near_duplicate_threshold']:.2f}. Near candidates: **{duplicates['near_match_count']}**.",
        "",
        *_table(
            ("Exact group digest", "Article paths"),
            (
                (f"`{row['sha256']}`", ", ".join(f"`{path}`" for path in row["paths"]))
                for row in duplicates["exact_groups"]
            ),
        ),
        "Pairs at or above the threshold are shown for review."
        if duplicates["near_matches"]
        else "The closest available comparisons are shown for review.",
        "",
        *_table(
            ("Left article", "Right article", "Similarity"),
            (
                (f"`{row['left']}`", f"`{row['right']}`", f"{row['similarity']:.3f}")
                for row in nearest_pairs
            ),
        ),
        *_recommendations(summary),
    ]
    return "\n".join(lines)


def write_report(output: Path, summary: dict, documents: list[dict]) -> None:
    """Write a self-contained EDA report alongside its three chart images."""
    output.mkdir(parents=True, exist_ok=True)
    _category_chart(output, summary["categories"])
    _size_chart(output, documents, summary["statistics"])
    _structure_chart(output, summary["structure"])
    (output / "report.md").write_text(
        _markdown(summary), encoding="utf-8", newline="\n"
    )
