import asyncio
import base64
import io
import json
import sys
import wave
from types import SimpleNamespace

import httpx
import pytest
from conftest import poll
from modeldock.adapters import descriptors, speech, validate_adapter
from modeldock.adapters.base import ExecutionContext, InputFile, execution_context
from modeldock.adapters.edge_speech import EdgeTTSAdapter
from modeldock.adapters.speech import (
    FasterWhisperAdapter,
    KokoroAdapter,
    ParaformerAdapter,
    SenseVoiceAdapter,
    ZipVoiceAdapter,
)
from modeldock.errors import DockError
from modeldock.schemas import ModelInput
from modeldock.services import tasks
from pydantic import ValidationError
from redis.exceptions import ConnectionError as RedisConnectionError


def wav(samples: int = 1600) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(16000)
        audio.writeframes(b"\x00\x00" * samples)
    return output.getvalue()


@pytest.fixture
def engine_process(tmp_path, monkeypatch):
    """Protocol fixture, not a real ASR/TTS model. Exercises actual process lifecycle."""
    root = tmp_path / "models"
    root.mkdir()
    for name in ("good", "fail", "slow-load"):
        (root / name).mkdir()
    script = tmp_path / "engine.py"
    script.write_text(
        "import sys,json,time\n"
        "initial=json.loads(sys.stdin.readline())\n"
        "if initial['model_path'].endswith('slow-load'): time.sleep(30)\n"
        "if initial['model_path'].endswith('fail'):\n"
        " print(json.dumps({'error':'model_files_missing'}),flush=True); sys.exit()\n"
        "print(json.dumps({'ready':True}),flush=True)\n"
        "for line in sys.stdin:\n"
        " p=json.loads(line)\n"
        " if p['payload'].get('input')=='slow': time.sleep(30)\n"
        " if initial['engine']=='kokoro':\n"
        f"  print(json.dumps({{'audio':{base64.b64encode(wav()).decode()!r}}}),flush=True)\n"
        " elif initial['engine']=='pronunciada':\n"
        "  if p['payload'].get('language') == 'en':\n"
        "   print(json.dumps({'language':'en','reference_text':p['payload']['reference_text'],"
        "'score':0.85,'fluency':0.82,'completeness':1,'retry_recommended':False,'audio_issues':[],"
        "'words':[{'text':'Hello','score':0.91,'sounds_score':0.93,'omitted':False,'syllables':[],"
        "'stress_score':0.8,'phones':[{'ipa':'h','score':0.9,'heard':None}]}]}),flush=True); continue\n"
        "  if p['payload']['reference_text'] == '〇':\n"
        "   print(json.dumps({'error':'invalid_reference'}),flush=True); continue\n"
        "  assert p['audio_path'] and p['payload']['reference_text'] == '妈'\n"
        "  print(json.dumps({'reference_text':'妈','score':0.9,'retry_recommended':False,"
        "'audio_issues':[],'words':[{'text':'妈','score':0.8,'sounds_score':0.9,'omitted':False,"
        "'syllables':[{'text':'妈','expected_tone':1,'heard_tone':3,'tone_score':0.2}]}]}),flush=True)\n"
        " else: print(json.dumps({'text':'fixture transcript' + (' ' + initial['device'] if initial.get('device','cpu')!='cpu' else '')}),flush=True)\n"
    )
    monkeypatch.setattr(speech, "get_settings", lambda: SimpleNamespace(models_dir=root))
    original = asyncio.create_subprocess_exec
    processes = []

    async def spawn(*args, **kwargs):
        if "modeldock.adapters.speech_engine" not in args:
            return await original(*args, **kwargs)
        assert kwargs["env"]["HF_HUB_OFFLINE"] == "1"
        process = await original(sys.executable, str(script), **kwargs)
        processes.append(process)
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    return processes


def test_speech_config_and_no_api_model_imports():
    for descriptor in descriptors():
        if descriptor["name"].startswith("local."):
            validate_adapter(descriptor["name"], descriptor["capability"], descriptor["config_example"], True)
    for config in (
        {"model_path": "../escape"},
        {"model_path": "/absolute"},
        {"model_path": "ok", "device": "cuda"},
    ):
        with pytest.raises(ValidationError):
            SenseVoiceAdapter(config)
    with pytest.raises(ValidationError):
        ModelInput(name="bad", capability="asr", adapter="local.sensevoice.asr", config={"model_path": "ok"})
    with pytest.raises(DockError):
        ParaformerAdapter({"model_path": "ok"}).validate_payload({"language": "en"})
    with pytest.raises(DockError):
        KokoroAdapter({"model_path": "ok"}).validate_payload({"input": "hi", "voice": "unconfigured"})


@pytest.mark.parametrize("cls", [SenseVoiceAdapter, ParaformerAdapter, FasterWhisperAdapter, KokoroAdapter])
async def test_local_speech_load_infer_and_idempotent_unload(cls, engine_process, tmp_path):
    adapter = cls({"model_path": "good"})
    await asyncio.gather(adapter.load(), adapter.load())
    assert len(engine_process) == 1
    assert await adapter.health()
    path = tmp_path / "owned.wav"
    path.write_bytes(wav())

    async def update(values):
        pass

    token = execution_context.set(
        ExecutionContext("test", {"owned": InputFile("audio.wav", "audio/wav", path)}, update)
    )
    try:
        result = await adapter.infer({"input": "hello", "file_id": "owned"})
        assert result.data["mock"] is False
        if adapter.capability == "asr":
            assert result.data["text"] == "fixture transcript"
        else:
            assert result.artifacts[0].content.startswith(b"RIFF")
    finally:
        execution_context.reset(token)
        await adapter.unload()
        await adapter.unload()
    assert engine_process[0].returncode is not None
    assert not await adapter.health()


@pytest.mark.parametrize("device", ["cpu", "cuda:1"])
async def test_failed_and_cancelled_load_releases_process(engine_process, device):
    adapter = SenseVoiceAdapter({"model_path": "fail"})
    adapter.device = device
    with pytest.raises(DockError, match="local model files"):
        await adapter.load()
    assert not await adapter.health()
    assert engine_process[-1].returncode is not None
    slow = SenseVoiceAdapter({"model_path": "slow-load"})
    slow.device = device
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(slow.load(), 0.2)
    assert slow.process is None
    assert engine_process[-1].returncode is not None


@pytest.mark.parametrize("device", ["cpu", "cuda:1"])
async def test_cancel_timeout_concurrent_calls_and_reload(engine_process, device):
    adapter = KokoroAdapter({"model_path": "good"})
    adapter.device = device
    await adapter.load()
    slow = asyncio.create_task(adapter.infer({"input": "slow"}))
    await asyncio.sleep(0.05)
    fast = asyncio.create_task(adapter.infer({"input": "fast"}))
    slow.cancel()
    with pytest.raises(asyncio.CancelledError):
        await slow
    assert (await asyncio.wait_for(fast, 2)).artifacts
    await adapter.cancel("late-cancel")
    assert await adapter.health()
    assert engine_process[0].returncode is not None
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(adapter.infer({"input": "slow"}), 0.15)
    assert not await adapter.health()
    await adapter.unload()


@pytest.mark.parametrize("nested", [False, True])
async def test_zipvoice_protocol_and_bad_output(nested):
    adapter = ZipVoiceAdapter(
        {"base_url": "http://localhost:8005", "prompt_text": "reference", "prompt_wav_path": "prompt.wav"}
    )
    await adapter.load()
    await adapter.client.aclose()

    def handler(request):
        assert json.loads(request.content) == {
            "text": "hello",
            "prompt_text": "reference",
            "prompt_wav_path": "prompt.wav",
            "return_metrics": False,
            "raw_evaluation": False,
        }
        data = {"audio_base64": base64.b64encode(wav()).decode()}
        return httpx.Response(200, json={"data": data} if nested else data)

    adapter.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    assert (await adapter.infer({"input": "hello"})).artifacts[0].content == wav()
    await adapter.client.aclose()
    adapter.client = httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, content=b"bad", headers={"content-type": "audio/wav"})
        )
    )
    with pytest.raises(DockError) as error:
        await adapter.infer({"input": "hello"})
    assert error.value.error["code"] == "invalid_output"
    await adapter.unload()
    assert not await adapter.health()


async def test_edge_protocol_uses_configured_voice(monkeypatch):
    calls = []

    class Communicate:
        def __init__(self, text, **kwargs):
            calls.append((text, kwargs))

        async def stream(self):
            yield {"type": "audio", "data": b"fixture-mp3"}

    monkeypatch.setitem(sys.modules, "edge_tts", SimpleNamespace(Communicate=Communicate))
    adapter = EdgeTTSAdapter({})
    result = await adapter.infer({"input": "hello", "speed": 1.25, "response_format": "mp3"})
    assert calls == [("hello", {"voice": "zh-CN-XiaoxiaoNeural", "rate": "+25%"})]
    assert result.artifacts[0].media_type == "audio/mpeg"
    with pytest.raises(DockError):
        adapter.validate_payload({"input": "hi", "voice": "unconfigured"})


async def test_speech_worker_api_and_owned_inputs(system, engine_process):
    client, _, _ = system
    response = await client.post(
        "/api/v1/models",
        json={
            "name": "fixture-asr",
            "capability": "asr",
            "adapter": "local.sensevoice.asr",
            "device": "cpu",
            "config": {"model_path": "good"},
            "enabled": True,
        },
    )
    assert response.status_code == 201, response.text
    response = await client.post(
        "/v1/audio/transcriptions",
        data={"model": "fixture-asr"},
        files={"file": ("audio.wav", wav(), "audio/wav")},
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"text": "fixture transcript", "mock": False}
    response = await client.post(
        "/api/v1/models",
        json={
            "name": "fixture-tts",
            "capability": "tts",
            "adapter": "local.kokoro.tts",
            "device": "cpu",
            "config": {"model_path": "good"},
            "enabled": True,
        },
    )
    assert response.status_code == 201, response.text
    task = (
        await client.post(
            "/v1/tasks", json={"model": "fixture-tts", "capability": "tts", "parameters": {"input": "hi"}}
        )
    ).json()
    result = await poll(client, task["id"])
    assert result["status"] == "succeeded", result
    assert (await client.get(result["result"]["files"][0]["url"])).content == wav()


@pytest.fixture
async def pronunciation_model(system, engine_process):
    admin, _, _ = system
    created = await admin.post(
        "/api/v1/models",
        json={
            "name": "pronunciada-fixture",
            "capability": "pronunciation",
            "adapter": "local.pronunciada.pronunciation",
            "device": "cpu",
            "config": {"model_path": "good"},
            "enabled": True,
        },
    )
    assert created.status_code == 201, created.text
    return created.json()["id"]


async def test_synchronous_pronunciation_returns_scores_and_stores_recording(system, pronunciation_model):
    admin, app, _ = system
    path = "/v1/audio/pronunciation"
    data = {"model": "pronunciada-fixture", "reference_text": "妈"}
    files = {"file": ("recording.wav", wav(16000), "audio/wav")}
    key = await admin.post("/api/v1/keys", json={"name": "sync", "model_ids": [pronunciation_model]})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post(path, data=data, files=files)).status_code == 401
        client.headers["Authorization"] = "Bearer " + key.json()["secret"]
        response = await client.post(path, data=data, files=files)
        assert response.status_code == 200, response.text
        result = response.json()
        assert result["language"] == "zh" and "phones" not in result["words"][0]
        assert result["score"] == 0.9 and result["reference_text"] == "妈"
        assert result["retry_recommended"] is False
        assert result["words"][0]["syllables"][0]["heard_tone"] == 3
        (task,) = (await client.get("/v1/tasks")).json()["data"]
        assert task["status"] == "succeeded" and result == task["result"]
        (recording,) = (await client.get("/v1/files")).json()["data"]
        assert (await client.get(recording["url"])).content == wav(16000)
        failed = await client.post(path, data={**data, "reference_text": "〇"}, files=files)
        assert failed.status_code == 422 and failed.json()["error"]["code"] == "invalid_reference"
        assert (await client.get("/v1/files")).json()["total"] == 2


async def test_sync_pronunciation_rejects_invalid_input_before_inference(
    system, pronunciation_model, engine_process, monkeypatch
):
    client, app, _ = system
    path = "/v1/audio/pronunciation"
    data = {"model": "pronunciada-fixture", "reference_text": "妈"}
    files = {"file": ("recording.wav", wav(), "audio/wav")}
    for fields in ({"reference_text": "ma1"}, {"reference_text": "妈" * 33}, {"file_id": "unexpected"}):
        response = await client.post(path, data={**data, **fields}, files=files)
        assert response.status_code == 422 and response.json()["error"]["code"] == "validation_error"
    for audio in (b"invalid", wav(240001), wav()[:-1]):
        response = await client.post(path, data=data, files={"file": ("bad.wav", audio, "audio/wav")})
        assert response.status_code == 400 and response.json()["error"]["code"] == "invalid_audio"
    monkeypatch.setattr(app.state.settings, "upload_max_mb", 1)
    oversized = await client.post(path, data=data, files={"file": ("big.wav", wav(524288), "audio/wav")})
    assert oversized.status_code == 413 and oversized.json()["error"]["code"] == "file_size"

    async def offline():
        return {"online": False}

    monkeypatch.setattr(app.state.runtime, "snapshot", offline)
    unavailable = await client.post(path, data=data, files=files)
    assert unavailable.status_code == 503 and unavailable.json()["error"]["code"] == "worker_unavailable"
    assert (await client.get("/v1/files")).json()["total"] == 0
    assert (await client.get("/v1/tasks")).json()["total"] == 0
    assert not engine_process


@pytest.mark.parametrize("failure", ["redis", "database", "cancel"])
async def test_sync_pronunciation_discards_unsubmitted_recording(
    system, pronunciation_model, monkeypatch, failure
):
    client, app, _ = system
    staged = asyncio.Event()

    async def unavailable():
        raise RedisConnectionError("snapshot unavailable")

    async def interrupted(session, model):
        await session.flush()
        if failure == "cancel":
            staged.set()
            await asyncio.Event().wait()
        raise RuntimeError("simulated failure after flushing the recording")

    if failure == "redis":
        monkeypatch.setattr(app.state.runtime, "snapshot", unavailable)
    else:
        monkeypatch.setattr(tasks, "adapter_config", interrupted)
    request = asyncio.create_task(
        client.post(
            "/v1/audio/pronunciation",
            data={"model": "pronunciada-fixture", "reference_text": "妈"},
            files={"file": ("recording.wav", wav(), "audio/wav")},
        )
    )
    if failure == "cancel":
        await asyncio.wait_for(staged.wait(), 5)
        assert list(app.state.storage.root.iterdir())
        assert (await client.get("/v1/files")).json()["total"] == 0
        request.cancel()
        with pytest.raises(asyncio.CancelledError):
            await request
    else:
        response = await request
        assert response.status_code == 503 and response.json()["error"]["code"] == "internal_error"
    assert (await client.get("/v1/tasks")).json()["total"] == 0
    assert (await client.get("/v1/files")).json()["total"] == 0
    assert not list(app.state.storage.root.iterdir())


async def test_sync_pronunciation_timeout_keeps_submitted_recording(system, pronunciation_model, monkeypatch):
    client, app, _ = system

    async def timeout(task_id, deadline):
        raise DockError("Inference deadline exceeded", "timeout", 504)

    monkeypatch.setattr(app.state.runtime, "wait", timeout)
    response = await client.post(
        "/v1/audio/pronunciation",
        data={"model": "pronunciada-fixture", "reference_text": "妈"},
        files={"file": ("recording.wav", wav(), "audio/wav")},
    )
    assert response.status_code == 504 and response.json()["error"]["code"] == "timeout"
    assert (await client.get("/v1/tasks")).json()["total"] == 1
    (recording,) = (await client.get("/v1/files")).json()["data"]
    assert (await client.get(recording["url"])).content == wav()


async def test_pronunciation_task_scopes_model_and_recording(system, engine_process, pronunciation_model):
    admin, app, _ = system
    model_id = pronunciation_model
    models = (await admin.get("/api/v1/models")).json()["data"]
    chat_id = next(model["id"] for model in models if model["name"] == "mock-chat")
    alice = await admin.post(
        "/api/v1/users",
        json={"username": "alice", "password": "test-alice-password", "model_ids": [chat_id, model_id]},
    )
    assert alice.status_code == 201, alice.text
    fixture = (await admin.post("/v1/files", files={"file": ("owned.wav", wav(), "audio/wav")})).json()
    body = {
        "model": "pronunciada-fixture",
        "capability": "pronunciation",
        "parameters": {"file_id": fixture["id"], "reference_text": "妈"},
    }
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        login = await client.post(
            "/api/v1/auth/login", json={"username": "alice", "password": "test-alice-password"}
        )
        client.headers["X-CSRF-Token"] = login.json()["csrf_token"]
        key = await client.post("/api/v1/keys", json={"name": "pronunciation", "model_ids": [chat_id]})
        assert key.status_code == 201, key.text
        bearer = {"Authorization": "Bearer " + key.json()["secret"]}
        before = await client.get("/v1/models", headers=bearer)
        assert [model["id"] for model in before.json()["data"]] == ["mock-chat"]
        denied = await client.post(
            "/v1/audio/pronunciation",
            headers=bearer,
            data={"model": "pronunciada-fixture", "reference_text": "妈"},
            files={"file": ("recording.wav", wav(), "audio/wav")},
        )
        assert denied.status_code == 404 and denied.json()["error"]["code"] == "model_not_found"
        assert (await client.get("/v1/files")).json()["total"] == 0
        edited = await client.patch(
            f"/api/v1/keys/{key.json()['id']}", json={"model_ids": [chat_id, model_id, model_id]}
        )
        assert edited.status_code == 200 and edited.json()["model_ids"] == [chat_id, model_id]
        after = await client.get("/v1/models", headers=bearer)
        assert {model["id"] for model in after.json()["data"]} == {"mock-chat", "pronunciada-fixture"}
        client.cookies.clear()
        client.headers.update(bearer)
        rejected = await client.post("/v1/tasks", json=body)
        assert rejected.status_code == 404 and rejected.json()["error"]["code"] == "not_found"
        long = await client.post("/v1/files", files={"file": ("long.wav", wav(240001), "audio/wav")})
        assert long.status_code == 201, long.text
        body["parameters"]["file_id"] = long.json()["id"]
        rejected = await client.post("/v1/tasks", json=body)
        assert rejected.status_code == 400 and rejected.json()["error"]["code"] == "invalid_audio"
        owned = await client.post("/v1/files", files={"file": ("own.wav", wav(16000), "audio/wav")})
        assert owned.status_code == 201, owned.text
        body["parameters"] = {"file_id": owned.json()["id"], "reference_text": "ma1"}
        assert (await client.post("/v1/tasks", json=body)).status_code == 422
        body["parameters"]["reference_text"] = "妈"
        submitted = await client.post("/v1/tasks", json=body)
        assert submitted.status_code == 202, submitted.text
        task = await poll(client, submitted.json()["id"])
        assert task["status"] == "succeeded", task
        assert task["result"]["engine"] == "pronunciada"
        assert task["result"]["words"][0]["syllables"][0]["heard_tone"] == 3
        assert (await admin.get(f"/v1/tasks/{task['id']}")).status_code == 404
        assert len(engine_process) == 1


@pytest.mark.parametrize("language,text", [("zh", "妈"), ("en", "Hi")])
def test_pronunciation_returns_retry_for_short_audio(tmp_path, language, text):
    from modeldock.adapters.speech_engine import assess_pronunciation

    path = tmp_path / "short.wav"
    path.write_bytes(wav())
    result = assess_pronunciation(None, str(path), text, language)
    assert result == {
        "language": language,
        "reference_text": text,
        "retry_recommended": True,
        "audio_issues": ["too_short"],
        "score": None,
        "words": [],
    }


@pytest.mark.parametrize(
    "precision,filename", [("int8", "model.int8.onnx"), ("fp16", "model.fp16.onnx"), ("fp32", "model.onnx")]
)
def test_pronunciada_uses_only_selected_local_precision(tmp_path, monkeypatch, precision, filename):
    from modeldock.adapters.speech_engine import load_pronunciada

    captured = {}

    def scorer(lang, **options):
        captured.update(lang=lang, **options)

    monkeypatch.setitem(sys.modules, "pronunciada", SimpleNamespace(Scorer=scorer))
    monkeypatch.setitem(
        sys.modules,
        "pronunciada.acoustic",
        SimpleNamespace(model_cached=lambda *args: True, union_model_path=lambda *args: tmp_path / "missing"),
    )
    for variable in ("PRONUNCIADA_CACHE", "PRONUNCIADA_KEEP_DOWNLOAD"):
        monkeypatch.delenv(variable, raising=False)
    root = tmp_path / "models/zipa-small-crctc-500k"
    root.mkdir(parents=True)
    (root / "tokens.txt").touch()
    with pytest.raises(FileNotFoundError):
        load_pronunciada(tmp_path, 2, precision)
    (root / filename).touch()
    load_pronunciada(tmp_path, 2, precision)
    assert captured["precision"] == precision and captured["lang"] == "zh"
    load_pronunciada(tmp_path, 2, precision, "en")
    assert captured["precision"] == precision and captured["lang"] == "en"
    assert captured["model"] == root.name


async def test_english_pronunciation_sync_and_async(system, pronunciation_model, engine_process):
    client, _, _ = system
    model = "pronunciada-fixture"
    fields = {"language": "en", "reference_text": "Hello, I'm ready for a well-known story!"}
    files = {"file": ("english.wav", wav(16000), "audio/wav")}
    path = "/v1/audio/pronunciation"
    for invalid in (
        {"reference_text": "Hello"},
        {"language": "en", "reference_text": "Hello世界"},
        {"language": "fr", "reference_text": "Hello"},
        {"language": "en", "reference_text": "123 !!"},
        {"language": "en", "reference_text": "a" * 201},
    ):
        response = await client.post(path, data={"model": model, **invalid}, files=files)
        assert response.status_code == 422
        rejected = await client.post(
            "/v1/tasks",
            json={
                "model": model,
                "capability": "pronunciation",
                "parameters": {"file_id": "unused", **invalid},
            },
        )
        assert rejected.status_code == 422
    assert not engine_process
    assert (await client.get("/v1/files")).json()["total"] == 0
    response = await client.post(path, data={"model": model, **fields}, files=files)
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["language"] == "en" and result["reference_text"] == fields["reference_text"]
    assert result["fluency"] == 0.82 and result["completeness"] == 1
    word = result["words"][0]
    assert word["phones"][0]["ipa"] == "h" and word["stress_score"] == 0.8
    assert not word["syllables"]
    recording = (await client.get("/v1/files")).json()["data"][0]
    response = await client.post(
        "/v1/tasks",
        json={
            "model": model,
            "capability": "pronunciation",
            "parameters": {"file_id": recording["id"], **fields},
        },
    )
    assert response.status_code == 202
    task = await poll(client, response.json()["id"])
    assert task["result"] == result


def test_speech_engine_switches_language_and_maps_english_scores(tmp_path, monkeypatch):
    from modeldock.adapters import speech_engine
    from modeldock.schemas import PronunciationOutput

    path = tmp_path / "speech.wav"
    path.write_bytes(wav(16000))
    loads = []
    phone = SimpleNamespace(ipa="h", prob=0.1, heard="")
    word = SimpleNamespace(
        text="Hello", prob=0.6, sounds_prob=0.5, stress_prob=0.84, phones=[phone], omitted=False, syllables=[]
    )
    result = SimpleNamespace(prob=0.75, audio={}, words=[word], fluency=0.65, completeness=1)

    def load(root, ncpu, precision, language="zh"):
        assert (root, ncpu, precision) == (tmp_path, 2, "fp16")
        loads.append(language)
        return SimpleNamespace(
            lang=language,
            g2p=lambda text: SimpleNamespace(phones=[phone], syllables=[1, 2]),
            score=lambda audio, ref: result,
        )

    monkeypatch.setattr(speech_engine, "load_pronunciada", load)
    engine = speech_engine.SpeechEngine("pronunciada", {"ncpu": 2, "precision": "fp16"}, tmp_path)
    request = {"audio_path": str(path), "payload": {"reference_text": "Hello", "language": "en"}}
    assessment = PronunciationOutput.model_validate(engine.infer(request))
    assert assessment.fluency == 0.65 and assessment.completeness == 1
    assert assessment.words[0].stress_score == 0.84
    assert assessment.words[0].phones[0].model_dump() == {"ipa": "h", "score": 0.1, "heard": ""}
    result.audio = {"issues": ["too_noisy"]}
    retry = PronunciationOutput.model_validate(engine.infer(request))
    assert retry.language == "en" and retry.retry_recommended and not retry.words
    assert retry.score is None and retry.fluency is None and retry.completeness is None
    request["payload"] = {"reference_text": "妈"}
    assert engine.infer(request)["language"] == "zh"
    assert loads == ["zh", "en", "zh"]
