# ModelDock

本地部署的多模态模型 API 服务中心。统一管理模型、鉴权、推理任务、文件和资源，通过可扩展 Adapter 为多个业务系统提供服务。

语音扩展支持 SenseVoice、Paraformer、Faster-Whisper、Kokoro、Pronunciada、ZipVoice 与 Edge。管理员可在 **模型管理 → 主模型下载** 下载本地权重，查看进度、取消和创建配置。安装及版本切换见 [语音模型指南](docs/SPEECH.md)。

本地文本支持 Nanbeige4.3-3B、Qwen3.5-9B 和 Qwen3.5-4B。管理员可从同一下载入口安装 GGUF 权重，启用后通过标准对话 API 调用。英文和中文的 GPU Worker 启用步骤见 [本地文本模型部署](docs/ADAPTERS.md#本地文本模型--local-text-models)。

Local text chat supports Nanbeige4.3-3B, Qwen3.5-9B and Qwen3.5-4B through the same model downloads drawer and Chat Completions API. See [local text deployment](docs/ADAPTERS.md#本地文本模型--local-text-models) for the optional GPU Worker.

已提供厂商连接管理，支持 OpenAI、Claude、Gemini、DeepSeek、通义千问、豆包、Kimi、智谱与自定义 OpenAI 兼容文本服务。管理员在界面保存加密密钥，同一连接可供多个模型复用；部署时需配置 `MODELDock_PROVIDER_ENCRYPTION_KEY`，步骤见 [第三方服务接入](docs/PROVIDERS.md)。

另提供可选的 RunningHub、ComfyUI、火山引擎 TTS、CosyVoice 自部署语音服务和 WhisperX 字幕 Adapter，支持视频与图像编辑。配置与边界见 [第三方服务接入](docs/PROVIDERS.md)；默认仍只运行 Mock，不导入凭据或模型/工作流预设。

**首版是完整可运行的模拟环境**：包含文本流式对话、PNG 生图、WAV 提示音、WAV 上传转写、异步任务、用户隔离及 Web 工作台。无需 GPU、模型权重或外部模型 API Key。默认 GPU 指标为明确标注的虚拟资源，TTS 是提示音，ASR 为固定模拟转写，不代表真实推理能力。

![ModelDock 工作台](docs/screenshots/overview.png)

[深色英文界面](docs/screenshots/documentation-dark.png) · [移动端界面](docs/screenshots/mobile.png)

## 快速启动

需要 Docker Engine 和 Docker Compose v2。

```bash
cp .env.example .env
# 编辑 .env，设置 MODELDock_ADMIN_PASSWORD（至少 12 个字符）。
# 也建议修改 POSTGRES_PASSWORD；使用 URL 安全字符，如十六进制随机值。
docker compose up --build -d
```

- 工作台：[http://localhost:8000](http://localhost:8000)
- Swagger：[http://localhost:8000/docs](http://localhost:8000/docs)
- OpenAPI：[http://localhost:8000/openapi.json](http://localhost:8000/openapi.json)
- AI 文档：[http://localhost:8000/llms.txt](http://localhost:8000/llms.txt)
- 管理员用户名：`.env` 中的 `MODELDock_ADMIN_USERNAME`，默认 `admin`。
- 管理员密码：自行设置的 `MODELDock_ADMIN_PASSWORD`；项目没有固定默认密码。

迁移服务会幂等初始化管理员与 `mock-chat`、`mock-image`、`mock-tts`、`mock-asr` 四个模型。普通用户由管理员在工作台创建并授予模型访问权限。

首次登录后：**模型管理 → 在线测试 → API Key → 接入文档**。默认 Mock 模型已启用，首次调用时加载，空闲 10 分钟后卸载。在线测试使用登录会话；业务系统使用 Bearer API Key。

在 **模型管理 → 添加模型或编辑 → 加载策略** 中为本地语音和文本模型选择按需加载、启动预加载或永久驻留。已有模型升级后保持按需加载。驻留模型会一直占用资源，先停用才能卸载。操作与故障恢复见[运维指南](docs/OPERATIONS.md#load-policy)。

Under **Models → Add model or Edit → Load policy**, choose On demand, Preload at startup or Keep resident for a local speech or text model. Existing models remain on demand. Disable a resident model to release its resources. See [operations](docs/OPERATIONS.md#load-policy).

默认仅绑定 `127.0.0.1:8000`。需供其他机器访问时设置 `MODELDock_BIND_HOST=0.0.0.0`，按环境配置反向代理和 HTTPS；HTTPS 环境应设置 `MODELDock_SECURE_COOKIE=true`。

## 架构

```mermaid
flowchart LR
  UI[React 管理工作台] --> API[FastAPI / API 与控制面]
  Apps[业务系统 / OpenAI SDK] --> API
  API --> PG[(PostgreSQL / 配置、权限、任务与 Outbox)]
  API <-->|任务通知与 SSE| Redis[(Redis Streams / 命令、事件和租约)]
  PG <--> Worker[独立 Runtime Worker]
  Redis <--> Worker
  Worker --> Adapter[Adapter Registry]
  Adapter --> Mock[Mock Chat / Image / TTS / ASR]
  Adapter -.扩展.-> Engine[本地模型 / 远程推理服务]
  API --> Files[共享文件存储]
  Worker --> Files
```

API 进程不加载模型。首版一个 Runtime Worker 持有模型实例、处理资源预算、并发、取消和空闲回收；Redis 租约拒绝重复 Worker。PostgreSQL 持久化任务与 Outbox，API 提交后立即唤醒 Worker，终态提交后通过 Redis 通知 API。每个模型优先调度同步和流式请求，后台任务有公平调度保障。重启恢复排队任务，失联时正在运行的任务标为失败，需显式重试。

The API wakes the single Worker after committing a task and its outbox record. Redis events wake synchronous callers when results are committed. Each model prioritizes interactive work while reserving turns for background jobs.

前端支持中英文与浅色/深色主题。模型、资源、在线测试、任务、文件、Key、调用日志和用户页面连接后端；页面刷新不影响异步任务。

登录后可从侧栏 **适配器**（`/adapters`）浏览系统支持的接入方式，搜索或按能力、类型筛选，查看配置示例与 Schema。已实现不代表当前部署已就绪；Mock 与开发模板均明确标注。详见 [Adapter 指南](docs/ADAPTERS.md)。

The **Adapters** page (`/adapters`) lets signed-in users search and filter integrations and inspect configuration examples and schemas. Implementation status does not indicate deployment readiness; Mock adapters and development templates are explicitly labeled.

在线测试的语音识别支持上传 WAV 或麦克风实时录音，每约 5 秒识别一段并追加文字，60 秒自动停止；停止后可预览和重新提交完整录音。录音需要 HTTPS 或 localhost 及麦克风权限，Mock 仍返回模拟转写。使用方法与分段边界见 [语音模型指南](docs/SPEECH.md)。

Speech recognition in the playground supports WAV uploads and live microphone recording, with transcription segments about every five seconds and an automatic stop after 60 seconds. The complete recording can be previewed and resubmitted. Recording requires HTTPS or localhost and microphone permission; Mock transcripts remain simulated. See the [speech guide](docs/SPEECH.md) for limits.

## 接口示例

首次对接请先读 [业务系统对接指南](docs/INTEGRATION.md)，其中说明完整调用顺序、每个业务接口的用途和可执行示例；工作台 **接入文档** 同步提供六步流程。

Start with the [integration guide](docs/INTEGRATION.md) for the complete call sequence, endpoint purposes and a runnable example. The console Documentation page includes the same six-step flow.

发音评测支持普通话和英语，可共用同一份 Pronunciada 权重。提交目标文本和录音，默认评估普通话声调，传入 `language=en` 可评估英语单词、音素和重音。启用见 [Pronunciada 配置](docs/SPEECH.md#中英文发音评测--mandarin-and-english-pronunciation-assessment)，可[同步返回评分](docs/API.md#同步发音评测--synchronous-pronunciation-assessment)，也可通过[异步任务](docs/TASKS.md#中英文发音评测--mandarin-and-english-pronunciation)或 [MCP](docs/MCP.md) 调用。

Pronunciation assessment uses the same local CPU weights for Mandarin and English. Send text and audio for Mandarin tones by default or set `language=en` for English word, phone and stress scores. See [Pronunciada setup](docs/SPEECH.md#中英文发音评测--mandarin-and-english-pronunciation-assessment), the [synchronous API](docs/API.md#同步发音评测--synchronous-pronunciation-assessment), [async tasks](docs/TASKS.md#中英文发音评测--mandarin-and-english-pronunciation) and the [MCP guide](docs/MCP.md).


先在工作台创建只允许所需模型的 API Key，然后将其放入环境变量。

```bash
export MODELDock_API_KEY='替换为你创建的 Key'
curl http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $MODELDock_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"mock-chat","messages":[{"role":"user","content":"你好"}],"stream":true}'
```

Python SDK 示例：

```python
import os
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key=os.environ["MODELDock_API_KEY"])
response = client.chat.completions.create(
    model="mock-chat", messages=[{"role": "user", "content": "你好"}]
)
print(response.choices[0].message.content)
```

完整示例见 [examples](examples/)，包括流式文本、同步媒体、异步任务和授权文件下载。详细字段、错误和兼容边界见 [API 文档](docs/API.md)。文件 URL 也需要 Bearer 鉴权或有效登录会话，并非公开链接。

工作台 **接入文档 → 接口详情** 可展开查看每个业务接口的请求与响应字段。逐接口参数和返回示例见 [任务接口参考](docs/TASKS.md)。

The console’s **Documentation → API reference** shows request and response fields for each business endpoint. See the [task API reference](docs/TASKS.md) for endpoint schemas and full response examples.

### 让其他项目的 AI 读取文档 / AI-readable documentation

把 `http://<ModelDock地址>/llms.txt` 交给目标项目的 AI，或在工作台 **接入文档 → 让其他项目的 AI 接入** 复制提示词并补充业务需求。地址必须从目标项目可达；其他机器或容器中的 localhost 通常不指向本服务。按 [llms.txt 约定](https://llmstxt.org/) 提供 Markdown 索引，同时发布完整资料和业务 Schema：

Give `http://<ModelDock-host>/llms.txt` to the target agent, or copy the prompt from **Documentation → Connect another project’s AI** and add the use case. Use an address reachable from the target runtime. The service publishes an [llms.txt](https://llmstxt.org/) index, full context and business schema:

| 地址 / Endpoint | 内容 / Content |
|---|---|
| `/llms.txt`（或 / or `/ai-docs`） | 文档索引、读取顺序、链接 / Index, reading order and links |
| `/llms-full.txt` | AI 接入说明、流程、任务、API 合约、Python 示例、当前业务 OpenAPI / Handoff, workflow, task/API contracts, example and deployed business OpenAPI |
| `/ai-docs/openapi.json` | 当前 `/v1` 接口及完整引用类型，不包含管理接口 / Current `/v1` operations and referenced types, excluding management operations |
| `/ai-docs/agent.md` | [AI 接入说明](docs/AI_INTEGRATION.md) / [Agent handoff](docs/AI_INTEGRATION.md) |
| `/ai-docs/mcp.md` | [MCP 配置、工具与调用示例](docs/MCP.md) / [MCP configuration, tools, and examples](docs/MCP.md) |
| `/ai-docs/integration.md`、`tasks.md`、`api.md` | 原始 UTF-8 Markdown，文档链接自动指向当前服务 / Raw UTF-8 Markdown with service-resolvable links |

以上文档可匿名读取，无需浏览器渲染，也不依赖 Worker 在线；推理、任务、文件和管理权限维持原鉴权。只发布明确列出的仓库文档与示例，不读取部署中的密钥、模型配置、任务或用户文件。业务 Key 仍通过目标项目的服务端环境变量提供，不放入提示词。文档会随 wheel 和 Docker 镜像打包，安装后不依赖仓库目录。

Documentation is public and readable without JavaScript or a running Worker. Existing business and administration authorization still applies. Only allowlisted authored documents/examples are served; runtime credentials, model configuration and user records are never exported. Supply the business key through the target server environment, not the prompt. Documents are bundled into the wheel and Docker image.

## 本地开发

需要 Python 3.12、Node.js 20.19+、uv 0.9.11；部署与开发均有依赖锁文件。

```bash
uv sync --frozen --extra dev
npm ci --prefix web
# 可启动专用临时 PostgreSQL / Redis（与正式部署的卷隔离）
docker compose -f compose.test.yaml up -d --wait
# 开发数据库与会被测试重建的数据库分开
docker compose -f compose.test.yaml exec postgres createdb -U modeldock modeldock_dev
```

在开发 `.env` 中设置：

```dotenv
MODELDock_DATABASE_URL=postgresql+asyncpg://modeldock:test-only-password@127.0.0.1:55439/modeldock_dev
MODELDock_REDIS_URL=redis://127.0.0.1:56379/0
MODELDock_DATA_DIR=./data
MODELDock_ADMIN_PASSWORD=自行设置至少12字符密码
```

在 Linux 上配置好开发数据库后，运行 `./scripts/dev.sh start` 在宿主机启动 API、Worker 和 Vite。使用 `status`、`logs -f api`、`restart` 或 `stop` 管理开发进程。日志保存在 `data/dev/`，PostgreSQL 和 Redis 由各自的启动方式管理。

On Linux, run `./scripts/dev.sh start` after configuring the development database to launch the API, Worker, and Vite on the host. Use `status`, `logs -f api`, `restart`, or `stop` to manage them. Logs are stored in `data/dev/`. PostgreSQL and Redis have their own lifecycle.

也可以在三个终端手动运行以下命令。

```bash
uv run alembic upgrade head
uv run modeldock-init
uv run modeldock-worker
# 另一个终端
uv run modeldock-api
# 再一个终端，Vite 代理后端并支持热更新
npm run dev --prefix web
```

工作台开发地址默认为 `http://localhost:5173`。如已有本地 PostgreSQL/Redis，直接在 `.env` 配置连接地址，无需启动临时依赖容器。端口被占用时可设置 `MODELDock_PORT`（API）和 `MODELDock_WEB_PORT`（前端），Vite 会自动代理到配置的 API 端口。生产构建 `npm run build --prefix web` 后由 API 同源托管。Swagger JS/CSS 也打包到本地，运行时无需 CDN。

## 验证

```bash
uv run ruff check backend tests
uv run ruff format --check backend tests
uv run mypy backend/modeldock
uv run pytest -q
npm run lint --prefix web
npm test --prefix web
npm run build --prefix web
npm run format:check --prefix web
```

默认后端测试使用临时 SQLite + fakeredis；实际部署固定为 PostgreSQL + Redis，不会自动降级。

```bash
TEST_DATABASE_URL=postgresql+asyncpg://modeldock:test-only-password@127.0.0.1:55439/modeldock_test \
TEST_REDIS_URL=redis://127.0.0.1:56379/15 uv run pytest -q
```

**集成测试会重建 `TEST_DATABASE_URL` 对应数据库的业务表，清空 `TEST_REDIS_URL` 对应 Redis DB；只能使用可丢弃的测试实例。**

```bash
cd web
npx playwright install --no-shell chromium
npm run test:e2e
```

浏览器测试自动启动仅用于测试的临时环境，使用测试夹具账号并在退出时清理；生产入口不包含这些固定测试凭据。CI 包含 PostgreSQL/Redis 测试、前后端检查和关键浏览器流程。

## 运维与扩展

- [架构及恢复语义](docs/ARCHITECTURE.md)
- [Adapter 扩展指南](docs/ADAPTERS.md)
- [开发规范](CONTRIBUTING.md)
- [配置、部署、备份恢复及排障](docs/OPERATIONS.md)
- [验证记录与已知边界](docs/VERIFICATION.md)

默认部署不含模型权重；可选远程 Adapter 需自行配置。本地语音已提供可选 NVIDIA CUDA、按设备显存预算和实测资源展示，启用见 [GPU 指南](docs/SPEECH.md#nvidia-gpu--cuda)。首版不含多 Worker 调度、组织租户、计费、公开注册、视觉输入、工具调用或 Responses API。模板 Adapter 仅能保存为停用草稿；实现引擎后再注册和启用。
