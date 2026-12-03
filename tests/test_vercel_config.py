import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_vercel_services_route_and_bindings_are_consistent():
    config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    services = config["services"]

    assert set(services) == {"web", "api", "mcp"}
    assert services["web"]["root"] == "apps/web"
    assert services["web"]["framework"] == "nextjs"
    assert services["api"]["runtime"] == "container"
    assert services["api"]["entrypoint"] == "services/api/Dockerfile"
    assert services["mcp"]["root"] == "services/mcp"
    assert services["mcp"]["entrypoint"] == "vercel_app:app"

    assert services["mcp"]["bindings"] == [
        {
            "type": "service",
            "service": "api",
            "format": "url",
            "env": "SONIQ_API_URL",
        }
    ]

    rewrites = config["rewrites"]
    assert [item["source"] for item in rewrites] == [
        "/api/(.*)",
        "/mcp(.*)",
        "/(.*)",
    ]
    assert rewrites[-1]["destination"] == {"service": "web"}


def test_api_service_strips_public_api_prefix():
    config = json.loads((ROOT / "vercel.json").read_text(encoding="utf-8"))
    assert config["services"]["api"]["rewrites"] == [
        {
            "source": "/api/:path(.*)?",
            "destination": "/:path",
        }
    ]


def test_web_uses_same_origin_api_by_default():
    page = (ROOT / "apps/web/app/page.tsx").read_text(encoding="utf-8")
    assert "process.env.NEXT_PUBLIC_SONIQ_API_URL || '/api'" in page
    assert "|| 'http://localhost:8000'" not in page


def test_api_container_uses_vercel_port_and_compose_override():
    dockerfile = (ROOT / "services/api/Dockerfile").read_text(encoding="utf-8")
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    assert "--port ${PORT:-80}" in dockerfile
    assert "PORT: 8000" in compose
