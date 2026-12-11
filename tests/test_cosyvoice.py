import asyncio
import io
import wave
from types import SimpleNamespace
from urllib.parse import parse_qs

import httpx
import pytest
from conftest import poll
from modeldock.adapters import config_example, descriptors, validate_adapter
from modeldock.adapters import cosyvoice as module
from modeldock.adapters.cosyvoice import CosyVoiceAdapter
from modeldock.errors import DockError
from pydantic import ValidationError


def wav():
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * 160)
    return output.getvalue()


def config(mode="sft"):
    value = {"base_url": "http://cosyvoice:50000", "mode": mode}
    if mode in {"sft", "instruct"}:
        value["voices"] = ["中文女", "中文男"]
    else:
        value["prompt_wav_path"] = "reference.wav"
    if mode == "zero_shot":
        value["prompt_text"] = "reference transcript"
    if mode in {"instruct", "instruct2"}:
        value["instruct_text"] = "Speak happily"
    return value


def test_config():
    validate_adapter("cosyvoice.tts", "tts", config_example("cosyvoice.tts"), True)
    assert next(d for d in descriptors() if d["name"] == "cosyvoice.tts")["remote"]
    for extra in (
        {"mode": "unknown"},
        {"sample_rate": 16000},
        {"voices": []},
        {"voices": ["alloy"]},
        {"prompt_text": "ignored"},
        {"extra": True},
        {"prompt_wav_path": "../secret"},
        {"prompt_wav_path": "/absolute"},
        {"base_url": "https://user:secret@host"},
    ):
        with pytest.raises(ValidationError):
            CosyVoiceAdapter({**config(), **extra})
    for mode, required in (
        ("zero_shot", "prompt_text"),
        ("cross_lingual", "prompt_wav_path"),
        ("instruct", "instruct_text"),
        ("instruct2", "prompt_wav_path"),
    ):
        value = config(mode)
        del value[required]
        with pytest.raises(ValidationError):
            CosyVoiceAdapter(value)


@pytest.mark.parametrize("mode", ["sft", "zero_shot", "cross_lingual", "instruct", "instruct2"])
@pytest.mark.parametrize("rate", [22050, 24000])
async def test_official_protocol(mode, rate, tmp_path, monkeypatch):
    reference = wav()
    (tmp_path / "reference.wav").write_bytes(reference)
    monkeypatch.setattr(module, "get_settings", lambda: SimpleNamespace(models_dir=tmp_path))
    adapter = CosyVoiceAdapter({**config(mode), "sample_rate": rate})
    await asyncio.gather(adapter.load(), adapter.load())
    await adapter.client.aclose()

    def respond(request):
        assert request.url.path == f"/inference_{mode}"
        assert request.method == "POST"
        if adapter.reference:
            assert "multipart/form-data" in request.headers["content-type"]
            assert reference in request.content
            assert b'name="prompt_wav"' in request.content
            assert b'name="tts_text"' in request.content
            assert b"hello" in request.content
            if mode == "zero_shot":
                assert b"reference transcript" in request.content
            if mode == "instruct2":
                assert b"Speak happily" in request.content
        else:
            fields = parse_qs(request.content.decode())
            assert fields["tts_text"] == ["hello"]
            assert fields["spk_id"] == ["中文男"]
            if mode == "instruct":
                assert fields["instruct_text"] == ["Speak happily"]
        return httpx.Response(200, content=b"\x01\x00" * 240)

    adapter.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    try:
        result = await adapter.infer(
            {"input": "hello", "voice": "中文男" if adapter.config.voices else "alloy"}
        )
        assert result.data == {"mock": False}
        with wave.open(io.BytesIO(result.artifacts[0].content), "rb") as audio:
            assert audio.getframerate() == rate
            assert audio.getnchannels() == 1
            assert audio.getsampwidth() == 2
            assert audio.readframes(240) == b"\x01\x00" * 240
    finally:
        await adapter.unload()
        await adapter.unload()
    assert not await adapter.health()


@pytest.mark.parametrize(
    "field,value",
    [
        ("voice", "unknown"),
        ("speed", 2),
        ("volume", 2),
        ("pitch", 1),
        ("response_format", "mp3"),
        ("input", "x" * 4097),
    ],
)
def test_reject_unsupported_parameters(field, value):
    with pytest.raises(DockError) as error:
        CosyVoiceAdapter(config()).validate_payload({"input": "hello", field: value})
    assert error.value.error["code"] == "unsupported_parameter"


@pytest.mark.parametrize(
    "kind,code",
    [
        ("empty", "invalid_output"),
        ("odd", "invalid_output"),
        ("json", "invalid_output"),
        ("huge", "invalid_output"),
        ("http", "upstream_error"),
        ("timeout", "upstream_timeout"),
    ],
)
async def test_upstream_errors(kind, code):
    adapter = CosyVoiceAdapter({**config(), "max_output_mb": 1})
    await adapter.load()
    await adapter.client.aclose()

    def respond(request):
        if kind == "timeout":
            raise httpx.ReadTimeout("secret upstream details", request=request)
        if kind == "http":
            return httpx.Response(500, text="secret upstream details")
        if kind == "json":
            return httpx.Response(200, json={"error": "failure"})
        return httpx.Response(200, content={"empty": b"", "odd": b"x", "huge": b"x" * 1024 * 1024}[kind])

    adapter.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    try:
        with pytest.raises(DockError) as error:
            await adapter.infer({"input": "hello"})
        assert error.value.error["code"] == code
        assert "secret" not in str(error.value.error)
    finally:
        await adapter.unload()


async def test_failed_load_cleanup(tmp_path, monkeypatch):
    monkeypatch.setattr(module, "get_settings", lambda: SimpleNamespace(models_dir=tmp_path))
    for target in ("missing", "symlink", "bad"):
        adapter = CosyVoiceAdapter(config("zero_shot"))
        reference = tmp_path / "reference.wav"
        if target == "symlink":
            reference.symlink_to(tmp_path.parent / "outside.wav")
        elif target == "bad":
            reference.unlink()
            reference.write_bytes(b"invalid")
        with pytest.raises(DockError):
            await adapter.load()
        assert not await adapter.health()
        assert adapter.client is None and adapter.reference is None
    monkeypatch.delenv("MODELDock_COSY_TEST_KEY", raising=False)
    adapter = CosyVoiceAdapter({**config(), "api_key_env": "MODELDock_COSY_TEST_KEY"})
    with pytest.raises(DockError) as error:
        await adapter.load()
    assert error.value.error["code"] == "provider_credentials_missing"


async def test_cancel_timeout_and_concurrent_requests():
    started = asyncio.Event()
    closed = asyncio.Event()

    class Slow(httpx.AsyncByteStream):
        async def __aiter__(self):
            started.set()
            await asyncio.Event().wait()
            yield b"\x00\x00"

        async def aclose(self):
            closed.set()

    def respond(request):
        fields = parse_qs(request.content.decode())
        return (
            httpx.Response(200, stream=Slow())
            if fields["tts_text"] == ["slow"]
            else httpx.Response(200, content=b"\x00\x00")
        )

    adapter = CosyVoiceAdapter(config())
    await asyncio.gather(adapter.load(), adapter.load())
    await adapter.client.aclose()
    adapter.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    try:
        slow = asyncio.create_task(adapter.infer({"input": "slow"}))
        await started.wait()
        assert (await adapter.infer({"input": "fast"})).artifacts
        slow.cancel()
        with pytest.raises(asyncio.CancelledError):
            await slow
        assert closed.is_set()
        await adapter.cancel("late-cancel")
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(adapter.infer({"input": "slow"}), 0.05)
        assert await adapter.health()
        assert (await adapter.infer({"input": "fast"})).artifacts
    finally:
        await adapter.unload()


async def test_worker_api(system, monkeypatch):
    client, _, _ = system
    original_load = CosyVoiceAdapter.load

    async def load(adapter):
        await original_load(adapter)
        await adapter.client.aclose()
        adapter.client = httpx.AsyncClient(
            transport=httpx.MockTransport(lambda _: httpx.Response(200, content=b"\x00\x00" * 240))
        )

    monkeypatch.setattr(CosyVoiceAdapter, "load", load)
    response = await client.post(
        "/api/v1/models",
        json={
            "name": "cosy-fixture",
            "capability": "tts",
            "adapter": "cosyvoice.tts",
            "device": "cpu",
            "memory_mb": 0,
            "enabled": True,
            "config": config(),
        },
    )
    assert response.status_code == 201, response.text
    response = await client.post("/v1/audio/speech", json={"model": "cosy-fixture", "input": "hello"})
    assert response.status_code == 200, response.text
    assert response.content.startswith(b"RIFF")
    task = (
        await client.post(
            "/v1/tasks", json={"model": "cosy-fixture", "capability": "tts", "parameters": {"input": "hello"}}
        )
    ).json()
    result = await poll(client, task["id"])
    assert result["status"] == "succeeded", result
    assert (await client.get(result["result"]["files"][0]["url"])).content.startswith(b"RIFF")


async def test_fragmented_pcm_default_speaker_and_auth(monkeypatch):
    monkeypatch.setenv("MODELDock_COSY_TEST_KEY", "fixture-only-key")
    adapter = CosyVoiceAdapter({**config(), "api_key_env": "MODELDock_COSY_TEST_KEY"})
    await adapter.load()
    await adapter.client.aclose()

    class Fragments(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"\x01"
            yield b"\x00\x02"
            yield b"\x00"

    def respond(request):
        assert request.headers["authorization"] == "Bearer fixture-only-key"
        assert parse_qs(request.content.decode())["spk_id"] == ["中文女"]
        return httpx.Response(200, stream=Fragments())

    adapter.client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    try:
        result = await adapter.infer({"input": "hello"})
        with wave.open(io.BytesIO(result.artifacts[0].content), "rb") as audio:
            assert audio.readframes(2) == b"\x01\x00\x02\x00"
    finally:
        await adapter.unload()
