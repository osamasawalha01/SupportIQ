"""Evaluate the explicitly reviewed labels and summarize the complete pilot."""

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Literal

from pydantic import Field, StrictBool

from supportiq.schemas._common import (
    Contract,
    GitCommit,
    NonBlankText,
    RecordId,
    VersionedRecord,
)

from .acquisition_io import AcquisitionError
from .enrichment_models import DocumentType, EnrichedDocument
from .enrichment_rules import Taxonomy


class ArticleReference(Contract):
    document_type: DocumentType
    labels: dict[RecordId, StrictBool] = Field(min_length=1)
    note: NonBlankText


class ReferenceReview(VersionedRecord):
    snapshot_id: NonBlankText
    upstream_commit: GitCommit
    articles: dict[NonBlankText, ArticleReference] = Field(min_length=1)
    scope: Literal["complete", "sample"] = "complete"


def _scores(count: Counter) -> dict:
    tp, fp, fn, tn = (count[label] for label in ("tp", "fp", "fn", "tn"))
    return {
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": tn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
    }


def report_metrics(
    articles: list[EnrichedDocument], taxonomy: Taxonomy, review: ReferenceReview | None
) -> dict:
    references = review.articles if review is not None else {}
    identities = {row.document.source.path for row in articles}
    if review is not None and (
        not references.keys() <= identities
        or (review.scope == "complete" and references.keys() != identities)
    ):
        raise AcquisitionError(
            "reference review must cover each prepared article exactly once unless a sample is declared"
        )
    vocabulary = {term.label: term.kind for term in taxonomy.terms}
    by_kind = defaultdict(Counter)
    types = Counter()
    fields = Counter()
    type_correct = 0
    rows = []
    for article in articles:
        doc = article.document
        path = doc.source.path
        tags = {tag.label: tag.evidence.text for tag in article.tags}
        kind = article.classification.document_type
        types[kind or "unclassified"] += 1
        missing = [
            field
            for field in ("description", "content_type")
            if getattr(doc, field) is None
        ]
        if kind is None:
            missing.append("document_type")
        fields.update(missing)
        deviations = []
        reference = references.get(path)
        if reference is not None:
            if kind == reference.document_type:
                type_correct += 1
            else:
                deviations.append(
                    f"Document type expected {reference.document_type}; found {kind or 'unclassified'}."
                )
            for label, expected in sorted(reference.labels.items()):
                if label not in vocabulary:
                    raise AcquisitionError(f"reference label not in taxonomy: {label}")
                predicted = label in tags
                result = (
                    ("tp" if predicted else "fn")
                    if expected
                    else ("fp" if predicted else "tn")
                )
                by_kind[vocabulary[label]][result] += 1
                if result in {"fp", "fn"}:
                    deviations.append(
                        f"{label}: {'unexpected tag' if predicted else 'expected tag missing'}"
                    )
        rows.append(
            {
                "document_id": doc.document_id,
                "path": path,
                "category": doc.category,
                "document_type": kind,
                "type_basis": article.classification.basis,
                "secondary_categories": [
                    link.category for link in article.secondary_categories
                ],
                "missing": missing,
                "requires_additional_evidence": doc.requires_additional_evidence,
                "tags": tags,
                "review": reference.note if reference else None,
                "deviations": deviations,
            }
        )
    return {
        "schema_version": 1,
        "taxonomy_version": taxonomy.version,
        "documents": len(articles),
        "document_types": dict(types),
        "missing_metadata": dict(fields),
        "articles_with_evidence_restrictions": sum(
            row["requires_additional_evidence"] for row in rows
        ),
        "document_type_evaluation": {
            "reviewed": len(references),
            "correct": type_correct,
            "accuracy": type_correct / len(references) if references else None,
        },
        "tag_evaluation": {
            "scope": "Only explicitly judged label/article pairs are scored.",
            "overall": _scores(sum(by_kind.values(), Counter())),
            "by_kind": {
                kind: _scores(counts) for kind, counts in sorted(by_kind.items())
            },
        },
        "articles": sorted(rows, key=lambda row: row["path"]),
    }


def _score(value: float | None) -> str:
    return f"{value:.1%}" if value is not None else "—"


def _cell(value: str) -> str:
    return value.replace("|", r"\|").replace("\n", " ")


def write_report(directory: Path, quality: dict, snapshot_id: str, commit: str) -> None:
    data = json.dumps(
        quality, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2
    )
    (directory / "quality.json").write_bytes((data + "\n").encode("utf-8"))
    typed = quality["document_type_evaluation"]
    metrics = quality["tag_evaluation"]
    lines = [
        "# Expanded metadata quality review"
        if snapshot_id == "cloudflare-expanded"
        else "# Pilot metadata quality review",
        "",
        f"The offline build enriched {quality['documents']} primary articles in `{snapshot_id}` at `{commit}`.",
        f"Document type agreed with review for {typed['correct']} of {typed['reviewed']} reviewed articles.",
        f"{quality['articles_with_evidence_restrictions']} articles require complementary answer evidence.",
        "",
        "## Reviewed labels",
        "",
        "Scores cover explicitly judged label and article pairs. Unjudged predictions are outside the denominator. "
        + (
            f"The sample covers {typed['reviewed']} of {quality['documents']} articles. "
            "Extraction accuracy for the rest remains unmeasured."
            if typed["reviewed"] < quality["documents"]
            else "The review is a pilot spot check on the same corpus used to develop the rules."
        ),
        "",
        "| Scope | TP | FP | FN | TN | Precision | Recall |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for kind, row in [
        ("All judged pairs", metrics["overall"]),
        *metrics["by_kind"].items(),
    ]:
        counts = [
            row[key]
            for key in (
                "true_positive",
                "false_positive",
                "false_negative",
                "true_negative",
            )
        ]
        lines.append(
            "| "
            + " | ".join(
                map(
                    str,
                    (kind, *counts, _score(row["precision"]), _score(row["recall"])),
                )
            )
            + " |"
        )
    missing = ", ".join(
        f"{key} ({count})" for key, count in sorted(quality["missing_metadata"].items())
    )
    lines.extend(
        [
            "",
            f"Missing metadata fields among articles: {missing or 'none'}.",
            "",
            "## Article review",
            "",
            "| Article source | Type | Secondary categories | Review and scoped discrepancies |",
            "| --- | --- | --- | --- |",
        ]
    )
    for row in quality["articles"]:
        summary = " ".join(
            [row["review"] or "Awaiting reference review.", *row["deviations"]]
        )
        lines.append(
            "| "
            + " | ".join(
                map(
                    _cell,
                    (
                        "`" + row["path"].removeprefix("src/content/docs/") + "`",
                        row["document_type"] or "unclassified",
                        ", ".join(row["secondary_categories"]) or "—",
                        summary,
                    ),
                )
            )
            + " |"
        )
    lines.extend(
        [
            "",
            "## Limitations",
            "",
            "A tag records an observed mention. It can appear in a warning, exception, or comparison rather than as the topic of an article. "
            "Secondary categories require a qualifying heading. This can miss cross-topic guidance in body paragraphs. "
            "The diagnostic command rules recognize invocations in labeled shell fences and explicit inline code. They can miss prose, untyped fences, and multiline continuations. "
            "The vocabulary targets the English source material. New aliases and identifiers require review.",
            "",
            "Cloudflare and contributors retain attribution for the source documentation under CC BY 4.0. "
            "This report records metadata derived from the pinned articles. "
            f"[Pinned license notice](https://github.com/cloudflare/cloudflare-docs/blob/{commit}/README.md#license-and-legal-notices)",
            "",
        ]
    )
    (directory / "report.md").write_bytes("\n".join(lines).encode("utf-8"))
