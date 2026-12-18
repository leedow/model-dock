# API 合约

AI 文档入口：`/llms.txt`（索引）、`/llms-full.txt`（完整资料）、`/ai-docs/openapi.json`（当前业务接口 Schema）。原始文档 `/ai-docs/*.md` 可匿名读取，不执行推理或读取用户数据；业务端点仍需鉴权。接入 AI 的说明见 [AI 接入说明](AI_INTEGRATION.md)。

AI entry points: `/llms.txt` (index), `/llms-full.txt` (full context), and `/ai-docs/openapi.json` (deployed business schema). Allowlisted `/ai-docs/*.md` documents are public; they neither execute inference nor read user data. Business calls still require authentication. See the [agent handoff](AI_INTEGRATION.md).

## 从哪里开始 / Start here

先阅读 [业务系统对接指南](INTEGRATION.md)：按模型准备、创建 Key、查询模型、上传输入、选择同步/异步、取结果的顺序接入；指南逐个解释全部业务接口的用途与下一步操作，附可执行上传/异步识别示例。下文提供字段及协议细节。

Read the [application integration guide](INTEGRATION.md) for preparation, keys, discovery, inputs, sync/async selection and result consumption. It explains the purpose and next step for every business endpoint and includes a runnable upload/transcription example. This page provides field and protocol details.


## 本地模型加载策略 / Local model load policies

管理员通过登录会话和 CSRF 设置策略。业务 Key 不能调用管理接口。使用 `GET /api/v1/adapters` 的 `supports_load_policy` 判断是否支持。向 `POST /api/v1/models` 或 `PUT /api/v1/models/{id}` 提交完整配置时，顶层 `load_policy` 可选 `on_demand`、`preload`、`resident`。省略时新建默认按需，更新保留现值。非本地引擎只能使用按需策略。

`GET /api/v1/models` 返回 `load_policy`、`state`、`load_retry_count`（已开始的重试次数）、`next_load_retry_at`（Unix 秒或 null）和 `last_error`。对启用中的驻留模型调用 `POST /api/v1/models/{id}/unload` 返回 409 `resident_requires_disable`。请先调用 `disable`，等待自动卸载。手动重试使用 `load`。控制操作返回 202 后按状态确认结果。非法策略值返回 422，适配器不支持返回 400 `unsupported_load_policy`。

业务请求沿用现有端点。加载中的请求在各自的任务时限内等待。按需加载或预加载失败时，同轮排队请求共享失败结果，失败后提交的新请求可以重新触发加载。驻留模型自动恢复后，`load_retry_count` 会保留到引擎持续健康 60 秒。驻留模型退避期间返回 `model_retry_pending`，停止恢复后返回 `model_load_failed`。同步调用对应 HTTP 503，任务超时为 504。

Administrators use a web session and CSRF token. Read `supports_load_policy` in adapter descriptors. Model creation defaults to `on_demand` and updates preserve an omitted policy. Supported local engines also accept `preload` and `resident`. Poll the model state after a control request. Disable a resident model to unload it. Loading consumes the existing task deadline. Queued callers share the failure of an on-demand load or preload. A later request can start a new attempt. After automatic recovery, a resident model retains its retry count until the engine has remained healthy for 60 seconds. Synchronous requests receive HTTP 503 during recovery backoff or after retries stop, and 504 on timeout.

## 本地模型与主模型下载 / Local models and downloads

语音接口包括 `/v1/audio/transcriptions`、`/v1/audio/speech`、`/v1/audio/pronunciation` 和 `/v1/tasks`。配置示例由 `/api/v1/adapters` 返回。`local_speech=true` 表示本地语音引擎，`supports_cuda=true` 的适配器还可配置 `cuda:N`。CUDA 需正数 `memory_mb` 且 Worker 显式启用 GPU。PCM WAV、格式、音色和安装见 [语音指南](SPEECH.md)。真实语音返回 `mock=false`。

Speech uses `/v1/audio/transcriptions`, `/v1/audio/speech`, `/v1/audio/pronunciation` and `/v1/tasks`. `/api/v1/adapters` exposes configuration examples. `local_speech=true` identifies a local speech engine. `supports_cuda=true` identifies adapters that can also use `cuda:N` with a positive `memory_mb` and GPU enabled in the Worker. See the [speech guide](SPEECH.md) for inputs, formats, voices and installation. Real speech results have `mock=false`.

以下接口只允许管理员 Web 会话，写操作要求 CSRF，API Key 无权调用：

| 方法与路径 | 行为 |
|---|---|
| `GET /api/v1/model-downloads/catalog` | 主模型预设及 Adapter、配置、仓库。文本预设额外返回 `quantization` 和估算的 `download_mb`（十进制 MB） |
| `GET /api/v1/model-downloads` | 当前管理员最近 100 个下载记录 |
| `POST /api/v1/model-downloads` | 提交目录中的 `preset` ID，例如 `{"preset":"qwen3.5-4b"}`，返回 202 |
| `POST /api/v1/model-downloads/{id}/cancel` | 取消当前管理员的排队/执行中下载，返回 202；轮询确认终态 |
| `POST /api/v1/model-downloads/{id}/register` | 为已成功下载的权重创建停用模型，文本预设默认 `cuda:0`，语音预设默认 `cpu`。返回 201，同名冲突返回 409 |

下载记录包含 `id`、`preset`、`status`（queued/running/succeeded/failed/cancelled）、`downloaded_bytes`、`total_bytes`、`current_file`、`revision`、`error_code`、`cancel_requested`、时间戳。不暴露用户磁盘绝对路径、签名下载 URL 或凭据。未知预设/额外字段返回 422，已有活动下载返回 409 `download_busy`，跨用户记录返回 404。失败代码包括 `download_failed`、`download_timeout`、`download_checksum_failed`、`download_disk_full`、`download_size_limit`、`download_manifest_invalid`、`download_redirect_invalid`、`model_path_exists`、`worker_lost`。

English: Download endpoints require an administrator session and CSRF for writes, reject API keys, and scope records to the creating user. Submit a preset ID from the catalog. Text presets also advertise `quantization` and `download_mb` in decimal MB. Downloads expose persisted byte progress and a pinned revision. Register a verified snapshot to create a disabled model on the preset device, CUDA for local text and CPU for speech. See [local text deployment](ADAPTERS.md#本地文本模型--local-text-models).

版本前缀为 `/v1`（业务）和 `/api/v1`（管理）。Swagger `/docs`、OpenAPI `/openapi.json` 可在本地访问。业务接口使用 `Authorization: Bearer mdk_...`，也可使用 Web 会话。管理接口只接受 Web 会话，API Key 即使属于管理员也不能调用。

响应都包含 `X-Request-ID`。请求可提供 1–80 字符的安全请求 ID，服务会校验或重新生成。JSON 错误统一：

```json
{"error":{"message":"Please sign in","type":"authentication_error","param":null,"code":"unauthenticated"}}
```

## 文本

`POST /v1/chat/completions` 支持 model、messages（system/developer/user/assistant，纯文本）、stream、temperature（0–2）、top_p（0–1）、max_tokens 或 max_completion_tokens（互斥，1–8192）、stop（最多四项）、n=1 和 stream_options.include_usage。

普通结果包含 id、object、created、model、choices、usage。SSE 使用 `data: JSON\n\n`，依次包含 role 增量、content 增量、finish_reason=stop，可选 usage 空 choices 块，最后 `data: [DONE]`。流已经开始后发生错误，会发送统一 error 数据块并关闭连接，不伪造成功结束。

当前 Chat Completions 兼容范围依据 [OpenAI 官方协议](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)。不支持 tools、tool_calls、response_format、视觉消息、音频消息、多个候选、Responses API 等，未知字段返回 422。Mock 的 temperature、top_p 接受并校验但不改变确定性回复；max_tokens 与 stop 影响模拟输出，usage 为字符长度估算。

`GET /v1/models` 返回当前凭据有权调用且已启用的模型，包含 capability 扩展字段。

`local.llama_cpp.chat` 通过相同端点提供普通与流式文本响应，默认输出上限为 512 token，输入与输出共用 4,096 token 上下文。输入超出上下文或输出上限达到上下文大小时，返回 HTTP 400 和 `context_length_exceeded`。已经建立的 SSE 连接通过错误事件返回同一错误码。引擎保持加载。缺少引擎或权重分别返回 `llama_engine_missing` 或 `model_files_missing`。引擎启动失败返回 `llama_engine_load_failed`，其他本地生成错误使用 `llama_inference_failed`。

The `local.llama_cpp.chat` adapter serves normal and streaming responses through the same endpoint. Output defaults to at most 512 tokens. Input and output share a 4,096-token context. Oversized input or an output limit that reaches the context size returns HTTP 400 with `context_length_exceeded`. If the SSE stream has already started, it sends the same code as an error event. The engine stays loaded. Missing engine or model files return `llama_engine_missing` or `model_files_missing`. Engine startup and other local generation failures use `llama_engine_load_failed` or `llama_inference_failed`.

## 媒体

| 接口 | 参数 | 结果 |
|---|---|---|
| `POST /v1/images/generations` | model、prompt、size、n、response_format | created、data、mock；每项包含 file_id 及 url 或 b64_json |
| `POST /v1/audio/speech` | model、input、voice、speed、response_format=wav | audio/wav，`X-File-ID` 指向统一文件记录 |
| `POST /v1/audio/transcriptions` | multipart：model、file、language、response_format | JSON `{text,mock}` 或 text/plain |
| `POST /v1/audio/pronunciation` | multipart/form-data，必填 model、reference_text、file，可选 language（zh/en） | JSON `PronunciationOutput`，含评分、中文声调或英文音素和重录建议 |

生图尺寸支持 256x256、512x512、1024x1024，n 为 1–4。TTS voice 为 alloy/echo/nova，speed 为 0.25–4；首版 voice 仅作协议演示，实际生成 440Hz 提示音。ASR 上传仅接受有效 PCM WAV，默认上限 25 MB；language 不改变模拟转写。

同步和流式请求优先于同模型的后台任务，不中断执行中的调用。queued 表示等待执行名额，running 包括模型加载。模型超时从任务创建起计，包含排队时间。同步接口超时会请求取消后台执行。耗时调用推荐异步接口。Mock 媒体结果均明确标记模拟性质。

Sync and streaming requests have non-preemptive priority over background jobs on the same model. Queued jobs wait for capacity. Running includes model loading. The model timeout starts at task creation and includes queueing.

### 同步发音评测 / Synchronous pronunciation assessment

使用已授权的发音评测模型名、目标文本和一段最长 15 秒的单声道或双声道 PCM WAV（8–96 kHz）。直接提交录音，无需预上传。服务按当前用户的文件和任务保留策略保存录音与评测记录。

Send an authorized pronunciation model name, reference text and a mono or stereo PCM WAV (8–96 kHz, up to 15 seconds) in one request. The recording and assessment follow the account’s normal file and task retention rules.

```bash
curl --fail-with-body "$MODELDock_BASE_URL/v1/audio/pronunciation" \
  -H "Authorization: Bearer $MODELDock_API_KEY" \
  -F 'model=pronunciada-zh' \
  -F 'reference_text=妈' \
  -F 'file=@recording.wav;type=audio/wav'
```

省略 `language` 或指定 `zh` 时，`reference_text` 只接受 1–32 个汉字。英语指定 `en`，允许 1–200 个字符，至少一个英文字母，可含数字、空格和常用英文标点。一次评测一种语言。示例中的 `pronunciada-zh` 是已授权的模型名，名称不决定评测语言。

Omit `language` or use `zh` for 1–32 Han characters. For English, use `en` and 1–200 characters including at least one English letter. Digits, spaces and common punctuation are allowed. Use one language per request. The example model name `pronunciada-zh` does not determine the language.

```bash
curl --fail-with-body "$MODELDock_BASE_URL/v1/audio/pronunciation" \
  -H "Authorization: Bearer $MODELDock_API_KEY" \
  -F 'model=pronunciada-zh' -F 'language=en' \
  -F 'reference_text=Hello, world!' \
  -F 'file=@english.wav;type=audio/wav'
```

HTTP 200 的 JSON 正文与[异步任务的 result](TASKS.md#中英文发音评测--mandarin-and-english-pronunciation) 结构相同。直接读取 `score`（0–1），中文查看 `words[].syllables`，英文查看 `words[].phones` 和 `words[].stress_score`。当 `retry_recommended=true` 时，`score` 为 `null`，请根据 `audio_issues` 提示重录。录音格式或时长不符合要求返回 400 `invalid_audio`，表单校验失败返回 422 `validation_error`，模型无法解析目标文本返回 422 `invalid_reference`。

HTTP 200 returns the [async task result](TASKS.md#中英文发音评测--mandarin-and-english-pronunciation) directly. Read `score` (0–1) and either Mandarin `words[].syllables` or English `words[].phones` and `words[].stress_score`. When `retry_recommended=true`, `score` is `null`. Use `audio_issues` to request a new recording. Invalid audio format or duration returns 400 `invalid_audio`. Invalid form fields return 422 `validation_error`. If the model cannot interpret the text, it returns 422 `invalid_reference`.

## 异步任务

完整逐接口说明见 [异步任务接口详情 / Async task API reference](TASKS.md)，包含创建、列表、查询、取消和重试的参数和示例。发音评测提交 `capability=pronunciation`、可选语言、目标文本和 WAV 文件 ID，也可通过 [MCP](MCP.md) 调用。

工作台 **接入文档 → 接口详情**、Swagger `/docs` 与 `/openapi.json` 均展示当前部署的任务参数。`POST /v1/tasks` 返回 202，使用 `/v1/tasks/{task_id}` 轮询终态。202 仅代表接受请求，执行失败通过 `error` 返回。

See the [complete task reference](TASKS.md) for per-endpoint inputs, responses and examples. For pronunciation assessment, submit `capability=pronunciation`, the optional language, reference text and a WAV file ID, or use [MCP](MCP.md). The console API reference and local Swagger/OpenAPI expose the deployed schemas. A 202 response acknowledges submission. Poll by task ID for the outcome.

## 文件

- `POST /v1/files`：multipart file，支持 PNG/JPEG/WebP、PCM WAV/MP3/FLAC、MP4 与 UTF-8 文本，返回 201 文件元数据；ASR 输入仍限 PCM WAV。
- `GET /v1/files?media_type=audio/wav&offset=0&limit=20`：分页与类型筛选。
- `GET /v1/files/{id}`：元数据。
- `GET /v1/files/{id}/content`：内容，必须鉴权，支持浏览器预览或客户端下载。
- `DELETE /v1/files/{id}`：删除；被 queued/running 引用时返回 409。

元数据为 id、filename、media_type、size、created_at、expires_at、task_id、url。存储路径只用服务 UUID，与原始文件名无关。文件过期或不存在返回 404。管理员通过普通文件接口也只能访问自己的文件。

## 模型简介 / Model descriptions

管理模型的 POST / PUT 请求支持 `description` 字符串，最多 1000 字符，可显式传空字符串清除。GET `/api/v1/models` 返回保存的简介，仍按模型授权过滤；写操作仅限管理员会话和 CSRF。创建时省略该字段会按适配器补充默认简介；更新时省略会保留原简介，兼容旧客户端。简介是可编辑的用户内容，不随界面语言自动翻译，也不代表服务已部署就绪。

升级执行 `uv run alembic upgrade head`，迁移 `c82d6f1a904e` 为已有模型按适配器补充简介，未知适配器使用通用说明；默认 Mock 初始化和主模型下载注册也生成简介。迁移只修改模型描述信息，不加载模型或访问上游。

English: Management model requests accept an editable `description` of up to 1000 characters; an explicit empty string clears it. Model listings return descriptions under existing grants. Omission on creation uses an adapter-specific default; omission on update preserves existing text. Writes still require an administrator session and CSRF. Descriptions are user content and are not automatically translated. Run `uv run alembic upgrade head` to backfill existing configurations; defaults indicate capabilities and requirements, not deployment readiness.

## Web 会话及管理

`POST /api/v1/auth/login` 接受 username/password，返回 user/csrf_token 并设置 HttpOnly、SameSite=Strict Cookie。后续写操作带 `X-CSRF-Token`；GET `/auth/me` 获取当前用户及 CSRF，POST `/auth/logout` 注销。POST `/auth/password` 验证旧密码并撤销该用户所有会话。

- `/api/v1/models`：授权模型列表；管理员 POST 创建、PUT `/{id}` 修改。
- `/api/v1/models/{id}/{enable|disable|load|unload}`：管理员控制动作；启用不意味着立即加载。
- `/api/v1/adapters`：能力、可执行状态、配置 JSON Schema，以及 `description`（中文简介）和 `description_en`（英文简介）；所有已登录用户可读，API Key 无权访问。
- `/api/v1/keys`：当前用户列表、POST 创建、PATCH `/{key_id}` 编辑、DELETE `/{key_id}` 撤销。原文仅创建响应展示一次。
- `/api/v1/users`：管理员列表、创建；PATCH `/{id}` 管理 enabled、password、model_ids。
- `/api/v1/logs`：分页，支持 model/status/request_id/since/until；管理员看全局元数据，普通用户看自己的。
- `/api/v1/overview`：近 24 小时调用、延迟、任务、模型和模拟资源快照。


Adapter registry entries include Chinese `description` and English `description_en` explaining their purpose and requirements. These are static metadata, including explicit Mock and unimplemented-template limitations, and do not indicate deployment readiness.

Key 的模型列表与用户当前授权始终取交集；Key 不因之后新加用户授权而自动扩大自身范围。撤销、过期或账号禁用后不再通过鉴权；禁用账号同时撤销其现有 Key，重新启用后需创建新 Key。RPM 是 Redis 原子固定分钟窗口，针对该 Key 的所有业务请求计数（包括轮询），超限返回 429 和 Retry-After。

在工作台 **API Key → 编辑 API Key** 可以修改自己的 Key 名称、模型权限、每分钟请求上限和过期时间。`PATCH /api/v1/keys/{key_id}` 接受 `name`、`model_ids`（至少一个当前用户有权访问的模型 UUID）、`rpm`（1–10000）及 `expires_at`（未来的 Unix 秒，传 `null` 清除过期时间）。省略的字段保留原值。保存后继续使用原密钥。已撤销的 Key 返回 `409 key_revoked`。

In **API Key → Edit API key**, update the name, model access, requests per minute and expiration of a key you own. `PATCH /api/v1/keys/{key_id}` accepts `name`, `model_ids` (one or more model UUIDs you can access), `rpm` (1–10000) and `expires_at` (future Unix seconds, or `null` to clear it). Omitted fields keep their values. The original secret stays valid after saving as long as the key is active. Revoked keys return `409 key_revoked`.

## 常见错误

| HTTP | code | 含义 |
|---|---|---|
| 401 | unauthenticated / invalid_api_key / account_disabled | 需要登录、Key 无效或账号禁用 |
| 403 | csrf_failed / forbidden | CSRF 或权限不足 |
| 404 | not_found / model_not_found | 资源不存在或未获授权 |
| 409 | model_busy / model_disabled / file_busy | 当前状态不允许操作 |
| 413 | file_size | 空文件或超出大小限制 |
| 422 | validation_error | 字段、类型或能力参数不支持 |
| 429 | rate_limit | Key 或登录尝试超限 |
| 503 | worker_unavailable / worker_lost / resource_exhausted / mock_failure / runtime_error | Worker、资源或推理故障 |
| 504 | timeout | 同步等待超时 |

接口接受错误与任务执行错误分开：异步提交合法时返回 202，随后执行失败通过任务 error 查询。诊断使用 request_id，客户端不依赖错误文案。


## 可选第三方能力

详见 [第三方服务](PROVIDERS.md)。默认 Mock 合约保持原行为，真实模型支持范围由 Adapter 配置校验。

- 模型列表增加 operations；/api/v1/adapters 增加 remote、operations、input_schema、config_example。
- /v1/tasks 增加 video、subtitle；image parameters 增加 operation=generate/edit 和 image_file_id。video 支持 image_to_video/start_end/lip_sync/upscale，输入分别为 image_file_id、end_image_file_id、audio_file_id、video_file_id。字幕接受 file_id 和 text 或 text_file_id（二选一）。未知字段仍拒绝。
- 图片生成增加 aspect_ratio、resolution；size 的支持范围由 Adapter 校验。TTS voice 为配置音色名，支持 response_format=wav/mp3、volume、pitch；长文本上限 100000，v1 与 Mock 仍限制 4096。同步语音按实际 MIME 和扩展名响应，X-File-ID 保留。
- mock 字段反映实际 Adapter 结果；文本 finish_reason/usage 来自上游流或普通响应。未提供计数时用零值，任务 result.usage_estimated 明确标记。
- 任务增加 execution_metadata，保存脱敏上游任务标识和 cancellation。取消接口仍返回 202，本地 cancelled 不保证远端生成或计费停止。worker_lost 不恢复上游轮询，显式重试可能再次计费。
- /v1/files 上传增加 JPEG/PNG/WebP、MP3/FLAC、MP4、UTF-8 文本；鉴权下载支持视频 Range 请求。所有输入仍受所有权、保留期与引用保护约束。
- 新错误包括 provider_credentials_missing、unsupported_parameter、invalid_media、invalid_output、invalid_output_host、upstream_error、upstream_timeout、upstream_download、upstream_stream_incomplete、media_inspector_unavailable。上游内容和凭据不回显。


## 厂商连接管理 / Provider connection management

以下接口仅接受管理员登录会话，写操作需 CSRF token；普通用户及 Bearer API Key 均不可访问。

| 接口 | 行为 |
|---|---|
| GET /api/v1/provider-presets | 返回厂商 id、显示名称、推荐 base_url、官方文档和 Adapter |
| GET /api/v1/provider-connections | 返回连接配置、has_api_key、时间戳及关联模型列表 |
| POST /api/v1/provider-connections | 创建连接，201；api_key 必填且仅写入 |
| PUT /api/v1/provider-connections/{id} | 更新连接，api_key 省略/null/空串保留原值 |
| DELETE /api/v1/provider-connections/{id} | 删除无模型引用的连接，204 |

创建/更新字段：`name`（1–80 字符）、`provider`（预设 id）、`base_url`（可信 HTTP(S)，不接受账号密码、查询或 fragment）、`connect_timeout`（默认 10 秒，>0 且 ≤60）、`read_timeout`（默认 60 秒，>0 且 ≤300）、只写 `api_key`。响应不包含 api_key 或 encrypted_api_key；读取不能用于恢复凭据。

模型创建/更新新增可空 `provider_connection_id`。绑定连接时 capability 必须为 chat，Adapter 必须匹配协议，config 仅接受 `model` 和可选 `token_parameter`（max_tokens/max_completion_tokens）。旧模型不填连接字段时继续使用原有配置。普通用户只能列出已授权模型，不可查询连接管理接口。

Chat 请求新增 `max_completion_tokens`，与 max_tokens 同时提供返回 422。远程模型不注入未提供的 temperature/top_p 或 Token 上限；Claude 因协议要求默认 max_tokens=256，Mock 仍默认 256。客户端用 ModelDock 模型名调用，Worker 替换为管理员配置的上游 ID。stream_options.include_usage 控制面向业务客户端的 usage 输出；上游缺失 usage 时零计数并在任务结果中标记 usage_estimated。

稳定错误码包括：`provider_encryption_unavailable`、`provider_decryption_failed`（503）；`provider_connection_busy`、`provider_connection_in_use`、`duplicate_connection`（409）；`provider_connection_not_found`（404）；`upstream_authentication_failed`（502）、`upstream_rate_limit`（429）、`upstream_timeout`（504）、`upstream_invalid_response`、`upstream_stream_incomplete`、`upstream_unsupported_response`（502）。HTTP 流建立后的错误以 SSE error 事件返回，不发送成功 DONE。生成不自动重试。

**English:** Provider management requires an administrator session and CSRF on writes. API keys are write-only; reads return only `has_api_key`. Models bind a reusable connection through nullable `provider_connection_id`; connected chat configuration contains only the upstream `model` and optional `token_parameter`. Legacy environment references remain supported. Chat accepts mutually exclusive `max_tokens` and `max_completion_tokens`; omitted sampling parameters are not sent upstream. Error codes are stable and sanitized. Stream errors never end with a success DONE event.

### CUDA devices / CUDA 设备

`POST /api/v1/models` 与 `PUT /api/v1/models/{id}` 的 `device` 接受 `cpu`、`virtual:0` 和 `cuda:0` 至 `cuda:999`。CUDA 适用于声明 `supports_cuda` 的本地 Adapter，`memory_mb` 必须大于 0，设备写在模型顶层。本地文本模型要求 `concurrency=1`。Worker 在加载时检查 GPU。现有设备列可存储 CUDA ID，无 SQL 结构变更。

`GET /api/v1/overview` 的 `runtime` 新增 `gpu_enabled`、可选的 `gpu_error` 和 `gpu_sampled_at`（Unix 秒）；`devices[]` 新增每设备 `simulated`。CUDA 的 `used_mb` / `free_mb` 是全设备实测值，`virtual:0` 是模拟预算。`runtime.simulated=false` 表示包含真实设备，混合列表必须按设备区分。探测失败清除真实设备旧读数，保留明确的错误代码。

English: Model create/update accepts `cuda:N` (logical IDs 0–999) for local adapters with `supports_cuda` and a positive VRAM budget. Set `device` on the top-level model. Local text models use `concurrency=1`. The Worker validates CUDA on load. Overview includes `gpu_enabled`, optional `gpu_error`/`gpu_sampled_at` and a per-device `simulated` flag. Real memory metrics include other applications. No SQL schema changes. See [local text deployment](ADAPTERS.md#本地文本模型--local-text-models) and [speech CUDA deployment](SPEECH.md#nvidia-gpu--cuda).
