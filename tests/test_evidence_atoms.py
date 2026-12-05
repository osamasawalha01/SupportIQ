import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

from supportiq.rag_evidence import EvidenceViolation
from supportiq.schemas.corpus import SourceFile, SourceSpan


@pytest.fixture
def pilot():
    return runpy.run_path(str(Path("scripts/evidence_atoms.py").resolve()))


def test_blocks_preserve_steps_and_pinned_source_ranges(pilot):
    md = "Check the scope first.\n\n1. Run `probe --status`.\n2. Record the output.\n"
    source = SourceFile(path="docs/setup.mdx", commit="a" * 40, sha256="b" * 64)
    span = SourceSpan(source=source, start_line=4, end_line=7)
    ranges = SimpleNamespace(start=60, end=60 + len(md))
    chunk = SimpleNamespace(
        chunk_id="chunk-1",
        text=md,
        prepared_range=ranges,
        source_map=(SimpleNamespace(prepared_range=ranges, source=span),),
    )
    excerpts = pilot["catalog"]({"e1": chunk})
    steps = next(value for value in excerpts.values() if "1. Run" in value.text)
    assert "2. Record the output." in steps.text
    assert steps.source_spans == (span,)
    assert md[steps.start - 60 : steps.end - 60] == steps.text


def test_keeps_complements_together_and_rejects_unknown_spans(pilot):
    adapter = pilot["SELECT"]
    spans = {"e1-s1": object(), "e2-s2": object()}
    outcome = {
        "outcome": "selected",
        "atoms": [{"role": "condition", "spans": list(spans)}],
    }
    assert pilot["resolve"](adapter.validate_python(outcome), spans) == (
        ("condition", tuple(spans.values())),
    )
    with pytest.raises(EvidenceViolation, match="unissued"):
        pilot["resolve"](adapter.validate_python(outcome), {"e1-s1": spans["e1-s1"]})


@pytest.mark.parametrize(
    ("id_", "text", "error"),
    [
        ("other", "Run `probe --status` for 524.", "source inventory"),
        ("a", "Run `probe --help` for 524.", "protected literal"),
        ("a", "Visit https://example.test then run `probe --status` for 524.", "link"),
    ],
)
def test_localization_keeps_atom_identity_and_literals(pilot, id_, text, error):
    reviewed = [
        {
            "id": "a",
            "role": "procedure",
            "text": "Run `probe --status` for 524.",
            "sources": ["s"],
        }
    ]
    localized = pilot["LOCALIZE"].validate_python(
        {"atoms": [{"atom_id": id_, "text": text}]}
    )
    with pytest.raises(EvidenceViolation, match=error):
        pilot["render"](reviewed, "ar_jo", localized)


def test_renderer_preserves_order_and_citations(pilot):
    reviewed = [
        {"id": "a", "role": "fact", "text": "The response is 524.", "sources": ["s1"]},
        {
            "id": "b",
            "role": "condition",
            "text": "The deadline is 125 seconds.",
            "sources": ["s2"],
        },
    ]
    localized = pilot["LOCALIZE"].validate_python(
        {
            "atoms": [
                {"atom_id": "b", "text": "المهلة 125 ثانية."},
                {"atom_id": "a", "text": "الاستجابة هي 524."},
            ]
        }
    )
    rendered = pilot["render"](reviewed, "msa", localized)
    assert [(item["id"], item["sources"]) for item in rendered] == [
        ("a", ["s1"]),
        ("b", ["s2"]),
    ]
    assert rendered[0]["text"] == "الاستجابة هي 524."
