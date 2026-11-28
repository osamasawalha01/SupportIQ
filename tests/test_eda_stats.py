import json
from math import sqrt

import pytest

from supportiq.data.eda_stats import summarize

DEFAULTS = {
    "near_duplicate_threshold": 0.7,
    "shingle_words": 2,
    "minimum_similarity_words": 3,
    "iqr_multiplier": 1.5,
}


def _row(path: str, size: int = 10, **extra: object) -> dict:
    return {
        "path": path,
        "role": "primary_article",
        "category": "dns",
        "bytes": size,
        "characters": size - 1,
        "words": size // 2,
        "lines": size // 10,
        "estimated_tokens": (size + 3) // 4,
        "sha256": path,
        "blob_id": path,
        "article_id": path,
        "canonical_url": f"https://developers.cloudflare.com/dns/{path}/",
        "source_url": f"https://github.com/cloudflare/cloudflare-docs/{path}",
        "metadata": {
            "title": path,
            "description": "Synthetic article",
            "pcx_content_type": "troubleshooting",
        },
        **extra,
    }


def test_sizes_category_totals_and_iqr_outliers_exclude_partials() -> None:
    documents = [
        _row("e.mdx", 100, category="http"),
        _row("d.mdx", 30, category="http"),
        _row("c.mdx", 20),
        _row("b.mdx", 20),
        _row("a.mdx", 10),
        _row("partial.mdx", 10000, role="text_dependency", category=None),
    ]

    report = summarize(documents, {}, **DEFAULTS)

    assert report["statistics"]["bytes"] == {
        "n": 5,
        "min": 10,
        "max": 100,
        "mean": 36.0,
        "median": 20.0,
        "q1": 20.0,
        "q3": 30.0,
        "p95": pytest.approx(86.0),
        "std": pytest.approx(sqrt(1330)),
        "total": 180,
    }
    assert report["statistics"]["estimated_tokens"]["total"] == 46
    assert report["categories"] == [
        {
            "category": "dns",
            "articles": 3,
            "bytes": 50,
            "words": 25,
            "estimated_tokens": 13,
        },
        {
            "category": "http",
            "articles": 2,
            "bytes": 130,
            "words": 65,
            "estimated_tokens": 33,
        },
    ]
    assert report["outliers"]["bytes"] == {
        "n": 5,
        "q1": 20.0,
        "q3": 30.0,
        "iqr": 10.0,
        "lower": 5.0,
        "upper": 45.0,
        "documents": [{"path": "e.mdx", "value": 100}],
    }


def test_raw_duplicate_groups_only_use_nonblank_primary_hashes() -> None:
    documents = [
        _row("b.mdx", sha256="1" * 64),
        _row("a.mdx", sha256="1" * 64),
        _row("partial.mdx", role="text_dependency", sha256="2" * 64),
        _row("c.mdx", sha256="2" * 64),
        _row("d.mdx", sha256=" "),
        _row("e.mdx", sha256=" "),
        _row("f.mdx", sha256=None),
        _row("g.mdx", sha256=None),
    ]

    duplicates = summarize(documents, {}, **DEFAULTS)["duplicates"]

    assert duplicates["exact_group_count"] == 1
    assert duplicates["exact_groups"] == [
        {"sha256": "1" * 64, "paths": ["a.mdx", "b.mdx"]}
    ]


@pytest.mark.parametrize("threshold", [0.5, 0.7])
def test_word_shingle_jaccard_reports_matches_and_tied_highest_below_threshold(
    threshold: float,
) -> None:
    documents = [
        _row("c.mdx"),
        _row("b.mdx"),
        _row("a.mdx"),
        _row("short.mdx"),
        _row("partial.mdx", role="text_dependency"),
    ]
    words = {
        "a.mdx": ("check", "dns", "records"),
        "b.mdx": ("check", "dns", "records", "now"),
        "c.mdx": ("check", "dns", "records", "then"),
        "short.mdx": ("check", "dns"),
        "partial.mdx": ("check", "dns", "records"),
    }
    options = {**DEFAULTS, "near_duplicate_threshold": threshold}

    report = summarize(documents, words, **options)

    duplicates = report["duplicates"]
    highest = [
        {"left": "a.mdx", "right": "b.mdx", "similarity": 2 / 3},
        {"left": "a.mdx", "right": "c.mdx", "similarity": 2 / 3},
    ]
    expected_matches = (
        [*highest, {"left": "b.mdx", "right": "c.mdx", "similarity": 0.5}]
        if threshold == 0.5
        else []
    )
    assert duplicates["eligible_documents"] == 3
    assert duplicates["compared_pairs"] == 3
    assert duplicates["highest_similarity"] == 2 / 3
    assert duplicates["highest_pairs"] == highest
    assert duplicates["near_matches"] == expected_matches
    assert duplicates["near_match_count"] == len(expected_matches)
    assert json.dumps(report, allow_nan=False) == json.dumps(
        summarize(list(reversed(documents)), words, **options), allow_nan=False
    )


def test_missing_metadata_and_provenance_are_reported_by_path() -> None:
    documents = [
        _row("b.mdx", category=None, source_url=" \t", metadata=None),
        _row("partial.mdx", role="text_dependency", metadata=None),
        _row("a.mdx", metadata={"title": "Existing"}),
    ]

    report = summarize(documents, {}, **DEFAULTS)

    completeness = report["completeness"]
    assert completeness["primary_articles"] == 2
    assert completeness["missing_by_field"] == {
        "article_id": [],
        "category": ["b.mdx"],
        "canonical_url": [],
        "source_url": ["b.mdx"],
        "blob_id": [],
        "sha256": [],
        "metadata.title": ["b.mdx"],
        "metadata.description": ["a.mdx", "b.mdx"],
        "metadata.pcx_content_type": ["a.mdx", "b.mdx"],
    }
    assert [row["category"] for row in report["categories"]] == ["dns", "unassigned"]
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize(
    "documents", [[], [_row("partial.mdx", role="text_dependency")]]
)
def test_empty_primary_population_has_no_nan_or_synthetic_results(
    documents: list[dict],
) -> None:
    report = summarize(documents, {}, **DEFAULTS)

    assert report["statistics"]["bytes"] == {
        "n": 0,
        "min": None,
        "max": None,
        "mean": None,
        "median": None,
        "q1": None,
        "q3": None,
        "p95": None,
        "std": None,
        "total": 0,
    }
    assert report["categories"] == []
    assert report["outliers"]["bytes"]["documents"] == []
    assert report["duplicates"]["highest_similarity"] is None
    assert report["duplicates"]["highest_pairs"] == []
    assert report["completeness"]["primary_articles"] == 0
    json.dumps(report, allow_nan=False)


def test_singleton_statistics_are_finite_with_undefined_sample_std() -> None:
    report = summarize(
        [_row("one.mdx")], {"one.mdx": ("check", "dns", "records")}, **DEFAULTS
    )

    assert report["statistics"]["bytes"]["std"] is None
    assert report["outliers"]["bytes"]["iqr"] == 0
    assert report["outliers"]["bytes"]["documents"] == []
    assert report["duplicates"]["eligible_documents"] == 1
    assert report["duplicates"]["compared_pairs"] == 0
    assert report["duplicates"]["highest_similarity"] is None
    json.dumps(report, allow_nan=False)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("near_duplicate_threshold", 1.1),
        ("shingle_words", 0),
        ("minimum_similarity_words", -1),
        ("iqr_multiplier", float("inf")),
    ],
)
def test_invalid_settings_fail_before_calculating_statistics(
    field: str, value: int | float
) -> None:
    with pytest.raises(ValueError):
        summarize([], {}, **{**DEFAULTS, field: value})
