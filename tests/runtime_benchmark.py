"""Optional instrumentation for process_smoke.py --benchmark on disposable databases."""

import asyncio
import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from uuid import uuid4

import httpx


def instrument(role: str) -> None:
    """Count statements and checked-out connections without recording SQL or parameters."""
    from modeldock.db import engine
    from sqlalchemy import event

    count = peak = 0

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def count_statement(*args):
        nonlocal count, peak
        count += 1
        checked_out = engine.sync_engine.pool.checkedout()
        if checked_out > peak or count % 100 == 0:
            peak = max(peak, checked_out)
            print(f"pool {role} {count} {peak}", flush=True)

    if role == "modeldock-worker":
        from modeldock.worker import run
    elif role == "modeldock-api":
        from modeldock.main import run
    else:
        raise ValueError(role)
    run()


def percentiles(samples):
    values = sorted(samples)
    return [round(values[int((len(values) - 1) * p)], 2) for p in (0.5, 0.95, 0.99)]


async def benchmark(session: httpx.Client, log: Path) -> None:
    model = next(m for m in session.get("/api/v1/models").json()["data"] if m["name"] == "mock-chat")
    assert model["adapter"] == "mock.chat"
    config = {key: model[key] for key in ("name", "adapter", "capability", "device", "memory_mb", "enabled")}
    config.update(concurrency=8, config={"delay_ms": 0, "load_delay_ms": 0})
    session.put("/api/v1/models/" + model["id"], json=config).raise_for_status()
    async with httpx.AsyncClient(
        base_url=session.base_url,
        cookies=session.cookies,
        headers={"x-csrf-token": session.headers["x-csrf-token"]},
        timeout=60,
        trust_env=False,
    ) as client:

        async def chat():
            rid = uuid4().hex
            start = time.perf_counter()
            response = await client.post(
                "/v1/chat/completions",
                headers={"x-request-id": rid},
                json={"model": "mock-chat", "messages": [{"role": "user", "content": "test"}]},
            )
            response.raise_for_status()
            return rid, (time.perf_counter() - start) * 1000

        await chat()
        print("Milliseconds [P50, P95, P99]")
        for concurrency, requests in ((1, 1000), (8, 160), (32, 160), (100, 200)):
            samples = {}
            for _ in range(requests // concurrency):
                samples.update(await asyncio.gather(*(chat() for _ in range(concurrency))))
            print(f"concurrency={concurrency} requests={len(samples)} HTTP={percentiles(samples.values())}")
            if concurrency == 1:
                serial = samples

    metrics = defaultdict(dict)
    pools = {}
    for line in log.read_text().splitlines():
        if line.startswith("pool "):
            _, role, count, peak = line.split()
            pools[role] = (int(count), int(peak))
        if line.startswith("{"):
            entry = json.loads(line)
            if entry.get("task_id"):
                metrics[entry["task_id"]].update(entry)
    totals = [
        row["dispatch_ms"] + row["notify_ms"]
        for row in metrics.values()
        if row.get("request_id") in serial and "dispatch_ms" in row and "notify_ms" in row
    ]
    print(f"serial dispatch + notify={percentiles(totals)} samples={len(totals)}")
    print("SQL estimates (statements rounded down to hundreds, peak checked out)", pools)
    assert len(totals) == len(serial), "Missing delivery metrics, check transport fallbacks"


if __name__ == "__main__":
    instrument(sys.argv[1])
