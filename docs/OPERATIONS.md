# 配置与运维

本地语音、主模型下载、模型目录、可选依赖和 Docker 模型卷配置见 [语音模型指南](SPEECH.md)。默认不下载模型；后台下载须由管理员显式发起。

## 配置

所有配置以 `MODELDock_` 为前缀，从环境变量和 `.env` 读取，环境变量优先。不得提交 `.env`。Compose 覆盖数据库/Redis 主机为服务名，并把文件目录设置为 `/data`；本机开发可使用 localhost 和 `./data`。

| 变量 | 默认 / 说明 |
|---|---|
| ADMIN_USERNAME | admin |
| ADMIN_PASSWORD | 无；首次初始化至少 12 字符，已有管理员不会被启动配置重置 |
| DATABASE_URL | PostgreSQL asyncpg URL |
| REDIS_URL | Redis URL |
| DATA_DIR | data；Compose 为 /data |
| STATIC_DIR | web/dist |
| SECURE_COOKIE | false；HTTPS 时设 true |
| SESSION_HOURS | 12 |
| FILE_RETENTION_DAYS | 7；也控制任务保留期 |
| LOG_RETENTION_DAYS | 30 |
| VIRTUAL_GPU_MB | 24576；明确为模拟资源 |
| GPU_ENABLED | false；Worker 显式启用 NVIDIA CUDA 探测与加载 |
| GPU_RESERVE_MB | 256；每个真实设备加载后保留的空闲显存余量 |
| UPLOAD_MAX_MB | 25 |
| WORKER_LEASE_SECONDS | 20；续约每秒一次 |
| PORT | 8000 |

Compose 额外读取 `POSTGRES_PASSWORD`、`MODELDock_BIND_HOST`（默认 127.0.0.1）和宿主端口 `MODELDock_PORT`。数据库密码用于 URL，因此建议使用 URL 安全的随机十六进制字符串。数据库与 Redis 不暴露宿主端口，只有 API 对外。

镜像使用固定版本基础镜像与锁文件，PostgreSQL/Redis 使用明确摘要。镜像内以 UID 10001 非 root 用户运行 API/Worker，共享文件卷继承镜像目录权限；挂载自建宿主目录时确保该 UID 可读写。

## 启动与升级

AI 文档以 `/llms.txt`、`/llms-full.txt`、`/ai-docs` 和 `/ai-docs/openapi.json` 公开提供。反向代理应将这些路径交给 API，不能改写成前端 `index.html`；开发 Vite 已代理这些路径。公开内容仅限仓库中明确列出的 Markdown 和示例，不读取 `.env`、用户文件或运行配置。文档修改需随发布重新构建 wheel / Docker 镜像并重启 API；无需数据库迁移。

AI documentation is served publicly at `/llms.txt`, `/llms-full.txt`, `/ai-docs` and `/ai-docs/openapi.json`. Reverse proxies must forward these paths to the API instead of rewriting them to the SPA; Vite development proxies are configured. Only allowlisted authored Markdown/examples are published. Rebuild the wheel/image and restart the API to deploy documentation changes; no database migration is needed for this documentation feature.

```bash
docker compose up --build -d
docker compose ps
docker compose logs --tail=100 api worker migrate
curl -f http://localhost:8000/health/ready
```

migrate 单独运行 Alembic 和幂等初始化；成功后 Worker 启动，Worker 健康后 API 启动。多个 API 进程可共享数据和 Runtime，但不能复制当前 Worker。API 存活检查 `/health/live`；就绪检查同时验证 PostgreSQL、Redis 与 Worker 快照。

更新前备份。部署升级必须运行 migrate，不能仅替换静态目录。`docker compose down` 保留 named volumes；不要添加 `-v`，除非确实要清空部署数据。

## 备份恢复

建议在没有运行任务时暂停 API/Worker，使数据库和文件备份一致：

```bash
mkdir -p backup
docker compose stop api worker
docker compose exec -T postgres pg_dump -U modeldock -Fc modeldock > backup/database.dump
docker compose run --rm --no-deps --entrypoint tar api czf - -C /data . > backup/files.tar.gz
docker compose up -d worker api
```

恢复会替换当前数据库，请在新部署或已备份的目标执行：

```bash
docker compose stop api worker
docker compose exec -T postgres pg_restore -U modeldock -d modeldock --clean --if-exists < backup/database.dump
docker compose run --rm --no-deps --entrypoint tar api xzf - -C /data < backup/files.tar.gz
docker compose run --rm migrate
docker compose up -d worker api
```

数据库保存任务和授权，文件卷保存内容，两者均需备份。Redis 不作为唯一任务源；重启会从数据库恢复 queued。备份可能包含任务输入与用户密码摘要，按业务要求保护备份文件。

<a id="load-policy"></a>

## 加载策略 / Load policies

在模型管理页添加或编辑 Worker 直接运行的本地语音或文本模型。编辑前等待任务完成并卸载模型。下载后创建的配置仍为停用，已有模型升级后保持按需加载。

| 策略 / Policy | 触发加载 | 释放资源 |
|---|---|---|
| 按需加载 / On demand | 首次请求或手动加载 | 空闲超时、手动卸载或资源回收 |
| 启动预加载 / Preload at startup | Worker 启动、首次启用、重新启用或切换到此策略且已启用 | 与按需相同。释放后等下一次调用 |
| 永久驻留 / Keep resident | 启动或启用时自动加载 | 先停用，等待在途推理结束后自动卸载 |

驻留期间忽略空闲超时，切换策略时恢复原值。驻留实例不会因为空闲或其他模型申请显存被回收。如果同设备上可回收的显存仍不足，新加载返回 `resource_exhausted`。CPU 模型也会持续占用内存。主机故障、进程退出和 Worker 重启仍可能导致重新加载。

驻留引擎首次退出时立即尝试恢复。首次加载失败、恢复失败或恢复后 60 秒内再次退出，都会进入同一轮退避，依次等待 10、30、60 秒，最多再试 3 次。自动恢复后，Worker 确认引擎持续健康 60 秒才清零重试次数。取消推理引起的进程关闭不消耗崩溃重试次数。文件或依赖缺失等错误需人工修复。重试耗尽后，重启 Worker 不会重置错误。查看模型卡片或详情，修复后点「重试」或停用再启用。启动预加载失败可手动重试，或等待下一次请求。服务就绪与单个模型就绪分开显示。

升级到 `9ec78d2cab41` 前，停接新请求、排空任务、停止 API 和 Worker，并按上文备份。执行 `alembic upgrade head` 和 `alembic check`，再启动匹配版本的单 Worker 和 API。只回退 Worker 所有权字段时，可在停机后降级到 `e61fa3b20d94` 并使用对应旧版本。若需回退全部加载策略，先保存新策略并再次排空和停机，使用新版迁移文件执行 `alembic downgrade d1935b8012af`，再切换旧版本。回退会删除加载策略及重试信息。

On demand loads on first use. Preload at startup also runs when enabled or switched to this policy while enabled. Both release idle models. Keep resident protects against idle and capacity eviction. Disable it to drain and unload. Hosts still need enough RAM and VRAM. The first engine exit triggers immediate recovery. Failed starts and exits within 60 seconds of recovery share a limit of three retries after 10, 30 and 60 seconds. The Worker clears the count once the recovered engine has remained healthy for 60 seconds. Stopping an engine to cancel inference does not consume a crash retry. Missing files or dependencies require intervention. Fix the cause and retry manually after exhaustion. Restarting the Worker preserves exhausted retries.

Drain, stop and back up before migration. Upgrade and check the schema before starting a matching Worker and API. To revert only the runtime owner column, stop both processes, downgrade to `e61fa3b20d94` and use the matching binaries. To roll back all load policy changes, save policy settings first, drain and stop both processes, downgrade to `d1935b8012af` and restore the preceding binaries. Downgrade removes policy and retry fields.

## 故障排查

- **首次启动失败**：检查 ADMIN_PASSWORD 至少 12 字符；检查 migrate 日志，不要靠删除卷解决迁移错误。
- **Runtime 离线**：查看 Worker 日志、Redis 连接及唯一租约；正常租约约 20 秒过期。不要手工清除仍活跃 Worker 的锁。
- **模型无法编辑**：先完成/取消任务并卸载模型；运行参数不支持热修改。
- **显存不足**：virtual:0 为模拟预算；CUDA 检查真实空闲显存、每卡模型预算和保留余量。检查外部 GPU 进程、降低并发或卸载空闲模型；部署与设备错误见 [GPU 指南](SPEECH.md#nvidia-gpu--cuda)。
- **文件无法播放/转写**：首版上传仅接受 PCM WAV；TTS 仅返回示例提示音。
- **Key 429**：RPM 也包含模型列表与任务轮询，可降低轮询频率或调整 Key 限制。
- **登录后写操作 403**：需要当前会话 CSRF，旧会话 token 无效。
- **HTTPS 登录问题**：SECURE_COOKIE=true 只能通过 HTTPS 发送；本机 HTTP 使用 false。
- **镜像拉取失败**：检查宿主 Docker daemon 代理与 registry 镜像配置。客户端 npm/pip 配置不会修复 daemon 的失效代理。不要为此自动修改其他项目使用的 Docker 配置。

日志为 JSON，通过 request_id/task_id 定位，不含提示词、响应或 Key 原文。保留配置改变仅影响后续创建的任务/文件，已有记录的 expires_at 不自动改写。

## 可选第三方推理服务

参考 [PROVIDERS.md](PROVIDERS.md)。凭据通过 Worker 环境变量注入；宿主开发需 export 变量并安装 ffmpeg/ffprobe，Docker 镜像已包含。ComfyUI/WhisperX 是外部服务，容器中的 localhost 不指向宿主；使用实际可达的主机地址。端点、模型/工作流、音色及输出 CDN 由管理员配置，默认不启用远程模型。迁移前备份数据库，新迁移为任务增加 execution_metadata JSON 列。


## 厂商密钥主密钥 / Provider encryption key

使用界面保存厂商 API Key 前，为 API 与 Worker 配置同一个 `MODELDock_PROVIDER_ENCRYPTION_KEY`（Fernet.generate_key() 生成）。主密钥不得写入数据库、日志或版本库；Compose 的 `.env` 注入已覆盖两进程。本次增加数据库迁移，升级先执行 `alembic upgrade head`。

备份数据库时，另行安全备份主密钥。恢复时先注入原主密钥，再启动 API/Worker。缺失或错误主密钥不会退回明文，也不会生成替代密钥；Mock 与环境变量方式仍可用。界面只支持替换各连接的 API Key；本版不自动轮换服务器主密钥。必须更换主密钥时，先停止任务并卸载全部关联模型，保留旧主密钥与数据库备份，在 API/Worker 切换后逐一重新填写各连接的厂商 API Key，再恢复调用。

Connections use an authenticated Fernet ciphertext and a persistent environment master key shared by API and Worker. Back up that key separately. Missing or incorrect keys fail closed for stored credentials; legacy environment adapters and Mock remain available. Master-key rotation is manual and requires re-entering connection credentials after draining and unloading models. Provider calls are never made automatically to validate credentials.

## 事件调度升级与排障 / Event scheduling rollout and diagnosis

停接请求并排空在途任务，停止旧版 API 和 Worker。备份后运行 `alembic upgrade head`，确认 `alembic check` 通过。先启动新版单 Worker，再启动配套 API。迁移 d1935b8012af 新增内部调度类别与索引，旧聊天任务回填为 realtime，其余为 background。回滚时先排空并停机，再运行 `alembic downgrade c82d6f1a904e` 并恢复旧版。不要混跑两版命令协议。

Drain requests and stop both processes. Back up the database, run `alembic upgrade head` and `alembic check`, then start one updated Worker followed by the matching API. Revision d1935b8012af adds the scheduling class and index, backfilling chat as realtime and other tasks as background. To roll back, drain and stop both processes, downgrade to c82d6f1a904e, and restore both binaries together.

按 task_id 关联结构化日志。submit_ms 是任务提交阶段，dispatch_ms 从提交后到 Worker 登记，queue_ms 是登记后等待执行名额的时间，load_ms 和 inference_ms 分别为加载和引擎耗时。persist_ms 记录终态事务，notify_ms 从提交后到 API 收到事件。first_token_ms 从 HTTP 请求开始算到首个非空增量，total_ms 统计接口响应就绪或 SSE 结束。不要把各阶段分位数直接相加。

Correlate timings by task_id. Compare submission, dispatch, queue, load, inference, terminal persistence and notification times separately. First token excludes the initial empty role chunk. For streams, total time ends when the stream closes. Calculate percentiles over per-request sums.

持续出现 command_notify_failed、outbox_recovered、terminal_notify_failed 或 result_wait_fallback 时检查 Redis 连通性、连接数与 Worker 租约。恢复扫描也会在重启时记录。等待事件占用 Redis 连接，不持有 SQL 会话。并发容量规划需为阻塞读取、命令和心跳留足连接。

Repeated command_notify_failed, outbox_recovered, terminal_notify_failed or result_wait_fallback events warrant checking Redis connectivity, connection counts and the Worker lease. Recovery also occurs during startup. Budget Redis connections for blocking reads, commands and heartbeats. Event waits release database sessions.
