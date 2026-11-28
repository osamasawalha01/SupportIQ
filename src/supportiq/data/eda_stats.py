"""Describe primary article sizes, provenance completeness, and duplicate candidates."""

from itertools import combinations
from math import isfinite
from operator import itemgetter

import pandas as pd

_SIZE_FIELDS = ("bytes", "characters", "words", "lines", "estimated_tokens")
_ORIGIN_FIELDS = (
    "article_id",
    "category",
    "canonical_url",
    "source_url",
    "blob_id",
    "sha256",
)
_METADATA_FIELDS = ("title", "description", "pcx_content_type")


def _missing(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _describe(values: pd.Series) -> dict[str, int | float | None]:
    n = int(values.count())
    if not n:
        return dict(
            n=0,
            min=None,
            max=None,
            mean=None,
            median=None,
            q1=None,
            q3=None,
            p95=None,
            std=None,
            total=0,
        )
    quartiles = values.quantile([0.25, 0.5, 0.75, 0.95], interpolation="linear")
    return dict(
        n=n,
        min=int(values.min()),
        max=int(values.max()),
        mean=float(values.mean()),
        median=float(quartiles.loc[0.5]),
        q1=float(quartiles.loc[0.25]),
        q3=float(quartiles.loc[0.75]),
        p95=float(quartiles.loc[0.95]),
        std=float(values.std(ddof=1)) if n > 1 else None,
        total=int(values.sum()),
    )


def _category_totals(frame: pd.DataFrame) -> list[dict]:
    category = (
        frame["category"]
        .fillna("unassigned")
        .map(lambda value: "unassigned" if _missing(value) else value)
    )
    grouped = frame.groupby(category, sort=True, dropna=False).agg(
        articles=("path", "size"),
        bytes=("bytes", "sum"),
        words=("words", "sum"),
        estimated_tokens=("estimated_tokens", "sum"),
    )
    return grouped.rename_axis("category").reset_index().to_dict(orient="records")


def _outliers(
    frame: pd.DataFrame,
    field: str,
    stats: dict[str, int | float | None],
    multiplier: float,
) -> dict:
    q1, q3 = stats["q1"], stats["q3"]
    iqr = lower = upper = None
    documents = []
    if q1 is not None and q3 is not None:
        iqr = q3 - q1
        lower = q1 - multiplier * iqr
        upper = q3 + multiplier * iqr
        values = frame[field]
        flagged = frame.loc[(values < lower) | (values > upper), ["path", field]]
        documents = flagged.rename(columns={field: "value"}).to_dict(orient="records")
    return dict(
        n=stats["n"],
        q1=q1,
        q3=q3,
        iqr=iqr,
        lower=lower,
        upper=upper,
        documents=documents,
    )


def _duplicate_candidates(
    frame: pd.DataFrame,
    words_by_path: dict[str, tuple[str, ...]],
    *,
    threshold: float,
    shingle_words: int,
    minimum_words: int,
) -> dict:
    exact_groups = [
        {"sha256": checksum, "paths": paths.tolist()}
        for checksum, paths in frame.groupby("sha256", sort=True)["path"]
        if not _missing(checksum) and len(paths) > 1
    ]
    shingles_by_path = {}
    minimum_words = max(minimum_words, shingle_words)
    for path in frame["path"]:
        words = words_by_path.get(path, ())
        if len(words) >= minimum_words:
            shingles_by_path[path] = {
                words[start : start + shingle_words]
                for start in range(len(words) - shingle_words + 1)
            }

    compared_pairs = 0
    highest_similarity = None
    highest_pairs = []
    near_matches = []
    for left, right in combinations(shingles_by_path, 2):
        compared_pairs += 1
        left_shingles, right_shingles = shingles_by_path[left], shingles_by_path[right]
        similarity = len(left_shingles & right_shingles) / len(
            left_shingles | right_shingles
        )
        pair = {"left": left, "right": right, "similarity": similarity}
        if similarity >= threshold:
            near_matches.append(pair)
        if highest_similarity is None or similarity > highest_similarity:
            highest_similarity, highest_pairs = similarity, [pair]
        elif similarity == highest_similarity:
            highest_pairs.append(pair)

    near_matches.sort(
        key=lambda pair: (-pair["similarity"], pair["left"], pair["right"])
    )
    return dict(
        exact_groups=exact_groups,
        exact_group_count=len(exact_groups),
        eligible_documents=len(shingles_by_path),
        compared_pairs=compared_pairs,
        near_matches=near_matches,
        near_match_count=len(near_matches),
        highest_similarity=highest_similarity,
        highest_pairs=highest_pairs,
    )


def _completeness(documents: list[dict]) -> dict:
    missing_by_field = {field: [] for field in _ORIGIN_FIELDS}
    missing_by_field.update({f"metadata.{field}": [] for field in _METADATA_FIELDS})
    for document in documents:
        path = document["path"]
        metadata = document.get("metadata") or {}
        for field in _ORIGIN_FIELDS:
            if _missing(document.get(field)):
                missing_by_field[field].append(path)
        for field in _METADATA_FIELDS:
            if _missing(metadata.get(field)):
                missing_by_field[f"metadata.{field}"].append(path)
    return {"primary_articles": len(documents), "missing_by_field": missing_by_field}


def summarize(
    documents: list[dict],
    words_by_path: dict[str, tuple[str, ...]],
    *,
    near_duplicate_threshold: float,
    shingle_words: int,
    minimum_similarity_words: int,
    iqr_multiplier: float,
) -> dict:
    """Summarize primary articles without treating shared partials as articles."""
    if not 0 <= near_duplicate_threshold <= 1:
        raise ValueError("near-duplicate threshold must be between zero and one")
    if shingle_words < 1 or minimum_similarity_words < 0:
        raise ValueError(
            "shingle width must be positive and minimum word count nonnegative"
        )
    if not isfinite(iqr_multiplier) or iqr_multiplier < 0:
        raise ValueError("IQR multiplier must be finite and nonnegative")

    primary = sorted(
        (document for document in documents if document["role"] == "primary_article"),
        key=itemgetter("path"),
    )
    frame = pd.DataFrame.from_records(
        primary, columns=["path", "category", "sha256", *_SIZE_FIELDS]
    )
    statistics = {field: _describe(frame[field]) for field in _SIZE_FIELDS}
    return {
        "statistics": statistics,
        "categories": _category_totals(frame),
        "outliers": {
            field: _outliers(frame, field, statistics[field], iqr_multiplier)
            for field in _SIZE_FIELDS
        },
        "duplicates": _duplicate_candidates(
            frame,
            words_by_path,
            threshold=near_duplicate_threshold,
            shingle_words=shingle_words,
            minimum_words=minimum_similarity_words,
        ),
        "completeness": _completeness(primary),
    }
