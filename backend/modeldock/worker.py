"""Single-owner asynchronous runtime. PostgreSQL is authoritative; Redis is transport."""

import asyncio
import contextlib
import json
import logging
import signal
import time
from collections import defaultdict
from collections.abc import Awaitable, Callable, Coroutine
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from pydantic import ValidationError
from redis.asyncio import Redis
from sqlalchemy import and_, case, delete, func, select, update

from modeldock.adapters import REGISTRY
from modeldock.adapters.base import BaseAdapter, ExecutionContext, InputFile, StreamEvent, execution_context
from modeldock.adapters.llama_chat import LlamaChatAdapter
from modeldock.adapters.remote import RemoteAdapter
from modeldock.adapters.speech import LocalSpeechAdapter
from modeldock.config import get_settings
from modeldock.db import Session
from modeldock.entities import CallLog, Model, Outbox, StoredFile, Task, WebSession, uid
from modeldock.errors import DockError
from modeldock.infrastructure.resources import CudaResourceProvider, MockResourceProvider
from modeldock.infrastructure.runtime import (
    COMMAND_STREAM,
    LEASE_KEY,
    SNAPSHOT_KEY,
    notify_terminal,
    publish_event,
    wake,
)
from modeldock.infrastructure.scheduler import ModelQueue, Pending
from modeldock.infrastructure.storage import LocalFileStorage
from modeldock.services.files import file_is_busy, input_file_ids, public_file, save_file
from modeldock.services.model_downloads import DownloadManager
from modeldock.services.providers import adapter_config, decrypt_key, lock_model
from modeldock.services.tasks import TERMINAL, record_task_log

logger = logging.getLogger("modeldock.worker")


RETRY_DELAYS = (10, 30, 60)
RECOVERY_STABLE_SECONDS = 60
PERMANENT_LOAD_ERRORS = {
    "speech_dependencies_missing",
    "model_files_missing",
    "llama_weights_invalid",
    "llama_engine_missing",
    "unsupported_compute_type",
    "gpu_disabled",
    "invalid_adapter",
    "adapter_not_implemented",
    "validation_error",
}


@dataclass(frozen=True)
class LoadFailure:
    """Replay a failed initialization to queued callers without retaining a traceback."""

    control_id: str | None
    failed_at: float
    error: dict[str, Any]
    status: int

    def check(self, model: Model, created_at: float) -> None:
        if self.control_id != model.control_id or created_at > self.failed_at:
            return
        if self.error["code"] == "timeout":
            raise TimeoutError
        raise DockError(
            self.error["message"], self.error["code"], self.status, self.error["param"], self.error["type"]
        )


class Worker:
    def __init__(self, sessions: Any, redis: Any, settings: Any, storage: Any):
        self.sessions, self.redis, self.settings, self.storage = sessions, redis, settings, storage
        self.id = uid()
        self.state = SimpleNamespace(sessions=sessions, redis=redis, settings=settings, storage=storage)
        self.adapters: dict[str, BaseAdapter] = {}
        self.models: dict[str, Model] = {}
        self.active: dict[str, int] = defaultdict(int)
        self.last_used: dict[str, float] = {}
        self.model_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self.device_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self.reservations: dict[str, Model] = {}
        self.reservation_changes: dict[str, asyncio.Event] = {}
        self.queues: dict[str, ModelQueue] = {}
        self.waiting: dict[str, tuple[str, Pending]] = {}
        self.draining: dict[str, asyncio.Event] = {}
        self.dispatch_lock = asyncio.Lock()
        self.cancellable: set[str] = set()
        self.cancel_pending: set[str] = set()
        self.jobs: dict[str, asyncio.Task[None]] = {}
        self.finalizers: set[asyncio.Task[None]] = set()
        self.loading: dict[str, asyncio.Task[BaseAdapter | None]] = {}
        self.load_waiters: dict[str, int] = defaultdict(int)
        self.recovering_until: dict[str, float] = {}
        self.load_failures: dict[str, LoadFailure] = {}
        self.controls: set[asyncio.Task[None]] = set()
        self.restoring = False
        self.stop = asyncio.Event()
        self.resources = MockResourceProvider(settings.virtual_gpu_mb)
        self.cuda = CudaResourceProvider() if settings.gpu_enabled else None
        self.last_renewal = time.monotonic()

    async def start(self) -> None:
        acquired = await self.redis.set(LEASE_KEY, self.id, nx=True, ex=self.settings.worker_lease_seconds)
        if not acquired:
            raise RuntimeError("Another Runtime Worker owns this deployment; v1 supports one worker")
        self.last_renewal = time.monotonic()
        # Fence the predecessor in the same transaction that takes over its models.
        async with self.sessions() as session:
            # A restart must not reset an exhausted recovery loop or a pending backoff.
            keep_error = and_(
                Model.enabled.is_(True), Model.load_policy == "resident", Model.state == "error"
            )
            automatic = and_(Model.enabled.is_(True), Model.load_policy.in_(["resident", "preload"]))
            await session.execute(
                update(Model).values(
                    state=case((keep_error, "error"), (automatic, "loading"), else_="unloaded"),
                    active=0,
                    control_id=self.id,
                    runtime_worker_id=self.id,
                )
            )
            # Control commands are obsolete after restart; only tasks are recovered.
            await session.execute(update(Outbox).where(Outbox.kind != "task").values(delivered=True))
            lost = list(
                await session.scalars(
                    update(Task)
                    .where(Task.status == "running")
                    .values(
                        status="failed",
                        finished_at=time.time(),
                        error={
                            "message": "Runtime lost during inference; retry explicitly",
                            "type": "server_error",
                            "param": None,
                            "code": "worker_lost",
                        },
                    )
                    .returning(Task.id)
                )
            )
            if await self.redis.get(LEASE_KEY) != self.id:
                raise RuntimeError("Runtime lease expired during startup")
            await session.commit()
        self.restoring = True
        if lost:
            self.finalize(self.notify_lost(lost))
        await self.publish_snapshot()

    async def notify_lost(self, lost: list[str]) -> None:
        for task_id in lost:
            await notify_terminal(self.redis, task_id, "failed")

    async def publish_snapshot(self) -> None:
        used = sum(m.memory_mb for m in self.models.values() if m.device == "virtual:0")
        snapshot = self.resources.snapshot(used)
        if self.cuda:
            snapshot["devices"] = self.cuda.devices + snapshot["devices"]
            snapshot["simulated"] = not bool(self.cuda.devices)
            snapshot["gpu_error"] = self.cuda.error
            snapshot["gpu_sampled_at"] = self.cuda.sampled_at
        snapshot["gpu_enabled"] = self.cuda is not None
        snapshot.update(online=True, worker_id=self.id, heartbeat=time.time(), loaded=len(self.adapters))
        await self.redis.set(SNAPSHOT_KEY, json.dumps(snapshot), ex=self.settings.worker_lease_seconds)

    async def _bind_runtime(self, model: Model) -> None:
        # Models created after startup have no owner yet. Check the lease once,
        # under the row lock, before binding their first runtime transaction.
        if model.runtime_worker_id == self.id:
            return
        if model.runtime_worker_id is not None or await self.redis.get(LEASE_KEY) != self.id:
            raise DockError("Worker ownership changed", "worker_lost", 503)
        model.runtime_worker_id = self.id

    async def _release_local(self, key: str) -> None:
        if adapter := self.adapters.get(key):
            await adapter.unload()
        self.adapters.pop(key, None)
        self.models.pop(key, None)
        self.last_used.pop(key, None)
        self.recovering_until.pop(key, None)

    async def _unload_locked(
        self,
        model_id: str,
        *,
        disabled_only: bool = False,
        command_id: str | None = None,
        automatic: bool = False,
    ) -> None:
        if self.active[model_id]:
            raise DockError("Model has in-flight requests", "model_busy", 409)
        # A delayed drain or maintenance snapshot may predate a later enable.
        # Check the live flag in the same write that starts the unload.
        async with self.sessions() as session:
            transition = update(Model).where(
                Model.id == model_id,
                (Model.runtime_worker_id == self.id) | Model.runtime_worker_id.is_(None),
            )
            if command_id is not None:
                transition = transition.where(Model.control_id == command_id)
            if automatic:
                transition = transition.where((Model.load_policy != "resident") | Model.enabled.is_(False))
            if disabled_only:
                transition = transition.where(Model.enabled.is_(False))
            model = await session.scalar(transition.values(state="unloading").returning(Model))
            if model is None:
                return
            await self._bind_runtime(model)
            await session.commit()
        await self._release_local(model_id)
        self.load_failures.pop(model_id, None)
        async with self.sessions() as session:
            await session.execute(
                update(Model)
                .where(
                    Model.id == model_id,
                    Model.state == "unloading",
                    Model.runtime_worker_id == self.id,
                )
                .values(state="unloaded", last_error=None)
            )
            await session.commit()

    async def _reserve(self, model: Model) -> None:
        while True:
            async with self.device_locks[model.device]:
                changed = await self._ensure_capacity(model)
                if changed is None:
                    self.reservations[model.id] = model
                    return
            # Only ambiguous CUDA samples need to wait. Other loaders can still
            # reserve space on this device while the current engine starts.
            await changed.wait()

    def _release_reservation(self, model_id: str) -> None:
        if model := self.reservations.pop(model_id, None):
            if changed := self.reservation_changes.pop(model.device, None):
                changed.set()

    async def _ensure_capacity(self, model: Model) -> asyncio.Event | None:
        if model.device == "cpu":
            return None
        cuda = model.device.startswith("cuda:")
        if cuda and self.cuda is None:
            raise DockError("Enable MODELDock_GPU_ENABLED for CUDA models", "gpu_disabled", 503)

        async def available() -> int | asyncio.Event:
            if cuda:
                assert self.cuda is not None
                await self.cuda.refresh()
            pending = sum(m.memory_mb for m in self.reservations.values() if m.device == model.device)
            reserved = pending + sum(m.memory_mb for m in self.models.values() if m.device == model.device)
            if not cuda:
                if model.memory_mb > self.settings.virtual_gpu_mb:
                    raise DockError("Model exceeds virtual GPU capacity", "resource_exhausted", 503)
                return self.settings.virtual_gpu_mb - reserved
            assert self.cuda is not None
            device = next((d for d in self.cuda.devices if d["id"] == model.device), None)
            if device is None:
                raise DockError(
                    "CUDA device unavailable; check GPU runtime and dependencies",
                    self.cuda.error or "gpu_unavailable",
                    503,
                )
            if model.memory_mb > device["total_mb"] - self.settings.gpu_reserve_mb:
                raise DockError("Model exceeds CUDA device capacity", "resource_exhausted", 503)
            budget = device["total_mb"] - reserved - self.settings.gpu_reserve_mb
            free = device["free_mb"] - self.settings.gpu_reserve_mb
            # A pending engine may already be reflected in the driver's reading.
            # Re-probe on completion before evicting or rejecting in that case.
            if free - pending < model.memory_mb <= min(free, budget):
                return self.reservation_changes.setdefault(model.device, asyncio.Event())
            return min(free - pending, budget)

        remaining = await available()
        for candidate in sorted(list(self.models), key=lambda key: self.last_used.get(key, 0)):
            if isinstance(remaining, asyncio.Event):
                return remaining
            if remaining >= model.memory_mb:
                break
            other = self.models.get(candidate)
            lock = self.model_locks[candidate]
            # Never wait for another loader while holding a device lock.
            if (
                other
                and other.device == model.device
                and other.load_policy != "resident"
                and not self.active[candidate]
                and not lock.locked()
            ):
                async with lock:
                    await self._unload_locked(candidate, automatic=True)
                remaining = await available()
        if isinstance(remaining, asyncio.Event):
            return remaining
        if remaining < model.memory_mb:
            raise DockError("Insufficient memory on selected device", "resource_exhausted", 503)
        return None

    async def load(
        self, model: Model, *, control: bool = False, trigger: str = "request"
    ) -> BaseAdapter | None:
        """One independent load per model. Caller deadlines never cancel other waiters."""
        key = model.id
        job = self.loading.get(key)
        if job is None or job.done():
            job = asyncio.create_task(self._load_once(key, control, trigger))
            self.loading[key] = job

            def completed(done: asyncio.Task[BaseAdapter | None]) -> None:
                if self.loading.get(key) is done:
                    self.loading.pop(key)
                if not done.cancelled():
                    done.exception()  # The last waiter may have disconnected.

            job.add_done_callback(completed)
        self.load_waiters[key] += 1
        try:
            result = await asyncio.shield(job)
        except asyncio.CancelledError:
            if job.cancelled() and not self.stop.is_set():
                if control:
                    return None
                async with self.sessions() as session:
                    if not await session.scalar(select(Model.enabled).where(Model.id == key)):
                        raise DockError("Model is disabled", "model_disabled", 409) from None
            queue = self.queues.get(key)
            if (
                not control
                and model.load_policy == "on_demand"
                and self.load_waiters[key] == 1
                and self.active[key] <= 1
                and not (queue and (queue.background or queue.realtime))
                and not job.done()
            ):
                # No other waiter or controller owns this on-demand reservation.
                job.cancel()
                await asyncio.gather(job, return_exceptions=True)
            raise
        finally:
            self.load_waiters[key] -= 1
            if not self.load_waiters[key]:
                self.load_waiters.pop(key)
        if result is None and not control:
            # A stale control was discarded while this request was joining it.
            return await self.load(model)
        return result

    async def _mark_stable(self, key: str) -> None:
        if key not in self.recovering_until or time.monotonic() < self.recovering_until[key]:
            return
        model = self.models[key]
        if model.load_retry_count:
            async with self.sessions() as session:
                await session.execute(
                    update(Model)
                    .where(
                        Model.id == key,
                        Model.runtime_worker_id == self.id,
                        Model.control_id == model.control_id,
                        Model.state == "ready",
                    )
                    .values(load_retry_count=0)
                )
                await session.commit()
            model.load_retry_count = 0
        self.recovering_until.pop(key, None)

    async def _load_once(self, key: str, control: bool, trigger: str) -> BaseAdapter | None:
        async with self.model_locks[key]:
            existing = self.adapters.get(key)
            recovering = False
            unstable = False
            if existing is not None:
                if (
                    not isinstance(existing, (LlamaChatAdapter, LocalSpeechAdapter))
                    or await existing.health()
                ):
                    await self._mark_stable(key)
                    if control:
                        async with self.sessions() as session:
                            await session.execute(
                                update(Model)
                                .where(
                                    Model.id == key,
                                    Model.runtime_worker_id == self.id,
                                    Model.enabled.is_(True),
                                    Model.state == "loading",
                                )
                                .values(
                                    state="ready",
                                    last_error=None,
                                    next_load_retry_at=None,
                                )
                            )
                            await session.commit()
                    return existing
                # Cancellation deliberately terminates a local engine to stop inference.
                recovering = self.models[key].load_policy == "resident" and not existing.interrupted
                unstable = key in self.recovering_until
                await self._release_local(key)
            async with self.sessions() as session:
                current = await session.get(Model, key)
                if current is None:
                    raise DockError("Model not found", "not_found", 404)
                model = await lock_model(session, current)
                await self._bind_runtime(model)
                if not model.enabled:
                    raise DockError("Model is disabled", "model_disabled", 409)
                resident = model.load_policy == "resident"
                if recovering and resident and model.state == "ready":
                    if unstable:
                        # A just-restarted process exited before proving stable.
                        count = model.load_retry_count
                        model.next_load_retry_at = (
                            time.time() + RETRY_DELAYS[count] if count < len(RETRY_DELAYS) else None
                        )
                        model.state = "error"
                        model.last_error = "Resident engine stopped during recovery (adapter_unhealthy)"
                        await session.commit()
                    else:
                        model.load_retry_count = 0
                if resident and model.state == "error":
                    due = model.next_load_retry_at
                    if due is None:
                        raise DockError(
                            "Resident model requires administrator action", "model_load_failed", 503
                        )
                    if due > time.time():
                        raise DockError(f"Model recovery scheduled at {due:.0f}", "model_retry_pending", 503)
                    model.load_retry_count += 1
                    model.next_load_retry_at = None
                    trigger = "retry"
                elif control and model.state != "loading" and not (resident and model.state == "ready"):
                    return None
                config, connection = await adapter_config(session, model)
                model.state, model.last_error = "loading", None
                await session.commit()

            adapter: BaseAdapter | None = None
            started = time.monotonic()
            attempt = model.load_retry_count
            ownership = and_(
                Model.id == key,
                Model.runtime_worker_id == self.id,
                Model.control_id == model.control_id,
                Model.enabled.is_(True),
                Model.state == "loading",
            )
            metrics = {"model_id": key, "load_trigger": trigger, "load_retry_count": attempt}
            try:
                cls = REGISTRY.get(model.adapter)
                if cls is None:
                    raise DockError("Adapter is not implemented", "adapter_not_implemented")
                adapter = cls(config)
                if isinstance(adapter, LocalSpeechAdapter):
                    adapter.device = model.device
                    adapter.worker_managed = True
                if isinstance(adapter, LlamaChatAdapter):
                    adapter.configure_runtime(self.settings, model.device)
                if connection:
                    if not isinstance(adapter, RemoteAdapter):
                        raise DockError("Connection requires remote adapter", "invalid_adapter")
                    adapter.bind_credentials(
                        decrypt_key(self.settings, connection.encrypted_api_key), connection.provider
                    )
                async with asyncio.timeout(model.timeout_seconds):
                    if model.device != "cpu":
                        await self._reserve(model)
                    await adapter.load()
                    if not await adapter.health():
                        raise DockError("Adapter health check failed", "adapter_unhealthy", 503)
                async with self.sessions() as session:
                    accepted = await session.scalar(
                        update(Model)
                        .where(ownership)
                        .values(state="ready", last_error=None, next_load_retry_at=None)
                        .returning(Model.id)
                    )
                    if accepted is None or self.stop.is_set():
                        raise DockError("Model loading superseded", "model_disabled", 409)
                    await session.commit()
            except BaseException as exc:
                if adapter:
                    with contextlib.suppress(Exception):
                        await adapter.unload()
                if isinstance(exc, asyncio.CancelledError):
                    async with self.sessions() as session:
                        await session.execute(update(Model).where(ownership).values(state="unloaded"))
                        await session.commit()
                    raise
                code = exc.error["code"] if isinstance(exc, DockError) else "model_load_failed"
                if isinstance(exc, TimeoutError):
                    code = "timeout"
                elif isinstance(exc, ValidationError):
                    code = "validation_error"
                retry_at = None
                if resident and code not in PERMANENT_LOAD_ERRORS and attempt < len(RETRY_DELAYS):
                    retry_at = time.time() + RETRY_DELAYS[attempt]
                message = exc.error["message"] if isinstance(exc, DockError) else "Model loading failed"
                if isinstance(adapter, LocalSpeechAdapter) or resident:
                    message = f"{message} ({code})"
                failure = exc if isinstance(exc, DockError) else DockError(message, code, 503)
                failed_at = time.time()
                async with self.sessions() as session:
                    recorded = await session.scalar(
                        update(Model)
                        .where(ownership)
                        .values(state="error", last_error=message, next_load_retry_at=retry_at)
                        .returning(Model.id)
                    )
                    await session.commit()
                if recorded and not resident:
                    self.load_failures[key] = LoadFailure(
                        model.control_id, failed_at, failure.error, failure.status
                    )
                logger.warning(
                    "model_load_failed",
                    extra={
                        **metrics,
                        "error_code": code,
                        "load_ms": round((time.monotonic() - started) * 1000, 3),
                    },
                )
                if isinstance(exc, (DockError, TimeoutError)):
                    raise
                raise failure from None
            finally:
                self._release_reservation(key)
            self.adapters[key], self.models[key] = adapter, model
            if resident and (recovering or attempt):
                self.recovering_until[key] = time.monotonic() + RECOVERY_STABLE_SECONDS
            self.last_used[key] = time.time()
            logger.info(
                "model_loaded", extra={**metrics, "load_ms": round((time.monotonic() - started) * 1000, 3)}
            )
            return adapter

    async def control(
        self, kind: str, model_id: str, command_id: str | None = None, *, trigger: str = "control"
    ) -> None:
        try:
            async with self.sessions() as session:
                model = await session.get(Model, model_id)
            if model is None or (command_id is not None and model.control_id != command_id):
                return
            if kind == "load":
                await self.load(model, control=True, trigger=trigger)
            elif kind in {"unload", "drain"}:
                if kind == "drain" and (model.enabled or model_id in self.draining):
                    return
                try:
                    if kind == "drain":
                        drained = self.draining[model_id] = asyncio.Event()
                        if job := self.loading.get(model_id):
                            job.cancel()
                        if self.active[model_id]:
                            await drained.wait()
                    async with self.model_locks[model_id]:
                        await self._unload_locked(
                            model_id,
                            disabled_only=kind == "drain",
                            command_id=command_id,
                            automatic=kind == "unload",
                        )
                finally:
                    if kind == "drain":
                        self.draining.pop(model_id, None)
                        if model_id in self.queues:
                            self.schedule(model_id)
        except (DockError, TimeoutError):
            # The load owner records its result conditionally, never overwrite a newer command.
            return
        except Exception:
            logger.exception("model_control_failed", extra={"model_id": model_id})

    async def execute(self, item: Pending) -> None:
        task_id = item.task_id
        task = None
        model = None
        ctx = None
        token = None
        saved_files = []
        successful = False
        claimed = False
        try:
            async with self.sessions() as session:
                task = await session.scalar(
                    update(Task)
                    .where(Task.id == task_id, Task.status == "queued")
                    .values(status="running", started_at=time.time(), worker_id=self.id, progress=20)
                    .returning(Task)
                )
                if task is None:
                    return
                model = await session.scalar(
                    update(Model)
                    .where(
                        Model.id == task.model_id,
                        (Model.runtime_worker_id == self.id) | Model.runtime_worker_id.is_(None),
                    )
                    .values(active=Model.active + 1)
                    .returning(Model)
                )
                if model is None:
                    # Roll back the claim so the current owner can still run it.
                    return
                await self._bind_runtime(model)
                await session.commit()
                claimed = True
            if model is None or not model.enabled:
                raise DockError("Model disabled before execution", "model_disabled", 409)
            if task.expires_at <= time.time():
                raise DockError("Queued task expired before execution", "task_expired", 410)
            self.cancellable.add(task_id)
            if task_id in self.cancel_pending or self.stop.is_set():
                raise asyncio.CancelledError
            remaining = item.deadline - time.time()
            if remaining <= 0:
                raise TimeoutError
            async with asyncio.timeout(remaining):
                start_load = time.monotonic()
                if failure := self.load_failures.get(model.id):
                    failure.check(model, task.created_at)
                adapter = await self.load(model)
                assert adapter is not None
                load_ms = (time.monotonic() - start_load) * 1000

                async def update_metadata(values: dict[str, Any]) -> None:
                    async with self.sessions() as session:
                        row = await session.get(Task, task_id)
                        if row and row.worker_id == self.id:
                            row.execution_metadata = {**(row.execution_metadata or {}), **values}
                            await session.commit()

                inputs = {}
                ids = input_file_ids(task.payload)
                if ids:
                    async with self.sessions() as session:
                        rows = await session.scalars(
                            select(StoredFile).where(
                                StoredFile.id.in_(ids), StoredFile.user_id == task.user_id
                            )
                        )
                        for file_row in rows:
                            inputs[file_row.id] = InputFile(
                                file_row.filename, file_row.media_type, self.storage.path(file_row.id)
                            )
                    if set(inputs) != set(ids):
                        raise DockError("Input file unavailable", "not_found", 404)

                async def report_progress(progress: int) -> None:
                    async with self.sessions() as session:
                        await session.execute(
                            update(Task)
                            .where(Task.id == task_id, Task.worker_id == self.id, Task.status == "running")
                            .values(progress=max(20, min(99, progress)))
                        )
                        await session.commit()

                ctx = ExecutionContext(task_id, inputs, update_metadata, report_progress=report_progress)
                token = execution_context.set(ctx)
                inference_start = time.monotonic()
                if task.payload.get("stream"):
                    fragments = []
                    async with contextlib.aclosing(adapter.stream(task.payload)) as stream:
                        async for fragment in stream:
                            if isinstance(fragment, StreamEvent):
                                if fragment.usage is not None:
                                    ctx.usage = fragment.usage
                                if fragment.finish_reason:
                                    ctx.finish_reason = fragment.finish_reason
                                fragment = fragment.text
                            if fragment:
                                fragments.append(fragment)
                                await publish_event(self.redis, task_id, {"delta": fragment})
                    inference_end = time.monotonic()
                    text = "".join(fragments)
                    data: dict[str, Any] = {
                        "text": text,
                        "usage": ctx.usage
                        or adapter.usage(task.payload, text)
                        or {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
                        "finish_reason": ctx.finish_reason,
                        "usage_estimated": not bool(ctx.usage),
                    }
                else:
                    result = await adapter.infer(task.payload)
                    inference_end = time.monotonic()
                    data = dict(result.data)
                    files = []
                    for artifact in result.artifacts:
                        file = await save_file(
                            self.state,
                            task.user_id,
                            artifact.filename,
                            artifact.media_type,
                            artifact.path if artifact.path is not None else artifact.content,
                            task_id,
                        )
                        saved_files.append(file.id)
                        files.append(public_file(file))
                    if files:
                        data["files"] = files
            self.cancellable.discard(task_id)
            successful = await self.finish(task_id, "succeeded", result=data)
            logger.info(
                "inference",
                extra={
                    "task_id": task_id,
                    "model_id": model.id,
                    "request_id": task.request_id,
                    "queue_ms": round(max(0, (task.started_at or time.time()) - item.received_at) * 1000, 3),
                    "load_ms": round(load_ms, 3),
                    "inference_ms": round((inference_end - inference_start) * 1000, 3),
                },
            )
        except asyncio.CancelledError:
            if task:
                cancelling_adapter = self.adapters.get(task.model_id)
                if cancelling_adapter:
                    with contextlib.suppress(Exception):
                        await asyncio.wait_for(cancelling_adapter.cancel(task_id), 5)
                await self.finish(
                    task_id,
                    "cancelled",
                    error={
                        "message": "Inference cancelled",
                        "code": "cancelled",
                        "type": "server_error",
                        "param": None,
                    },
                )
            # Cancellation belongs to this job, not the worker loop.
        except TimeoutError:
            if not claimed:
                # The claim transaction rolled back. Recovery rechecks queued
                # state independently of the original notification.
                logger.warning("claim_timeout", extra={"task_id": task_id})
                return
            self.cancellable.discard(task_id)
            if task and (timed_adapter := self.adapters.get(task.model_id)):
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(timed_adapter.cancel(task_id), 5)
            await self.finish(
                task_id,
                "failed",
                error={
                    "message": "Inference timed out",
                    "code": "timeout",
                    "type": "server_error",
                    "param": None,
                },
            )
        except DockError as exc:
            self.cancellable.discard(task_id)
            if task and (failed_adapter := self.adapters.get(task.model_id)):
                with contextlib.suppress(Exception):
                    await asyncio.wait_for(failed_adapter.cancel(task_id), 5)
            await self.finish(task_id, "failed", error=exc.error)
        except Exception:
            if not claimed:
                raise
            self.cancellable.discard(task_id)
            logger.error("inference_failed", extra={"task_id": task_id})
            await self.finish(
                task_id,
                "failed",
                error={
                    "message": "Runtime inference failed",
                    "code": "runtime_error",
                    "type": "server_error",
                    "param": None,
                },
            )
        finally:
            if not successful:
                for file_id in saved_files:
                    await self.storage.delete(file_id)
                    async with self.sessions() as session:
                        await session.execute(delete(StoredFile).where(StoredFile.id == file_id))
                        await session.commit()
            if ctx:
                for path in ctx.temporary:
                    path.unlink(missing_ok=True)
            if token is not None:
                execution_context.reset(token)
            if (
                claimed
                and task
                and (completed_adapter := self.adapters.get(task.model_id))
                and hasattr(completed_adapter, "release")
            ):
                completed_adapter.release(task_id)
            if claimed and model and model.id in self.models:
                self.last_used[model.id] = time.time()

    async def finish(self, task_id: str, status: str, **values: Any) -> bool:
        started = time.monotonic()
        if status == "succeeded":
            values["progress"] = 100
        async with self.sessions() as session:
            task = await session.scalar(
                update(Task)
                .where(Task.id == task_id, Task.status == "running", Task.worker_id == self.id)
                .values(status=status, finished_at=time.time(), **values)
                .returning(Task)
            )
            if task is None:
                return False
            await session.execute(
                update(Model)
                .where(
                    Model.id == task.model_id,
                    Model.runtime_worker_id == self.id,
                )
                .values(active=Model.active - 1, last_used=time.time())
            )
            await session.commit()
        persist_ms = (time.monotonic() - started) * 1000
        self.finalize(self.publish_result(task, time.time()))
        logger.info(
            "task_persisted", extra={"task_id": task_id, "status": status, "persist_ms": round(persist_ms, 3)}
        )
        return True

    def finalize(self, operation: Coroutine[Any, Any, None]) -> None:
        # Only committed work belongs here. Drain before relinquishing the lease.
        job = asyncio.create_task(operation)
        self.finalizers.add(job)
        job.add_done_callback(self.finalizers.discard)

    async def publish_result(self, task: Task, committed: float) -> None:
        await notify_terminal(self.redis, task.id, task.status, committed)
        await self.write_log(task)

    async def write_log(self, task: Task) -> None:
        try:
            await record_task_log(self.state, task)
        except Exception:
            # Maintenance retries missing records independently of inference.
            logger.warning("log_deferred", extra={"task_id": task.id})

    def schedule(self, model_id: str) -> None:
        queue = self.queues[model_id]
        while (
            not self.stop.is_set()
            and model_id not in self.draining
            and self.active[model_id] < queue.limit
            and (item := queue.take()) is not None
        ):
            self.waiting.pop(item.task_id)
            self.active[model_id] += 1
            self.jobs[item.task_id] = asyncio.create_task(self.run_job(model_id, item))

    async def run_job(self, model_id: str, item: Pending) -> None:
        try:
            await self.execute(item)
        except Exception:
            logger.exception("job_failed", extra={"task_id": item.task_id})
        finally:
            self.cancellable.discard(item.task_id)
            self.cancel_pending.discard(item.task_id)
            self.jobs.pop(item.task_id, None)
            self.active[model_id] -= 1
            if not self.active[model_id] and (event := self.draining.get(model_id)):
                event.set()
            self.schedule(model_id)

    def cancel(self, task_id: str) -> None:
        waiting = self.waiting.pop(task_id, None)
        if waiting:
            model_id, item = waiting
            self.queues[model_id].discard(item)
        if job := self.jobs.get(task_id):
            # Never interrupt a claim/terminal transaction. Observe cancellation after claim.
            self.cancel_pending.add(task_id)
            if task_id in self.cancellable and not job.cancelling():
                job.cancel()

    async def dispatch_outbox(self, hints: dict[str, float] | None = None) -> None:
        # Hints wake the Worker. Read the whole undelivered snapshot so neither
        # Redis nor SQL page boundaries can split competing tasks before admission.
        async with self.dispatch_lock, self.sessions() as session:
            pending = select(Outbox.id, Outbox.kind, Outbox.target_id).where(Outbox.delivered.is_(False))
            fields = (
                Task.model_id,
                Task.created_at,
                Task.scheduling_class,
                Model.adapter,
                Model.concurrency,
                Model.timeout_seconds,
            )
            if hints is None:
                # A rolled-back claim may leave a queued task with an already
                # delivered (or expired) outbox row. Reconcile from Task directly.
                # Read the outbox first so we never acknowledge a newer submission.
                messages = (await session.execute(pending)).all()
                queued = set(await session.scalars(select(Task.id).where(Task.status == "queued")))
                for task_id in self.waiting.keys() - queued:
                    self.cancel(task_id)
                missing = list(queued.difference(self.waiting, self.jobs))
                tasks = []
                for offset in range(0, len(missing), 500):
                    tasks.extend(
                        await session.execute(
                            select(Task.id, *fields)
                            .join(Model, Model.id == Task.model_id)
                            .where(Task.status == "queued", Task.id.in_(missing[offset : offset + 500]))
                        )
                    )
            else:
                rows = (
                    await session.execute(
                        pending.add_columns(*fields)
                        .outerjoin(
                            Task,
                            and_(Outbox.kind == "task", Outbox.target_id == Task.id, Task.status == "queued"),
                        )
                        .outerjoin(Model, Model.id == Task.model_id)
                    )
                ).all()
                messages = [row[:3] for row in rows]
                tasks = [row[2:] for row in rows if row.model_id is not None]

            committed = {}
            for outbox_id, kind, target in messages:
                if kind == "task":
                    if hints and outbox_id in hints:
                        committed[target] = hints[outbox_id]
                else:
                    job = asyncio.create_task(self.control(kind, target, outbox_id))
                    self.controls.add(job)
                    job.add_done_callback(self.controls.discard)

            touched = set()
            for target, model_id, created, priority, adapter, limit, timeout in tasks:
                if target in self.jobs or target in self.waiting:
                    continue
                cls = REGISTRY.get(adapter)
                if cls and issubclass(cls, LocalSpeechAdapter):
                    limit = 1
                queue = self.queues.setdefault(model_id, ModelQueue(limit))
                queue.limit = limit
                now = time.time()
                item = Pending(created, target, priority == "realtime", now, created + timeout)
                self.waiting[target] = (model_id, item)
                queue.push(item)
                touched.add(model_id)
                logger.info(
                    "task_dispatched",
                    extra={
                        "task_id": target,
                        "model_id": model_id,
                        "dispatch_ms": round(max(0, now - committed.get(target, created)) * 1000, 3),
                    },
                )
            for key in touched:
                self.schedule(key)
            if messages:
                ids = [row[0] for row in messages]
                for offset in range(0, len(ids), 500):
                    await session.execute(
                        update(Outbox).where(Outbox.id.in_(ids[offset : offset + 500])).values(delivered=True)
                    )
                await session.commit()
                if hints is None:
                    logger.info("outbox_recovered", extra={"count": len(messages)})

    async def recover(self) -> None:
        await self.dispatch_outbox()

    async def check_cancellations(self) -> None:
        now = time.time()
        async with self.sessions() as session:
            ids = await session.scalars(
                select(Task.id).where(
                    Task.status == "running", Task.cancel_requested.is_(True), Task.worker_id == self.id
                )
            )
            for task_id in ids:
                self.cancel(task_id)
        expired = [key for key, (_, item) in self.waiting.items() if item.deadline <= now]
        for offset in range(0, len(expired), 100):
            async with self.sessions() as session:
                failed = list(
                    await session.scalars(
                        update(Task)
                        .where(Task.id.in_(expired[offset : offset + 100]), Task.status == "queued")
                        .values(
                            status="failed",
                            finished_at=now,
                            error={
                                "message": "Inference timed out",
                                "code": "timeout",
                                "type": "server_error",
                                "param": None,
                            },
                        )
                        .returning(Task.id)
                    )
                )
                await session.commit()
            for task_id in failed:
                if task_id in self.waiting:
                    self.cancel(task_id)
                self.finalize(notify_terminal(self.redis, task_id, "failed"))

    async def monitor_models(self) -> None:
        while not self.stop.is_set():
            try:
                await self.maintain_models()
            except Exception:
                logger.exception("model_maintenance_retry")
            # Also wake at the first idle deadline between routine health checks.
            now = time.time()
            due = (
                self.last_used[key] + model.idle_seconds - now
                for key, model in self.models.items()
                if key in self.last_used and not self.active[key] and model.load_policy != "resident"
            )
            await asyncio.sleep(min((delay for delay in due if 0 < delay < 1), default=1))

    async def restore_models(self) -> None:
        # After start() discards obsolete controls the current policy is authoritative.
        try:
            async with self.sessions() as session:
                ids = list(
                    await session.scalars(
                        select(Model.id)
                        .where(
                            Model.enabled.is_(True),
                            Model.state == "loading",
                            Model.load_policy != "on_demand",
                            Model.control_id == self.id,
                        )
                        .order_by((Model.load_policy == "resident").desc(), Model.created_at, Model.id)
                    )
                )
            for key in ids:
                if self.stop.is_set():
                    return
                await self.control("load", key, self.id, trigger="startup")
        except Exception:
            # The regular reconciliation pass will pick up any unfinished startup loads.
            logger.exception("startup_load_interrupted")
        finally:
            self.restoring = False

    async def maintain_models(self) -> None:
        # Reconcile missed controls and persisted backoff in one read. An idle
        # preload is "unloaded" and must never be queued by this scan.
        pending = Model.state == "loading"
        if self.restoring:
            pending = pending & Model.control_id.is_distinct_from(self.id)
        due = and_(
            Model.load_policy == "resident", Model.state == "error", Model.next_load_retry_at <= time.time()
        )
        async with self.sessions() as session:
            rows = (
                await session.execute(
                    select(Model.id, Model.enabled).where(
                        (Model.enabled.is_(False) & (Model.state != "unloaded")) | pending | due
                    )
                )
            ).all()
        disabled = {key for key, enabled in rows if not enabled}
        recover = {key for key, enabled in rows if enabled}
        for key in set(self.models) | disabled:
            lock = self.model_locks[key]
            if self.active[key] or key in self.draining or lock.locked():
                continue
            async with lock:
                model = self.models.get(key)
                adapter = self.adapters.get(key)
                if key in disabled:
                    await self._unload_locked(key, disabled_only=True)
                elif not model:
                    continue
                elif (
                    isinstance(adapter, (LlamaChatAdapter, LocalSpeechAdapter)) and not await adapter.health()
                ):
                    if model.load_policy == "resident":
                        recover.add(key)
                    else:
                        await self._unload_locked(key, automatic=True)
                elif model.load_policy == "resident":
                    await self._mark_stable(key)
                elif time.time() - self.last_used[key] >= model.idle_seconds:
                    await self._unload_locked(key, automatic=True)
        for key in recover:
            if key not in self.loading and not self.stop.is_set():
                job = asyncio.create_task(self.control("load", key, trigger="recovery"))
                self.controls.add(job)
                job.add_done_callback(self.controls.discard)

    async def maintenance(self) -> None:
        now = time.time()
        log_cutoff = now - self.settings.log_retention_days * 86400
        log_time = func.coalesce(Task.finished_at, Task.created_at)
        async with self.sessions() as session:
            terminal = list(
                await session.scalars(
                    select(Task)
                    .outerjoin(CallLog, CallLog.id == Task.id)
                    .where(
                        Task.status.in_(TERMINAL),
                        CallLog.id.is_(None),
                        log_time >= log_cutoff,
                    )
                    .limit(100)
                )
            )
        for task in terminal:
            await self.write_log(task)
        # A busy prefix of expired inputs must not starve later eligible files.
        cursor = ""
        while True:
            async with self.sessions() as session:
                page = list(
                    await session.scalars(
                        select(StoredFile.id)
                        .where(StoredFile.expires_at < now, StoredFile.id > cursor)
                        .order_by(StoredFile.id)
                        .limit(100)
                    )
                )
            for file_id in page:
                async with self.sessions() as session:
                    if await file_is_busy(session, file_id):
                        continue
                    await self.storage.delete(file_id)
                    await session.execute(delete(StoredFile).where(StoredFile.id == file_id))
                    await session.commit()
            if len(page) < 100 or self.stop.is_set():
                break
            cursor = page[-1]
        async with self.sessions() as session:
            # Never remove the only source of a retained log, even when backfill
            # is catching up in batches or a log write failed.
            removable = and_(
                Task.status.in_(TERMINAL),
                Task.expires_at < now,
                (log_time < log_cutoff) | select(CallLog.id).where(CallLog.id == Task.id).exists(),
            )
            for table, key, condition in (
                (CallLog, CallLog.id, CallLog.created_at < log_cutoff),
                (Task, Task.id, removable),
                (Outbox, Outbox.id, and_(Outbox.delivered.is_(True), Outbox.created_at < now - 3600)),
                (WebSession, WebSession.token_hash, WebSession.expires_at < now),
            ):
                await session.execute(
                    delete(table)
                    .where(key.in_(select(key).where(condition).limit(500)))
                    .execution_options(synchronize_session=False)
                )
            await session.commit()

    async def periodic(self, operation: Callable[[], Awaitable[None]], interval: float) -> None:
        while not self.stop.is_set():
            try:
                await operation()
            except Exception:
                logger.exception("maintenance_retry")
            await asyncio.sleep(interval)

    async def listen(self, cursor: str) -> None:
        while not self.stop.is_set():
            try:
                batches = await self.redis.xread({COMMAND_STREAM: cursor}, count=100, block=1000)
                if self.stop.is_set():
                    break
                hints = {}
                for _, messages in batches:
                    for cursor, fields in messages:
                        if fields["kind"] == "cancel":
                            self.cancel(fields["target_id"])
                        elif "outbox_id" in fields:
                            hints[fields["outbox_id"]] = float(fields.get("committed", time.time()))
                if hints:
                    await self.dispatch_outbox(hints)
            except Exception:
                logger.exception("runtime_loop_retry")
                await asyncio.sleep(0.5)

    async def heartbeat(self) -> None:
        while not self.stop.is_set():
            try:
                renewed = await self.redis.eval(
                    "if redis.call('GET',KEYS[1])==ARGV[1] then return redis.call('EXPIRE',KEYS[1],ARGV[2]) end return 0",
                    1,
                    LEASE_KEY,
                    self.id,
                    self.settings.worker_lease_seconds,
                )
                if not renewed:
                    self.stop.set()
                    return
                self.last_renewal = time.monotonic()
                await self.publish_snapshot()
            except Exception:
                if time.monotonic() - self.last_renewal >= self.settings.worker_lease_seconds / 2:
                    self.stop.set()
                    return
                logger.warning("runtime_heartbeat_retry")
            await asyncio.sleep(1)

    async def serve(self) -> None:
        latest = await self.redis.xrevrange(COMMAND_STREAM, count=1)
        await self.start()
        listener = asyncio.create_task(self.listen(latest[0][0] if latest else "0-0"))
        services = [
            asyncio.create_task(self.heartbeat()),
            asyncio.create_task(self.restore_models()),
            asyncio.create_task(self.periodic(self.recover, 1)),
            asyncio.create_task(self.periodic(self.check_cancellations, 1)),
            asyncio.create_task(self.monitor_models()),
            asyncio.create_task(self.periodic(self.maintenance, 30)),
            asyncio.create_task(DownloadManager(self.sessions, self.settings, self.id, self.stop).serve()),
        ]
        if self.cuda:
            services.append(asyncio.create_task(self.cuda.monitor()))
        try:
            await self.stop.wait()
        finally:
            self.stop.set()
            for service in services:
                service.cancel()
            # Drain the pending blocking read before returning its connection to the pool.
            await wake(self.redis, kind="stop")
            await asyncio.gather(listener, *services, return_exceptions=True)
            for task_id in list(self.jobs):
                self.cancel(task_id)
            for control in self.controls:
                control.cancel()
            await asyncio.gather(*self.jobs.values(), *self.controls, return_exceptions=True)
            for loader in self.loading.values():
                loader.cancel()
            await asyncio.gather(*self.loading.values(), return_exceptions=True)
            await asyncio.gather(*self.finalizers, return_exceptions=True)
            for model_id in list(self.adapters):
                async with self.model_locks[model_id]:
                    try:
                        await self._unload_locked(model_id)
                    finally:
                        # A successor may already own the database row.
                        if model_id in self.adapters:
                            await self._release_local(model_id)
            with contextlib.suppress(Exception):
                await self.redis.eval(
                    "if redis.call('GET',KEYS[1])==ARGV[1] then return redis.call('DEL',KEYS[1]) end return 0",
                    1,
                    LEASE_KEY,
                    self.id,
                )


async def main() -> None:
    settings = get_settings()
    redis = Redis.from_url(settings.redis_url, decode_responses=True, socket_timeout=3)
    worker = Worker(Session, redis, settings, LocalFileStorage(settings.data_dir))
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, worker.stop.set)
    try:
        await worker.serve()
    finally:
        await redis.aclose()


def run() -> None:
    from modeldock.logging_config import configure_logging

    configure_logging()
    asyncio.run(main())


if __name__ == "__main__":
    run()
