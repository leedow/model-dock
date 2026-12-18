"""Exercise real admission order, transport failures and lifecycle isolation."""

import asyncio
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from conftest import poll
from modeldock.adapters.mock import MockImageAdapter
from modeldock.entities import CallLog, Model, Outbox, Task, User, uid
from modeldock.infrastructure import runtime
from modeldock.infrastructure.scheduler import ModelQueue, Pending
from modeldock.worker import Worker
from redis.exceptions import ConnectionError
from sqlalchemy import select

CHAT = {"model": "mock-chat", "messages": [{"role": "user", "content": "hello"}]}


def test_fifo_burst_limit_and_aging():
    now = time.time()
    q = ModelQueue(1)
    q.push(Pending(now, "background", False, now, now + 60))
    for i in reversed(range(10)):
        q.push(Pending(now + i, f"r{i}", True, now, now + 60))
    assert [q.take().task_id for _ in range(8)] == [f"r{i}" for i in range(8)]
    assert q.take().task_id == "background"
    q.push(Pending(now - 31, "aged", False, now, now + 60))
    assert q.take().task_id == "r8"
    assert q.take().task_id == "aged"
    assert q.take().task_id == "r9"


async def background(client, prompt):
    response = await client.post(
        "/v1/tasks", json={"model": "mock-image", "capability": "image", "parameters": {"prompt": prompt}}
    )
    assert response.status_code == 202
    assert "scheduling_class" not in response.json()
    return response.json()["id"]


async def until(predicate):
    async with asyncio.timeout(5):
        while not predicate():
            await asyncio.sleep(0.01)


async def test_busy_model_prioritizes_sync_and_never_claims_cancelled(system, monkeypatch):
    client, app, worker = system
    started, release = asyncio.Event(), asyncio.Event()
    original = MockImageAdapter.infer
    calls = []

    async def gated(adapter, payload):
        calls.append(payload["prompt"])
        if payload["prompt"] == "first":
            started.set()
            await release.wait()
        return await original(adapter, payload)

    monkeypatch.setattr(MockImageAdapter, "infer", gated)
    first = await background(client, "first")
    await asyncio.wait_for(started.wait(), 5)
    second = await background(client, "second")
    cancelled = await background(client, "cancel")
    await until(lambda: second in worker.waiting and cancelled in worker.waiting)
    row = (await client.get(f"/v1/tasks/{second}")).json()
    assert row["status"] == "queued" and row["started_at"] is None
    async with app.state.sessions() as session:
        session.add(Outbox(kind="task", target_id=second))
        await session.commit()
    await worker.recover()
    assert (await client.post(f"/v1/tasks/{cancelled}/cancel")).json()["status"] == "cancelled"
    await until(lambda: cancelled not in worker.waiting)
    realtime = asyncio.create_task(
        client.post("/v1/images/generations", json={"model": "mock-image", "prompt": "interactive"})
    )
    try:
        await until(lambda: any(item.realtime for _, item in worker.waiting.values()))
        assert calls == ["first"]
    finally:
        release.set()
    assert (await realtime).status_code == 200
    assert (await poll(client, first))["status"] == "succeeded"
    assert (await poll(client, second))["status"] == "succeeded"
    assert calls == ["first", "interactive", "second"]


async def test_cold_load_does_not_block_warm_model_and_reserves_memory(system, monkeypatch):
    client, app, worker = system
    assert (await client.post("/v1/chat/completions", json=CHAT)).status_code == 200
    original = MockImageAdapter.load
    started, release = asyncio.Event(), asyncio.Event()

    async def slow(adapter):
        started.set()
        await release.wait()
        await original(adapter)

    monkeypatch.setattr(MockImageAdapter, "load", slow)
    task_id = await background(client, "slow")
    try:
        await asyncio.wait_for(started.wait(), 5)
        assert len(worker.reservations) == 1
        reply = await asyncio.wait_for(client.post("/v1/chat/completions", json=CHAT), 2)
        assert reply.status_code == 200
        assert not release.is_set()
        worker.settings.virtual_gpu_mb = 6144
        speech = await client.post("/v1/audio/speech", json={"model": "mock-tts", "input": "test"})
        assert speech.json()["error"]["code"] == "resource_exhausted"
        assert (await client.post(f"/v1/tasks/{task_id}/cancel")).status_code == 202
        assert (await poll(client, task_id))["status"] == "cancelled"
        assert not worker.reservations
    finally:
        release.set()


async def test_lost_command_recovered_from_durable_outbox(system, monkeypatch):
    client, app, worker = system
    original = app.state.redis.xadd
    dropped = []

    async def drop(key, fields, **kwargs):
        if key == runtime.COMMAND_STREAM and fields["kind"] == "task":
            dropped.append(fields["target_id"])
            raise ConnectionError("lost notification")
        return await original(key, fields, **kwargs)

    monkeypatch.setattr(app.state.redis, "xadd", drop)
    task_id = await background(client, "recover")
    assert dropped == [task_id]
    assert (await poll(client, task_id))["status"] == "succeeded"
    async with app.state.sessions() as session:
        assert await session.scalar(select(Outbox.delivered).where(Outbox.target_id == task_id))


@pytest.mark.parametrize("failure", ["read", "publish", "late_listener"])
async def test_result_delivery_fallback_preserves_success_and_output(system, monkeypatch, failure):
    client, app, _ = system
    redis = app.state.redis
    original_read = redis.xread
    original_publish = runtime.publish_event
    published = asyncio.Event()
    reads = []

    async def read(streams, **kwargs):
        if any(key.startswith("modeldock:events:") for key in streams):
            reads.append(streams)
            if failure == "read":
                raise ConnectionError("no event reads")
            if failure == "late_listener":
                await asyncio.wait_for(published.wait(), 3)
        return await original_read(streams, **kwargs)

    async def publish(redis, task_id, event):
        if failure == "publish":
            raise ConnectionError("no terminal write")
        await original_publish(redis, task_id, event)
        published.set()

    monkeypatch.setattr(redis, "xread", read)
    monkeypatch.setattr(runtime, "publish_event", publish)
    response = await client.post("/v1/audio/speech", json={"model": "mock-tts", "input": "test"})
    assert response.status_code == 200 and response.content.startswith(b"RIFF")
    assert reads and list(reads[0].values()) == ["0-0"]
    if failure == "late_listener":
        assert len(reads) == 1
    async with app.state.sessions() as session:
        task = await session.scalar(select(Task))
        assert task.status == "succeeded" and task.scheduling_class == "realtime"
        assert (await client.get(task.result["files"][0]["url"])).content == response.content


async def test_asr_rejection_does_not_publish_recording(system):
    from test_speech import wav

    client, app, _ = system
    response = await client.post(
        "/v1/audio/transcriptions",
        data={"model": "unknown"},
        files={"file": ("speech.wav", wav(), "audio/wav")},
    )
    assert response.status_code == 404
    assert (await client.get("/v1/files")).json()["total"] == 0
    assert not list(app.state.storage.root.iterdir())


async def test_sync_disconnect_cancels_inflight_work(system, monkeypatch):
    from modeldock.api.inference import synchronous
    from modeldock.errors import DockError
    from modeldock.security import Principal
    from starlette.requests import Request

    client, app, worker = system
    started = asyncio.Event()

    async def hold(adapter, payload):
        started.set()
        await asyncio.Event().wait()

    async def receive():
        await started.wait()
        return {"type": "http.disconnect"}

    monkeypatch.setattr(MockImageAdapter, "infer", hold)
    async with app.state.sessions() as session:
        user = await session.scalar(select(User).where(User.role == "admin"))
    request = Request({"type": "http", "app": app, "state": {"request_id": "disconnect"}}, receive)
    with pytest.raises(DockError) as exc:
        await asyncio.wait_for(
            synchronous(
                request,
                Principal(user.id, user.username, user.role, set()),
                "mock-image",
                "image",
                {"prompt": "disconnect"},
            ),
            5,
        )
    assert exc.value.error["code"] == "cancelled"
    assert (await poll(client, request.state.task_id))["status"] == "cancelled"
    await until(lambda: not worker.jobs)
    assert not any(worker.active.values())


async def test_expired_queued_request_never_invokes_engine(system, monkeypatch):
    client, app, worker = system
    calls = []

    async def fail_if_called(*args):
        calls.append(True)
        raise AssertionError("expired inference")

    monkeypatch.setattr(MockImageAdapter, "infer", fail_if_called)
    async with worker.dispatch_lock:
        task_id = await background(client, "expired")
        async with app.state.sessions() as session:
            task = await session.get(Task, task_id)
            task.created_at = time.time() - 600
            await session.commit()
    result = await poll(client, task_id)
    assert result["status"] == "failed" and result["error"]["code"] == "timeout"
    assert not calls


async def test_claim_timeout_recovers_after_outbox_ack(system, monkeypatch):
    client, app, worker = system
    sessions = worker.sessions
    timed_out = asyncio.Event()
    calls = []
    infer = MockImageAdapter.infer

    @asynccontextmanager
    async def faulty_sessions():
        async with sessions() as session:
            scalar = session.scalar

            async def fail_once(stmt, *args, **kwargs):
                result = await scalar(stmt, *args, **kwargs)
                if not timed_out.is_set() and isinstance(result, Task) and result.status == "running":
                    timed_out.set()
                    raise TimeoutError("database timeout before claim commit")
                return result

            session.scalar = fail_once
            yield session

    async def count(adapter, payload):
        calls.append(payload["prompt"])
        return await infer(adapter, payload)

    monkeypatch.setattr(worker, "sessions", faulty_sessions)
    monkeypatch.setattr(MockImageAdapter, "infer", count)
    task_id = await background(client, "retry claim")
    await asyncio.wait_for(timed_out.wait(), 5)
    result = await poll(client, task_id)
    assert result["status"] == "succeeded"
    assert calls == ["retry claim"]
    async with app.state.sessions() as session:
        model = await session.scalar(select(Model).where(Model.name == "mock-image"))
        assert model.active == 0
        assert await session.scalar(select(Outbox.delivered).where(Outbox.target_id == task_id))


@pytest.fixture
async def manual_worker(system):
    """Control the recovery and maintenance ticks without racing the periodic services."""
    client, app, worker = system
    worker.stop.set()
    async with asyncio.timeout(5):
        while await worker.redis.get(runtime.LEASE_KEY):
            await asyncio.sleep(0.01)
    fresh = Worker(app.state.sessions, worker.redis, worker.settings, app.state.storage)
    await fresh.start()
    await fresh.restore_models()
    return client, fresh


async def seed_tasks(worker, count, *, expired=False):
    async with worker.sessions() as session:
        model = await session.scalar(select(Model).where(Model.name == "mock-image"))
        user_id = await session.scalar(select(User.id))
        created = time.time() - 2 - (7 * 86400 if expired else 0)
        messages = []
        for i in range(count):
            timestamp = created + i / 1000
            task = Task(
                id=uid(),
                user_id=user_id,
                model_id=model.id,
                model_name=model.name,
                capability="image",
                request_id=uid(),
                payload={"prompt": str(i)},
                created_at=timestamp,
                expires_at=timestamp + 7 * 86400,
                status="cancelled" if expired else "queued",
                finished_at=timestamp + 0.1 if expired else None,
                scheduling_class="realtime" if i == count - 1 else "background",
            )
            session.add(task)
            if not expired:
                message = Outbox(kind="task", target_id=task.id, created_at=timestamp)
                messages.append(message)
                session.add(message)
        await session.commit()
        return messages


@pytest.mark.parametrize("hinted", [False, True])
async def test_admission_sees_realtime_beyond_first_page(manual_worker, hinted):
    _, worker = manual_worker
    messages = await seed_tasks(worker, 101 if hinted else 501)
    order = []

    async def execute(item):
        order.append(item.task_id)

    worker.execute = execute
    if hinted:
        await worker.dispatch_outbox({row.id: row.created_at for row in messages[:100]})
    else:
        await worker.recover()
    await until(lambda: not worker.jobs)
    assert order == [messages[-1].target_id, *(row.target_id for row in messages[:-1])]


async def test_delayed_drain_cannot_unload_reenabled_model(manual_worker):
    client, worker = manual_worker
    async with worker.sessions() as session:
        model_id = await session.scalar(select(Model.id).where(Model.name == "mock-chat"))
    path = f"/api/v1/models/{model_id}/"
    for action in ("disable", "enable", "load"):
        assert (await client.post(path + action)).status_code == 202
    # The load hint arrived first. Recovery will replay the missed drain.
    await worker.control("load", model_id)
    loaded = worker.adapters[model_id]
    await worker.recover()
    await asyncio.gather(*worker.controls)
    assert worker.adapters.get(model_id) is loaded
    async with worker.sessions() as session:
        assert (await session.get(Model, model_id)).state == "ready"
    assert (await client.post(path + "disable")).status_code == 202
    await worker.recover()
    await asyncio.gather(*worker.controls)
    assert model_id not in worker.adapters


async def test_expired_tasks_survive_until_missing_logs_are_backfilled(manual_worker):
    _, worker = manual_worker
    await seed_tasks(worker, 105, expired=True)
    async with worker.sessions() as session:
        ids = set(await session.scalars(select(Task.id)))
    assert len(ids) == 105
    for _ in range(2):
        await worker.maintenance()
        async with worker.sessions() as session:
            remaining = set(await session.scalars(select(Task.id)))
            logged = set(await session.scalars(select(CallLog.id)))
        assert logged | remaining == ids
    assert logged == ids and not remaining


async def test_cuda_probe_includes_pending_allocation(manual_worker, monkeypatch):
    _, worker = manual_worker
    device = {"id": "cuda:0", "total_mb": 16000, "free_mb": 16000}
    worker.cuda = SimpleNamespace(devices=[device], refresh=AsyncMock())
    async with worker.sessions() as session:
        first = await session.scalar(select(Model).where(Model.name == "mock-image"))
        second = await session.scalar(select(Model).where(Model.name == "mock-chat"))
        first.device = second.device = device["id"]
        first.memory_mb, second.memory_mb = 6000, 5000
        await session.commit()

    allocated, release = asyncio.Event(), asyncio.Event()

    async def health(adapter):
        device["free_mb"] -= first.memory_mb
        allocated.set()
        await release.wait()
        return True

    monkeypatch.setattr(MockImageAdapter, "health", health)
    async with asyncio.timeout(5), asyncio.TaskGroup() as group:
        group.create_task(worker.load(first))
        await allocated.wait()
        other = group.create_task(worker.load(second))
        try:
            await until(lambda: worker.cuda.refresh.await_count >= 2)
            assert not other.done()
            assert not worker.device_locks[first.device].locked()
        finally:
            release.set()
    assert worker.cuda.refresh.await_count >= 3
    assert set(worker.adapters) == {first.id, second.id}
    assert not worker.reservations
    for model in (first, second):
        await worker._unload_locked(model.id)


async def test_cancel_during_load_rollback_preserves_cancellation(manual_worker, monkeypatch):
    _, worker = manual_worker
    sessions = worker.sessions
    async with sessions() as session:
        model = await session.scalar(select(Model).where(Model.name == "mock-image"))

    @asynccontextmanager
    async def rollback_loading():
        async with sessions() as session:
            commit = session.commit

            async def cancel_loading():
                if any(isinstance(row, Model) and row.state == "loading" for row in session.dirty):
                    await session.rollback()
                    raise asyncio.CancelledError
                await commit()

            session.commit = cancel_loading
            yield session

    monkeypatch.setattr(worker, "sessions", rollback_loading)
    with pytest.raises(asyncio.CancelledError):
        await worker.load(model)
    assert not worker.reservations and not worker.adapters
