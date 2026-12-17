"""Optional loopback hosting for the evidence workspace."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.staticfiles import StaticFiles

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; "
    "connect-src 'self'; img-src 'self'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'; object-src 'none'"
)
PAGES = (
    "",
    "/dashboard",
    "/dashboard/conversations",
    "/dashboard/settings",
    "/dashboard/retrieval-quality",
    "/dashboard/knowledge-review",
    "/dashboard/corpus-and-experiments",
)


def mount_evidence_web(app: FastAPI, directory: Path) -> None:
    root = directory.resolve(strict=True)
    index = (root / "index.html").resolve(strict=True)
    assets = (root / "assets").resolve(strict=True)
    if index.parent != root or assets.parent != root or not index.is_file():
        raise ValueError("invalid frontend build directory")

    @app.middleware("http")
    async def browser_boundary(request: Request, call_next):
        origins = request.headers.getlist("origin")
        sites = request.headers.getlist("sec-fetch-site")
        origin = f"{request.url.scheme}://{request.url.netloc}"
        if (
            request.method == "POST"
            and request.url.path
            in {"/v1/evidence/search", "/v1/feedback", "/v1/conversation/events"}
            and (
                (origins or sites)
                and (origins != [origin] or sites not in ([], ["same-origin"]))
            )
        ):
            response = JSONResponse(
                {"detail": "browser request forbidden"}, status_code=403
            )
        else:
            response = await call_next(request)
        response.headers["Content-Security-Policy"] = CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    async def frontend_page():
        return FileResponse(index, media_type="text/html")

    app.add_api_route("/", frontend_page, include_in_schema=False)
    for locale in ("en", "ar"):
        for page in PAGES:
            app.add_api_route(
                f"/{locale}{page}", frontend_page, include_in_schema=False
            )
    app.mount("/assets", StaticFiles(directory=assets), name="frontend-assets")
