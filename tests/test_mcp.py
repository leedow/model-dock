import json
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from modeldock import mcp_server


@pytest.mark.parametrize(
    "reference", [{"reference_text": "妈"}, {"language": "en", "reference_text": "Hello!"}]
)
async def test_pronunciation_mcp_discovers_submits_and_polls(monkeypatch, reference):
    memory = pytest.importorskip("mcp.shared.memory")
    file_id, task_id = str(uuid4()), str(uuid4())
    requests = []

    def respond(request):
        requests.append((request.method, request.url.path))
        assert request.headers["Authorization"] == "Bearer fixture-key"
        if request.url.path == "/v1/models":
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"id": "mandarin", "created": 0, "capability": "pronunciation"},
                        {"id": "mock-asr", "created": 0, "capability": "asr"},
                    ]
                },
            )
        if request.method == "POST":
            assert json.loads(request.content) == {
                "model": "mandarin",
                "capability": "pronunciation",
                "parameters": {"file_id": file_id, **reference},
            }
        completed = request.method == "GET"
        return httpx.Response(
            200 if completed else 202,
            json={
                "id": task_id,
                "model": "mandarin",
                "capability": "pronunciation",
                "status": "succeeded" if completed else "queued",
                "progress": 100 if completed else 0,
                "result": {
                    "engine": "pronunciada",
                    "mock": False,
                    **reference,
                    "score": None,
                    "retry_recommended": True,
                    "audio_issues": ["too_short"],
                    "words": [],
                }
                if completed
                else None,
                "error": None,
                "created_at": 0,
                "started_at": None,
                "finished_at": None,
                "expires_at": 60,
                "request_id": "fixture-request",
                "cancel_requested": False,
            },
        )

    monkeypatch.setattr(
        mcp_server,
        "httpx",
        SimpleNamespace(
            AsyncClient=lambda **kwargs: httpx.AsyncClient(transport=httpx.MockTransport(respond), **kwargs),
            RequestError=httpx.RequestError,
        ),
    )
    server = mcp_server.create_server("http://modeldock.test", "fixture-key")
    async with memory.create_connected_server_and_client_session(server) as session:
        discovery = await session.call_tool("list_pronunciation_models", {})
        assert [item["id"] for item in discovery.structuredContent["data"]] == ["mandarin"]
        invalid = await session.call_tool(
            "assess_pronunciation", {"model": "mandarin", "reference_text": "hello", "file_id": file_id}
        )
        assert invalid.isError
        submitted = await session.call_tool(
            "assess_pronunciation", {"model": "mandarin", **reference, "file_id": file_id}
        )
        assert not submitted.isError, submitted.content
        assert submitted.structuredContent["id"] == task_id
        queried = await session.call_tool("get_pronunciation_task", {"task_id": task_id})
        assert not queried.isError, queried.content
        assert queried.structuredContent["result"]["retry_recommended"] is True
    assert requests == [("GET", "/v1/models"), ("POST", "/v1/tasks"), ("GET", f"/v1/tasks/{task_id}")]
