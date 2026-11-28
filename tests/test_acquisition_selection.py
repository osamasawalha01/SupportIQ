from copy import deepcopy
from typing import Any

import pytest
from pydantic import ValidationError

from supportiq.data.selection import Selection, SourceBlob


@pytest.fixture
def selection_payload() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "snapshot_id": "cloudflare-pilot",
        "upstream_commit": "a" * 40,
        "articles": [
            {
                "path": "src/content/docs/dns/proxy-status/index.mdx",
                "blob_id": "b" * 40,
                "size": 1024,
                "canonical_url": "https://developers.cloudflare.com/dns/proxy-status/",
                "category": "dns",
                "rationale": "Explain when Cloudflare proxies web traffic.",
            }
        ],
        "dependencies": [
            {
                "path": "src/content/partials/dns/proxy-note.mdx",
                "blob_id": "c" * 40,
                "size": 128,
            }
        ],
        "license_files": [
            {"path": "LICENSE", "blob_id": "d" * 40, "size": 256},
            {"path": "LICENSE-CODE", "blob_id": "e" * 40, "size": 512},
        ],
    }


def test_selection_round_trips_with_optional_readme(
    selection_payload: dict[str, Any],
) -> None:
    selection_payload["license_files"].append(
        {"path": "README.md", "blob_id": "f" * 40, "size": 768}
    )
    selection = Selection.model_validate(selection_payload)
    assert Selection.model_validate_json(selection.model_dump_json()) == selection
    assert selection.articles[0].category == "dns"


def test_selection_accepts_a_leaf_article_and_omitted_dependencies(
    selection_payload: dict[str, Any],
) -> None:
    selection_payload["articles"][0]["path"] = "src/content/docs/dns/proxy-status.mdx"
    del selection_payload["dependencies"]
    selection = Selection.model_validate(selection_payload)
    assert selection.dependencies == ()


@pytest.mark.parametrize("size", [True, "10", 0, -1, 1024 * 1024 + 1])
def test_source_blob_rejects_invalid_byte_length(size: object) -> None:
    with pytest.raises(ValidationError, match="size"):
        SourceBlob(path="LICENSE", blob_id="e" * 40, size=size)


@pytest.mark.parametrize("path", ["../LICENSE", "src/content/CON.mdx"])
def test_source_blob_rejects_nonportable_path(path: str) -> None:
    with pytest.raises(ValidationError, match="portable repository-relative path"):
        SourceBlob(path=path, blob_id="e" * 40, size=1)


@pytest.mark.parametrize(
    "snapshot_id", ["../pilot", "Pilot", "-pilot", "a" * 33, "nul"]
)
def test_selection_rejects_unsafe_snapshot_id(
    selection_payload: dict[str, Any], snapshot_id: str
) -> None:
    selection_payload["snapshot_id"] = snapshot_id
    with pytest.raises(ValidationError, match="snapshot_id"):
        Selection.model_validate(selection_payload)


def test_selection_rejects_article_outside_docs(
    selection_payload: dict[str, Any],
) -> None:
    selection_payload["articles"][0]["path"] = "src/content/partials/dns/index.mdx"
    with pytest.raises(ValidationError, match="article path must be an MDX file"):
        Selection.model_validate(selection_payload)


def test_selection_rejects_wrong_canonical_route(
    selection_payload: dict[str, Any],
) -> None:
    selection_payload["articles"][0]["canonical_url"] = (
        "https://developers.cloudflare.com/dns/"
    )
    with pytest.raises(
        ValidationError, match="canonical URL path must be /dns/proxy-status/"
    ):
        Selection.model_validate(selection_payload)


def test_selection_rejects_dependency_outside_partials(
    selection_payload: dict[str, Any],
) -> None:
    selection_payload["dependencies"][0]["path"] = "src/content/docs/dns/proxy-note.mdx"
    with pytest.raises(ValidationError, match="dependency path must be an MDX file"):
        Selection.model_validate(selection_payload)


@pytest.mark.parametrize("other_path", ["NOTICE", "src/LICENSE-CODE"])
def test_selection_requires_the_root_license_files(
    selection_payload: dict[str, Any], other_path: str
) -> None:
    selection_payload["license_files"][1]["path"] = other_path
    with pytest.raises(ValidationError, match="license files must include LICENSE"):
        Selection.model_validate(selection_payload)


def test_selection_rejects_duplicate_canonical_routes(
    selection_payload: dict[str, Any],
) -> None:
    other_article = deepcopy(selection_payload["articles"][0])
    other_article["path"] = "src/content/docs/dns/proxy-status.mdx"
    other_article["blob_id"] = "c" * 40
    selection_payload["articles"].append(other_article)
    with pytest.raises(ValidationError, match="canonical URLs must be unique"):
        Selection.model_validate(selection_payload)


def test_selection_rejects_duplicate_article_blob_ids(
    selection_payload: dict[str, Any],
) -> None:
    other_article = deepcopy(selection_payload["articles"][0])
    other_article["path"] = "src/content/docs/dns/dns-issues.mdx"
    other_article["canonical_url"] = "https://developers.cloudflare.com/dns/dns-issues/"
    selection_payload["articles"].append(other_article)
    with pytest.raises(ValidationError, match="blob IDs must be unique"):
        Selection.model_validate(selection_payload)


def test_selection_rejects_colliding_destinations(
    selection_payload: dict[str, Any],
) -> None:
    other_partial = deepcopy(selection_payload["dependencies"][0])
    other_partial["path"] = "src/content/partials/dns/Proxy-Note.mdx"
    selection_payload["dependencies"].append(other_partial)
    with pytest.raises(ValidationError, match="(?i)collision|conflict"):
        Selection.model_validate(selection_payload)
