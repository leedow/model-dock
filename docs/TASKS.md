# 异步任务接口详情 / Async task API reference

首次接入请先读 [业务系统对接指南](INTEGRATION.md)，明确先上传、再提交、轮询与下载的完整顺序，以及每个接口的用途。本页侧重任务字段与返回结构。

For first-time integration, start with the [integration guide](INTEGRATION.md) for upload → submit → poll → consume and per-endpoint purposes. This page focuses on task field contracts.


这些接口使用 `/v1`，支持图片、语音合成、语音识别、发音评测、视频和字幕。文本使用 `/v1/chat/completions`。工作台 **接入文档 → 接口详情**、Swagger `/docs` 与 `/openapi.json` 发布当前任务参数。

These `/v1` endpoints support images, speech synthesis, transcription, video and subtitles. Text uses `/v1/chat/completions`. The console’s **Documentation → API reference** and local Swagger/OpenAPI expose the deployed field definitions, including all five parameter schemas.

所有业务接口均需 `Authorization: Bearer <API Key>` 或有效登录会话；会话写请求还需 X-CSRF-Token。文件和任务仅能由所有者访问。

All business endpoints require `Authorization: Bearer <API Key>` or a valid session. Session writes also require X-CSRF-Token. Tasks and files are scoped to their owner.

API Key 权限与所属用户当前授权取交集。轮询也计入 Key 的 RPM，429 返回 `Retry-After`。所有响应带 `X-Request-ID`；请求可提供 1–80 个安全字符（字母、数字、`.`、`_`、`-`），不合法时服务生成新 ID。

API key model access is intersected with current user grants. Polling counts toward RPM; 429 includes `Retry-After`. Every response includes `X-Request-ID`. Clients may supply 1–80 letters, digits, dots, underscores or hyphens; invalid IDs are replaced.

## 接口一览 / Endpoints

| 方法与路径 / Method and path | 请求 / Request | 成功 / Success |
|---|---|---|
| `POST /v1/tasks` | JSON：model、capability、parameters | 202 `Task` |
| `GET /v1/tasks` | 查询：status、offset、limit / Query parameters | 200 `{data: Task[], total: integer}` |
| `GET /v1/tasks/{task_id}` | 路径 task_id，无请求体 / Path ID, no body | 200 `Task` |
| `POST /v1/tasks/{task_id}/cancel` | 路径 task_id，无请求体 / Path ID, no body | 202 当前 / current `Task` |
| `POST /v1/tasks/{task_id}/retry` | 路径 task_id，无请求体 / Path ID, no body | 202 新 / new `Task` |

路径 `task_id` 为提交响应中的 `id`（string），必填。下文的 ID、模型名及时间均为示意；只有四个 Mock 模型默认存在，其他模型需管理员显式配置并授权。

The required string `task_id` comes from the submission response’s `id`. IDs, model names and timestamps below are illustrative. Only four Mock models are seeded; other models require explicit administrator configuration and grants.

## 创建任务 / Create: POST /v1/tasks

Content-Type: `application/json`

JSON 提交成功返回 HTTP 202 和 queued 任务。202 代表已接收，执行结果需轮询；此接口不接受 chat。

JSON submission returns HTTP 202 and a queued task. Acceptance does not mean execution succeeded; poll for the outcome. This endpoint does not accept chat.

| 字段 / Field | 类型 / Type | 必填 / Required | 默认 / Default | 约束 / Constraints |
|---|---|---|---|---|
| `model` | string | 是 / Yes | — | — |
| `capability` | "image" / "tts" / "asr" / "pronunciation" / "video" / "subtitle" | 是 / Yes | — | — |
| `parameters` | object | 否 / No | `{}` | 依能力校验 / Validated by capability |

model 和 capability 放在顶层，parameters 中无需重复 model。ASR、编辑图片、视频和字幕所需文件须先上传至 POST /v1/files，再传入文件 ID。video/subtitle 示例模型名需替换为已配置且已授权的模型。

Keep model and capability at the top level; do not repeat model inside parameters. Upload input files with POST /v1/files and pass their IDs for ASR, image editing, video and subtitles. Replace video/subtitle example model names with configured, authorized models.

未知 JSON 字段返回 422；Adapter 不支持的参数可能返回 400 `unsupported_parameter`。以下表格为协议范围，实际支持范围还受 Adapter 配置约束；可从模型列表的 `capability` / `operations` 及适配器页确认。

Unknown JSON fields return 422. Adapter-specific rejection may return 400 `unsupported_parameter`. Tables show protocol limits; configured adapters can be more restrictive. Inspect model `capability` / `operations` and adapter details.

### parameters: image

prompt 必填（1–8000 字符）。operation 默认 generate；edit 另需 image_file_id。Mock 仅支持 generate、256x256/512x512/1024x1024，不支持 aspect_ratio/resolution。其他尺寸和编辑能力由 Adapter 决定。

prompt is required (1–8000 characters). operation defaults to generate; edit also requires image_file_id. Mock supports only generate and 256x256/512x512/1024x1024, with no aspect_ratio/resolution. Other sizes and editing depend on the adapter.

| 字段 / Field | 类型 / Type | 必填 / Required | 默认 / Default | 约束 / Constraints |
|---|---|---|---|---|
| `prompt` | string | 是 / Yes | — | minLength=1; maxLength=8000 |
| `n` | integer | 否 / No | 1 | minimum=1; maximum=4 |
| `size` | string | 否 / No | "512x512" | pattern=^\d{2,5}x\d{2,5}$ |
| `aspect_ratio` | string / null | 否 / No | null | maxLength=16 |
| `resolution` | string / null | 否 / No | null | maxLength=32 |
| `response_format` | "url" / "b64_json" | 否 / No | "url" | — |
| `operation` | "generate" / "edit" | 否 / No | "generate" | — |
| `image_file_id` | string / null | 否 / No | null | — |

```json
{
  "model": "mock-image",
  "capability": "image",
  "parameters": {
    "prompt": "a blue planet",
    "size": "512x512",
    "n": 1
  }
}
```

{mock: boolean, files: File[]}；url/b64_json 只影响同步生图接口，任务结果始终提供文件记录。

{mock: boolean, files: File[]}; url/b64_json affects only synchronous image responses. Tasks always return file records.

### parameters: tts

input 必填。协议上限 100000 字符，Mock 与 v1 语音限制 4096。Mock 仅支持 alloy/echo/nova、wav、volume=1、pitch=0，输出为提示音；真实音色、格式及参数由 Adapter 决定。

input is required. The protocol allows 100000 characters; Mock and v1 speech limit input to 4096. Mock supports alloy/echo/nova, wav, volume=1 and pitch=0 and produces a tone. Real voices, formats and parameters depend on the adapter.

| 字段 / Field | 类型 / Type | 必填 / Required | 默认 / Default | 约束 / Constraints |
|---|---|---|---|---|
| `input` | string | 是 / Yes | — | minLength=1; maxLength=100000 |
| `voice` | string | 否 / No | "alloy" | minLength=1; maxLength=128 |
| `response_format` | "wav" / "mp3" | 否 / No | "wav" | — |
| `volume` | number | 否 / No | 1 | minimum=0.5; maximum=2 |
| `pitch` | number | 否 / No | 0 | minimum=-12; maximum=12 |
| `speed` | number | 否 / No | 1 | minimum=0.25; maximum=4 |

```json
{
  "model": "mock-tts",
  "capability": "tts",
  "parameters": {
    "input": "Hello",
    "voice": "alloy",
    "response_format": "wav"
  }
}
```

{mock: boolean, files: File[]}；Mock 可能另有 notice。按 files[].media_type 识别实际音频格式。

{mock: boolean, files: File[]}; Mock may also include notice. Use files[].media_type for the actual audio format.

### parameters: asr

file_id 必填且须为当前用户有效的 PCM WAV。language 可选（最多 20 字符），Mock 不按语言改变结果。response_format 为 json/text（默认 json），异步查询始终返回 JSON 任务对象，文字位于 result.text。

file_id must identify an unexpired PCM WAV owned by the current user. language is optional (up to 20 characters) and does not change Mock output. response_format accepts json/text (default json); async polling always returns a JSON task, with text in result.text.

| 字段 / Field | 类型 / Type | 必填 / Required | 默认 / Default | 约束 / Constraints |
|---|---|---|---|---|
| `file_id` | string | 是 / Yes | — | — |
| `language` | string / null | 否 / No | null | maxLength=20 |
| `response_format` | "json" / "text" | 否 / No | "json" | — |

```json
{
  "model": "mock-asr",
  "capability": "asr",
  "parameters": {
    "file_id": "uploaded-audio-id",
    "language": "zh"
  }
}
```

{text: string, mock: boolean}；Mock 明确返回模拟转写。

{text: string, mock: boolean}; Mock explicitly returns a simulated transcript.

<a id="普通话发音评测--mandarin-pronunciation"></a>

### 中英文发音评测 / Mandarin and English pronunciation

先上传当前用户的 WAV，取得 `id`。录音为 8–96 kHz、单或双声道 PCM WAV，最长 15 秒。

Upload a WAV under the calling account and use the returned `id`. The input is mono or stereo PCM WAV, 8–96 kHz, up to 15 seconds.

```bash
curl "$MODELDock_BASE_URL/v1/files" \
  -H "Authorization: Bearer $MODELDock_API_KEY" \
  -F 'file=@recording.wav;type=audio/wav'
```

```json
{
  "model": "pronunciada-zh",
  "capability": "pronunciation",
  "parameters": {
    "file_id": "842bccfc-6724-43ba-be9f-d1f64a4e8d3a",
    "reference_text": "妈"
  }
}
```

`parameters.file_id` 和 `reference_text` 均必填。默认 `parameters.language=zh`，接受 1–32 个汉字。英语使用 `parameters.language=en`，接受 1–200 个字符，至少一个英文字母，可含数字、空格和常用英文标点。提交至 `POST /v1/tasks` 后轮询 `GET /v1/tasks/{task_id}`。下面是一个 `result` 示例。

Both `parameters.file_id` and `reference_text` are required. The default `parameters.language=zh` accepts 1–32 Han characters. Use `parameters.language=en` for 1–200 characters with at least one English letter, optionally including digits, spaces and common punctuation. Submit to `POST /v1/tasks` and poll `GET /v1/tasks/{task_id}`. Example `result`:

```json
{
  "engine": "pronunciada",
  "mock": false,
  "language": "zh",
  "reference_text": "妈",
  "score": 0.73,
  "retry_recommended": false,
  "audio_issues": [],
  "words": [{
    "text": "妈",
    "score": 0.68,
    "sounds_score": 0.95,
    "omitted": false,
    "syllables": [{"text": "妈", "expected_tone": 1, "heard_tone": 3, "tone_score": 0.21}]
  }]
}
```

英语请求示例 / English request

```json
{
  "model": "pronunciada-zh",
  "capability": "pronunciation",
  "parameters": {
    "file_id": "842bccfc-6724-43ba-be9f-d1f64a4e8d3a",
    "language": "en",
    "reference_text": "Hello, world!"
  }
}
```

英文结果包含 `language: "en"`，沿用整体与逐词评分。每个词的 `syllables` 为空数组，`phones` 按顺序列出目标音素 `ipa`、评分 `score` 和 `heard`（`null` 表示未报告替代音，空字符串表示漏读）。`words[].stress_score` 表示单词重音评分，顶层 `fluency` 和 `completeness` 分别为流利度与完整度。无法评分时省略这些可选字段。

English results include `language: "en"` and the same overall and per-word scores. Each word has empty `syllables` and ordered `phones` with target `ipa`, `score` and `heard` (`null` for no reported substitution, an empty string for a missing sound). Optional `words[].stress_score`, top-level `fluency` and `completeness` are omitted when unavailable.

评分范围为 0–1。声调 1–4 对应四声，5 为轻声，`null` 表示缺少可报告分数或声调。`retry_recommended=true` 时，`audio_issues` 提供原因，例如 `too_short`、`too_noisy` 或 `mostly_silence`，此时整体评分为 `null`、`words` 为空。任务 `succeeded` 表示取得评测响应。

Scores range from 0 to 1. Tone values 1–4 are the four lexical tones, 5 is neutral, and `null` means the score or tone is unavailable. When `retry_recommended=true`, `audio_issues` reports reasons such as `too_short`, `too_noisy` or `mostly_silence`, `score` is `null`, and `words` is empty. A `succeeded` task means an assessment response is available.

### parameters: video

operation：image_to_video 需 image_file_id；start_end 另需 end_image_file_id；lip_sync 需 image_file_id + audio_file_id；upscale 需 video_file_id。scale 仅 upscale 可修改；audio_start/audio_end 仅 lip_sync 可设置，单位秒且结束须晚于开始。其他操作不接受多余文件。时长、分辨率与操作须在 Adapter 支持范围内。

operation: image_to_video requires image_file_id; start_end also requires end_image_file_id; lip_sync requires image_file_id + audio_file_id; upscale requires video_file_id. Only upscale allows a custom scale. Only lip_sync allows audio_start/audio_end, in seconds, with end after start. Other operations reject unrelated input files. Duration, resolution and operation must be supported by the adapter.

| 字段 / Field | 类型 / Type | 必填 / Required | 默认 / Default | 约束 / Constraints |
|---|---|---|---|---|
| `operation` | "image_to_video" / "start_end" / "lip_sync" / "upscale" | 否 / No | "image_to_video" | — |
| `prompt` | string | 否 / No | "" | maxLength=8000 |
| `image_file_id` | string / null | 否 / No | null | — |
| `end_image_file_id` | string / null | 否 / No | null | — |
| `audio_file_id` | string / null | 否 / No | null | — |
| `video_file_id` | string / null | 否 / No | null | — |
| `aspect_ratio` | string / null | 否 / No | null | maxLength=16 |
| `resolution` | string / null | 否 / No | null | maxLength=32 |
| `duration` | number / null | 否 / No | null | maximum=120; exclusiveMinimum=0 |
| `scale` | number | 否 / No | 2 | minimum=1; maximum=8 |
| `audio_start` | number | 否 / No | 0 | minimum=0 |
| `audio_end` | number / null | 否 / No | null | exclusiveMinimum=0 |

```json
{
  "model": "your-video-model",
  "capability": "video",
  "parameters": {
    "operation": "image_to_video",
    "image_file_id": "uploaded-image-id",
    "prompt": "Slow camera movement"
  }
}
```

{mock: false, files: File[]}；下载 files[].url 获取视频。

{mock: false, files: File[]}; download video from files[].url.

### parameters: subtitle

file_id 为音频文件。text（1–100000 字符）与 text_file_id 必须且只能提供一个；text_file_id 指向当前用户上传的 UTF-8 文本。需要已配置的字幕 Adapter。

file_id identifies audio. Provide exactly one of text (1–100000 characters) or text_file_id, referencing an uploaded UTF-8 text file owned by the current user. Requires a configured subtitle adapter.

| 字段 / Field | 类型 / Type | 必填 / Required | 默认 / Default | 约束 / Constraints |
|---|---|---|---|---|
| `file_id` | string | 是 / Yes | — | — |
| `text` | string / null | 否 / No | null | minLength=1; maxLength=100000 |
| `text_file_id` | string / null | 否 / No | null | — |

```json
{
  "model": "your-subtitle-model",
  "capability": "subtitle",
  "parameters": {
    "file_id": "uploaded-audio-id",
    "text": "Hello"
  }
}
```

{mock: false, files: File[]}；字幕文件为 ASS，文件信息见下方 File 结构。

{mock: false, files: File[]}; subtitles are ASS files. See the File structure below.

## 列表 / List: GET /v1/tasks

只列当前用户未过期的媒体任务，按创建时间倒序。status 可用 queued/running/succeeded/failed/cancelled；未知状态匹配空列表。offset 默认 0（≥0），limit 默认 50（1–200）。total 是应用筛选后、分页前的总数。

Lists the current user’s unexpired media tasks, newest first. status can be queued/running/succeeded/failed/cancelled; unknown statuses match no tasks. offset defaults to 0 (≥0), limit to 50 (1–200). total counts filtered tasks before pagination.

| 查询字段 / Query | 类型 / Type | 必填 / Required | 默认 / Default | 说明 / Notes |
|---|---|---|---|---|
| `status` | string | 否 / No | 不筛选 / No filter | queued / running / succeeded / failed / cancelled |
| `offset` | integer | 否 / No | 0 | ≥ 0 |
| `limit` | integer | 否 / No | 50 | 1–200 |

```http
GET /v1/tasks?status=running&offset=0&limit=20
Authorization: Bearer <API Key>
```

空结果返回 `{"data":[],"total":0}`。`total` 为 integer，`data` 每项均为下文的完整 Task 对象。非法分页返回 400 `invalid_pagination`。

Empty results return `{"data":[],"total":0}`. `total` is an integer; each `data` item is a complete Task object below. Invalid pagination returns 400 `invalid_pagination`.

## 查询 / Get: GET /v1/tasks/{task_id}

task_id 为提交响应中的 id。查询返回 HTTP 200；任务失败通过 error 字段表达。跨用户或已过期任务返回 404。

task_id is the id returned on submission. A successful query returns HTTP 200 even for a failed task; inspect error. Tasks owned by another user or expired tasks return 404.

```http
GET /v1/tasks/task-id
Authorization: Bearer <API Key>
```

## 取消 / Cancel: POST /v1/tasks/{task_id}/cancel

无需请求体，返回 HTTP 202 和当前任务。排队任务立即进入 cancelled；运行任务先置 cancel_requested=true，继续轮询到终态。终态任务保持原状态。远端任务或计费不保证停止，参见 execution_metadata.cancellation。

No request body. Returns HTTP 202 and the current task. Queued tasks become cancelled immediately; running tasks first set cancel_requested=true. Poll until terminal. Terminal tasks keep their state. Remote execution or billing may continue; inspect execution_metadata.cancellation.

```http
POST /v1/tasks/task-id/cancel
Authorization: Bearer <API Key>
```

排队取消响应示例 / Queued cancellation response:

```json
{
  "id": "task-id",
  "model": "mock-image",
  "capability": "image",
  "status": "cancelled",
  "progress": 0,
  "result": null,
  "error": null,
  "cancel_requested": true,
  "created_at": 1794614400,
  "started_at": null,
  "finished_at": 1794614401,
  "expires_at": 1795219200,
  "request_id": "request-id",
  "execution_metadata": {}
}
```

## 重试 / Retry: POST /v1/tasks/{task_id}/retry

无需请求体。仅 failed/cancelled 任务可重试，否则 409 invalid_task_state。重新校验当前模型及授权，返回 HTTP 202 和新的任务 ID；原任务保留。远端服务可能再次计费。

No request body. Only failed/cancelled tasks can be retried; other states return 409 invalid_task_state. Current model availability and grants are checked again. Returns HTTP 202 with a new task ID; the original is preserved. Remote services may charge again.

```http
POST /v1/tasks/task-id/retry
Authorization: Bearer <API Key>
```

成功响应结构与创建任务相同；`id` 是新任务 ID，`request_id` 关联本次重试请求。输入文件过期或当前模型不可用时可能被拒绝。

The response has the same shape as submission, with a new `id` and the retry request’s `request_id`. Expired input files or unavailable models may cause rejection.

## Task 返回对象 / Task response

创建、查询、取消和重试共用此结构，列表返回相同对象的数组。所有下表字段都会返回；“可空”不表示省略字段。

Create, get, cancel and retry share this structure; list returns an array of the same objects. All fields below are returned. Nullable values are not omitted.

| 字段 / Field | 类型 / Type | 必填 / Required | 默认 / Default | 约束 / Constraints |
|---|---|---|---|---|
| `id` | string | 是 / Yes | — | 任务唯一 ID / Unique task ID |
| `model` | string | 是 / Yes | — | 调用时的模型名称 / Model name |
| `capability` | "chat" / "image" / "tts" / "asr" / "pronunciation" / "video" / "subtitle" | 是 / Yes | — | 能力 / Capability |
| `status` | "queued" / "running" / "succeeded" / "failed" / "cancelled" | 是 / Yes | — | queued/running/succeeded/failed/cancelled |
| `progress` | integer | 是 / Yes | — | 0–100；不代表 ETA / Not an ETA |
| `result` | object / null | 是 / Yes | — | 可空，成功时按能力变化 / Nullable, capability-specific result |
| `error` | ErrorDetail / null | 是 / Yes | — | 可空，失败为 ErrorDetail / Nullable ErrorDetail on failure |
| `cancel_requested` | boolean | 是 / Yes | — | 取消请求已记录，不保证远端停止 / Cancellation requested, not proof of remote stop |
| `created_at` | number | 是 / Yes | — | UTC Unix 秒 / seconds |
| `started_at` | number / null | 是 / Yes | — | 可空，UTC Unix 秒 / Nullable UTC seconds |
| `finished_at` | number / null | 是 / Yes | — | 可空，UTC Unix 秒 / Nullable UTC seconds |
| `expires_at` | number | 是 / Yes | — | UTC Unix 秒 / seconds |
| `request_id` | string | 是 / Yes | — | 诊断关联 ID / Diagnostic correlation ID |
| `execution_metadata` | object | 否 / No | — | 默认 {}；可含脱敏 upstream_task_id/cancellation / Sanitized metadata |

提交成功响应示例 / Accepted submission response:

```json
{
  "id": "task-id",
  "model": "mock-image",
  "capability": "image",
  "status": "queued",
  "progress": 0,
  "result": null,
  "error": null,
  "cancel_requested": false,
  "created_at": 1794614400,
  "started_at": null,
  "finished_at": null,
  "expires_at": 1795219200,
  "request_id": "request-id",
  "execution_metadata": {}
}
```

成功查询示例 / Successful query response:

```json
{
  "id": "task-id",
  "model": "mock-image",
  "capability": "image",
  "status": "succeeded",
  "progress": 100,
  "result": {
    "mock": true,
    "files": [
      {
        "id": "file-id",
        "filename": "mock-image-1.png",
        "media_type": "image/png",
        "size": 2048,
        "created_at": 1794614401,
        "expires_at": 1795219201,
        "task_id": "task-id",
        "url": "/v1/files/file-id/content"
      }
    ]
  },
  "error": null,
  "cancel_requested": false,
  "created_at": 1794614400,
  "started_at": 1794614401,
  "finished_at": 1794614402,
  "expires_at": 1795219200,
  "request_id": "request-id",
  "execution_metadata": {}
}
```

### result 与 File / Result and files

| capability | result 结构 / Shape |
|---|---|
| image | `{"mock":true,"files":[File]}`（真实结果 mock=false / false for real inference） |
| tts | `{"mock":true,"notice":"Mock tone, not synthesized speech","files":[File]}`；真实结果通常无 notice / real results usually omit notice |
| asr | `{"text":"transcribed text","mock":true}`（真实结果 mock=false / false for real inference） |
| pronunciation | `PronunciationOutput`，见上方评测示例 / see the assessment example above |
| video | `{"mock":false,"files":[File]}` |
| subtitle | `{"mock":false,"files":[File]}`（ASS 字幕 / subtitles） |

`result` 可有 Adapter 附加字段。异步生图即使指定 `response_format=b64_json` 仍返回文件记录；该选项仅影响同步接口的表示。异步 ASR 即使指定 `response_format=text`，查询仍返回 JSON Task，文本在 `result.text`。

Adapters may add result fields. Async image results contain files even with `response_format=b64_json`, which controls only synchronous representation. Async ASR polling returns a JSON Task even with `response_format=text`; read `result.text`.

| 字段 / Field | 类型 / Type | 必填 / Required | 默认 / Default | 约束 / Constraints |
|---|---|---|---|---|
| `id` | string | 是 / Yes | — | — |
| `filename` | string | 是 / Yes | — | — |
| `media_type` | string | 是 / Yes | — | — |
| `size` | integer | 是 / Yes | — | 字节 / bytes |
| `created_at` | number | 是 / Yes | — | UTC Unix 秒 / seconds |
| `expires_at` | number | 是 / Yes | — | UTC Unix 秒 / seconds |
| `task_id` | string / null | 是 / Yes | — | 上传文件为 null / null for uploaded files |
| `url` | string | 是 / Yes | — | 相对路径，下载需相同鉴权 / Relative path, authenticated download |

```json
{
  "id": "file-id",
  "filename": "mock-image-1.png",
  "media_type": "image/png",
  "size": 2048,
  "created_at": 1794614401,
  "expires_at": 1795219201,
  "task_id": "task-id",
  "url": "/v1/files/file-id/content"
}
```

queued → running → succeeded / failed / cancelled。progress 为 0–100，并非剩余时间承诺。result/error 未产生时为 null；时间为 UTC Unix 秒。任务与文件默认保留 7 天。execution_metadata 可包含脱敏 upstream_task_id 和 cancellation，不包含凭据。结果文件删除或过期后，历史任务仍可能保留旧引用，下载返回 404。

queued → running → succeeded / failed / cancelled. progress is 0–100 and does not predict time remaining. result/error are null before available. Timestamps are UTC Unix seconds. Tasks and files default to seven-day retention. execution_metadata may include sanitized upstream_task_id and cancellation, never credentials. Historical tasks may retain deleted/expired file references; downloads then return 404.

## 错误 / Errors

HTTP 错误统一为 {error:{message,type,param,code}}。常见状态：400 参数/分页不支持；401 未鉴权；403 权限/CSRF；404 任务、文件或模型不可见；409 状态冲突；413 文件大小；422 字段校验；429 限流（含 Retry-After）；503 Worker/资源故障；504 超时。所有响应带 X-Request-ID；API Key 的轮询也计入 RPM。

HTTP errors use {error:{message,type,param,code}}. Common statuses: 400 unsupported parameters/pagination; 401 authentication; 403 permission/CSRF; 404 inaccessible task/file/model; 409 state conflict; 413 file size; 422 field validation; 429 rate limit (Retry-After); 503 Worker/resources; 504 timeout. All responses include X-Request-ID; API key polling counts toward RPM.

```json
{
  "error": {
    "message": "Task not found",
    "type": "invalid_request_error",
    "param": null,
    "code": "not_found"
  }
}
```

| ErrorDetail 字段 / Field | 类型 / Type | 说明 / Notes |
|---|---|---|
| `message` | string | 安全的可读提示，不作分支依据 / Sanitized human-readable text |
| `type` | string | invalid_request_error / authentication_error / server_error 等 / etc. |
| `param` | string 或 null / or null | 相关字段 / Related field |
| `code` | string | 稳定机器可读代码 / Stable machine-readable code |

异步执行失败时，查询仍为 HTTP 200，status=failed，error 为上述内层对象；例如 {code:"mock_failure",type:"server_error",message:"Configured mock failure",param:null}。请依据稳定 code 与 request_id 诊断，不依赖 message 文案。

When async execution fails, polling still returns HTTP 200 with status=failed and error set to the inner object above, e.g. {code:"mock_failure",type:"server_error",message:"Configured mock failure",param:null}. Diagnose using stable code and request_id rather than message text.

失败任务中的片段 / Failed task fragment:

```json
{
  "status": "failed",
  "result": null,
  "error": {
    "message": "Configured mock failure",
    "type": "server_error",
    "param": null,
    "code": "mock_failure"
  }
}
```

提交和重试会校验模型、权限、参数与输入文件；202 后的运行错误通过 `Task.error` 获取。Worker 失联标记 `worker_lost`，不会自动重新提交远端任务。更多错误码见 [API 合约](API.md#常见错误) 与 [第三方能力](API.md#可选第三方能力)。

Submission/retry validates models, permissions, parameters and input files. Execution errors after acceptance appear in `Task.error`. A lost Worker records `worker_lost` without automatically resubmitting remote jobs. See [API errors](API.md#常见错误) and [provider capabilities](API.md#可选第三方能力).
