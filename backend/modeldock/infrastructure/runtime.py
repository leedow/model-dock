import asyncio
import json
import logging
import time
from typing import Any, Protocol

from modeldock.entities import Task
from modeldock.errors import DockError

COMMAND_STREAM = "modeldock:commands"
LEASE_KEY = "modeldock:runtime:lease"
SNAPSHOT_KEY = "modeldock:runtime:snapshot"


logger = logging.getLogger("modeldock.runtime")


async def wake(redis: Any, **fields: str) -> None:
    """Best effort only. Outbox rows and cancellation flags survive transport faults."""
    try:
        async with asyncio.timeout(0.1):
            await redis.xadd(COMMAND_STREAM, fields, maxlen=10000)
    except Exception:
        logger.warning("command_notify_failed", extra={"task_id": fields.get("target_id")})


async def publish_event(redis: Any, task_id: str, event: dict[str, Any]) -> None:
    key = f"modeldock:events:{task_id}"
    async with redis.pipeline(transaction=False) as pipe:
        pipe.xadd(key, {"data": json.dumps(event, ensure_ascii=False)}, maxlen=20000)
        pipe.expire(key, 3600)
        await pipe.execute()


async def notify_terminal(redis: Any, task_id: str, status: str, committed: float | None = None) -> None:
    event = {"succeeded": "done", "failed": "error", "cancelled": "cancelled"}[status]
    try:
        async with asyncio.timeout(0.1):
            await publish_event(redis, task_id, {event: True, "committed": committed or time.time()})
    except Exception:
        logger.warning("terminal_notify_failed", extra={"task_id": task_id})


def block_ms(remaining: float) -> int:
    # XREAD BLOCK 0 would remove the deadline.
    return max(1, min(1000, int(remaining * 1000)))


def log_delivery(task: Task, received: float, committed: float | None) -> None:
    if committed is not None:
        logger.info(
            "result_received",
            extra={
                "task_id": task.id,
                "request_id": task.request_id,
                "notify_ms": round(max(0, received - committed) * 1000, 3),
            },
        )


class RuntimeClient(Protocol):
    async def wait(self, task_id: str, timeout: float) -> dict[str, Any]: ...


class RedisRuntimeClient:
    def __init__(self, redis: Any, sessions: Any):
        self.redis, self.sessions = redis, sessions

    async def wait(self, task_id: str, timeout: float) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        cursor = "0-0"
        key = f"modeldock:events:{task_id}"
        while (remaining := deadline - time.monotonic()) > 0:
            degraded = False
            committed = None
            try:
                async with asyncio.timeout(min(remaining, 1.25)):
                    batches = await self.redis.xread({key: cursor}, count=100, block=block_ms(remaining))
                if batches:
                    cursor, entry = batches[-1][1][-1]
                    committed = json.loads(entry["data"]).get("committed")
            except Exception:
                degraded = True
                logger.warning("result_wait_fallback", extra={"task_id": task_id})
            received = time.time()
            async with self.sessions() as session:
                task = await session.get(Task, task_id)
                if task is None:
                    raise DockError("Task not found", "not_found", 404)
                log_delivery(task, received, committed)
                if task.status == "succeeded":
                    return task.result or {}
                if task.status in {"failed", "cancelled"}:
                    error = task.error or {"message": "Task cancelled", "code": "cancelled"}
                    status = {
                        "timeout": 504,
                        "cancelled": 409,
                        "model_disabled": 409,
                        "unsupported_capability": 400,
                        "invalid_reference": 422,
                        "context_length_exceeded": 400,
                    }.get(error["code"], 503)
                    raise DockError(
                        error["message"],
                        error["code"],
                        status,
                        param=error.get("param"),
                        error_type=error.get("type", "server_error"),
                    )
            if degraded:
                await asyncio.sleep(min(0.1, max(0, deadline - time.monotonic())))
        raise DockError("Inference deadline exceeded", "timeout", 504, error_type="server_error")

    async def snapshot(self) -> dict[str, Any]:
        raw = await self.redis.get(SNAPSHOT_KEY)
        if not raw:
            return {"online": False, "simulated": True, "devices": []}
        return json.loads(raw)
