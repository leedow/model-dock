"""Policy lifecycle on isolated stores. Engine subprocesses only run test fixtures."""

import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from modeldock import worker as runtime
from modeldock.adapters.speech import SenseVoiceAdapter
from modeldock.entities import Model, Outbox
from modeldock.errors import DockError
from sqlalchemy import select
from test_runtime_scheduling import manual_worker  # noqa: F401
from test_speech import engine_process, wav  # noqa: F401

BASE = "/api/v1/models"
LOCAL = dict(
    name="local-test",
    adapter="local.sensevoice.asr",
    capability="asr",
    device="cpu",
    config={"model_path": "good"},
    enabled=True,
    idle_seconds=600,
)


async def create(client, policy="resident", **fields):
    response = await client.post(BASE, json={**LOCAL, "load_policy": policy, **fields})
    assert response.status_code == 201, response.text
    assert {"control_id", "runtime_worker_id"}.isdisjoint(response.json())
    return response.json()["id"]


async def wait_state(client, key, state):
    async with asyncio.timeout(6):
        while True:
            models = (await client.get(BASE)).json()["data"]
            model = next(m for m in models if m["id"] == key)
            if model["state"] == state:
                return model
            await asyncio.sleep(0.025)


async def transcribe(client):
    return await client.post(
        "/v1/audio/transcriptions",
        data={"model": LOCAL["name"]},
        files={"file": ("sample.wav", wav(), "audio/wav")},
    )


async def test_contract_and_legacy_update(system):
    client, _, _ = system
    descriptors = (await client.get("/api/v1/adapters")).json()["data"]
    assert {d["name"] for d in descriptors if d["supports_load_policy"]} == {
        "local.sensevoice.asr",
        "local.paraformer.asr",
        "local.faster_whisper.asr",
        "local.pronunciada.pronunciation",
        "local.kokoro.tts",
        "local.llama_cpp.chat",
    }
    assert (await client.post(BASE, json={**LOCAL, "load_policy": "always"})).status_code == 422
    for adapter in ("mock.asr", "edge.tts"):
        response = await client.post(
            BASE,
            json={
                "name": "bad-policy",
                "adapter": adapter,
                "capability": "asr" if adapter == "mock.asr" else "tts",
                "load_policy": "resident",
            },
        )
        assert response.json()["error"]["code"] == "unsupported_load_policy"
    key = await create(client, enabled=False)
    response = await client.put(f"{BASE}/{key}", json={**LOCAL, "enabled": False, "idle_seconds": 21})
    assert response.json()["load_policy"] == "resident"
    assert response.json()["state"] == "unloaded"
    assert (await client.get(BASE)).json()["data"][0]["load_policy"] == "on_demand"


@pytest.mark.usefixtures("engine_process")
async def test_policy_update_and_idle_release(system):
    client, _, worker = system
    key = await create(client, "on_demand")
    assert key not in worker.adapters
    path = f"{BASE}/{key}"
    res = await client.put(path, json={**LOCAL, "load_policy": "preload"})
    assert res.json()["state"] == "loading"
    await wait_state(client, key, "ready")
    worker.last_used[key] -= 601
    await worker.maintain_models()
    await worker.maintain_models()
    await wait_state(client, key, "unloaded")
    assert key not in worker.adapters
    assert (await transcribe(client)).status_code == 200
    assert (await client.post(path + "/unload")).status_code == 202
    await wait_state(client, key, "unloaded")
    assert (await client.put(path, json={**LOCAL, "load_policy": "resident"})).status_code == 200
    await wait_state(client, key, "ready")
    worker.last_used[key] -= 601
    await worker.maintain_models()
    assert key in worker.adapters
    assert (await client.post(path + "/unload")).json()["error"]["code"] == "resident_requires_disable"
    assert (await client.post(path + "/disable")).status_code == 202
    assert not (await wait_state(client, key, "unloaded"))["enabled"]
    assert (await transcribe(client)).status_code == 409
    assert (await client.post(path + "/enable")).status_code == 202
    assert (await wait_state(client, key, "ready"))["load_policy"] == "resident"


async def restart(worker):
    await worker.redis.delete(runtime.LEASE_KEY)
    fresh = runtime.Worker(worker.sessions, worker.redis, worker.settings, worker.storage)
    await fresh.start()
    await fresh.restore_models()
    return fresh


async def test_restore_after_restart_and_dead_engine(manual_worker, engine_process):  # noqa: F811
    client, worker = manual_worker
    preload = await create(client, "preload", name="pre")
    resident = await create(client)
    await create(client, "on_demand", name="cold")
    await create(client, "resident", enabled=False, name="disabled")
    worker = await restart(worker)
    try:
        assert list(worker.adapters) == [resident, preload]
        engine_process[0].kill()
        await engine_process[0].wait()
        await worker.maintain_models()
        async with worker.sessions() as session:
            model = await session.get(Model, resident)
        await asyncio.gather(worker.load(model), *worker.controls)
        assert len(engine_process) == 3
        assert await worker.adapters[resident].health()
    finally:
        for key in list(worker.adapters):
            await worker._unload_locked(key)


async def test_bounded_recovery_and_manual_retry(manual_worker, monkeypatch, engine_process):  # noqa: F811
    client, worker = manual_worker
    key = await create(client)
    now = 1000
    clock = SimpleNamespace(time=lambda: now, monotonic=time.monotonic)
    monkeypatch.setattr(runtime, "time", clock)
    starts = []
    original = SenseVoiceAdapter.load

    async def broken(adapter):
        starts.append(now)
        raise DockError("Engine unavailable", "speech_engine_error", 503)

    monkeypatch.setattr(SenseVoiceAdapter, "load", broken)
    async with worker.sessions() as session:
        model = await session.get(Model, key)
    await worker.recover()
    await asyncio.gather(*worker.controls)
    for count, delay in enumerate([10, 30, 60]):
        row = await wait_state(client, key, "error")
        assert row["next_load_retry_at"] == now + delay
        assert row["load_retry_count"] == count
        for _ in range(3):
            with pytest.raises(DockError) as e:
                await worker.load(model)
            assert e.value.error["code"] == "model_retry_pending"
        now += delay
        await worker.maintain_models()
        await asyncio.gather(*worker.controls)
    assert starts == [1000, 1010, 1040, 1100]
    row = await wait_state(client, key, "error")
    assert row["next_load_retry_at"] is None and row["load_retry_count"] == 3
    worker = await restart(worker)
    with pytest.raises(DockError) as e:
        await worker.load(model)
    assert e.value.error["code"] == "model_load_failed"
    assert len(starts) == 4
    monkeypatch.setattr(SenseVoiceAdapter, "load", original)
    await client.post(f"{BASE}/{key}/load")
    await worker.recover()
    await asyncio.gather(*worker.controls)
    assert (await wait_state(client, key, "ready"))["load_retry_count"] == 0
    await worker._unload_locked(key)
    assert len(engine_process) == 1


@pytest.mark.usefixtures("engine_process")
async def test_missing_files_stop_and_disable_for_edit(system):
    client, _, worker = system
    key = await create(client, config={"model_path": "missing"})
    row = await wait_state(client, key, "error")
    assert row["next_load_retry_at"] is None and row["last_error"]
    assert (await transcribe(client)).json()["error"]["code"] == "model_load_failed"
    assert not worker.reservations
    await client.post(f"{BASE}/{key}/disable")
    await wait_state(client, key, "unloaded")
    assert (await client.put(f"{BASE}/{key}", json=LOCAL)).status_code == 200
    await wait_state(client, key, "ready")


async def test_single_load_survives_cancel_and_serves_queued_request(system, engine_process, monkeypatch):  # noqa: F811
    client, _, worker = system
    started, go = asyncio.Event(), asyncio.Event()
    original = SenseVoiceAdapter.load

    async def slow(adapter):
        started.set()
        await go.wait()
        await original(adapter)

    monkeypatch.setattr(SenseVoiceAdapter, "load", slow)
    key = await create(client)
    await asyncio.wait_for(started.wait(), 3)
    first = asyncio.create_task(transcribe(client))
    second = asyncio.create_task(transcribe(client))
    try:
        async with asyncio.timeout(4):
            while not worker.waiting or worker.load_waiters.get(key, 0) < 2:
                await asyncio.sleep(0.01)
        worker.cancel(next(iter(worker.jobs)))
        async with asyncio.timeout(4):
            while not (first.done() or second.done()):
                await asyncio.sleep(0.01)
        assert key in worker.loading
    finally:
        go.set()
    responses = await asyncio.gather(first, second)
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert len(engine_process) == 1


async def test_disable_while_loading_and_stale_drain(system, engine_process):  # noqa: F811
    client, _, worker = system
    key = await create(client, config={"model_path": "slow-load"})
    async with asyncio.timeout(4):
        while not engine_process:
            await asyncio.sleep(0.02)
    await client.post(f"{BASE}/{key}/disable")
    await wait_state(client, key, "unloaded")
    assert engine_process[0].returncode is not None
    async with worker.sessions() as session:
        command = await session.scalar(
            select(Outbox.id).where(Outbox.target_id == key, Outbox.kind == "drain")
        )
    await client.put(f"{BASE}/{key}", json=LOCAL)
    await wait_state(client, key, "ready")
    await worker.control("drain", key, command)
    assert key in worker.adapters and len(engine_process) == 2


async def test_resident_gpu_protection(manual_worker, engine_process):  # noqa: F811
    client, worker = manual_worker
    device = {"id": "cuda:0", "total_mb": 12288, "free_mb": 12288}
    worker.cuda = SimpleNamespace(devices=[device], refresh=AsyncMock(), error=None)
    for name, mb, policy in (("a", 1024, "resident"), ("b", 2048, "resident"), ("c", 8192, "preload")):
        key = await create(client, policy, name=name, memory_mb=mb, device="cuda:0")
        await worker.control("load", key)
    assert len(worker.adapters) == 3
    key = await create(client, "on_demand", name="large", memory_mb=10240, device="cuda:0")
    async with worker.sessions() as session:
        model = await session.get(Model, key)
    with pytest.raises(DockError) as err:
        await worker.load(model)
    assert err.value.error["code"] == "resource_exhausted"
    assert {m.name for m in worker.models.values()} == {"a", "b"}
    assert not worker.reservations
    for key in list(worker.adapters):
        await worker._unload_locked(key)
    assert all(p.returncode is not None for p in engine_process)


@pytest.mark.usefixtures("engine_process")
async def test_preload_failure_then_first_request_and_resident_drain(system, monkeypatch):
    client, _, worker = system
    original = SenseVoiceAdapter.load
    attempts = 0

    async def fail_once(adapter):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise DockError("Temporary engine error", "speech_engine_error", 503)
        await original(adapter)

    monkeypatch.setattr(SenseVoiceAdapter, "load", fail_once)
    key = await create(client, "preload")
    assert (await wait_state(client, key, "error"))["next_load_retry_at"] is None
    await worker.maintain_models()
    assert attempts == 1
    assert (await transcribe(client)).status_code == 200
    assert attempts == 2
    path = f"{BASE}/{key}"
    await client.post(path + "/disable")
    await wait_state(client, key, "unloaded")
    await client.put(path, json={**LOCAL, "load_policy": "resident"})
    await wait_state(client, key, "ready")
    started, release = asyncio.Event(), asyncio.Event()
    infer = SenseVoiceAdapter.infer

    async def gate(adapter, payload):
        started.set()
        await release.wait()
        return await infer(adapter, payload)

    monkeypatch.setattr(SenseVoiceAdapter, "infer", gate)
    call = asyncio.create_task(transcribe(client))
    try:
        await asyncio.wait_for(started.wait(), 3)
        await client.post(path + "/disable")
        assert key in worker.adapters
        assert (await transcribe(client)).status_code == 409
    finally:
        release.set()
    assert (await call).status_code == 200
    await wait_state(client, key, "unloaded")


async def test_pending_recovery_pauses_requests_and_disable_cancels_retry(system, monkeypatch):
    client, _, worker = system
    load = AsyncMock(side_effect=DockError("Temporary failure", "speech_engine_error", 503))
    monkeypatch.setattr(SenseVoiceAdapter, "load", load)
    key = await create(client)
    await wait_state(client, key, "error")
    results = await asyncio.gather(*(transcribe(client) for _ in range(4)))
    assert all(r.status_code == 503 and r.json()["error"]["code"] == "model_retry_pending" for r in results)
    await client.post(f"{BASE}/{key}/disable")
    assert (await wait_state(client, key, "unloaded"))["next_load_retry_at"] is None
    await worker.maintain_models()
    assert load.await_count == 1


@pytest.mark.usefixtures("engine_process")
async def test_retry_stability_and_timeout_only_detaches_waiter(manual_worker, monkeypatch):  # noqa: F811
    client, worker = manual_worker
    monkeypatch.setattr(runtime, "RETRY_DELAYS", (0, 0, 0))
    now = 1000
    monkeypatch.setattr(runtime, "time", SimpleNamespace(time=time.time, monotonic=lambda: now))
    trigger, go = asyncio.Event(), asyncio.Event()
    original = SenseVoiceAdapter.load
    attempts = 0

    async def fail_then_load(adapter):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise DockError("Temporary failure", "speech_engine_error", 503)
        trigger.set()
        await go.wait()
        await original(adapter)

    monkeypatch.setattr(SenseVoiceAdapter, "load", fail_then_load)
    key = await create(client)
    await worker.control("load", key)
    await worker.maintain_models()
    await asyncio.wait_for(trigger.wait(), 3)
    async with worker.sessions() as session:
        row = await session.get(Model, key)
    assert row.load_retry_count == 1
    try:
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(worker.load(row), 0.02)
    finally:
        go.set()
    await asyncio.gather(*worker.controls)
    ready = await wait_state(client, key, "ready")
    assert ready["load_retry_count"] == 1 and ready["last_error"] is None and attempts == 2
    now += 60
    await worker.maintain_models()
    assert (await wait_state(client, key, "ready"))["load_retry_count"] == 0
    await worker._unload_locked(key)


@pytest.mark.parametrize("policy", ["resident", "preload", "on_demand"])
async def test_queued_requests_during_load(system, monkeypatch, policy):
    client, _, worker = system
    started, release = asyncio.Event(), asyncio.Event()
    attempts = 0

    async def gated(adapter):
        nonlocal attempts
        attempts += 1
        started.set()
        await release.wait()
        raise DockError("Engine unavailable", "speech_engine_error", 503)

    monkeypatch.setattr(SenseVoiceAdapter, "load", gated)
    key = await create(client, policy)
    path = f"{BASE}/{key}"
    requests = [asyncio.create_task(transcribe(client)) for _ in range(4)]
    try:
        async with asyncio.timeout(6):
            await started.wait()
            while len(worker.waiting) < 3 or worker.load_waiters.get(key, 0) < (
                1 if policy == "on_demand" else 2
            ):
                await asyncio.sleep(0.01)
            if policy == "resident":
                assert (await client.post(path + "/disable")).status_code == 202
            else:
                release.set()
            responses = await asyncio.gather(*requests)
    finally:
        release.set()
        await asyncio.gather(*requests, return_exceptions=True)
    assert attempts == 1
    if policy == "resident":
        assert all(r.status_code == 409 for r in responses)
        await worker.maintain_models()
        row = await wait_state(client, key, "unloaded")
        assert not row["enabled"] and not row["active"]
        assert (await client.put(path, json={**LOCAL, "enabled": False})).status_code == 200
    else:
        assert all(
            r.status_code == 503 and r.json()["error"]["code"] == "speech_engine_error" for r in responses
        )
        assert (await transcribe(client)).status_code == 503
        assert attempts == 2


async def test_lease_takeover_during_shutdown(system, engine_process):  # noqa: F811
    client, app, old = system
    key = await create(client)
    await wait_state(client, key, "ready")
    async with asyncio.timeout(5):
        while key not in old.adapters:
            await asyncio.sleep(0.01)
    successor = runtime.Worker(app.state.sessions, old.redis, old.settings, app.state.storage)
    # Hold shutdown until the successor has already published its ready state.
    async with old.model_locks[key]:
        await old.redis.delete(runtime.LEASE_KEY)
        await successor.start()
        await successor.restore_models()
        await wait_state(client, key, "ready")
        old.stop.set()
    try:
        async with asyncio.timeout(5):
            while key in old.adapters:
                await asyncio.sleep(0.01)
        assert engine_process[0].returncode is not None
        assert await successor.adapters[key].health()
        assert (await client.put(f"{BASE}/{key}", json=LOCAL)).status_code == 409
        await wait_state(client, key, "ready")
    finally:
        await successor._unload_locked(key)


async def test_repeated_resident_exits_share_retry_budget(manual_worker, monkeypatch, engine_process):  # noqa: F811
    client, worker = manual_worker
    now = 1000
    monkeypatch.setattr(runtime, "time", SimpleNamespace(time=lambda: now, monotonic=lambda: now))
    key = await create(client)
    await worker.control("load", key)

    async def tick():
        await worker.maintain_models()
        await asyncio.gather(*worker.controls)

    async def crash():
        process = worker.adapters[key].process
        process.kill()
        await process.wait()
        await tick()

    try:
        await crash()
        assert len(engine_process) == 2
        for count, delay in enumerate((10, 30, 60)):
            await crash()
            row = await wait_state(client, key, "error")
            assert row["next_load_retry_at"] == now + delay and row["load_retry_count"] == count
            await tick()
            assert len(engine_process) == count + 2
            now += delay
            await tick()
            assert (await wait_state(client, key, "ready"))["load_retry_count"] == count + 1
        await crash()
        assert (await wait_state(client, key, "error"))["next_load_retry_at"] is None
        now += 600
        await tick()
        assert len(engine_process) == 5 and key not in worker.adapters
    finally:
        if key in worker.adapters:
            await worker._unload_locked(key)


async def test_reconcile_disabled_load_without_an_instance(manual_worker):  # noqa: F811
    client, worker = manual_worker
    key = await create(client)
    await client.post(f"{BASE}/{key}/disable")
    # Simulate a missed drain before an adapter was ever installed.
    await worker.maintain_models()
    assert (await wait_state(client, key, "unloaded"))["enabled"] is False
    assert (await client.put(f"{BASE}/{key}", json={**LOCAL, "enabled": False})).status_code == 200


async def test_old_worker_cannot_claim_new_model(manual_worker, engine_process):  # noqa: F811
    client, old = manual_worker
    current = await restart(old)
    key = await create(client)
    await old.control("load", key)
    assert not engine_process
    await current.control("load", key)
    try:
        assert await current.adapters[key].health()
        await old._unload_locked(key)
        assert (await wait_state(client, key, "ready"))["enabled"]
    finally:
        await current._unload_locked(key)


async def test_interrupted_inference_does_not_spend_resident_retries(system, engine_process, monkeypatch):  # noqa: F811
    client, _, worker = system
    key = await create(client)
    await wait_state(client, key, "ready")
    reading = asyncio.Event()
    original = SenseVoiceAdapter._read

    async def hold_response(adapter):
        if adapter.loaded:
            reading.set()
            await asyncio.Event().wait()
        return await original(adapter)

    with monkeypatch.context() as patch:
        patch.setattr(SenseVoiceAdapter, "_read", hold_response)
        for _ in range(2):
            reading.clear()
            pending = asyncio.create_task(transcribe(client))
            await asyncio.wait_for(reading.wait(), 4)
            worker.cancel(next(iter(worker.jobs)))
            assert (await asyncio.wait_for(pending, 4)).status_code == 409
    assert (await transcribe(client)).status_code == 200
    assert len(engine_process) == 3
    assert (await wait_state(client, key, "ready"))["load_retry_count"] == 0
