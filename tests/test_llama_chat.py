import asyncio
import json
import sys
from textwrap import dedent
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest
from modeldock.adapters.llama_chat import LlamaChatAdapter
from modeldock.config import Settings
from modeldock.errors import DockError
from modeldock.schemas import ModelInput
from modeldock.services.model_downloads import CATALOG
from pydantic import ValidationError
from test_model_downloads import download_hub, wait_download  # noqa: F401

PRESETS = ["nanbeige4.3-3b", "qwen3.5-9b", "qwen3.5-4b"]
USAGE = {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}


@pytest.fixture
def binary(tmp_path):
    path = tmp_path / "fake-llama-server"
    path.write_text(
        f"#!{sys.executable}\n"
        + dedent("""\
        import json
        import os
        import socketserver
        import sys
        import time
        from http.server import BaseHTTPRequestHandler
        from pathlib import Path

        def option(name):
            return sys.argv[sys.argv.index(name) + 1]

        assert option("--ctx-size") == "4096"
        assert option("--parallel") == "1"
        if option("--device").startswith("CUDA"):
            assert option("--n-gpu-layers") == "all"
        assert "MODELDock_PROVIDER_ENCRYPTION_KEY" not in os.environ
        weights = Path(option("--model"))
        if weights.name == "broken.gguf":
            sys.exit(1)
        usage = {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7}

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def send_content(self, mime, status=200):
                self.send_response(status)
                self.send_header("Content-Type", mime)
                self.end_headers()

            def do_GET(self):
                assert self.path == "/health"
                self.send_content("application/json")
                self.wfile.write(b'{"status":"ok"}')

            def do_POST(self):
                assert self.path == "/v1/chat/completions"
                request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                assert request["model"] == "modeldock"
                assert request["messages"][0]["role"] == "system"
                assert request["max_tokens"] in (16, 512)
                prompt = request["messages"][-1]["content"]
                if len(prompt) > 4096:
                    error = {"code": 400, "type": "exceed_context_size_error", "message": "fixture engine detail"}
                    if request.get("stream") and prompt.endswith("sse-error"):
                        self.send_content("text/event-stream")
                        self.wfile.write(b"data: " + json.dumps({"error": error}).encode() + b"\\n\\n")
                    else:
                        self.send_content("application/json", status=400)
                        self.wfile.write(json.dumps({"error": error}).encode())
                    return
                text = "Fixture: " + weights.name
                if not request.get("stream"):
                    self.send_content("application/json")
                    self.wfile.write(json.dumps({"choices": [{"message": {
                        "content": text, "reasoning_content": "private reasoning"},
                        "finish_reason": "stop"}], "usage": usage}).encode())
                    return
                assert request["stream_options"]["include_usage"] is True
                self.send_content("text/event-stream")
                self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": {
                    "content": text, "reasoning_content": "private reasoning"}}]}).encode() + b"\\n\\n")
                if request["messages"][-1]["content"] == "hold":
                    time.sleep(60)
                self.wfile.write(b"data: " + json.dumps({"choices": [{"delta": {},
                    "finish_reason": "stop"}], "usage": usage}).encode() + b"\\n\\ndata: [DONE]\\n\\n")

        with socketserver.UnixStreamServer(option("--host"), Handler) as server:
            server.serve_forever()
        """)
    )
    path.chmod(0o700)
    return path


@pytest.fixture
def gpu_worker(system, binary, tmp_path):
    _, app, worker = system
    app.state.settings.models_dir = tmp_path / "weights"
    app.state.settings.llama_server_path = binary
    worker.cuda = SimpleNamespace(
        devices=[{"id": "cuda:0", "total_mb": 12288, "free_mb": 12000}],
        error=None,
        sampled_at=0,
        refresh=AsyncMock(),
    )
    return worker


async def registered(client, preset, *, timeout=None):
    started = await client.post("/api/v1/model-downloads", json={"preset": preset})
    assert started.status_code == 202, started.text
    item = await wait_download(client, started.json()["id"])
    assert item["status"] == "succeeded", item
    model = await client.post(f"/api/v1/model-downloads/{item['id']}/register")
    assert model.status_code == 201, model.text
    model = model.json()
    if timeout:
        settings = {
            key: model[key] for key in ("name", "adapter", "capability", "config", "device", "memory_mb")
        }
        updated = await client.put(
            f"/api/v1/models/{model['id']}", json={**settings, "timeout_seconds": timeout}
        )
        assert updated.status_code == 200, updated.text
    assert (await client.post(f"/api/v1/models/{model['id']}/enable")).status_code == 202
    return model


def messages(text="hello"):
    return [{"role": "developer", "content": "Answer in text"}, {"role": "user", "content": text}]


@pytest.mark.parametrize("preset", PRESETS)
@pytest.mark.usefixtures("download_hub", "gpu_worker")
async def test_downloaded_gguf_chat_through_business_api(system, preset):
    client, app, _ = system
    model = await registered(client, preset)
    key = await client.post("/api/v1/keys", json={"name": "local-llm", "model_ids": [model["id"]]})
    assert key.status_code == 201, key.text
    payload = {"model": model["name"], "messages": messages(), "max_completion_tokens": 16}
    expected = "Fixture: " + CATALOG[preset].config["checkpoint"]
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": "Bearer " + key.json()["secret"]},
    ) as business:
        result, streaming = await asyncio.gather(
            business.post("/v1/chat/completions", json=payload),
            business.post(
                "/v1/chat/completions",
                json={**payload, "stream": True, "stream_options": {"include_usage": True}},
            ),
        )
        assert result.status_code == 200, result.text
        assert result.json()["choices"][0]["message"]["content"] == expected
        assert result.json()["usage"] == USAGE
        assert streaming.status_code == 200, streaming.text
        events = [
            line.removeprefix("data: ") for line in streaming.text.splitlines() if line.startswith("data: ")
        ]
        assert events[-1] == "[DONE]"
        chunks = [json.loads(event) for event in events[:-1]]
        assert expected in [c["choices"][0]["delta"].get("content") for c in chunks if c["choices"]]
        assert chunks[-1]["usage"] == USAGE
        assert "private reasoning" not in streaming.text
        denied = await business.post("/v1/chat/completions", json={**payload, "model": "mock-chat"})
        assert denied.status_code == 404
        assert (await business.get("/api/v1/model-downloads/catalog")).status_code == 403


@pytest.mark.usefixtures("download_hub")
@pytest.mark.parametrize("stream, error_event", [(False, False), (True, False), (True, True)])
async def test_oversized_input_preserves_engine(system, gpu_worker, stream, error_event):
    client, _, _ = system
    model = await registered(client, "qwen3.5-4b")
    payload = {"model": model["name"], "messages": messages()}
    first = await client.post("/v1/chat/completions", json=payload)
    assert first.status_code == 200, first.text
    engine = gpu_worker.adapters[model["id"]].process

    oversized = "token " * 4200 + ("sse-error" if error_event else "")
    response = await client.post(
        "/v1/chat/completions", json={**payload, "messages": messages(oversized), "stream": stream}
    )
    if stream:
        assert response.status_code == 200, response.text
        events = [line[6:] for line in response.text.splitlines() if line.startswith("data: ")]
        assert "[DONE]" not in events
        error = json.loads(events[-1])["error"]
    else:
        assert response.status_code == 400, response.text
        error = response.json()["error"]
    assert error["code"] == "context_length_exceeded"
    assert error["type"] == "invalid_request_error" and error["param"] == "messages"
    assert "fixture engine detail" not in response.text

    later = await client.post("/v1/chat/completions", json=payload)
    assert later.status_code == 200, later.text
    assert gpu_worker.adapters[model["id"]].process is engine
    assert engine.returncode is None


@pytest.mark.usefixtures("download_hub")
async def test_maintenance_releases_exited_idle_engine_for_manual_reload(system, gpu_worker):
    client, _, _ = system
    model = await registered(client, "qwen3.5-4b")
    model_id = model["id"]
    payload = {"model": model["name"], "messages": messages()}
    response = await client.post("/v1/chat/completions", json=payload)
    assert response.status_code == 200, response.text

    async def wait_for_state(state):
        async with asyncio.timeout(5):
            while True:
                listing = await client.get("/api/v1/models")
                row = next(row for row in listing.json()["data"] if row["id"] == model_id)
                if row["state"] == state and row["active"] == 0:
                    return row
                await asyncio.sleep(0.05)

    await wait_for_state("ready")
    old = gpu_worker.adapters[model_id].process
    old.kill()
    await old.wait()
    unloaded = await wait_for_state("unloaded")
    assert unloaded["enabled"] is True
    assert model_id not in gpu_worker.adapters and model_id not in gpu_worker.models

    load = await client.post(f"/api/v1/models/{model_id}/load")
    assert load.status_code == 202 and load.json()["state"] == "loading"
    await wait_for_state("ready")
    new = gpu_worker.adapters[model_id].process
    assert new is not old and new.returncode is None


@pytest.mark.usefixtures("download_hub")
@pytest.mark.parametrize("error", ["cancelled", "timeout"])
async def test_interrupted_local_stream_releases_process_before_next_chat(system, gpu_worker, error):
    client, app, _ = system
    model = await registered(client, "qwen3.5-4b", timeout=3 if error == "timeout" else None)
    pending = asyncio.create_task(
        client.post(
            "/v1/chat/completions",
            json={"model": model["name"], "messages": messages("hold"), "stream": True},
        )
    )
    try:
        async with asyncio.timeout(8):
            while True:
                for task_id in list(gpu_worker.jobs):
                    events = await app.state.redis.xrange(f"modeldock:events:{task_id}")
                    if any("Fixture:" in event["data"] for _, event in events):
                        break
                else:
                    await asyncio.sleep(0.025)
                    continue
                break
        old = gpu_worker.adapters[model["id"]].process
        assert old is not None and old.returncode is None
        if error == "cancelled":
            assert (await client.post(f"/v1/tasks/{task_id}/cancel")).status_code == 202
        response = await asyncio.wait_for(pending, 5)
        assert f'"code": "{error}"' in response.text and "[DONE]" not in response.text
        assert old.returncode is not None
        again = await client.post(
            "/v1/chat/completions", json={"model": model["name"], "messages": messages()}
        )
        assert again.status_code == 200, again.text
        new = gpu_worker.adapters[model["id"]].process
        assert new is not old and new.returncode is None
        assert (await client.post(f"/api/v1/models/{model['id']}/unload")).status_code == 202
        assert await asyncio.wait_for(new.wait(), 5) != 0
    finally:
        if not pending.done():
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)


async def test_load_errors_and_cleanup(binary, tmp_path):
    adapter = LlamaChatAdapter({"model_path": "weights", "checkpoint": "broken.gguf"})
    settings = Settings(models_dir=tmp_path, _env_file=None)
    adapter.configure_runtime(settings, "cpu")
    with pytest.raises(DockError) as missing_engine:
        await adapter.load()
    assert missing_engine.value.error["code"] == "llama_engine_missing"
    settings.llama_server_path = binary
    with pytest.raises(DockError) as missing_weights:
        await adapter.load()
    assert missing_weights.value.error["code"] == "model_files_missing"
    (tmp_path / "weights").mkdir()
    (tmp_path / "weights" / "broken.gguf").write_bytes(b"GGUF fixture")
    with pytest.raises(DockError) as process_error:
        await adapter.load()
    assert process_error.value.error["code"] == "llama_engine_load_failed"
    assert not adapter.process and not adapter.socket_dir and not await adapter.health()
    await adapter.unload()


def test_local_text_rejects_virtual_device_concurrency_and_invalid_paths():
    preset = CATALOG["qwen3.5-4b"]
    model = {"name": "fixture", "capability": "chat", "adapter": preset.adapter, "config": preset.config}
    with pytest.raises(ValidationError):
        ModelInput.model_validate(model)
    with pytest.raises(ValidationError):
        ModelInput.model_validate({**model, "device": "cpu", "concurrency": 2})
    for path in ("/tmp/weights", "chat/../weights", "chat\\weights"):
        with pytest.raises(ValidationError):
            LlamaChatAdapter({**preset.config, "model_path": path})


@pytest.mark.usefixtures("download_hub")
async def test_resident_text_engine_recovers_without_next_request(system, gpu_worker):
    client, _, _ = system
    model = await registered(client, "qwen3.5-4b")
    body = {key: model[key] for key in ("name", "adapter", "capability", "config", "device", "memory_mb")}
    key = model["id"]
    result = await client.put(
        f"/api/v1/models/{key}", json={**body, "enabled": True, "load_policy": "resident"}
    )
    assert result.status_code == 200
    async with asyncio.timeout(5):
        while key not in gpu_worker.adapters:
            await asyncio.sleep(0.02)
        old = gpu_worker.adapters[key].process
        old.kill()
        await old.wait()
        await gpu_worker.maintain_models()
        while key not in gpu_worker.adapters or gpu_worker.adapters[key].process is old:
            await asyncio.sleep(0.02)
    assert await gpu_worker.adapters[key].health()
