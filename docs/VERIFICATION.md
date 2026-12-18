# 验证记录

## 2026-12-15 本地模型加载策略 / Local model load policies

- Ruff 检查和格式检查、mypy、前端 lint、格式检查、9 项 Vitest 和构建通过。UI 依赖分块仍有体积提示。
- 后端全量回归在临时 SQLite 和 fakeredis 上通过 250 项，跳过 2 项 PostgreSQL 行锁测试。独立 PostgreSQL 18 和 Redis 7 上 252 项全部通过。后续文档、OpenAPI、加载策略与本地文本复测 33 项通过。隔离 PostgreSQL 上演练空库升级、旧记录回填、降级再升级及 Alembic check。旧记录的 4321 秒空闲值保留。
- Playwright 使用隔离测试入口和离线引擎夹具，31 项通过，包含策略回显、驻留保护、停用再启用、键盘重试、普通用户只读和中英文切换。运行时的两次加载错误来自专门的缺失文件用例。
- 用可控时钟模拟即时失败，在第 0、10、40、100 秒共尝试 4 次，验证上限、退避期间的排队请求、重启与手动恢复。模拟显存验证驻留保护，使用独立进程夹具验证语音和本地文本引擎退出后自动恢复。
- 隔离进程使用已有 Kokoro 与 SenseVoice CPU 权重，通过进程内 HTTP 客户端对同一段 5 秒中文 WAV 进行单次对照。将 Worker 的上次使用时间回拨 601 秒并执行巡检。驻留复用进程，耗时 341 毫秒。预加载与按需均重建进程，分别为 5048 和 5089 毫秒。这是模拟空闲后的样本，未实际等待 10 分钟，不代表稳定时延。
- 本地开发部署在备份后迁移至 `e61fa3b20d94`。模型配置校验值与用户、Key、授权、任务和文件计数保持一致。重启后验证两个 Web 入口、单 Worker、就绪检查、OpenAPI 和策略选择器。未验证物理 GPU 抢占、真实大语言模型推理或整套 Docker 应用部署。未下载权重或调用付费服务。

Static checks, the web build, nine Vitest tests and 31 browser tests passed. SQLite with fakeredis passed 250 tests and skipped two PostgreSQL locking checks. All 252 passed on disposable PostgreSQL and Redis. Migration and rollback checks passed. Simulated failures produced attempts at 0, 10, 40 and 100 seconds. A CPU SenseVoice test advanced the idle clock by 601 seconds. Only the resident policy reused its engine. These single samples do not predict latency. Both local web entry points and the single Worker were verified after migration. Physical GPU behavior, real text inference and full Docker application deployment remain unverified.

## 2026-12-15 Worker 调度与恢复修复 / Worker scheduling and recovery fixes

新增 7 个回归用例，覆盖领取事务超时回滚、Redis 首批 100 条通知之外的实时任务、501 条积压任务跨批恢复、重新启用后的过期排空命令、105 条过期任务补写日志、CUDA 探测与预留重叠、模型加载事务回滚期间的取消。使用独立 Redis 额外重复 20 次流式传输中断，任务均进入 cancelled。

临时 SQLite 和 fakeredis 全量回归 228 项通过、6 项跳过。一次性 Colima 中的 PostgreSQL 18 配合独立 Redis 8.6.3 全量回归 230 项通过、4 项跳过，跳过原因是缺少 NumPy、MCP 以及 macOS 不支持 Linux 父进程退出信号。独立 API 和 Worker 进程验证通过 SSE、Worker 强制中断和重启后的排队任务恢复。Ruff、mypy、前端 lint、9 项 Vitest、构建和格式检查通过。Playwright 使用本机 Chrome 执行工作台、移动端和 GPU 配置 3 项测试，均通过。未使用物理 GPU、真实权重或付费服务，未验证完整容器部署。

Seven new regression cases cover claim rollback, priority across notification and recovery batches, obsolete drain commands, log retention, overlapping CUDA allocations and cancellation during load rollback. All 20 simulated stream disconnects with a dedicated Redis instance ended in cancellation. The SQLite/fakeredis suite passed 228 tests with six skips. PostgreSQL 18 and Redis 8.6.3 passed 230 tests with four skips for optional dependencies and a Linux-only signal. Separate API and Worker processes passed streaming and abrupt restart recovery checks. Static checks, the web build, nine frontend unit tests and three Chrome browser tests passed. Physical GPUs, model weights, paid services and full container deployment were outside this run.

使用下文的 `process_smoke.py --benchmark` 对预热的 mock-chat 重复两轮测试。两轮各 1,520 次请求均成功。串行调度和通知合计 P50 为 2.23 / 2.25 ms，P95 为 5.78 / 5.11 ms。下表列出端到端 HTTP P95，单位为毫秒。两轮高并发延迟均高于下文早期记录，未在相同环境下对旧版本做对照，无法判定差异来源。

Two warm mock-chat benchmark runs completed all 1,520 requests each. Serial dispatch plus notification took 5.78 and 5.11 ms at P95. Concurrent HTTP latency exceeded the earlier measurements below. The previous version was not rerun under identical conditions, so these measurements do not establish the cause.

| 并发 / Concurrency | 每轮请求数 / Requests per run | HTTP P95 ms (1) | HTTP P95 ms (2) |
|---:|---:|---:|---:|
| 1 | 1000 | 38.33 | 43.29 |
| 8 | 160 | 510.33 | 420.98 |
| 32 | 160 | 596.52 | 1149.42 |
| 100 | 200 | 1209.67 | 1417.95 |

## 2026-12-15 英语发音评测 / English pronunciation assessment

使用临时 SQLite、fakeredis 和替身评分引擎验证默认普通话与显式 `language=en`。后端全量运行通过 222 项，因缺少 SciPy、Linux 信号和 PostgreSQL 行锁环境跳过 4 项。补充英文短录音和三种精度的语言选择断言后，语音、OpenAPI 和 MCP 复测通过 30 项。使用校验过锁文件哈希的 Pronunciada 1.1.0 源码验证了 6 组英文文本转音素和模拟结果序列化，覆盖缩写、弯引号、数字和 200 字符边界。未下载 ZIPA 权重，未验证真实录音评分质量或部署。

前端 lint、格式、构建和 9 项 Vitest 通过，构建保留包体积提示。Playwright 的 12 项文档和录音场景均通过，其中语言切换改为点击可见标签后单独复测通过。Ruff 静态检查、mypy 和本次改动文件的格式检查通过。全仓 Ruff 格式检查仍报告已有 `worker.py` 调度代码的格式差异。

A disposable SQLite/fakeredis run with stand-in scoring passed 222 tests and skipped four requiring SciPy, Linux signals or PostgreSQL row locks. All 30 focused speech, OpenAPI and MCP checks passed after adding English short-audio and precision coverage. Six examples exercised the pinned Pronunciada 1.1.0 English dictionary and result types with simulated scores, including a 200-character input. No ZIPA download, real acoustic scoring or deployment verification was performed.

Frontend lint, formatting, build and nine Vitest tests passed with the existing bundle size warning. All 12 documentation and recording scenarios passed across the Playwright run and the focused language-switch rerun. Ruff lint, mypy and formatting of the files changed here passed. The repository-wide format check flagged existing scheduling code in `worker.py`.

## 2026-12-15 事件调度与实时优先 / Event-driven scheduling

在一次性 Colima 虚拟机中使用项目锁定的 PostgreSQL 18 镜像，宿主运行独立 Redis 8.6.3、API 和单 Worker。通过管理会话调用已预热的 mock-chat，模型并发为 8，加载和推理延迟均设为 0。改造前快照的 50 次串行请求端到端 P50 为 267.81 ms，P95 为 348.26 ms。改造后单独运行的 1000 次串行请求为 14.98 / 24.84 ms，逐请求合计 dispatch_ms 与 notify_ms 为 2.05 / 3.30 ms。与浏览器测试同时运行的一轮端到端 P95 达到 165.83 ms，宿主负载会影响结果。

The baseline used 50 sequential requests against the previous code. With 1,000 warm serial calls the updated API delivered HTTP P50/P95 of 14.98/24.84 ms in isolation. Dispatch plus result notification took 2.05/3.30 ms per request at P50/P95. HTTP P95 rose to 165.83 ms during a separate run alongside browser tests. These are local Mock measurements with zero artificial delay. Real model, GPU and paid provider performance remain unverified.

复现时将 `PROCESS_DATABASE_URL` 和 `PROCESS_REDIS_URL` 指向全新、可丢弃的专用 PostgreSQL 和 Redis 库。在已安装开发依赖的仓库根目录执行 `.venv/bin/python tests/process_smoke.py --benchmark`。脚本会迁移和初始化测试库、修改 Mock 配置并使用本机端口 8011。每次使用新的空库，管理员密码按运行随机生成。下面是启用 SQL 统计后的一次独立复测，所有 1520 次请求均成功。

Run `.venv/bin/python tests/process_smoke.py --benchmark` with fresh disposable PROCESS_DATABASE_URL and PROCESS_REDIS_URL values for each run. It migrates the test database, initializes a random administrator password, configures Mock and uses port 8011. The table shows a separate instrumented run. All 1,520 measured calls succeeded.

| 并发 / Concurrency | 样本 / Calls | HTTP P50 ms | P95 ms | P99 ms |
|---:|---:|---:|---:|---:|
| 1 | 1000 | 15.74 | 33.45 | 68.49 |
| 8 | 160 | 130.29 | 208.82 | 222.43 |
| 32 | 160 | 329.67 | 671.30 | 690.26 |
| 100 | 200 | 617.93 | 832.67 | 857.68 |

串行调度和通知合计 P50/P95/P99 为 2.17/4.53/8.02 ms。含启动和维护，API 与 Worker 分别执行约 13700 和 13200 条 SQL，连接池各自最高借出 15 条连接。高并发仍受数据库和模型容量约束。未使用真实权重、GPU 或付费上游。

Serial dispatch plus notification P50/P95/P99 was 2.17/4.53/8.02 ms. Including startup and maintenance, the API and Worker executed approximately 13,700 and 13,200 statements respectively. Each pool peaked at 15 checked-out connections. Concurrency still incurs database contention and model queueing.

PostgreSQL 与 Redis 下 pytest 228 项通过，macOS 跳过 1 项 Linux 父进程信号测试。分进程 SSE、杀掉 Worker 后排队恢复、迁移回滚与再升级、3093 条历史聊天回填及 Alembic check 均通过。Ruff、mypy、前端 lint、格式、构建及 9 项 Vitest 通过，构建仍有大包提示。Playwright 全量 28/29 通过，修复语音测试的跨用例选择器与慢下载夹具后，复测模型下载、语音和录音 9/9 通过。

PostgreSQL/Redis pytest passed 228 tests with one Linux-only parent-death test skipped on macOS. Separate-process SSE and crash recovery, migration rollback/reapply, backfill of 3,093 chat rows and Alembic check passed. Ruff, mypy, frontend lint, format, build and nine Vitest tests passed with a bundle-size warning. Playwright passed 28 of 29 in the full run. After scoping the registration selector and restoring the slow-download fixture, all nine focused browser tests passed.

## 2026-12-14 同步评测的录音清理与文件删除

录音元数据、评测任务和 Outbox 在同一事务中提交。验证了 Redis 快照读取失败、录音记录写入后事务异常和提交前取消，均未留下录音或任务。提交后等待超时仍保留录音供重试。文件删除在单连接池下通过，待处理任务仍能阻止删除。

SQLite/fakeredis 全量测试 217 项通过，跳过的两项行锁测试已在专用 PostgreSQL/Redis 的 80 项回归中通过。Ruff、mypy、前端 lint、格式与构建、9 项 Vitest 和 2 项 Playwright 通过。构建仍有包体积提示。开发服务重启后 API 与工作台代理均就绪。测试使用替身引擎，未运行真实模型。

Recording metadata, task and outbox now commit together. A Redis snapshot failure, a transaction failure after flushing the file row and cancellation before submission left no recordings or tasks. A timeout after submission retained the input for retry. File deletion succeeded with a single pooled connection and still protected queued inputs.

The SQLite/fakeredis suite passed 217 tests. Both skipped row-lock tests passed in the 80-test PostgreSQL/Redis run. Ruff, mypy, frontend lint, formatting, build, nine Vitest tests and two Playwright scenarios passed. The existing bundle size warning remains. API and console proxy readiness checks passed after the development restart. Tests used a stand-in speech engine.

## 2026-12-14 同步普通话发音评测

使用替身语音引擎验证 `POST /v1/audio/pronunciation`。同一请求返回评分和逐音节声调，结果与保存的任务一致。覆盖了 Key 授权、汉字校验、录音格式、时长和大小限制、Worker 离线、提交被拒后的文件清理以及原有异步流程。未下载权重，未验证真实模型评分质量。

临时 SQLite/fakeredis 上 212 项通过，2 项 PostgreSQL 行锁测试跳过。专用 PostgreSQL/Redis 上语音、OpenAPI 和系统测试 34 项通过。Ruff 检查和格式、mypy、前端 lint、9 项 Vitest、构建和格式检查通过。Playwright 文档与录音评测 7 项通过。前端构建仍有包体积提示。

The synchronous endpoint returned the same scores and syllable tones as the stored task. A stand-in speech engine exercised API key permissions, text and WAV validation, upload limits, Worker availability, rejected upload cleanup and the existing asynchronous flow. No weights were downloaded. Real model scoring quality was outside this verification.

The SQLite/fakeredis suite passed 212 tests and skipped two PostgreSQL row-lock tests. All 34 speech, OpenAPI and system tests passed on isolated PostgreSQL and Redis instances. Ruff, mypy, frontend lint and formatting, nine Vitest tests, the production build and seven Playwright checks passed. The existing bundle size warning remains.

## 2026-12-11 工作台顶栏并入侧栏

桌面工作台从当前页面标题开始，语言、主题和账户入口集中在侧栏底部。移动端通过「导航菜单」抽屉访问相同控件。抽屉支持用 Escape 关闭并将焦点还给菜单按钮，选中导航项后自动关闭。

Ruff check/format、mypy、前端 lint、9 项 Vitest、构建、format:check 与差异检查通过。后端使用临时 SQLite/fakeredis，201 项通过、5 项跳过。Chromium Mock 回归中 14 项通过，最终调整后复验移动导航、普通用户适配器、移动深色文档和英文模型卡片共 4 项，均通过。运行中的本地 Vite 代理就绪检查通过，构建保留已有包体积提示。

English: The desktop console opens directly at the page heading. Language, appearance, and account controls are grouped in the sidebar footer and are available in the mobile navigation drawer. Escape dismisses the drawer and restores focus to the menu button. Static and frontend checks passed, as did 201 backend tests using disposable SQLite and fakeredis, with five skips. Four mobile scenarios passed after the final adjustment. The local Vite health proxy returned ready. The build still reports the existing bundle size warning.

## 2026-12-11 本地文本上下文错误与引擎恢复

替身引擎复现了普通请求、流式请求的上游 HTTP 400 和 SSE 错误事件。修复后，三种路径都返回 `context_length_exceeded`，后续正常请求复用原进程。另验证了空闲引擎退出后恢复为未加载状态并释放显存预留，管理员可以加载新进程。

后端全量 201 项通过、5 项跳过。专用 PostgreSQL/Redis 回归 11 项通过，Playwright 2 项通过。Ruff、mypy、前端 lint、9 项 Vitest、格式和构建检查通过。验证使用合成权重与替身引擎。

English: Verified context errors from regular HTTP responses, streaming HTTP errors and SSE error events. Each path returned `context_length_exceeded`, and the next valid request reused the same engine. An idle engine exit released its VRAM reservation and set model state to unloaded, allowing an administrator to start a new process. Static and frontend checks passed, along with 201 backend tests (five skipped), 11 disposable PostgreSQL/Redis tests and two Playwright tests. Verification used synthetic weights and a stand-in engine.

## 2026-12-11 本地 GGUF 文本模型

使用合成权重和 `llama-server` 替身验证三个文本模型的下载校验、注册、普通与流式调用、业务 Key 授权，以及取消或超时后回收并重新加载推理进程。下载测试使用临时数据库和模型目录。

Ruff check/format、mypy、前端 lint、9 项 Vitest、构建和格式检查均通过。临时 SQLite/fakeredis 回归 197 项通过、5 项跳过。专用 PostgreSQL 18 和 Redis 8.6 上的下载与推理集成测试 27 项通过，临时实例已清理。Playwright 下载注册及模型来源 2 项通过。Compose 合并配置检查通过，确认 CUDA 仅配置给可选 Worker。前端构建仍有包体积提示。

未下载真实权重。宿主没有可用的 Docker daemon，因此 GPU Worker 镜像构建和真实 RTX 4070 推理、显存占用仍待部署验证。

English: Synthetic weights and a stand-in `llama-server` exercised verified downloads, registration, regular and streaming chat, API key authorization, and engine cleanup and reload after cancellation or timeout. Static and frontend checks passed, as did 197 SQLite/fakeredis tests (five skipped), 27 disposable PostgreSQL/Redis integration tests and two Playwright tests. The merged Compose config enables CUDA for the optional Worker only. The frontend build reports a chunk size warning. No real weights were downloaded. The host had no available Docker daemon. The GPU image build, RTX 4070 inference and VRAM usage remain unverified.

## 2026-11-24：API Key 编辑与发音评测授权

宿主 API 按原配置重启后，检查了工作台构建、编辑接口及服务就绪状态，原 Runtime Worker 持续在线。现有业务 Key 的授权列表新增 `pronunciada-zh`，读回复核保留原有 7 项授权。发音评测任务使用离线夹具验证既有 Bearer 密钥在授权编辑后可继续调用。

Ruff、mypy、前端 lint、9 项 Vitest、构建和格式检查通过。临时 SQLite/fakeredis 全量回归 194 项通过、2 项跳过。独立 PostgreSQL/Redis 中 3 项权限与发音评测用例通过，Playwright 控制台及移动导航 2 项通过。前端构建仍有分包体积提示。

English: Verified the deployed console bundle, key edit endpoint and service readiness after restarting the host API. The existing Runtime Worker stayed online. The existing business key gained `pronunciada-zh` and retained all seven prior model grants. An offline pronunciation fixture verified that a key could submit a pronunciation task with its original Bearer secret after editing. Static and frontend checks passed, along with 194 SQLite/fakeredis tests (two skipped), three isolated PostgreSQL/Redis cases and two Playwright cases. The frontend build still reports a chunk size warning.

## 2026-11-24：Pronunciada 下载重试与模型注册

在宿主 Worker 的运行环境复现了 Hugging Face 清单请求的 TLS 中断，词表和权重 CDN 探测可达。FP32 重试成功。FP16 再次在词表阶段失败后，Worker 改为先取小文件，并在临时网络错误、HTTP 429 或 5xx 时最多自动重试两次。按原配置重启宿主服务后，FP16 下载成功。两个版本的落盘文件均复核了 SHA-256，并注册为停用的独立模型 `local-pronunciada-fp32` 和 `local-pronunciada-fp16`。

FP32 通过真实 CPU 适配器加载。FP16 加载时，上游 Pronunciada 给新增 ONNX 输出声明了 `float` 类型，原模型输出为 `float16`，ONNX Runtime 拒绝该图。Ruff、mypy 和差异检查通过。临时 SQLite/fakeredis 完整回归 194 项通过、2 项跳过。下载用例在专用 PostgreSQL/Redis 上 16 项通过，测试容器已清理。

English: Reproduced a transient TLS interruption from the host Worker. Both downloads eventually completed and passed SHA-256 verification. The backend now starts with smaller files for Pronunciada and retries transient transport failures, HTTP 429 and 5xx. Both versions were registered as disabled models. FP32 loaded on CPU. FP16 failed during upstream ONNX graph augmentation because a float output declaration did not match the float16 tensor. Static checks, 194 SQLite/fakeredis tests with two skips, and 16 dedicated PostgreSQL/Redis download tests passed.

## 2026-11-24：后台下载与切换 Pronunciada 权重

模型下载目录加入 INT8、FP16、FP32 三个预设。下载和校验沿用 Worker，按版本存放并可创建停用模型。模型卡片展示当前精度，编辑器用下拉框修改精度及托管目录。旧配置沿用 INT8。宿主 API 和单 Worker 按原配置重启，确认线上目录返回三个版本，并实际加载已有 INT8。读取了官方仓库的三个权重清单及响应头。

Ruff、mypy、前端 lint、9 项 Vitest、构建、格式和差异检查通过。临时 SQLite/fakeredis 回归 193 项通过、2 项跳过。专用 PostgreSQL/Redis 上下载和语音回归 33 项通过并已清理。Playwright 通过 7 项回归及新增下载、创建模型和切换用例。下载流程使用离线夹具验证，FP16 和 FP32 的实际推理仍待验证。

English: Added managed INT8, FP16 and FP32 downloads and a precision selector in the model editor. The live catalog exposes all three, and the live Worker loaded the existing INT8 cache. Static and frontend checks passed, along with 193 SQLite/fakeredis tests (two skipped), 33 dedicated PostgreSQL/Redis tests, and eight browser scenarios including a focused rerun. Download behavior was verified with offline fixtures and upstream metadata. FP16 and FP32 inference remains unverified.

## 2026-11-24：宿主启用 Pronunciada

已准备本地 ZIPA int8 权重，按原配置重启 `127.0.0.1:8001` 的 API 和唯一 Runtime Worker，并启用 CPU 模型 `pronunciada-zh`。使用公开 `mā` 和 `mǎ` 录音验证实际 MCP 提交、任务查询和已部署工作台上传。目标「妈」的一声样本识别为一声。三声样本被识别为四声，页面显示与目标声调不同的提示。综合发音评分和逐音节声调分别展示。已删除服务中的样本文件并撤销测试 Key。儿童录音准确率待评估。

English: Staged local ZIPA int8 weights, restarted the host API and its single Worker with their original settings, and enabled the CPU model `pronunciada-zh`. Public `mā` and `mǎ` recordings exercised live MCP calls and browser uploads. The first-tone sample matched the reference. The third-tone sample was classified as fourth tone and triggered a mismatch prompt. The samples were removed from the service and the test key was revoked. Accuracy on child recordings remains unverified.

## 2026-11-24：Pronunciada 发音评测与 MCP

新增本地 CPU 发音评测适配器。在线测试可输入汉字并录音或上传 WAV，任务返回发音分数、目标声调、识别声调及重录建议。新增 [MCP 指南](MCP.md)，同步发布到工作台、`/llms.txt` 和 `/llms-full.txt`。MCP 通过 stdio 接收工具调用，并以业务 Key 使用现有文件和任务接口。

| 检查 | 本次结果 |
|---|---|
| Ruff check / format、mypy、锁文件检查、git diff --check | 通过 |
| 后端完整回归 | 临时 SQLite/fakeredis 180 项通过、3 项跳过 |
| 专用 PostgreSQL / Redis 与 MCP | 3 项通过，覆盖业务 Key、文件所有权、最长录音限制、OpenAPI、MCP 发现及提交查询。临时容器已清理 |
| 前端 lint / Vitest / build / format:check | 通过，Vitest 9 项。保留已有构建包体积提示 |
| Playwright | 16 项通过，最终构建的发音录音用例额外复验通过。使用 Chromium 虚拟麦克风和离线评测夹具 |
| 打包与启动检查 | 离线 wheel 包含 MCP 模块和文档。stdio 握手列出三个工具，空模型缓存返回 `model_files_missing`。Compose 配置校验通过 |

本次使用离线引擎夹具，未加载 ZIPA 权重。真实儿童录音的评测表现和完整 Docker 应用部署仍待验证。

English: Added a CPU Pronunciada adapter, recording-based assessment in the playground, and a documented stdio MCP bridge. Static and frontend checks passed. The backend passed 180 tests with three skips on disposable SQLite/fakeredis, and three focused tests passed with dedicated PostgreSQL/Redis and MCP fixtures. Playwright passed 16 cases plus a final pronunciation rerun using a virtual microphone and offline scoring. Wheel contents, the MCP stdio handshake, the empty model cache error and Compose configuration were checked. Real ZIPA inference on child recordings and full Docker application deployment remain unverified.

## 2026-11-16：宿主服务全量重启

按用户要求重新构建前端，沿用原进程命令、环境与监听地址，优雅停止并重新启动 API（127.0.0.1:8001）、唯一 Runtime Worker 和 Vite（127.0.0.1:5177）。重启前数据库已在 `c82d6f1a904e`，`alembic check` 通过，无需执行结构升级；没有排队/运行中的推理或下载任务。只读检查确认现有 1 个用户、25 个模型、51 个任务和 37 个文件记录，未运行清库测试。

前端生产构建通过，保留已有 UI chunk 体积提示。重启后在 API 和 Vite 代理两个入口验证 liveness/readiness、12 个公开文档地址、15 个业务操作的 OpenAPI、任务请求/响应定义、业务与管理接口匿名访问返回 401。API 托管的全部构建资源返回 200；三个新进程持续存活、启动日志无异常，确认只有一个 Worker。日志位于被 Git 忽略的 `data/logs/restart-20261116-121608/`。

本次为现有宿主进程部署的重启及 HTTP 冒烟验证，没有重新运行完整测试或浏览器交互测试，没有执行全栈 Docker 部署、下载模型权重或调用真实推理。

English: Rebuilt the frontend and gracefully restarted the existing host API, single Worker and Vite with their original commands and environment. The database was already at `c82d6f1a904e`; Alembic reported no pending schema changes and no inference/download jobs were queued or running. Both ports passed readiness, all 12 documentation endpoints, the 15-operation business schema and retained authentication checks. Built assets loaded successfully and all three new processes remained alive with one Worker. This was a host restart and HTTP smoke check; full regression/browser tests, full Docker deployment and real inference were not performed.

## 2026-11-15：适配器双语简介

为 22 个内置适配器（含 Mock 与开发模板）补充用途、依赖和使用边界简介。注册表接口返回 `description`（中文）与 `description_en`（英文），目录列表名称下方及详情抽屉随语言切换展示。未列入内置文案的扩展适配器返回通用说明，旧接口缺少字段时界面显示空简介提示。此变更为静态元数据，不修改数据库结构或模型配置。

Ruff check / format、mypy、前端 lint、Vitest（9 项）、build、format:check 与 diff 检查通过；后端临时 SQLite/fakeredis 完整回归 184 通过、2 个 PostgreSQL 专属用例跳过。Playwright 5 项通过，覆盖全部双语简介、配置详情、Mock/模板边界、筛选、普通用户移动端、错误恢复、缺字段提示与 CosyVoice 原有流程；调整截图等待后，移动端用例额外复验 1 项通过。已检查英文深色目录和中文移动端详情截图。

已按原配置重启宿主 8001 端口的 API，实际登录读取目录确认 22 项中英文简介均非空后注销；页面和就绪检查通过，原有唯一 Worker 保持运行。本次没有执行数据库迁移、下载模型权重、调用真实上游或验证完整 Docker 应用部署。测试使用临时夹具，未对业务库运行测试；浏览器和异步后端测试在允许本地回环访问的沙箱外运行。构建保留已有包体积提示。

English: Added Chinese and English descriptions for all 22 built-in registry entries, rendered beneath names and in details with the selected language. Static checks, nine frontend tests, 184 SQLite/fakeredis tests and five browser scenarios passed; two PostgreSQL-only tests were skipped, and the mobile scenario passed an additional screenshot rerun. The host API was restarted with its original configuration and verified to return all bilingual descriptions, while the single Worker stayed running. No schema migration, real weights, paid inference or full Docker deployment was involved.


## 2026-11-15：公开 AI 文档入口

新增 `/llms.txt`、`/llms-full.txt`、`/ai-docs`、`/ai-docs/openapi.json` 及明确允许的原始 Markdown / Python 示例入口。索引使用 llms.txt 的 Markdown 组织方式；完整资料包含 AI 接入说明、对接流程、任务与 API 合约、可执行示例和当前部署的业务 Schema。业务 Schema 从现有 OpenAPI 筛选 `/v1` 端点并递归保留引用类型，不修改原 OpenAPI。公开路由不读取部署中的 Key、运行模型配置、用户任务或文件，且不依赖数据库或 Worker 在线。

文档读取采用固定清单；未知路径和路径穿越请求返回 404，不落入 SPA 页面。仓库文档中的相对链接改写为可读取的服务 URL，支持 ASGI root_path 前缀。缺失资料返回明确的 503 `documentation_unavailable`。通过 wheel 的 force-include 打包 8 份文档/示例，Docker 构建复制对应源码文件；Vite 代理新增路径。工作台新增中英文 AI 文档入口、完整资料链接和可复制的 AI 接入提示词，Key 继续通过目标项目服务端环境提供。

| 检查 | 本次结果 |
|---|---|
| Ruff check / format、mypy、git diff --check | 通过 |
| 后端完整回归：临时 SQLite + fakeredis | 182 项通过，2 项 PostgreSQL 专用测试跳过；包含工作区同期其他功能修改 |
| 新增后端文档场景 | 覆盖无数据库/Worker 的匿名读取、失效 Bearer 不影响公开文档、索引链接、递归 Schema 引用、原 Schema 不被过滤修改、路径清单、SPA 隔离、代理前缀、打包资源回退及缺失资料错误 |
| 前端 lint / Vitest / build / format:check | 通过，Vitest 9 项；保留已有 UI chunk 体积提示 |
| 既有文档与控制台浏览器回归 | 6 项通过：控制台 2 项、对接文档 4 项；其中对接脚本用临时 ASR Key 完成 Mock 上传/异步识别 |
| 新增 AI 文档浏览器最终复验 | 2 项通过：外部匿名读取和全部索引链接、业务接口仍返回 401、提示词中英文复制、完整原始文档打开、移动端布局和无横向溢出；等待布局切换完成后验证 |
| 离线 wheel 构建及安装布局验证 | 通过；临时目录解包真实 wheel，使用项目虚拟环境依赖从该包导入应用，在无仓库 docs 目录时请求全部 8 份资产、索引和完整资料均通过 |

测试仅使用临时 SQLite/fakeredis 和明确 Mock。未连接正式业务数据库，未运行专用 PostgreSQL/Redis 集成、Docker 镜像构建/部署或外部 AI 产品的真实联网接入验收；Docker 仅修改打包声明，不能据此宣称部署通过。未下载权重或调用付费推理。运行中的服务需重新发布并重启 API 才能使用新路由。

English: ModelDock now publishes an anonymous llms.txt index, full context, allowlisted raw documents/examples and a filtered business OpenAPI. Runtime credentials and user records are not exported. Documentation works without a database or Worker, supports proxy prefixes, and is bundled into the wheel. Static checks, frontend checks and nine unit tests passed. Backend regression passed 182 tests with two PostgreSQL-only skips. Six existing console/documentation browser scenarios passed, plus the final two AI-documentation cases covering anonymous links, retained business authentication, bilingual clipboard prompts, raw text and mobile layout. A real offline-built wheel served all eight assets and full context from an extracted installation without repository docs. Docker deployment, production services, real external AI network access and paid inference were not validated.

## 2026-11-15：宿主实例数据库升级与服务重启

经用户授权，升级当前宿主部署（`http://127.0.0.1:8001`）。升级前待处理任务为 0，使用本机已有 PostgreSQL 18 镜像中的 pg_dump 生成并校验自定义格式备份，保存在被 Git 忽略的 `data/backups/20261115-202329/database.dump`（42,592 字节，权限 0600）。未下载镜像或模型权重。

API 与 Worker 均优雅退出后，Alembic 从 `b7d3a582910e` 升至 `c82d6f1a904e`，`alembic check` 通过；25 个模型保留且全部回填简介。按原进程参数与环境重启 API 和唯一 Runtime Worker。最终确认两进程存活、只有一个 Worker，`/health/live`、`/health/ready`、模型页面和构建后的静态资源正常；使用配置管理员会话验证模型列表返回 25 个非空简介后立即注销。前端生产构建通过，保留已有包体积提示。

这是宿主 PostgreSQL/Redis 与进程部署的实际升级验证，没有将其表述为完整 Docker 应用部署或真实模型推理验证。

English: The user-authorized host deployment at port 8001 was backed up, migrated from `b7d3a582910e` to `c82d6f1a904e`, and restarted with its original process configuration. Migration checks passed; all 25 models remain and have descriptions. API readiness, built assets, authenticated model listing and a single running Worker were verified. This validates the host deployment upgrade, not a full application Docker deployment or real inference.


## 2026-11-15：模型卡片、类型 Tab 与模型简介

模型管理改为响应式卡片与带数量的类型 Tab，保留搜索、分页、详情和管理员操作。卡片展示可编辑简介、来源与状态，隐藏运行设备、显存预算和空闲释放；长名称最多展示两行、简介最多三行，完整内容可在详情查看。增加中英文标签、空状态、加载占位及移动端更多类型按钮的可访问名称。

新增 `description`（最多 1000 字符）与 Alembic 迁移 `c82d6f1a904e`，按适配器回填已有模型说明，未知适配器使用通用说明；Mock 初始化、API 创建时省略简介和下载模型注册均提供默认内容。更新时省略简介保留已存内容，显式空字符串可清除。简介作为用户内容保存，不自动翻译；默认说明不代表部署就绪。

- Ruff check / format、mypy、前端 lint、Vitest（9 项）、build、format:check 和 diff 检查通过；构建仍有已有 UI chunk 体积提示。
- 完整后端回归使用临时 SQLite / fakeredis：173 通过、2 个 PostgreSQL 专属用例跳过。
- 独立可丢弃 PostgreSQL 数据库与专用测试 Redis DB 12：简介、系统与模型下载相关测试 28 通过；另在独立迁移数据库验证旧模型回填、重复 upgrade 不覆盖编辑内容、downgrade / upgrade / check。两个临时数据库已清理。
- Playwright 分批验证控制台、移动导航、来源/双语、厂商连接、媒体和语音注册共 6 项，以及新增卡片筛选/分页/键盘、移动深色英文和简介创建/编辑/清空/刷新保存 3 项。初次发现的定位和菜单可访问名称问题已修正；最终排版调整后复验模型相关 4 项。

沙箱内异步 SQLite 与本地浏览器服务探测停滞后，后端及浏览器验证在沙箱外完成。测试仅使用临时 SQLite、专用测试 PostgreSQL/Redis 与离线夹具，没有操作业务数据库、下载真实权重、调用付费模型或验证完整 Docker 部署。已有部署须执行 `uv run alembic upgrade head` 并重启应用进程后使用新字段。

English: Model management now uses responsive cards, counted capability tabs and editable descriptions. Migration `c82d6f1a904e` backfills existing configurations by adapter; omitted descriptions preserve old clients' update behavior. Static checks, nine frontend unit tests, 173 SQLite/fakeredis tests and 28 focused disposable PostgreSQL/Redis tests passed. Migration upgrade/backfill/preservation/downgrade/upgrade checks passed on a separate PostgreSQL database, then both databases were removed. Nine browser scenarios passed across regression and targeted reruns; the final four model scenarios were rerun after layout adjustments. Tests ran outside the sandbox after local IPC/loopback stalls. No business database, real weights, paid inference or full Docker deployment was used.


## 2026-11-15：业务对接流程与接口用途

接入文档首页新增六步流程、按业务场景选择接口的说明表和完整上传/异步识别示例；完整示例链接会定位并选中对应代码。15 个业务接口在折叠标题中显示功能名称，展开后分别解释用途、使用场景与下一步。文件上传、列表、详情、内容下载和删除分别说明，不再共用一段功能描述。Swagger / OpenAPI 同步提供中英文 summary 和 description。

新增 [INTEGRATION.md](INTEGRATION.md)，包含调用顺序图、模型名称与管理 UUID 的区别、服务根地址和 SDK base_url、鉴权、输入文件依赖、202 与任务成功的区别、轮询和限流、下载、取消、显式重试及常见问题。完整可执行示例为 [integration_flow.py](../examples/integration_flow.py)，默认仅使用 Mock，不自动重试生成请求、不记录 Key 或完整推理内容。

| 检查 | 本次结果 |
|---|---|
| Ruff check / format、mypy、git diff --check | 通过；包括新增 Python 示例的 Ruff 检查 |
| 后端完整回归：临时 SQLite + fakeredis | 170 项通过、2 项 PostgreSQL 专用测试跳过；为执行时的工作区快照，包含同期其他功能修改 |
| 前端 lint / Vitest / build / format:check | 通过；Vitest 9 项，保留已有 UI chunk 体积提示 |
| 控制台 Playwright | 2 项通过：完整控制台流程及移动端导航 |
| 文档 Playwright 最终复验 | 4 项通过：字段/能力、移动端暗色与无页面横向溢出、加载失败重试、六步流程和全部 15 个接口用途 |
| 对接示例整链路 | 在上述浏览器测试中创建仅授权 ASR 的临时 API Key，用 Mock TTS 产生有效 WAV，实际执行 Python 示例：查询业务模型、上传、提交、轮询并保存模拟转写；确认 UI 示例与可执行脚本一致，最后撤销临时 Key |

后端与浏览器测试在允许本地回环连接及测试子进程的环境执行，测试服务使用可丢弃 SQLite/fakeredis 与显式 Mock。未运行专用 PostgreSQL/Redis 集成测试、Docker 部署或真实上游推理；未下载权重、未调用付费服务。测试输出、临时 Key、音频、转写及构建产物均不提交。

English: The integration page now explains the six-step workflow and each of the 15 business endpoints’ purpose and next action. Swagger exposes the same bilingual functional descriptions. The guide includes an external call sequence and a runnable upload/async-ASR example. Static checks, frontend checks and nine unit tests passed. Backend regression passed 170 tests with two PostgreSQL-only skips at the tested workspace snapshot. Two console browser cases and the final four documentation cases passed. The full example ran with a temporary ASR-only key and Mock audio, and the key was revoked afterward. Tests used disposable SQLite/fakeredis; deployment, production databases, real weights and paid inference were not validated.

## 2026-11-15：模型管理来源展示

模型列表与详情新增“模型来源 / Model source”，根据适配器注册表区分本地模型与三方远程模型；Mock 单独标注，未知适配器不猜测来源。厂商连接模型和远程模板显示远程来源，本地模板显示本地来源。

本次验证：Ruff check/format、mypy、前端 lint、Vitest（9 项）、build、format:check 与 diff 检查通过；后端临时 SQLite + fakeredis 测试 143 项通过、2 项跳过。新增 Playwright 用例通过，覆盖本地 SenseVoice、远程聊天、Edge、ZipVoice、Mock 的列表、详情与英文切换。浏览器服务在沙箱内启动后就绪探测超时，改在沙箱外运行临时测试服务后通过；沙箱内后端测试无进展后中止，沙箱外默认临时数据测试完成。未验证真实 PostgreSQL/Redis、Docker 部署或真实供应商服务，未下载模型权重。

## 2026-11-14：接入文档与完整任务接口参考

工作台接入文档新增基于当前 OpenAPI 的业务接口详情：请求/响应字段、必填项、默认值、枚举、范围与嵌套结构；列全任务列表、查询、取消、重试和文件端点。任务参数由后端现有校验模型发布至 OpenAPI，分 image / tts / asr / video / subtitle 展示完整参数、请求及结果示例、文件依赖、状态、错误和保留期。同步音频、纯文本转写与文件下载的 OpenAPI 也明确标注实际响应类型。新增双语 [TASKS.md](TASKS.md)，API 文档同步链接。

| 检查 | 本次结果 |
|---|---|
| Ruff check / format、mypy、git diff --check | 通过 |
| 后端完整回归：临时 SQLite + fakeredis | 143 项通过、2 项跳过；跳过项要求 PostgreSQL 行锁 |
| 最终 OpenAPI / 媒体及任务 / 文本专项复验 | 3 项通过，含二进制和纯文本响应声明、未知任务参数拒绝 |
| 前端 lint / Vitest / build / format:check | 通过；Vitest 9 项，保留已有 UI chunk 体积提示 |
| Playwright 原有场景 | 14 项通过，包含工作区已有 Adapter、厂商连接、控制台、CUDA 配置、媒体、语音和录音测试 |
| 新增文档专项最终复验 | 3 项通过：全部任务能力与生命周期、嵌套字段和约束、双语、移动端溢出菜单与无横向溢出、暗色主题、OpenAPI 失败重试 |

最初沙箱内浏览器无法完成本地服务就绪检查，后续在允许本地回环连接的环境完成上述浏览器验证。后端完整回归也在沙箱外使用临时 SQLite/fakeredis 执行；未设置 TEST_DATABASE_URL / TEST_REDIS_URL，未清空业务实例。完整回归后仅调整响应的 OpenAPI 声明，并通过最终 3 项后端专项复验；最终文档布局修复后复跑文档 3 项，未将其表述为同一次完整浏览器回归。

未执行专用 PostgreSQL/Redis 集成测试、Docker 部署或真实模型推理；没有下载模型权重或调用付费上游。截图、构建与测试产物均保持忽略，不作为源码提交。

English: The console now reads deployed OpenAPI schemas for endpoint inputs and outputs, while task parameter schemas reuse backend validators. The bilingual task reference covers all five capabilities and create/list/get/cancel/retry behavior. Ruff, mypy, frontend checks and nine unit tests passed. Backend regression passed 143 tests with two PostgreSQL-only skips; three targeted tests passed after final response-schema edits. All 14 existing browser scenarios passed, and the three new documentation scenarios passed in the final targeted run after mobile fixes. Browser tests required loopback access outside the initial sandbox. Tests used disposable SQLite/fakeredis and offline fixtures; PostgreSQL/Redis integration, Docker deployment, real weights and paid inference were not validated.


## 2026-11-14：侧栏菜单滚动条

仅调整侧栏导航的 CSS：使用细滚动条和透明轨道，悬停或键盘焦点进入菜单时提高滑块对比度，预留滚动条空间；强制颜色模式沿用系统配色。

前端 lint、Vitest（6 项）、build、format:check，以及 Ruff check / format、mypy、git diff --check 均通过。构建保留已有 UI chunk 体积提示。Playwright 移动端导航用例通过；另在 Chromium 的 1440 × 700 视口验证浅色与深色主题下菜单溢出、实际滚动和细滚动条样式，并检查临时截图。沙箱内浏览器启动受限，浏览器验证在沙箱外使用临时 SQLite / fakeredis Mock 服务完成。没有执行真实模型推理或 Docker 部署验证。

后端完整回归在沙箱外使用临时 SQLite / fakeredis：142 项通过、2 项 PostgreSQL 专属测试跳过；沙箱内执行停滞并超时。未执行真实 PostgreSQL / Redis 集成验证。

English: Sidebar navigation now uses a thin scrollbar with a transparent track, stronger thumb contrast on hover or keyboard focus, a stable gutter, and system colors in forced-colors mode. Frontend checks, six unit tests, Python static checks and the mobile Playwright navigation test passed. Backend regression passed 142 tests with two PostgreSQL-only skips outside the sandbox using disposable SQLite/fakeredis; the sandbox run stalled and timed out. Chromium scrolling and appearance were checked in both themes at 1440 × 700 using a disposable SQLite/fakeredis Mock service outside the sandbox. The existing bundle-size warning remains; real PostgreSQL/Redis integration, real inference and Docker deployment were not tested.

## 2026-11-14：适配器目录页面

侧栏新增 **适配器**（`/adapters`），复用现有已登录会话接口展示运行时注册表。支持名称搜索、能力与类型组合筛选，以及操作、配置示例、配置 Schema 和通用请求 Schema 详情。普通用户无需模型授权即可查看公开目录元数据；不展示已保存模型配置或凭据。中英文与浅色/深色主题沿用现有机制，明确区分已实现、部署就绪、Mock 和未实现模板。后端协议与数据库结构均未变更。

| 检查 | 本次结果 |
|---|---|
| Ruff check / format、mypy、git diff --check | 通过 |
| 后端完整回归：临时 SQLite + fakeredis | 142 项通过，2 项 PostgreSQL 专属测试按条件跳过 |
| 前端 lint / Vitest / build / format:check | 通过；Vitest 6 项，保留已有 UI chunk 体积提示 |
| Playwright 全套及修复后复验 | 全套 14 项中 12 项先通过；修正抽屉焦点恢复时序及旧媒体测试同名定位后，适配器 3 项与远程媒体 1 项全部复验通过；其余 10 项此前通过 |

新增浏览器场景覆盖目录与接口一致、搜索与组合筛选、配置和请求 Schema、Mock/模板说明、双语和主题刷新持久化、移动端导航与详情、无模型授权的普通用户、加载/错误/重试/空列表。桌面深色与移动端截图在忽略的测试产物目录中检查，不提交生成文件。侧栏增加滚动以适配更多导航；旧媒体测试定位限定在模型表单内，避免与新导航同名。

沙箱内浏览器健康检查超时，异步 SQLite 后端测试出现停滞；最终浏览器与后端回归在沙箱外完成。后端运行显式移除 TEST_DATABASE_URL / TEST_REDIS_URL，浏览器使用自身临时夹具，均只使用临时 SQLite 和 fakeredis。未执行真实 PostgreSQL/Redis 集成或完整 Docker 部署验收；未下载模型权重、调用真实上游或付费推理，也未修改用户运行配置。

English: Added an authenticated adapter catalog with search, combined capability/type filters, operations, examples and schema details. Frontend checks and six unit tests passed; backend regression passed 142 tests with two PostgreSQL-only skips. Twelve of fourteen browser scenarios initially passed; after fixing drawer-focus timing and an ambiguous legacy media selector, all four targeted adapter/media scenarios passed, with the other ten already passing. Final backend/browser runs used disposable SQLite/fakeredis outside the sandbox after sandbox-specific stalls. No real provider calls, weights, PostgreSQL/Redis integration or full Docker deployment were tested.

## 2026-11-14：本地语音 NVIDIA CUDA 支持

四个本地语音 Adapter 增加 `cuda:N` 设备选择，保留 CPU 默认与显式 Mock。Worker 使用独立子进程探测真实显存，按设备检查空闲量、配置预算与保留余量，只回收同设备空闲模型；GPU 错误不静默降级。界面展示真实/模拟设备并支持切换；增加 Worker 专用 Compose GPU 覆盖文件。现有设备列无需 SQL 迁移，依赖沿用原锁文件。

| 检查 | 本次结果 |
|---|---|
| Ruff check / format、mypy、git diff --check | 通过 |
| 完整后端回归：临时 SQLite + fakeredis | 142 项通过，2 项 PostgreSQL 行锁测试按原条件跳过 |
| 专用 PostgreSQL + Redis：GPU、语音与系统流程 | 51 项通过；新建可丢弃 `modeldock_gpu_test`，使用测试 Redis DB 13 |
| 前端 lint / Vitest / build / format:check | 通过；Vitest 6 项；保留已有 UI chunk 体积提示 |
| Playwright 全套与修复后复验 | 全套 11 项中 9 项先通过；修复加载按钮可访问名称及 GPU 测试下拉定位后，控制台、移动端、GPU 配置 3 项最终复验均通过，其余 8 项此前通过 |
| RTX 4070 实机 CUDA 基础检查 | 通过；沙箱外 `nvidia-smi`、新增真实显存探测器、Torch CUDA 12.8 小型线性层运算、CTranslate2 计算类型发现及 cuBLAS/cuDNN 动态加载 |
| GPU Compose | 合并配置校验通过；未构建或启动 GPU 生产容器 |
| 完整语音权重推理 | 未执行；没有下载权重或接入付费模型 |

GPU 测试覆盖设备参数与引擎加载映射、CPU/CUDA 计算类型边界、真实子进程 IPC、探测超时与取消清理、同卡空闲回收/活跃保护/跨卡隔离、加载失败、推理取消/超时/并发等待后重载、Linux Worker 硬退出后引擎回收，以及慢探测不影响心跳。引擎与浏览器测试使用明确夹具，不代表真实语音质量验证。RTX 4070 硬件检查只使用小型临时张量，没有加载 ASR/TTS 权重。

最初沙箱内 `nvidia-smi` 无法访问驱动，沙箱外已确认宿主驱动及 CUDA 正常，不能将该沙箱限制解释为宿主故障。普通异步 SQLite 测试也在沙箱外执行，避免沙箱内线程通知受限导致的初始化挂起。没有修改用户 `.env`、生产模型配置或宿主驱动；部署启用步骤见 [GPU 指南](SPEECH.md#nvidia-gpu--cuda)。

English: Optional NVIDIA CUDA support was added for local speech, preserving CPU and explicit Mock defaults. Backend regression passed 142 tests with two existing PostgreSQL-only skips; 51 GPU/speech/system tests passed on disposable PostgreSQL and Redis. Frontend checks and six unit tests passed. Nine of eleven full-suite browser tests initially passed; after accessibility/test-selector repairs, the console, mobile and GPU tests all passed targeted reruns. The other eight scenarios had already passed. Real RTX 4070 checks passed for CUDA memory probing, a small tensor operation, CTranslate2 compute-type discovery and cuBLAS/cuDNN loading. GPU Compose configuration was validated; container deployment and full speech-weight inference were not performed. No weights were downloaded and no paid models were called.


## 2026-11-14：在线测试实时录音识别

Mock 与本地 ASR 测试面板新增浏览器麦克风录音，每约 5 秒按顺序提交完整 PCM WAV 并追加转写，停止时提交尾段，60 秒自动停止。完整录音可预览、重新同步发送或提交异步任务。复用现有鉴权和识别接口，没有新增模型依赖、权重下载或付费服务。中英文文案及使用边界见 [SPEECH.md](SPEECH.md)。

| 检查 | 本次结果 |
|---|---|
| Ruff check / format、mypy、git diff --check | 通过 |
| 后端完整回归：临时 SQLite + fakeredis | 138 项通过，2 项跳过；包含工作区同期 GPU 测试，不代表真实 GPU 验收 |
| 前端 lint / Vitest / build / format:check | 通过；Vitest 6 项，含 PCM WAV 格式、采样率及音量裁剪；保留已有 UI chunk 体积提示 |
| 完整 Playwright | 10 项通过；原有控制台模型行定位改为精确匹配，避免名称相近的厂商连接干扰 |
| 录音专项最终复验 | 5 项通过：录音中转写、尾段、完整 WAV 重提、语言参数、失败恢复、取消及页面离开释放设备、权限拒绝、不支持环境、晚到授权释放与自动停止 |

录音浏览器测试使用 Chromium 虚拟麦克风；Mock 转写和本地 ASR 使用明确的离线夹具。浏览器时钟用于触发 60 秒自动停止，实际音频采集、PCM WAV 提交和接口调用仍在浏览器中执行。测试不连接业务数据库；未运行专用 PostgreSQL/Redis 集成测试或完整 Docker 部署验收，也未验证物理麦克风兼容性及真实 ASR 权重识别质量。没有提交录音、测试截图、构建产物或凭据。

English: The playground now captures microphone PCM and transcribes independent WAV segments about every five seconds, with a final segment on stop and a 60-second limit. Frontend checks, six unit tests, ten browser tests and the final five recording tests passed. Backend regression passed 138 tests with two skips using disposable SQLite/fakeredis. Browser recording uses a virtual microphone and offline inference fixtures; the time limit uses a controlled browser clock. Physical devices, real ASR quality, PostgreSQL/Redis integration and full Docker deployment were not validated in this change.

日期：2026-11-06。以下区分已经执行的检查与尚未完成的环境验收，不将配置文件存在视为部署成功。

## 本次语音移植与主模型下载

以下为本次新增范围的实际验证；后面的表格保留首次 Mock 交付记录。

| 检查 | 结果 |
|---|---|
| Ruff check / format、mypy、uv lock --check | 通过 |
| 完整后端回归（临时 SQLite + fakeredis，临时 NumPy/SciPy） | 75 项通过 |
| 新增语音与模型下载：专用 PostgreSQL + Redis | 30 项通过 |
| 空 PostgreSQL 数据库 Alembic upgrade head / check | 通过，包含 `model_downloads` 迁移，无结构差异 |
| 前端 lint / Vitest / build / format:check | 通过；Vitest 4 项；构建仍有已有 UI 分块体积提示 |
| 完整 Playwright | 4 项通过：控制台全流程、移动端、第三方媒体、语音下载及播放 |
| 模型源元数据 | 已请求并核对四个官方仓库的文件名、版本、大小与哈希字段，未下载真实主权重 |
| 本地资产复制 | 三个 Silero VAD ONNX，4,897,522 字节，与源 SHA-256 一致；Git 忽略验证通过 |
| 实际 ASR/TTS 主模型推理、在线 Edge/ZipVoice、GPU | 未执行；测试使用明确的子进程/HTTP/浏览器夹具 |
| Docker 配置与权重卷 | Compose config 通过；本次未重新执行镜像构建或全栈容器验收 |

PostgreSQL 使用专用、可丢弃数据库 `modeldock_speech_test`，Redis 使用专用测试容器 DB 14；迁移使用独立空库 `modeldock_speech_migrate`，未接触业务数据库。数值测试通过临时安装在 `/tmp/modeldock-speech-test-deps` 的 NumPy/SciPy 运行；普通仅 dev 依赖环境会跳过该可选数值测试模块，其他语音/下载测试仍执行。

新增测试覆盖真实子进程的加载失败、取消/超时终止、并发等待与重新加载；PCM 位深、下混与重采样；Paraformer 精确分块边界及请求缓存隔离；Kokoro 多段音频拼接；ZipVoice 二进制/JSON 协议及错误；Edge 参数映射；主模型下载校验、清理、重复提交、取消、重启、已有目录保护、发布前 Worker 所有权及权限隔离。浏览器使用隔离临时模型目录与假模型源，真实页面完成下载、创建停用配置、启用、播放音频和取消下载，不能将这些夹具结果解释为真实模型推理验收。

Edge 可选依赖使用官方当前协议修复版 7.3.1 并锁定；未调用在线合成服务。[上游发布记录](https://github.com/rany2/edge-tts/releases)说明了相关协议更新。语音运行与下载限制见 [SPEECH.md](SPEECH.md)。

## 首次 Mock 交付记录

| 检查 | 结果 |
|---|---|
| Python Ruff 检查与格式、mypy | 通过 |
| 后端：临时 SQLite + fakeredis | 13 项通过 |
| 后端：真实 PostgreSQL + Redis | 相同 13 项通过 |
| PostgreSQL 空库 Alembic upgrade / check | 通过，无结构差异 |
| API 与 Worker 独立操作系统进程 | 通过；真实 PostgreSQL/Redis、SSE、文件下载、离线 Swagger |
| Worker 强制终止后重启 | 通过；排队任务从数据库恢复并生成有效 PNG |
| 前端 ESLint、TypeScript、Prettier | 通过 |
| 前端 Vitest | 4 项通过，包含分段 SSE、流式错误、CSRF 和统一错误 |
| 前端生产构建 | 通过；UI 依赖块约 1.11 MB / gzip 349 KB，有非阻断体积提示 |
| 桌面浏览器完整流程 | 通过：模型创建/加载/卸载、四类测试、异步任务、文件、Key 撤销、用户授权、日志及文档 |
| 双语、主题与刷新持久化 | 通过 |
| 移动端导航与页面无横向溢出 | 通过 |
| Compose 配置与非默认宿主端口 | 通过；容器内部监听和健康检查仍使用 8000 |
| Docker 镜像完整构建 / 全栈容器启动 | **未完成**：宿主 daemon 的代理 `127.0.0.1:7890` 连接被拒绝，基础镜像拉取阶段即失败 |

真实 PostgreSQL/Redis 来自专用、可丢弃的 `compose.test.yaml` 容器，没有使用其他项目的业务实例。独立进程测试使用单独的空数据库；测试数据与生产数据分离。

13 项后端场景还覆盖跨用户隔离、Web CSRF、API Key 不可访问管理接口、Key 撤销与限流、用户禁用/密码重置、授权收紧、并发首次加载、空闲释放、资源不足、空闲模型淘汰、超时、取消、重复投递、Worker 丢失、Redis 短暂断连、文件过期、任务引用保护、自定义 Adapter 配置与推理扩展，以及流式传输故障的统一错误与取消。

Docker 构建失败的根因来自宿主网络配置；未修改全局 Docker、npm 或代理配置。Python 与 npm 依赖通过单次安装的临时配置完成下载。实际容器镜像构建、非 root 卷权限及全栈 Compose 健康启动，仍需在 Docker registry 可用环境执行；CI 已包含相应容器验收。

首版没有真实模型、GPU 监控、多机资源调度或付费上游调用验证。Mock ASR 仅接受 PCM WAV，TTS 为示例提示音；这些边界在 UI、README 与 API 文档中明确说明。

界面截图保存在 `docs/screenshots/`，由实际浏览器运行生成。

## 2026-11-06：aivideo 第三方推理迁移

本次实现八个可配置协议 Adapter：OpenAI-compatible chat、RunningHub 图片/标准视频/工作流视频、ComfyUI 图片/视频、火山 TTS、WhisperX 字幕。没有读取或导入 aivideo 凭据、模型/音色/工作流预设；没有调用真实付费推理，没有下载模型权重，也没有修改 aivideo。

| 检查 | 本次结果 |
|---|---|
| 完整后端测试：临时 SQLite + fakeredis | 66 项通过（包含工作区同期新增的语音/下载测试） |
| 完整后端测试：真实 PostgreSQL + Redis | 66 项通过；本次独享 modeldock_remote_test、Redis DB 14 |
| 迁移 | 独立 modeldock_migration_remote 空库 upgrade/check/downgrade/upgrade 通过；新增后续迁移后再 upgrade/check 通过 |
| 第三方及原有系统最终回归 | 45 项通过；覆盖错误、超时、取消、并发、文件引用、所有权、重启元数据和八个 Adapter |
| Ruff check/format、mypy | 通过 |
| 前端 lint、Vitest、生产构建、format:check | 通过；Vitest 4 项；构建保留已有 UI chunk 体积提示 |
| Playwright | 原有桌面/移动端 2 项及新增第三方完整流程 1 项均通过（分别运行）；独立 8012 临时服务与本地假上游 |

浏览器媒体场景覆盖真实配置表单和 schema 展示、文生图、图像编辑、图生视频、首尾帧、口型、放大、语音、字幕预览/下载、取消与显式重试、中英文切换，以及带登录鉴权的 MP4 Range 下载。使用 AV1 编码的有效 MP4 测试视频检查浏览器媒体就绪状态。随 Playwright 提供的 Chromium 对 H.264 的 canPlayType 返回空，因此本环境不声称验证了 H.264 解码；该格式仍由后端 ffprobe 校验，播放器实际支持取决于客户端浏览器。假上游仅在 tests/browser_server.py 测试入口安装，不会进入生产入口。

新增音视频格式校验依赖系统 ffprobe；Dockerfile 已加入 ffmpeg。**本次未重新构建/启动完整应用 Docker 镜像，未做真实供应商账号或生成质量联调**；专用 PostgreSQL/Redis 容器通过不等于全栈部署通过。供应商端点、账号权限、有效模型、音色、工作流图及 CDN 白名单需部署者实际配置。

复验：`npm run test:e2e:providers --prefix web`；其余命令见 README。真实依赖测试会清空指定的测试业务表及 Redis DB，只能指向专用可丢弃实例。

## 2026-11-07：多厂商大语言模型连接

实现八家厂商与自定义兼容入口、可复用连接、Fernet 加密凭据、Claude Messages 普通/流式转换及管理界面。保留默认 Mock、旧环境变量配置、单 Worker 和模型授权边界。没有读取或导入真实厂商凭据，没有下载模型权重，没有访问付费推理。

| 检查 | 本次结果 |
|---|---|
| 完整后端：临时 SQLite + fakeredis | 108 项通过，3 项跳过（两个真实行锁测试及可选语音引擎模块） |
| 完整后端：真实 PostgreSQL + Redis | 110 项通过，1 项跳过；使用独享 modeldock_connections_test 与 Redis DB 13 |
| 后续 Claude 配置收紧回归 | 连接及远程 Adapter 72 项通过，2 个 PostgreSQL 专属用例在 SQLite 下跳过 |
| Alembic | 独立 modeldock_connections_migration：upgrade/check/downgrade/upgrade/check 通过；旧用户、授权、模型、Key、任务测试数据在升级后保留 |
| Ruff check/format、mypy、uv lock --check --offline | 通过 |
| 前端 lint、Vitest、build、format:check | 通过；Vitest 4 项；保留已有 UI chunk 体积提示 |
| Playwright 联合回归 | 4 项通过：连接完整流程、桌面工作台、移动端导航、媒体服务流程 |

新增验证覆盖每个厂商预设的请求地址、鉴权和普通/流式结果；思考内容排除、累计 usage、缺失 usage、鉴权失败、限流、超时、无效结果、提前断流及无成功 DONE；密钥加密与更换、缺失/错误主密钥、只写响应、管理员限制、模型绑定、共享连接忙碌限制、加载失败释放、并发加载合并、单请求取消、重启解密与过期加载命令。PostgreSQL 用例验证任务提交等待连接密钥修改事务、连接编辑等待加载状态预留事务。

浏览器用例使用测试入口内的假上游，覆盖创建和复用连接、密钥编辑不回显、普通/流式聊天、连接忙碌错误、浏览器存储无密钥。测试同时发现并修复在线测试页 URL 指定模型与默认模型选择竞争，避免从模型链接进入后误调默认 Mock。新测试模型采用独立名称，避免匹配原有工作台用例。

可选语音引擎测试模块因本环境未安装 numpy 而跳过；本次未安装语音模型依赖。真实数据库测试通过不代表全栈 Docker 部署验证：**未重新构建或启动完整应用 Docker 镜像，未验证真实厂商账号、网络可达性、实时 API 或生成质量**。部署前需要执行迁移，并为 API/Worker 配置同一个持久化 MODELDock_PROVIDER_ENCRYPTION_KEY；详见 PROVIDERS.md 和 OPERATIONS.md。

## 2026-11-15：CosyVoice 自部署语音接入

新增 `cosyvoice.tts` HTTP Adapter，按官方 FastAPI runtime 对接 sft、zero_shot、cross_lingual、instruct、instruct2。按模式严格校验配置，参考 WAV 限制在 Worker 模型目录内，PCM16 分片合并后封装 WAV。加入目录配置示例、在线测试音色及中英文提示，复用原有任务与所有权文件接口。未修改数据库结构、依赖、默认 Mock 或本地资源提供方；模型在独立上游服务中运行。

| 检查 | 本次结果 |
|---|---|
| Ruff check / format、mypy | 通过 |
| 完整后端回归（临时 SQLite + fakeredis） | 169 通过、2 跳过；在最后的生命周期锁和补充分片用例之前运行 |
| 最终 CosyVoice + 原有语音回归 | 40 通过（含 27 个 CosyVoice 用例） |
| 前端 lint / Vitest / build / format:check | 通过；9 个单元测试，构建仍有 UI chunk 体积提示 |
| Playwright 适配器目录 | 3 通过 |
| Playwright CosyVoice 合成流程 | 1 通过；使用真实 Adapter + 假 HTTP 上游，覆盖目录详情、预设音色模型、任务提交及 WAV 媒体就绪 |

后端用例覆盖五种模式、两种采样率、multipart 参考音频、预设音色与默认映射、可选 Bearer 鉴权、不支持参数、无效配置、参考路径越界/缺失/无效文件、加载失败清理、并发加载、幂等卸载、输出限额、奇数/空 PCM、错误内容类型、HTTP 错误与超时、分片拼接、并发推理、单请求取消、任务超时、同步 API 和异步任务文件返回。

受限沙箱内线程回调唤醒及 localhost 服务探测阻塞，后端和浏览器测试在放宽沙箱后完成；测试没有访问真实上游或下载权重。新浏览器用例首次因匹配到隐藏 textarea 失败，改为按可访问名称定位后通过。没有运行真实 PostgreSQL/Redis、CosyVoice 权重推理、GPU 或完整 Docker 部署验证。取消只关闭客户端响应，不能声称已中止上游 GPU 计算；加载状态只表示 HTTP 客户端和参考文件就绪。
