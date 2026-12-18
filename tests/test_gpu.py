"""CUDA contracts and lifecycle using explicit fixtures, without weights or a GPU."""

import asyncio
import contextlib
import ctypes
import json
import os
import signal
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from modeldock.adapters.speech import FunASRConfig, KokoroConfig, WhisperConfig
from modeldock.adapters.speech_engine import SpeechEngine
from modeldock.errors import DockError
from modeldock.infrastructure.cuda_probe import snapshot
from modeldock.infrastructure.resources import CudaResourceProvider
from modeldock.schemas import ModelInput
from pydantic import ValidationError
from test_speech import engine_process  # noqa: F401


@pytest.mark.parametrize("device", ["cuda:0", "cuda:12", "cpu"])
def test_local_device_contract(device):
    model = ModelInput(
        name="local",
        capability="asr",
        adapter="local.sensevoice.asr",
        device=device,
        memory_mb=2048,
        config={"model_path": "fixture"},
    )
    assert model.device == device


@pytest.mark.parametrize(
    "overrides",
    [
        {"device": "cuda"},
        {"device": "cuda:-1"},
        {"device": "cuda:01"},
        {"device": "cuda:1000"},
        {"device": "virtual:0"},
        {"device": "cuda:0", "memory_mb": 0},
        {"device": "cuda:0", "adapter": "mock.asr"},
        {"device": "cpu", "adapter": "local.faster_whisper.asr", "config": {"compute_type": "float16"}},
    ],
)
def test_invalid_device_contract(overrides):
    with pytest.raises(ValidationError):
        ModelInput.model_validate(
            {
                "name": "bad",
                "capability": "asr",
                "adapter": "local.sensevoice.asr",
                "device": "cpu",
                **overrides,
            }
        )


@pytest.fixture
def torch_cuda(monkeypatch):
    cuda = SimpleNamespace(
        is_available=lambda: True,
        device_count=lambda: 2,
        set_device=lambda index: None,
        mem_get_info=lambda index: (3 * 1024**3, 8 * 1024**3),
        get_device_properties=lambda index: SimpleNamespace(name=f"Fixture GPU {index}"),
    )
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=cuda, set_num_threads=lambda _: None))
    return cuda


def test_probe_uses_visible_logical_devices_and_actual_free_memory(torch_cuda):
    result = snapshot()
    assert [d["id"] for d in result["devices"]] == ["cuda:0", "cuda:1"]
    assert result["devices"][1]["free_mb"] == 3072
    torch_cuda.is_available = lambda: False
    assert snapshot() == {"devices": [], "error": "gpu_unavailable"}


def test_text_worker_probes_cuda_without_torch(monkeypatch):
    def write(pointer, value):
        pointer._obj.value = value
        return 0

    def memory(free, total):
        write(free, 3 * 1024**3)
        return write(total, 12 * 1024**3)

    released = []
    driver = SimpleNamespace(
        cuInit=lambda _: 0,
        cuDeviceGetCount=lambda count: write(count, 1),
        cuDeviceGet=lambda device, index: write(device, index),
        cuDeviceGetName=lambda name, _length, _device: write(ctypes.byref(name), b"Fixture GPU"),
        cuDevicePrimaryCtxRetain=lambda context, _device: write(context, 1),
        cuCtxSetCurrent=lambda _: 0,
        cuMemGetInfo_v2=memory,
        cuDevicePrimaryCtxRelease_v2=lambda device: released.append(device.value),
    )
    monkeypatch.setitem(sys.modules, "torch", None)
    monkeypatch.setattr(ctypes, "CDLL", lambda name: driver if name == "libcuda.so.1" else None)
    assert snapshot() == {
        "devices": [{"id": "cuda:0", "name": "Fixture GPU", "free_mb": 3072, "total_mb": 12288}]
    }
    assert released == [0]


@pytest.mark.parametrize("engine", ["sensevoice", "paraformer", "faster_whisper", "kokoro"])
def test_engine_loads_selected_cuda_device(engine, tmp_path, monkeypatch, torch_cuda):
    calls = []

    def record(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace()

    for name in [
        "model.pt",
        "config.yaml",
        "model.bin",
        "config.json",
        "tokenizer.json",
        "kokoro-v1_1-zh.pth",
        "voices/zf_001.pt",
    ]:
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"fixture")
    monkeypatch.setitem(sys.modules, "funasr", SimpleNamespace(AutoModel=record))
    monkeypatch.setitem(
        sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=lambda path, **kw: record(**kw))
    )
    monkeypatch.setitem(
        sys.modules, "ctranslate2", SimpleNamespace(get_supported_compute_types=lambda *a: {"float16"})
    )

    class KModel:
        def __init__(self, **kwargs):
            pass

        def to(self, device):
            calls.append({"model_device": device})
            return self

        def eval(self):
            return self

    monkeypatch.setitem(sys.modules, "kokoro", SimpleNamespace(KModel=KModel, KPipeline=record))
    config = (
        WhisperConfig(model_path="fixture", compute_type="float16")
        if engine == "faster_whisper"
        else KokoroConfig(model_path="fixture")
        if engine == "kokoro"
        else FunASRConfig(model_path="fixture")
    )
    SpeechEngine(engine, config.model_dump(), tmp_path, "cuda:1")
    if engine == "faster_whisper":
        assert calls[0]["device"] == "cuda"
        assert calls[0]["device_index"] == 1
        assert calls[0]["compute_type"] == "float16"
    else:
        assert calls[-1]["device"] == "cuda:1"
    if engine == "kokoro":
        assert calls[0] == {"model_device": "cuda:1"}
    torch_cuda.is_available = lambda: False
    with pytest.raises(DockError) as error:
        SpeechEngine(engine, config.model_dump(), tmp_path, "cuda:1")
    assert error.value.error["code"] == "gpu_unavailable"


async def test_probe_failure_discards_stale_metrics_and_kills_process(monkeypatch):
    provider = CudaResourceProvider()

    class Process:
        returncode = None

        async def communicate(self):
            raise TimeoutError

        def kill(self):
            self.returncode = -9

        async def wait(self):
            return self.returncode

    process = Process()
    monkeypatch.setattr(asyncio, "create_subprocess_exec", AsyncMock(return_value=process))
    provider.devices = [{"id": "cuda:0", "free_mb": 9000}]
    await provider.refresh()
    assert provider.devices == []
    assert provider.error == "gpu_probe_failed"
    assert process.returncode == -9


async def test_probe_reads_subprocess_and_cleans_up_on_cancel(tmp_path, monkeypatch):
    script = tmp_path / "probe.py"
    script.write_text(
        'import json\nprint(json.dumps({"devices":[{"id":"cuda:1","name":"Fixture","total_mb":8000,"free_mb":6000}]}))'
    )
    original = asyncio.create_subprocess_exec
    processes = []

    async def spawn(*args, **kwargs):
        process = await original(sys.executable, str(script), **kwargs)
        processes.append(process)
        return process

    monkeypatch.setattr(asyncio, "create_subprocess_exec", spawn)
    provider = CudaResourceProvider()
    await provider.refresh()
    assert provider.error is None
    assert provider.devices[0]["used_mb"] == 2000
    assert provider.devices[0]["simulated"] is False
    script.write_text("import time\ntime.sleep(30)")
    job = asyncio.create_task(provider.refresh())
    while len(processes) < 2:
        await asyncio.sleep(0.01)
    job.cancel()
    with pytest.raises(asyncio.CancelledError):
        await job
    assert processes[-1].returncode is not None


async def test_gpu_api_worker_device_propagation_and_unload(system, engine_process):  # noqa: F811
    client, _, worker = system
    device = {
        "id": "cuda:1",
        "name": "Fixture GPU",
        "total_mb": 8000,
        "free_mb": 6000,
        "used_mb": 2000,
        "simulated": False,
    }
    worker.cuda = SimpleNamespace(devices=[device], error=None, sampled_at=123, refresh=AsyncMock())
    response = await client.post(
        "/api/v1/models",
        json={
            "name": "fixture-gpu",
            "capability": "asr",
            "adapter": "local.sensevoice.asr",
            "device": "cuda:1",
            "memory_mb": 2048,
            "config": {"model_path": "good"},
            "enabled": True,
        },
    )
    assert response.status_code == 201, response.text
    model = response.json()
    # A fixture subprocess echoes the device received over the actual engine IPC.
    task = await client.post(
        "/v1/tasks", json={"model": "fixture-gpu", "capability": "asr", "parameters": {"file_id": "missing"}}
    )
    assert task.status_code != 200  # No owned audio: the existing boundary still applies.
    from test_speech import wav

    response = await client.post(
        "/v1/audio/transcriptions",
        data={"model": "fixture-gpu"},
        files={"file": ("audio.wav", wav(), "audio/wav")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["text"] == "fixture transcript cuda:1"
    await worker.publish_snapshot()
    runtime = (await client.get("/api/v1/overview")).json()["runtime"]
    assert runtime["devices"][0] == device
    assert runtime["devices"][-1]["simulated"] is True
    assert worker.adapters[model["id"]].device == "cuda:1"
    async with worker.model_locks[model["id"]]:
        await worker._unload_locked(model["id"])
    assert engine_process[-1].returncode is not None
    assert model["id"] not in worker.adapters


@pytest.mark.parametrize(
    "free,budget,active,expected",
    [
        (1000, 2048, False, "resource_exhausted"),
        (7000, 4000, True, "resource_exhausted"),
        (7000, 4000, False, None),
    ],
)
async def test_admission_evicts_only_idle_models_on_selected_device(system, free, budget, active, expected):
    _, _, worker = system
    device = {"id": "cuda:0", "total_mb": 8000, "free_mb": free}
    worker.cuda = SimpleNamespace(devices=[device], error=None, refresh=AsyncMock())
    worker.models = {
        "cpu": SimpleNamespace(device="cpu", memory_mb=0),
        "other": SimpleNamespace(device="cuda:1", memory_mb=7000),
        "same": SimpleNamespace(device="cuda:0", memory_mb=5000, load_policy="preload"),
    }
    worker.active["same"] = int(active)
    removed = []

    async def unload(key, *, automatic):
        assert automatic
        removed.append(key)
        worker.models.pop(key)

    worker._unload_locked = unload
    model = SimpleNamespace(device="cuda:0", memory_mb=budget)
    try:
        if expected:
            with pytest.raises(DockError) as error:
                await worker._ensure_capacity(model)
            assert error.value.error["code"] == expected
        else:
            await worker._ensure_capacity(model)
            assert removed == ["same"]
        assert "cpu" in worker.models and "other" in worker.models
        if active:
            assert not removed
    finally:
        worker.models.clear()


async def test_cuda_disabled_and_missing_device_fail_explicitly(system):
    _, _, worker = system
    model = SimpleNamespace(device="cuda:0", memory_mb=1000)
    with pytest.raises(DockError) as error:
        await worker._ensure_capacity(model)
    assert error.value.error["code"] == "gpu_disabled"
    worker.cuda = SimpleNamespace(devices=[], error="gpu_unavailable", refresh=AsyncMock())
    with pytest.raises(DockError) as error:
        await worker._ensure_capacity(model)
    assert error.value.error["code"] == "gpu_unavailable"


@pytest.mark.skipif(sys.platform != "linux", reason="Linux parent-death signal")
async def test_engine_exits_when_owning_worker_is_killed(tmp_path):
    # Fake engine loader pauses after initialization, with no framework or weights.
    for name in ["model.pt", "config.yaml"]:
        (tmp_path / name).write_bytes(b"fixture")
    (tmp_path / "funasr.py").write_text(
        "from pathlib import Path\nimport time\n"
        "def AutoModel(**kwargs):\n"
        " Path(kwargs['model'], 'ready').touch()\n time.sleep(60)\n"
    )
    supervisor = tmp_path / "supervisor.py"
    supervisor.write_text(
        "import json,os,subprocess,sys,time\n"
        "env={**os.environ,'MODELDock_ENGINE_PARENT_PID':str(os.getpid())}\n"
        "child=subprocess.Popen([sys.executable,'-m','modeldock.adapters.speech_engine'],"
        "stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env)\n"
        "child.stdin.write((json.dumps({'engine':'sensevoice','model_path':sys.argv[1],"
        "'config':{'ncpu':2}})+'\\n').encode());child.stdin.flush()\n"
        "print(child.pid,flush=True)\ntime.sleep(60)\n"
    )
    parent = await asyncio.create_subprocess_exec(
        sys.executable,
        str(supervisor),
        str(tmp_path),
        stdout=asyncio.subprocess.PIPE,
        env={**os.environ, "PYTHONPATH": os.pathsep.join([str(tmp_path), os.environ.get("PYTHONPATH", "")])},
    )
    child_pid = None
    try:
        assert parent.stdout
        child_pid = int(await asyncio.wait_for(parent.stdout.readline(), 5))
        async with asyncio.timeout(10):
            while not (tmp_path / "ready").exists():
                await asyncio.sleep(0.02)
        parent.kill()
        await parent.wait()
        async with asyncio.timeout(5):
            status = Path(f"/proc/{child_pid}/status")
            while status.exists() and "State:\tZ" not in status.read_text():
                await asyncio.sleep(0.02)
    finally:
        if parent.returncode is None:
            parent.kill()
            await parent.wait()
        if child_pid:
            with contextlib.suppress(ProcessLookupError):
                os.kill(child_pid, signal.SIGKILL)


async def test_slow_gpu_probe_does_not_delay_worker_heartbeat(system):
    _, _, worker = system
    provider = CudaResourceProvider()
    started = asyncio.Event()

    async def refresh():
        started.set()
        await asyncio.Event().wait()

    provider.refresh = refresh
    worker.cuda = provider
    monitor = asyncio.create_task(provider.monitor())
    try:
        await started.wait()
        before = worker.last_renewal
        async with asyncio.timeout(3):
            while worker.last_renewal == before:
                await asyncio.sleep(0.02)
        raw = await worker.redis.get("modeldock:runtime:snapshot")
        assert json.loads(raw)["gpu_error"] == "gpu_probe_pending"
    finally:
        monitor.cancel()
        await asyncio.gather(monitor, return_exceptions=True)
