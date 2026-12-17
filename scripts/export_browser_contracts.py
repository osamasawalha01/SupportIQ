"""Snapshot browser-facing OpenAPI operations without starting either service."""

import json
from pathlib import Path

from fastapi.openapi.utils import get_openapi

from supportiq.dashboard_api import create_dashboard_app
from supportiq.dashboard_auth import OwnerSessions
from supportiq.evidence_api import create_app

ROOT = Path(__file__).resolve().parents[1]
ROUTES = (
    (
        "evidence",
        frozenset(
            {
                "/health/live",
                "/health/ready",
                "/v1/evidence/search",
                "/v1/feedback",
                "/v1/conversation/events",
            }
        ),
    ),
    (
        "dashboard",
        frozenset(
            {
                "/v1/dashboard/status",
                "/v1/dashboard/evaluation",
                "/v1/dashboard/corpus",
                "/v1/dashboard/operations",
                "/v1/dashboard/conversations",
                "/v1/dashboard/providers",
            }
        ),
    ),
)


def main() -> None:
    apis = (create_app(), create_dashboard_app(ROOT, OwnerSessions(bytes(32))))
    output = ROOT / "frontend" / ".contracts"
    output.mkdir(parents=True, exist_ok=True)
    for (service, allowed), app in zip(ROUTES, apis, strict=True):
        routes = [route for route in app.routes if route.path in allowed]
        if {route.path for route in routes} != allowed:
            raise ValueError(f"unexpected paths in the {service} API")
        schema = get_openapi(
            title=f"SupportIQ {service}", version=app.version, routes=routes
        )
        (output / f"{service}.json").write_text(
            json.dumps(schema, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )


if __name__ == "__main__":
    main()
