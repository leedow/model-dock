"""Short-lived CUDA probe isolated from the API and Runtime Worker."""

import ctypes
import json
from typing import Any


def driver_devices(driver: ctypes.CDLL) -> list[dict[str, Any]]:
    def check(status: int) -> None:
        if status != 0:
            raise RuntimeError("CUDA driver probe failed")

    initialized = driver.cuInit(0)
    if initialized == 100:  # CUDA_ERROR_NO_DEVICE
        return []
    check(initialized)
    count = ctypes.c_int()
    check(driver.cuDeviceGetCount(ctypes.byref(count)))
    devices = []
    for index in range(count.value):
        device = ctypes.c_int()
        name = ctypes.create_string_buffer(256)
        context = ctypes.c_void_p()
        free, total = ctypes.c_size_t(), ctypes.c_size_t()
        check(driver.cuDeviceGet(ctypes.byref(device), index))
        check(driver.cuDeviceGetName(name, len(name), device))
        check(driver.cuDevicePrimaryCtxRetain(ctypes.byref(context), device))
        try:
            check(driver.cuCtxSetCurrent(context))
            check(driver.cuMemGetInfo_v2(ctypes.byref(free), ctypes.byref(total)))
        finally:
            driver.cuCtxSetCurrent(None)
            driver.cuDevicePrimaryCtxRelease_v2(device)
        devices.append(
            {
                "id": f"cuda:{index}",
                "name": name.value.decode("utf-8", errors="replace"),
                "total_mb": total.value // (1024 * 1024),
                "free_mb": free.value // (1024 * 1024),
            }
        )
    return devices


def snapshot() -> dict[str, Any]:
    try:
        import torch

        if not torch.cuda.is_available():
            return {"devices": [], "error": "gpu_unavailable"}
        devices = []
        for index in range(torch.cuda.device_count()):
            free, total = torch.cuda.mem_get_info(index)
            devices.append(
                {
                    "id": f"cuda:{index}",
                    "name": torch.cuda.get_device_properties(index).name,
                    "total_mb": total // (1024 * 1024),
                    "free_mb": free // (1024 * 1024),
                }
            )
        return {"devices": devices}
    except ImportError:
        # A text-only Worker has a CUDA driver but does not install Torch.
        try:
            driver = ctypes.CDLL("libcuda.so.1")
        except OSError:
            return {"devices": [], "error": "speech_dependencies_missing"}
        try:
            devices = driver_devices(driver)
        except (AttributeError, RuntimeError):
            return {"devices": [], "error": "gpu_probe_failed"}
        return {"devices": devices} if devices else {"devices": [], "error": "gpu_unavailable"}
    except Exception:
        return {"devices": [], "error": "gpu_probe_failed"}


if __name__ == "__main__":
    print(json.dumps(snapshot()))
