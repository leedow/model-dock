"""Discover a model, upload PCM WAV, submit ASR, poll and save text without logging its contents."""

import os
import time
from pathlib import Path

import httpx

base_url = os.getenv("MODELDock_BASE_URL", "http://localhost:8000")
model_name = os.getenv("MODELDock_ASR_MODEL", "mock-asr")
input_path = Path(os.getenv("MODELDock_INPUT_WAV", "input.wav"))
output_path = Path(os.getenv("MODELDock_OUTPUT_TEXT", "transcript.txt"))

with httpx.Client(
    base_url=base_url,
    headers={"Authorization": "Bearer " + os.environ["MODELDock_API_KEY"]},
    timeout=30,
) as client:
    # 1. Use the business API's model name, not a management UUID.
    response = client.get("/v1/models")
    response.raise_for_status()
    if not any(m["id"] == model_name and m["capability"] == "asr" for m in response.json()["data"]):
        raise RuntimeError("ASR model is unavailable; check model name, enabled state and grants")

    # 2. Upload once; pass the returned file ID to the task.
    with input_path.open("rb") as audio:
        response = client.post("/v1/files", files={"file": (input_path.name, audio, "audio/wav")})
    response.raise_for_status()
    file_id = response.json()["id"]

    # 3. HTTP 202 acknowledges submission. Do not automatically retry this POST.
    response = client.post(
        "/v1/tasks",
        json={"model": model_name, "capability": "asr", "parameters": {"file_id": file_id}},
    )
    response.raise_for_status()
    task = response.json()
    task_url = "/v1/tasks/" + task["id"]

    # 4. Bound the wait; only GET polling is retried on rate limiting.
    deadline = time.monotonic() + 120
    while task["status"] in {"queued", "running"}:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            cancelled = client.post(task_url + "/cancel")
            cancelled.raise_for_status()
            raise TimeoutError("Cancellation requested; query " + task_url + " until terminal")
        time.sleep(min(2, remaining))
        response = client.get(task_url, timeout=max(0.1, min(30, deadline - time.monotonic())))
        if response.status_code == 429:
            retry_after = float(response.headers.get("Retry-After", "60"))
            time.sleep(max(0, min(retry_after, deadline - time.monotonic())))
            continue
        response.raise_for_status()
        task = response.json()

    # 5. A successful query can still contain a failed/cancelled job.
    if task["status"] != "succeeded":
        error = task.get("error") or {}
        raise RuntimeError(f"Task {task['status']}: {error.get('code')}; request_id={task['request_id']}")
    output_path.write_text(task["result"]["text"], encoding="utf-8")
    print("Saved:", output_path)
    # Image/TTS/video/subtitle jobs instead download result.files[].url with this client.
