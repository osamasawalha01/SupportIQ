import runpy
from pathlib import Path

import pytest

CHECKER = runpy.run_path(
    str(Path(__file__).resolve().parents[1] / "scripts/check_branch_coverage.py")
)
SCHEMA = "src/supportiq/schemas/fixture.py"
OTHER = "src/supportiq/other.py"


def file_row(covered, total, *, executed=(), missing=()):
    return {
        "summary": {"covered_branches": covered, "num_branches": total},
        "executed_branches": list(executed),
        "missing_branches": list(missing),
    }


def set_totals(report):
    report["totals"] = {
        key: sum(row["summary"][key] for row in report["files"].values())
        for key in ("covered_branches", "num_branches")
    }


@pytest.fixture
def report(tmp_path):
    files = {name: file_row(9, 10) for name in CHECKER["ENROLLED_FILES"]}
    files[SCHEMA] = file_row(85, 100)
    files[OTHER] = file_row(1000, 1000)
    for name in files:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("", encoding="utf-8")

    for name, functions in CHECKER["ENROLLED_FUNCTIONS"].items():
        lines = ["# outside enrolled functions"]
        arcs = []
        for function in sorted(functions):
            start = len(lines) + 1
            lines += [
                f"def {function}(value):",
                "    if value:",
                "        return 1",
                "    return 0",
                "",
            ]
            arcs.append([start + 1, start + 2])
        (tmp_path / name).write_text("\n".join(lines), encoding="utf-8")
        files[name] = file_row(
            len(arcs), len(arcs) + 1, executed=arcs, missing=[[1, -1]]
        )

    fixture = {"meta": {"branch_coverage": True}, "files": files}
    set_totals(fixture)
    return fixture


def test_pure_scopes_include_all_sources_and_keep_function_enrollment(
    report, tmp_path, capsys
):
    assert CHECKER["coverage_scopes"](report, tmp_path) == {
        "aggregate": (1379, 1428),
        "enrolled": (294, 326),
        "schemas": (85, 100),
    }
    assert CHECKER["check_report"](report, tmp_path)
    assert "schemas: 85/100 (85.0000%)" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("scope", "file", "covered", "total"),
    [
        ("aggregate", OTHER, 100, 1000),
        ("enrolled", sorted(CHECKER["ENROLLED_FILES"])[0], 0, 20),
        ("schemas", SCHEMA, 84, 100),
    ],
)
def test_each_gate_can_fail_independently(
    report, tmp_path, capsys, scope, file, covered, total
):
    report["files"][file] = file_row(covered, total)
    set_totals(report)
    assert not CHECKER["check_report"](report, tmp_path)
    assert f"Pure branch coverage below 85%: {scope}\n" in capsys.readouterr().out


def test_windows_report_paths_are_normalized(report, tmp_path):
    report["files"] = {
        name.replace("/", "\\"): row for name, row in report["files"].items()
    }
    assert CHECKER["coverage_scopes"](report, tmp_path)["enrolled"] == (294, 326)


def test_rejects_missing_package_file_even_when_not_enrolled(report, tmp_path):
    del report["files"][OTHER]
    set_totals(report)
    with pytest.raises(ValueError, match=r"missing: src/supportiq/other\.py"):
        CHECKER["coverage_scopes"](report, tmp_path)


def test_rejects_mismatched_total_and_statement_only_report(report, tmp_path):
    with pytest.raises(ValueError, match="source file totals"):
        CHECKER["coverage_scopes"](
            report | {"totals": file_row(100, 100)["summary"]}, tmp_path
        )
    with pytest.raises(ValueError, match="collected with branch coverage"):
        CHECKER["coverage_scopes"](
            report | {"meta": {"branch_coverage": False}}, tmp_path
        )


def test_rejects_empty_branch_scope(report, tmp_path):
    report["files"][SCHEMA] = file_row(0, 0)
    set_totals(report)
    with pytest.raises(ValueError, match="schemas has no measured branch destinations"):
        CHECKER["check_report"](report, tmp_path)


def test_rejects_missing_enrolled_function(report, tmp_path):
    name = next(iter(CHECKER["ENROLLED_FUNCTIONS"]))
    (tmp_path / name).write_text("def replacement():\n    return 0\n", encoding="utf-8")
    with pytest.raises(ValueError, match="enrolled functions are missing"):
        CHECKER["coverage_scopes"](report, tmp_path)
