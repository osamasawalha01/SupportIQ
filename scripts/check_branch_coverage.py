"""Check SupportIQ's pure branch coverage gates from a coverage.py JSON report."""

import argparse
import ast
import json
from pathlib import Path, PurePosixPath

MINIMUM = 85
DATA = "src/supportiq/data"
ENROLLED_FILES = frozenset(
    f"{DATA}/{name}.py"
    for name in (
        "dashboard_receipts",
        "hybrid_retrieval",
        "hybrid_evaluation",
        "development_receipt",
        "retrieval_context",
        "retrieval_evaluation",
        "retrieval_variants",
        "generator_context_audit",
        "reranker",
        "reranker_candidates",
        "reranker_experiment",
        "reranker_tracking",
    )
) | {
    f"src/supportiq/{name}.py"
    for name in (
        "dashboard_auth",
        "dashboard_client",
        "dashboard_release",
        "diagnostic_dns",
        "diagnostic_ipc",
        "diagnostic_mcp_protocol",
        "diagnostic_policy",
        "diagnostic_supervisor",
        "diagnostic_tls",
        "diagnostic_transport",
        "diagnostic_worker",
        "generation",
        "evidence_contracts",
        "evidence_feedback",
        "evidence_service",
        "ollama_diagnostic",
        "ollama_generation",
        "ollama_support",
        "rag_evidence",
        "rag_workflow",
    )
}
# These modules mix deterministic helpers with live experiment orchestration.
# Keep the same function enrollment as the Stage 2 closeout.
ENROLLED_FUNCTIONS = {
    f"{DATA}/retrieval_selection.py": {
        "paired",
        "replay",
        "aggregate",
        "require_prefix",
    },
    f"{DATA}/retrieval_tracking.py": {"run_cards", "numeric_metrics"},
}

type Counts = tuple[int, int]


def _counts(summary: dict) -> Counts:
    covered = summary["covered_branches"]
    total = summary["num_branches"]
    if type(covered) is not int or type(total) is not int or not 0 <= covered <= total:
        raise ValueError("invalid covered or total branch count")
    return covered, total


def _sum_counts(counts) -> Counts:
    covered = total = 0
    for row_covered, row_total in counts:
        covered += row_covered
        total += row_total
    return covered, total


def _function_counts(source: Path, row: dict, names: set[str]) -> Counts:
    tree = ast.parse(source.read_text(encoding="utf-8"))
    selected = {
        node.name: (node.lineno, node.end_lineno)
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in names
    }
    if selected.keys() != names:
        raise ValueError(f"enrolled functions are missing from {source.name}")

    def count(arcs: list) -> int:
        return sum(
            any(first <= line <= last for first, last in selected.values())
            for line, _ in arcs
        )

    covered = count(row["executed_branches"])
    return covered, covered + count(row["missing_branches"])


def coverage_scopes(report: dict, root: Path) -> dict[str, Counts]:
    if report["meta"]["branch_coverage"] is not True:
        raise ValueError("expected a coverage.py report collected with branch coverage")
    rows = report["files"]
    files = {
        PurePosixPath(name.replace("\\", "/")).as_posix(): row
        for name, row in rows.items()
    }
    expected = {
        file.relative_to(root).as_posix()
        for file in (root / "src/supportiq").rglob("*.py")
    }
    if len(files) != len(rows) or files.keys() != expected:
        missing = ", ".join(sorted(expected - files.keys())) or "none"
        extra = ", ".join(sorted(files.keys() - expected)) or "none"
        raise ValueError(
            f"report must cover all SupportIQ source files (missing: {missing}, extra: {extra})"
        )

    counts = {name: _counts(row["summary"]) for name, row in files.items()}
    aggregate = _counts(report["totals"])
    if aggregate != _sum_counts(counts.values()):
        raise ValueError("aggregate branch counts differ from the source file totals")

    enrolled = _sum_counts(
        [counts[name] for name in ENROLLED_FILES]
        + [
            _function_counts(root / name, files[name], names)
            for name, names in ENROLLED_FUNCTIONS.items()
        ]
    )
    schemas = _sum_counts(
        value
        for name, value in counts.items()
        if name.startswith("src/supportiq/schemas/")
    )
    return {"aggregate": aggregate, "enrolled": enrolled, "schemas": schemas}


def check_report(report: dict, root: Path) -> bool:
    failed = []
    for name, (covered, total) in coverage_scopes(report, root).items():
        if not total:
            raise ValueError(f"{name} has no measured branch destinations")
        print(f"{name}: {covered}/{total} ({covered / total:.4%})")
        if 100 * covered < MINIMUM * total:
            failed.append(name)
    if failed:
        print(f"Pure branch coverage below {MINIMUM}%: {', '.join(failed)}")
    return not failed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    try:
        report = json.loads(args.report.read_bytes())
        root = Path(__file__).resolve().parents[1]
        return 0 if check_report(report, root) else 1
    except (OSError, KeyError, TypeError, ValueError) as error:
        parser.exit(1, f"Coverage check failed: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
