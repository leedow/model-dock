import re
from pathlib import Path

import httpx
import pytest
import pytest_asyncio
from modeldock.api import documentation
from modeldock.config import Settings
from modeldock.main import create_app


@pytest_asyncio.fixture
async def docs_client(tmp_path):
    static = tmp_path / "web"
    static.mkdir()
    (static / "index.html").write_text("<html>console fallback</html>")
    settings = Settings(
        data_dir=tmp_path / "data",
        static_dir=static,
        admin_password="private-deployment-password-sentinel",
        _env_file=None,
    )

    def unavailable_sessions():
        raise AssertionError("Public documentation must not access the database")

    app = create_app(settings, unavailable_sessions, object())
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://docs.test"
    ) as client:
        yield client, app


async def test_public_index_can_be_followed_without_login_or_running_worker(docs_client):
    client, _ = docs_client
    response = await client.get("/llms.txt", headers={"Authorization": "Bearer deliberately-invalid"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert response.text.startswith("# ModelDock\n")
    assert "X-Request-ID" in response.headers
    assert 'rel="describedby"' in response.headers["link"]
    links = re.findall(r"\]\((http://docs.test/[^)]+)\)", response.text)
    assert links
    for url in links:
        linked = await client.get(url)
        assert linked.status_code == 200, url
        assert "text/html" not in linked.headers["content-type"]
        assert "private-deployment-password-sentinel" not in linked.text
    workflow = await client.get("/ai-docs/integration.md")
    assert workflow.headers["content-type"].startswith("text/markdown")
    assert "http://docs.test/ai-docs/api.md" in workflow.text
    assert "http://docs.test/ai-docs/examples/integration_flow.py" in workflow.text
    handoff = await client.get("/ai-docs/agent.md")
    assert "http://docs.test/ai-docs/openapi.json" in handoff.text
    assert "http://docs.test/llms-full.txt" in handoff.text
    assert "http://docs.test/ai-docs/mcp.md" in handoff.text
    guide = await client.get("/ai-docs/mcp.md")
    assert "assess_pronunciation" in guide.text and "get_pronunciation_task" in guide.text


async def test_full_context_has_workflow_example_and_current_business_schema(docs_client):
    client, app = docs_client
    response = await client.get("/llms-full.txt")
    assert response.status_code == 200
    assert "MODELDock_BASE_URL" in response.text
    assert "X-Request-ID" in response.text
    assert "## Deployed business OpenAPI" in response.text
    assert "get_pronunciation_task" in response.text
    assert '"/v1/tasks/{task_id}/retry"' in response.text
    business = (await client.get("/ai-docs/openapi.json")).json()
    original = app.openapi()
    assert business["paths"] == {p: v for p, v in original["paths"].items() if p.startswith("/v1/")}
    assert "/api/v1/users" in original["paths"]  # Filtering did not mutate the main contract.
    definitions = business["components"]["schemas"]
    assert "ModelInput" not in definitions
    assert "UserCreate" not in definitions
    assert "TaskOutput" in definitions
    assert "VideoTaskParameters" in definitions

    def check_refs(value):
        if isinstance(value, dict):
            if "$ref" in value:
                assert value["$ref"].split("/")[-1] in definitions
            for child in value.values():
                check_refs(child)
        elif isinstance(value, list):
            for child in value:
                check_refs(child)

    check_refs(business)


@pytest.mark.parametrize(
    "path", [".env", "../.env", "%2e%2e%2f.env", "OPERATIONS.md", "examples/../../.env", "unknown.md"]
)
async def test_only_allowlisted_documents_are_served(docs_client, path):
    client, _ = docs_client
    # Encode the slash to keep traversal attempts in the documentation namespace.
    response = await client.get("/ai-docs/" + path.replace("/", "%2F"))
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["error"]["code"] == "not_found"


async def test_documentation_supports_proxy_prefix_and_packaged_assets(docs_client, tmp_path, monkeypatch):
    _, app = docs_client
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, root_path="/gateway"), base_url="https://docs.test/gateway"
    ) as client:
        response = await client.get("/llms.txt")
        assert "https://docs.test/gateway/ai-docs/integration.md" in response.text
        schema = (await client.get("/ai-docs/openapi.json")).json()
        assert schema["servers"] == [{"url": "/gateway"}]
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "integration.md").write_text("# Packaged workflow\n", encoding="utf-8")
    monkeypatch.setattr(documentation, "SOURCE_ROOT", tmp_path / "no-source-checkout")
    monkeypatch.setattr(documentation, "PACKAGE_ROOT", assets)
    client, _ = docs_client
    assert (await client.get("/ai-docs/integration.md")).text == "# Packaged workflow\n"
    missing = await client.get("/ai-docs/tasks.md")
    assert missing.status_code == 503
    assert missing.json()["error"]["code"] == "documentation_unavailable"
    assert str(Path(tmp_path)) not in missing.text
