import asyncio
import contextlib
import json
import sys
import time
from typing import Any, Protocol

from pydantic import BaseModel, Field, model_validator


class ResourceProvider(Protocol):
    def snapshot(self, allocated_mb: int) -> dict[str, Any]: ...


class MockResourceProvider:
    """Deliberately virtual: never claims to inspect the host's actual GPU."""

    def __init__(self, total_mb: int):
        self.total_mb = total_mb

    def snapshot(self, allocated_mb: int) -> dict[str, Any]:
        return {
            "simulated": True,
            "devices": [
                {
                    "id": "virtual:0",
                    "simulated": True,
                    "name": "ModelDock Virtual GPU",
                    "total_mb": self.total_mb,
                    "used_mb": allocated_mb,
                    "free_mb": max(0, self.total_mb - allocated_mb),
                }
            ],
        }


class CudaDevice(BaseModel):
    id: str = Field(pattern=r"^cuda:(0|[1-9][0-9]{0,2})$")
    name: str = Field(min_length=1, max_length=256)
    total_mb: int = Field(gt=0)
    free_mb: int = Field(ge=0)

    @model_validator(mode="after")
    def memory(self) -> "CudaDevice":
        if self.free_mb > self.total_mb:
            raise ValueError("Invalid GPU memory reading")
        return self


class CudaResourceProvider:
    """Probe visible logical CUDA devices without loading frameworks in the Worker.

    Heartbeats only read the cache. Probes and load admission run separately so a
    slow driver cannot stall lease renewal. Failed probes clear stale readings.
    """

    def __init__(self) -> None:
        self.devices: list[dict[str, Any]] = []
        self.error: str | None = "gpu_probe_pending"
        self.sampled_at: float | None = None
        self.lock = asyncio.Lock()

    async def refresh(self) -> None:
        async with self.lock:
            process = None
            try:
                process = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-m",
                    "modeldock.infrastructure.cuda_probe",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL,
                )
                output, _ = await asyncio.wait_for(process.communicate(), timeout=10)
                if process.returncode:
                    raise ValueError("Probe failed")
                result = json.loads(output)
                devices = [CudaDevice.model_validate(item) for item in result["devices"]]
                if len({item.id for item in devices}) != len(devices):
                    raise ValueError("Duplicate devices")
                self.devices = [
                    {**item.model_dump(), "used_mb": item.total_mb - item.free_mb, "simulated": False}
                    for item in devices
                ]
                self.error = None if devices else "gpu_unavailable"
                if not devices and result.get("error") in {
                    "speech_dependencies_missing",
                    "gpu_probe_failed",
                    "gpu_unavailable",
                }:
                    self.error = result["error"]
                self.sampled_at = time.time()
            except (OSError, ValueError, KeyError, TypeError, TimeoutError):
                self.devices, self.error, self.sampled_at = [], "gpu_probe_failed", None
            finally:
                if process and process.returncode is None:
                    with contextlib.suppress(ProcessLookupError):
                        process.kill()
                    await process.wait()

    async def monitor(self) -> None:
        while True:
            await self.refresh()
            await asyncio.sleep(5)
