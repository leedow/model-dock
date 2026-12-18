# 业务系统对接指南 / Application integration guide

其他项目的 AI 可直接从当前服务的 `/llms.txt` 读取索引、`/llms-full.txt` 读取完整资料、`/ai-docs/openapi.json` 读取业务 Schema，无需复制源码。具体读取顺序、接入约束和可复制任务见 [AI 接入说明](AI_INTEGRATION.md)。

Other coding agents can read `/llms.txt`, `/llms-full.txt` and `/ai-docs/openapi.json` from this service without a source checkout. See the [agent handoff](AI_INTEGRATION.md) for reading order, implementation constraints and a copyable task.

按以下顺序完成一次业务调用。管理员负责准备模型和授权，业务系统使用 ModelDock API Key 调用 /v1；厂商密钥由管理员配置，无需交给业务系统。

Follow these steps for a complete call. Administrators prepare models and grants; your application calls /v1 with a ModelDock API key. Provider credentials stay in administrator configuration.

本指南按“准备 → 鉴权 → 选模型 → 输入 → 推理 → 消费结果”的顺序说明如何对接；字段表见 [API 合约](API.md) 与 [任务接口参考](TASKS.md)。

This guide follows preparation → authentication → model selection → inputs → inference → result consumption. For field contracts see [API](API.md) and [tasks](TASKS.md).

## 1. 确认模型已准备并获得授权 / Confirm model readiness and access

请管理员配置并启用目标模型，将模型授权给调用账号；Worker 默认在首次调用时加载，本地模型也可预加载或保持驻留。可先用在线测试确认部署就绪。默认四个 Mock 仅用于跑通流程。

Ask an administrator to configure/enable the model and grant your account access. The Worker loads it on first use by default. Local models can also preload or stay resident. Check readiness in the playground. The four default Mock models exercise the integration flow.

## 2. 创建业务 Key，配置地址与鉴权 / Create an application key and configure authentication

在 API Key 页面勾选所需模型并创建 Key，原文只展示一次；存入业务后端环境变量 MODELDock_API_KEY。业务 HTTP 地址用下方服务根地址并拼接 /v1/...；OpenAI SDK 的 base_url 则填服务根地址 + /v1。Key 不要放入前端页面或日志。

Create a key on the API Key page with the required model grants; its secret is shown once. Store it in your server environment as MODELDock_API_KEY. For HTTP use the service origin below plus /v1/...; for the OpenAI SDK use origin + /v1 as base_url. Keep keys out of browser code and logs.

```bash
# 服务根地址，不带 /v1；远程部署请替换为可访问的实际地址。
# Service origin, without /v1. Replace for a remote deployment.
export MODELDock_BASE_URL='http://localhost:8000'
export MODELDock_API_KEY='替换为工作台创建的 ModelDock Key / replace with your key'
curl "$MODELDock_BASE_URL/v1/models" \
  -H "Authorization: Bearer $MODELDock_API_KEY"
```

业务 API Key 只能调用 `/v1`，不能调用 `/api/v1` 的管理接口。Web 会话鉴权主要用于工作台，写操作需 CSRF；服务对接用 Bearer Key，无需先登录取得 Cookie。请不要将 Key 或完整推理内容写入日志。

Business API keys call `/v1` and cannot call `/api/v1` management endpoints. Session authentication is mainly for the console and requires CSRF on writes. Server integrations use Bearer keys without first obtaining a login cookie. Keep keys and complete inference content out of logs.

## 3. 查询模型，选择调用方式 / Discover a model and choose an endpoint

携带 `Authorization: Bearer <Key>` 调用 GET /v1/models。用 data[].id 作为 model，并按 capability/operations 选择下表流程。HTTPX 的 base_url 填服务根地址，不能再追加一次 /v1。

Call GET /v1/models with `Authorization: Bearer <Key>`. Use data[].id as model and choose a flow below by capability/operations. Set HTTPX base_url to the service origin so /v1 is not duplicated.

## 4. 按需上传输入，再提交推理 / Upload inputs when needed, then submit inference

纯文本、文生图和 TTS 可直接提交。异步 ASR 和发音评测、图片编辑、视频、字幕先 POST /v1/files，取得 id 后填入对应 *_file_id 或 file_id；同步 ASR 和发音评测直接在 multipart 中带 file。文件必须属于调用账号且未过期。

Submit text, text-to-image and TTS directly. For async ASR and pronunciation assessment, image editing, video and subtitles, first POST /v1/files and place its id in the relevant *_file_id or file_id. For synchronous ASR and pronunciation assessment, send the file directly as multipart. Inputs must be unexpired and owned by the calling account.

## 5. 读取同步结果，或轮询异步任务 / Read a synchronous result or poll an async task

同步接口直接读取 JSON、SSE 或音频正文。异步提交得到 202 后保存 task.id，每隔约 2 秒 GET /v1/tasks/{task_id}；只有 status=succeeded 才读取结果，failed/cancelled 则停止等待。设置业务截止时间；429 遵守 Retry-After，轮询同样消耗 Key 的 RPM。

Read JSON, SSE or audio directly for synchronous calls. After async HTTP 202, save task.id and GET /v1/tasks/{task_id} about every two seconds. Read results only on succeeded; stop on failed/cancelled. Set an application deadline, honor Retry-After on 429, and budget polling against the key’s RPM.

## 6. 取结果，处理取消、重试与清理 / Consume results and handle cancellation, retries and cleanup

ASR 读取 result.text；图片、TTS、视频、字幕按 result.files[].url 带鉴权下载。等待超时或用户放弃时请求 cancel 并继续确认终态；解决错误后可显式 retry，改为轮询新 id。默认保留 7 天，重要结果及时保存；远端重试可能再次计费。

Read result.text for ASR. Download result.files[].url with authorization for image, TTS, video and subtitle jobs. On timeout/abandonment request cancel and confirm terminal state. Retry explicitly after resolving errors and poll the new id. Save needed outputs before the default seven-day retention expires; remote retries can incur another charge.

## 场景与接口选择 / Use cases and endpoint selection

```mermaid
sequenceDiagram
    participant App as 业务系统 / Application
    participant API as ModelDock API
    App->>API: GET /v1/models (Bearer Key)
    API-->>App: model name + capability
    opt 任务需要文件 / File input required
        App->>API: POST /v1/files
        API-->>App: file.id
    end
    App->>API: POST /v1/tasks (model, capability, parameters)
    API-->>App: 202 + task.id
    Note over API: Worker 后台执行，状态持久化 / Background execution with persisted state
    loop queued / running
        App->>API: GET /v1/tasks/{task_id}
        API-->>App: status + progress
    end
    App->>API: GET /v1/tasks/{task_id}
    API-->>App: succeeded + result / failed + error
    opt 文件结果 / File result
        App->>API: GET result.files[].url (Bearer Key)
        API-->>App: 文件内容 / File bytes
    end
```


| 场景 / Use case | 调用顺序与结果 / Sequence and output |
|---|---|
| 文本 / Text | POST /v1/chat/completions → 读取完整回答或累积 SSE 文字。文本不经 /v1/tasks。<br>POST /v1/chat/completions → read the complete reply or accumulate SSE text. Text does not use /v1/tasks. |
| 图片 / Images | 文生图：POST /v1/images/generations → 鉴权下载；后台生成：POST /v1/tasks (capability=image) → 轮询 → 下载。图片编辑需先上传图片。<br>Text-to-image: POST /v1/images/generations → authenticated download. Background: POST /v1/tasks (capability=image) → poll → download. Upload an image first for editing. |
| 语音合成 / Speech | POST /v1/audio/speech → 保存/播放音频二进制；后台合成：POST /v1/tasks (capability=tts) → 轮询 → 下载音频。<br>POST /v1/audio/speech → save/play audio bytes. Background: POST /v1/tasks (capability=tts) → poll → download audio. |
| 语音识别 / ASR | 同步：POST /v1/audio/transcriptions（带 WAV）；后台：上传 WAV → POST /v1/tasks (capability=asr) → 轮询 → result.text。<br>Synchronous: POST /v1/audio/transcriptions with WAV. Background: upload WAV → POST /v1/tasks (capability=asr) → poll → result.text. |
| 发音评测 / Pronunciation | 同步调用 POST /v1/audio/pronunciation，随 WAV 提交目标文本（英语加 `language=en`），直接读取评分。后台评测先上传 WAV，再提交 POST /v1/tasks（capability=pronunciation）并轮询。<br>POST /v1/audio/pronunciation with the WAV and reference text for a direct score. Set `language=en` for English. For background assessment, upload the WAV, POST /v1/tasks (capability=pronunciation) and poll. |
| 视频 / Video | 上传所需图片/音频/视频 → POST /v1/tasks (capability=video) → 轮询 → 下载视频；operation 与输入须匹配。<br>Upload the required images/audio/video → POST /v1/tasks (capability=video) → poll → download video. Match operation to its required inputs. |
| 字幕 / Subtitles | 上传音频，准备 text 或上传文本 → POST /v1/tasks (capability=subtitle) → 轮询 → 下载 ASS 字幕。<br>Upload audio, provide text or upload a text file → POST /v1/tasks (capability=subtitle) → poll → download ASS subtitles. |

表中 `tasks(capability)` 表示 `POST /v1/tasks`，随后 `GET /v1/tasks/{task_id}`。默认仅提供四个 Mock 模型，视频/编辑/字幕需管理员显式准备对应 Adapter 和模型。只需要同步转写时，文件直接提交 `/v1/audio/transcriptions`，不必先上传。

In the table, `tasks(capability)` means `POST /v1/tasks` followed by `GET /v1/tasks/{task_id}`. Only four Mock models are seeded. Video/editing/subtitles require an explicitly configured adapter and model. For synchronous transcription, send the file directly to `/v1/audio/transcriptions` without a separate upload.

## 完整可执行示例 / Complete runnable example

示例文件：[examples/integration_flow.py](../examples/integration_flow.py)。项目依赖已包含 `httpx`。准备一个有效 PCM WAV 文件，并配置自己的 Key：

The project includes `httpx`. Prepare a valid PCM WAV and your own key, then run [examples/integration_flow.py](../examples/integration_flow.py):

```bash
export MODELDock_INPUT_WAV='./input.wav'
export MODELDock_OUTPUT_TEXT='./transcript.txt'
# 可选：替换为 GET /v1/models 可见的 ASR 模型名。
# Optional: choose an ASR model name visible from GET /v1/models.
export MODELDock_ASR_MODEL='mock-asr'
.venv/bin/python examples/integration_flow.py
```

示例使用 httpx（项目依赖已包含）和本地 input.wav：查模型 → 上传 → 提交 → 限时轮询 → 保存 transcript.txt。请用自己的 Key；mock-asr 只返回固定模拟文字。程序不会自动重试生成任务。

This httpx example uses local input.wav: discover → upload → submit → poll with a deadline → save transcript.txt. Use your own key. mock-asr returns a fixed simulated transcript. The program never automatically retries inference.

```python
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
```

文件输出的任务（image/tts/video/subtitle）在成功后使用同一个客户端下载；不要对下载 URL 丢失鉴权，也不要将 Bearer Key 拼入 URL 查询参数：

For file-producing tasks, download with the same client after success. Preserve authentication on result URLs and never put a Bearer key in URL query parameters:

```python
import mimetypes

for index, file in enumerate(task["result"]["files"], start=1):
    response = client.get(file["url"])
    response.raise_for_status()
    # Choose your own local output name; media_type identifies the content format.
    extension = mimetypes.guess_extension(file["media_type"]) or ".bin"
    Path(f"output-{index}{extension}").write_bytes(response.content)
```

业务系统应保存 `task.id` 和 `request_id` 到自己的任务记录。等待超时不代表推理失败；示例请求取消后结束本地等待，需用保存的 ID 查询至终态。连接中断或提交响应丢失时，先通过任务列表核对，不要盲目重发生成请求或自动重试。客户端自定义 `X-Request-ID` 仅用于诊断，不提供幂等去重。

Persist `task.id` and `request_id` in your application. A waiting timeout does not prove inference failed. The example requests cancellation and stops waiting locally; use the saved ID to confirm a terminal state. If a connection drops or submission response is lost, inspect the task list before resubmitting. A custom `X-Request-ID` is diagnostic, not an idempotency key.

## 每个业务接口做什么 / What each business endpoint does

### GET `/v1/models` — 列出可调用模型 / List callable models

接入前确认当前 Key 能调用哪些已启用模型，以及各模型支持的能力和操作。此接口只读目录，不加载模型或发起推理。

Before calling inference, discover enabled models available to the current key and their capabilities/operations. This reads the catalog without loading models or running inference.

**下一步 / Next:** 选取 data[].id 作为后续请求的 model（模型名称，不是管理端 UUID）；列表为空时请管理员检查模型启用状态及用户和 Key 的授权。

Use data[].id as model in the next request (the API name, not the management UUID). For an empty list, ask the administrator to check enabled models and user/key grants.

### POST `/v1/chat/completions` — 文本对话与流式生成 / Generate text or stream a conversation

用于纯文本问答、摘要和多轮对话。提交 messages 后可等待完整回答，或用 stream=true 逐段接收文字。历史消息由调用方在每次请求中提供。

Use for text questions, summaries and conversations. Submit messages for a complete reply or set stream=true for incremental text. The caller sends conversation history on each request.

**下一步 / Next:** 普通响应读取 choices[0].message.content；流式响应累积 choices[].delta.content，处理 finish_reason、错误和 [DONE]。文本直接走此接口。

Read choices[0].message.content for a regular reply. For streaming, accumulate choices[].delta.content and handle finish_reason, errors and [DONE]. Send text generation directly to this endpoint.

### POST `/v1/images/generations` — 同步生成图片 / Generate images synchronously

根据 prompt 生成图片，并在本次 HTTP 请求中等待结果；适合能在请求超时内完成的文生图。编辑图片或耗时生成使用异步任务。

Generate images from prompt and wait for results in this HTTP request. Use for text-to-image calls that fit your request timeout; use async tasks for editing or longer jobs.

**下一步 / Next:** 读取 data[].url 并带同一 Key 下载，或解码 data[].b64_json。需要后台执行时改为 POST /v1/tasks，capability=image。

Download data[].url with the same key, or decode data[].b64_json. For background execution use POST /v1/tasks with capability=image.

### POST `/v1/audio/speech` — 同步将文字合成为语音 / Synthesize speech synchronously

把 input 文本转换为音频，适合播报、朗读和语音回复；本次请求等待并直接返回音频内容。Mock 返回提示音，真实语音取决于所选模型。

Convert input text to audio for narration, reading or voice replies. This request waits and returns audio bytes directly. Mock returns a tone; real speech depends on the selected model.

**下一步 / Next:** 按 Content-Type 保存或播放二进制；X-File-ID 可用于后续文件查询。需要后台执行时使用 capability=tts 的异步任务。

Save or play the bytes according to Content-Type. X-File-ID can be used for later file lookup. Use an async task with capability=tts for background processing.

### POST `/v1/audio/transcriptions` — 同步把音频识别为文字 / Transcribe audio synchronously

将一个 PCM WAV 文件识别成文字，适合短音频或录音分段识别。直接在 multipart 中提交文件，无需先调用上传接口。

Convert a PCM WAV file into text, suitable for short clips or independent recording segments. Submit the file directly as multipart; a separate upload call is unnecessary.

**下一步 / Next:** JSON 响应读取 text，text 格式响应读取正文。需要后台识别时先 POST /v1/files，再提交 capability=asr 的任务。

Read text from a JSON response or the body for text output. For background transcription, upload with POST /v1/files, then submit capability=asr.

### POST `/v1/audio/pronunciation` — 同步评测普通话或英语发音 / Assess Mandarin or English pronunciation synchronously

用 multipart/form-data 一次提交 `model`、`reference_text`（默认 `zh` 为 1–32 个汉字，`language=en` 为 1–200 个英文字符）与 `file`（最长 15 秒的 PCM WAV）。参见[同步调用示例](API.md#同步发音评测--synchronous-pronunciation-assessment)。

Send `model`, `reference_text` (default `zh` for 1–32 Han characters or `language=en` for 1–200 characters of English text) and `file` (PCM WAV up to 15 seconds) together as multipart/form-data. See the [synchronous example](API.md#同步发音评测--synchronous-pronunciation-assessment).

读取 `score`、中文声调 `words[].syllables` 或英文音素 `words[].phones`。若 `retry_recommended` 为 true，请根据 `audio_issues` 提示重录。

Read `score` and either Mandarin `words[].syllables` or English `words[].phones`. If `retry_recommended` is true, check `audio_issues` and ask for another recording.

### POST `/v1/tasks` — 提交后台推理任务 / Submit a background inference task

创建可持久化的图片、语音、视频或字幕任务，适合耗时调用或提交后离开页面的场景。需文件输入时先上传；202 表示接收，尚未得到推理结果。

Create a durable image, speech, video or subtitle job for long calls or processing that continues after leaving the page. Upload required input files first. HTTP 202 means accepted, not completed.

**下一步 / Next:** 保存 id 和 request_id，再调用 GET /v1/tasks/{task_id} 轮询。文本生成使用 chat/completions。

Save id and request_id, then poll GET /v1/tasks/{task_id}. Use chat/completions for text generation.

### GET `/v1/tasks` — 查找和恢复任务记录 / Find and recover task records

分页查看自己的媒体任务，用于任务中心、页面刷新后恢复记录，或按状态筛选待处理工作。此接口只查记录，不会创建或重新执行任务。

List your media jobs for a task center, recovery after page reload, or filtering work by status. This reads records without creating or re-executing jobs.

**下一步 / Next:** 从 data[] 找到目标 id，再查单个任务获取最新状态或执行取消/重试；使用 total 判断是否继续分页。

Take the target id from data[], then fetch the task or cancel/retry it as appropriate. Use total to determine whether more pages remain.

### GET `/v1/tasks/{task_id}` — 查询任务状态和结果 / Read task status and results

读取已提交任务的当前状态、进度、结果及执行错误，是异步对接的轮询接口。查询成功的 HTTP 200 不代表推理成功。

Read a submitted job’s current state, progress, result and execution error. This is the async polling endpoint. HTTP 200 means the query worked, not that inference succeeded.

**下一步 / Next:** queued/running 时间隔轮询；succeeded 时读取 result.text 或下载 result.files；failed/cancelled 时结束等待并处理 error。

Poll at intervals while queued/running. On succeeded, read result.text or download result.files. Stop waiting and handle error when failed/cancelled.

### POST `/v1/tasks/{task_id}/cancel` — 请求取消任务 / Request task cancellation

用户放弃操作或业务等待超时时，请求取消自己的排队/运行任务。运行中的取消是协作式操作，不等同于立即停止。

Request cancellation of your queued/running job when the user abandons work or your application stops waiting. Cancellation of a running job is cooperative, not immediate.

**下一步 / Next:** 继续查询原任务直到终态；检查 cancel_requested 和 execution_metadata.cancellation。远端执行或计费不保证停止。

Keep querying the original task until terminal. Inspect cancel_requested and execution_metadata.cancellation; remote execution or billing may continue.

### POST `/v1/tasks/{task_id}/retry` — 用原参数创建重试任务 / Create a retry using the original inputs

为 failed/cancelled 任务重新提交同一模型和输入；用于排除故障后显式重试。它创建新任务，保留原记录，并重新校验当前权限、模型及输入文件。

Explicitly resubmit a failed/cancelled job using its original model and inputs after resolving the cause. It creates a new job, preserves the original and rechecks current grants, model and input files.

**下一步 / Next:** 保存返回的新 id 并轮询新任务；输入已过期或需修改参数时，应重新上传并创建任务。远端重试可能再次计费。

Save and poll the new id. If inputs expired or parameters must change, upload again and create a fresh task. Remote retries may incur another charge.

### POST `/v1/files` — 上传可复用的输入文件 / Upload a reusable input file

将本地图片、音频、视频或文本保存为当前用户的文件资源，供异步 ASR、发音评测、图片编辑、视频和字幕任务引用。上传本身不发起推理。

Store local image, audio, video or text as an owned file for async ASR, pronunciation assessment, image editing, video or subtitles. Uploading alone does not start inference.

**下一步 / Next:** 保存返回的 id，填入下一次任务的 file_id、image_file_id 等对应字段；url 用于鉴权预览或下载。

Save the returned id and pass it as file_id, image_file_id or the appropriate task input. The url is for authenticated preview/download.

### GET `/v1/files` — 浏览当前用户的文件 / Browse your files

分页查找自己尚未过期的上传文件和生成结果，适合文件选择器、重复使用输入和文件管理。这里只返回元数据，不返回文件内容。

Find your unexpired uploads and generated outputs for a file picker, input reuse or file management. This returns metadata, not file bytes.

**下一步 / Next:** 选择 data[].id 引用到任务；需要确认单个文件时查详情，需要内容时调用对应 content 接口。

Use data[].id as a task input. Fetch file details to inspect one file, or use its content endpoint to read bytes.

### GET `/v1/files/{file_id}` — 查看单个文件信息 / Inspect one file’s metadata

按 file_id 读取文件名、MIME 类型、大小、所属任务和过期时间，用于展示信息或检查待引用的文件是否仍可访问。不会下载文件内容。

Read filename, MIME type, size, related task and expiration by file_id. Use it to display details or check whether an input remains accessible. This does not download bytes.

**下一步 / Next:** 读取返回的 url，再调用 content 接口获取内容；过期或删除的文件返回 404，应重新上传或重新生成。

Read the returned url and call the content endpoint for bytes. Expired/deleted files return 404 and must be uploaded or generated again.

### GET `/v1/files/{file_id}/content` — 下载或预览文件内容 / Download or preview file bytes

读取已上传文件或推理产物的原始内容，供应用保存图片、播放音频、获取视频或导出字幕。结果 URL 是鉴权入口。

Read raw uploaded or generated content to save images, play audio, retrieve video or export subtitles. Result URLs are authenticated endpoints.

**下一步 / Next:** 在请求中携带同一用户的 API Key；根据 Content-Type 保存或播放正文，浏览器前端可先鉴权 fetch 再生成 Blob URL。

Send an API key belonging to the same user. Save/play the body according to Content-Type; browser clients can fetch with authorization and create a Blob URL.

### DELETE `/v1/files/{file_id}` — 删除不再需要的文件 / Delete an unneeded file

删除自己不再需要的文件及其内容，用于业务清理。删除后依赖该文件的下载链接失效，历史任务中的文件引用可能仍保留。

Delete an owned file and its bytes when no longer needed. Its download URL becomes unavailable, although historical task records may retain the reference.

**下一步 / Next:** 204 表示完成且无正文；409 file_busy 时先等待引用它的排队/运行任务结束。需要继续使用的结果应先下载保存。

HTTP 204 means deletion completed without a body. For 409 file_busy, wait for referencing queued/running jobs to finish. Download results you still need before deleting.

## 常见接入问题 / Common integration problems

| 现象 / Symptom | 处理方式 / Action |
|---|---|
| 模型列表为空 / Empty model list | 检查模型启用、用户授权与 Key 范围的交集 / Check enabled models and the intersection of user/key grants. |
| model_not_found | 使用业务列表的模型名称，不用管理 UUID；检查授权 / Use the business model name, not the management UUID; check grants. |
| worker_unavailable / worker_lost | 请运维恢复单 Runtime Worker，读取任务实际状态后决定是否显式重试 / Restore the single Worker and inspect the task before deciding to retry. |
| 文件 URL 浏览器打开失败 / Cannot open result URL | 使用同一用户鉴权下载，或鉴权 fetch 后创建 Blob URL；检查保留期 / Authenticate as the same user, or fetch then create a Blob URL; check retention. |
| 429 | 遵守 Retry-After 并降低轮询频率；不自动重发生成 POST / Honor Retry-After and reduce polling; do not automatically repeat generation POSTs. |
| 202 或查询 200 后业务失败 / Failure after HTTP 202 or query 200 | 检查 Task.status 和 Task.error.code，用 request_id 排查 / Inspect Task.status and Task.error.code; diagnose with request_id. |
| 404 文件已过期 / Expired file | 重新上传输入或重新生成输出；任务历史可能仍保留旧引用 / Re-upload or regenerate; historical jobs may retain stale references. |

更完整的参数、状态码与兼容边界见 [API 合约](API.md) 和 [任务参考](TASKS.md)。

See [API contracts](API.md) and [task reference](TASKS.md) for complete fields, errors and compatibility limits.
