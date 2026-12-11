"""Short-lived CUDA probe. Only this subprocess imports Torch; never the API/Worker."""

import json
from typing import Any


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
        return {"devices": [], "error": "speech_dependencies_missing"}
    except Exception:
        return {"devices": [], "error": "gpu_probe_failed"}


if __name__ == "__main__":
    print(json.dumps(snapshot()))
