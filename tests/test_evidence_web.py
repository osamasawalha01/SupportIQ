from pathlib import Path
from unittest.mock import Mock

from fastapi.testclient import TestClient

from supportiq.evidence_api import create_app
from supportiq.persistence import InvalidCapability


def unavailable():
    raise RuntimeError("test fixture without a retrieval worker")


def test_serves_explicit_frontend_routes_and_confines_assets(tmp_path: Path):
    build = tmp_path / "dist"
    assets = build / "assets"
    assets.mkdir(parents=True)
    (build / "index.html").write_text("<main>Evidence</main>", encoding="utf-8")
    (assets / "app.js").write_text("// bundled asset", encoding="utf-8")
    (build / "private.txt").write_text("private", encoding="utf-8")
    with TestClient(
        create_app(unavailable, frontend_directory=build), base_url="http://localhost"
    ) as client:
        for path in ("/", "/ar", "/en/dashboard/retrieval-quality"):
            page = client.get(path)
            assert page.text == "<main>Evidence</main>"
            policy = page.headers["content-security-policy"]
            assert "default-src 'none'" in policy and "frame-ancestors 'none'" in policy
            assert "unsafe-inline" not in policy
        assert client.get("/assets/app.js").text == "// bundled asset"
        for path in (
            "/assets/%2e%2e/private.txt",
            "/assets/..%2fprivate.txt",
            "/v1/not-a-route",
            "/ar/unknown",
        ):
            response = client.get(path)
            assert response.status_code == 404 and response.json() == {
                "detail": "Not Found"
            }
        assert client.get("/health/live").json()["status"] == "live"
        assert "/ar" not in client.get("/openapi.json").json()["paths"]


def test_browser_checks_leave_api_authority_with_the_existing_handlers(
    tmp_path: Path, caplog
):
    (tmp_path / "index.html").touch()
    (tmp_path / "assets").mkdir()
    repository = Mock()
    repository.submit_capability_feedback.side_effect = InvalidCapability
    query = "synthetic private query marker"
    capability = "a" * 43
    caplog.set_level("INFO", logger="supportiq.evidence")
    app = create_app(
        unavailable, frontend_directory=tmp_path, feedback_repository=repository
    )
    with TestClient(app, base_url="http://localhost:8000") as client:
        for headers in (
            {"Origin": "http://localhost:9000", "Sec-Fetch-Site": "same-site"},
            {"Origin": "null"},
            {"Sec-Fetch-Site": "cross-site"},
        ):
            assert (
                client.post(
                    "/v1/evidence/search", json={"query": query}, headers=headers
                ).status_code
                == 403
            )
            denied = client.post(
                "/v1/feedback",
                json={"capability": capability, "code": "useful"},
                headers=headers,
            )
            assert denied.status_code == 403
            assert capability not in denied.text
        repository.submit_capability_feedback.assert_not_called()
        for headers in (
            {},
            {"Origin": "http://localhost:8000", "Sec-Fetch-Site": "same-origin"},
        ):
            search = client.post(
                "/v1/evidence/search", json={"query": query}, headers=headers
            )
            assert search.json()["code"] == "not_ready"
            assert query not in search.text
            feedback = client.post(
                "/v1/feedback",
                json={"capability": "forged", "code": "useful"},
                headers=headers,
            )
            assert feedback.json()["code"] == "invalid_request"
            forged = client.post(
                "/v1/feedback",
                json={"capability": capability, "code": "useful"},
                headers=headers,
            )
            assert forged.status_code == 403
            assert forged.json()["code"] == "invalid_feedback_capability"
            assert capability not in forged.text
        assert repository.submit_capability_feedback.call_count == 2
        assert client.get("/", headers={"Host": "example.com"}).status_code == 400
    assert "request_rejected" in caplog.text
    assert query not in caplog.text
    assert capability not in caplog.text
    with TestClient(create_app(unavailable), base_url="http://localhost") as client:
        assert client.get("/").status_code == 404
