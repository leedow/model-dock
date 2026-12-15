# ModelDock AI 接入说明 / AI integration handoff

本文面向在其他项目中实现 ModelDock 客户端的 AI 编程助手。它说明读取顺序、运行配置、实现边界与验收方式。公开文档不包含部署中的 API Key、实际授权模型、用户任务或文件；这些信息由用户提供配置或通过鉴权业务接口获取。

This handoff is for a coding agent implementing a ModelDock client in another project. It defines reading order, runtime configuration, boundaries and acceptance. Public documents contain no deployed credentials, authorized model inventory, user tasks or files. Obtain configuration from the user and discover authorized models through the business API.

## 读取顺序 / Reading order

1. [完整对接流程 / Integration workflow](INTEGRATION.md)：了解每个接口的用途和调用顺序 / understand endpoint purposes and call sequence.
2. [本部署业务 OpenAPI / Deployed business OpenAPI](openapi.json)：实现请求与响应类型 / implement request and response types.
3. [任务参数和结果 / Task reference](TASKS.md)：按所需能力读取 / read the capabilities needed for this integration.
4. [接口合约与错误 / API contracts and errors](API.md)：确认协议边界 / check protocol limits.
5. [可执行示例 / Runnable example](../examples/integration_flow.py)：参考流程，按目标项目语言实现 / adapt the flow to the target project’s language.
6. [MCP 接入 / MCP integration](MCP.md) 提供普通话和英语发音评测的 stdio 配置和工具调用顺序。 / Stdio configuration and tool calls for Mandarin and English assessment.

也可读取 [完整资料 / Full context](llms-full.txt)，其中包含上述核心资料、Python 示例及当前部署的业务 OpenAPI。补充能力资料可从 [索引 / Index](llms.txt) 获取。若文档与部署的 Schema 不一致，应指出差异并验证行为，不要猜测字段或静默增加兼容回退。

Alternatively, read [full context](llms-full.txt), containing the core guides, Python example and current business OpenAPI. Follow the [index](llms.txt) for optional capability guides. Report and investigate differences between prose and the deployed schema instead of inventing fields or adding silent fallbacks.

## 开始前需要的信息 / Required inputs

| 配置 / Input | 含义 / Meaning |
|---|---|
| `MODELDock_BASE_URL` | 从目标项目后端可达的服务根地址，不带 `/v1`；其他机器或容器的 localhost 通常不是 ModelDock / Service origin reachable from the target backend, without `/v1`; localhost in another machine/container usually is not ModelDock. |
| `MODELDock_API_KEY` | 用户通过环境变量或密钥存储提供的 ModelDock 业务 Key；不要索取厂商密钥或管理员密码 / A ModelDock business key supplied through environment or secret storage; provider keys and administrator passwords are unnecessary. |
| 业务需求 / Use case | 需要的能力、输入输出、同步或后台执行、业务等待时间 / Required capabilities, inputs, outputs, sync/background behavior and application deadline. |
| 模型选择 / Model selection | 使用鉴权 `GET /v1/models` 返回的 `data[].id`，并检查 capability/operations / Use `data[].id` from authenticated `GET /v1/models` and check capability/operations. |

缺少配置时可以先实现可配置客户端及离线测试，明确说明真实连通验证尚未完成。不要将 `mock-*` 模型名称当作所有部署都具备的真实能力；Mock 返回模拟内容。不得因为文档中列出 Adapter 就假定它已配置就绪。

When configuration is missing, implement a configurable client and offline tests while explicitly reporting that live connectivity remains unverified. Do not treat `mock-*` names as real capabilities on every deployment: Mock outputs are simulated. A documented adapter does not imply a ready configured model.

## 实现顺序 / Implementation sequence

1. 先读取目标项目的开发规范，确认服务端调用位置，复用现有配置、HTTP 客户端和错误处理方式。/ Read the target project’s instructions and reuse its server configuration, HTTP client and error handling.
2. 用业务 Key 调用 `GET /v1/models`，确认所需能力及模型名。不要用管理端模型 UUID 作为请求的 `model`。/ Discover accessible models with the business key. Request `model` is a business name, not the management UUID.
3. 文本调用 `/v1/chat/completions`；同步媒体用相应接口；后台媒体用 `/v1/tasks`。需要文件的任务先上传，再传文件 ID。/ Use chat completions for text, the appropriate synchronous media endpoint, or tasks for background media. Upload required inputs first and pass file IDs.
4. 提交任务后保存 `id` 和 `request_id` 到目标项目的业务记录。HTTP 202 只表示接收。轮询到 `succeeded` 才消费结果；`failed/cancelled` 结束等待。/ Persist task and request IDs. HTTP 202 is acceptance. Consume results only on succeeded; stop waiting on failed/cancelled.
5. ASR 读取 `result.text`；文件结果用同一用户的凭据请求 `result.files[].url`。浏览器端由目标项目后端代理，或安全地取得文件内容；不要把服务端 Key 嵌入浏览器代码或 URL。/ Read result.text for ASR; fetch result.files[].url using credentials for the same owner. Proxy through the target backend when needed; keep server keys out of browser code and URLs.
6. 设置总等待时间和请求超时，处理取消、鉴权失败、文件过期、Worker 错误和限流。429 遵守 `Retry-After`，轮询也计入 RPM。/ Set total deadlines and per-request timeouts; handle cancellation, authentication, expiration, Worker failures and rate limits. Honor Retry-After; polling counts toward RPM.
7. 提交响应丢失时先查询任务记录。`X-Request-ID` 仅用于诊断，不是幂等 Key。不要自动重试生成 POST；显式 retry 返回新任务，远端可能再次计费。/ Inspect task records after an ambiguous submission. X-Request-ID is diagnostic, not idempotent. Do not automatically repeat generation POSTs; explicit retry creates a new task and may incur another charge.

直接 HTTP 的请求路径包含 `/v1`，HTTPX 的 base_url 用服务根地址；OpenAI SDK 的 base_url 用服务根地址加 `/v1`。业务 Key 不能调用 `/api/v1` 管理接口，也不需要登录 Cookie 或 CSRF。

Direct HTTP paths contain `/v1`; use the service origin for HTTPX base_url. The OpenAI SDK base_url is origin plus `/v1`. Business keys cannot access `/api/v1` management endpoints and require neither login cookies nor CSRF.

## 验收与交付 / Acceptance and delivery

- 用目标项目的测试框架覆盖实际使用的成功路径、请求校验、失败任务、取消、超时、限流与鉴权下载。/ Test the used success paths, validation, failed jobs, cancellation, deadlines, rate limits and authenticated downloads.
- 在用户提供的开发服务上做明确授权的 Mock 验证；真实模型或可能付费的能力只在用户授权范围内调用。/ Use an explicitly authorized development Mock service; call real or potentially paid models only within the user’s authorization.
- 不提交 Key、`.env`、音频、生成结果或完整推理日志。/ Do not commit keys, .env, media, generated outputs or complete inference logs.
- 交付配置示例、客户端与业务调用位置、测试结果及未验证项；连接或部署失败不得写成验证通过。/ Deliver configuration examples, client/call locations, test evidence and unverified items. Do not describe connection or deployment failures as successful validation.

## 可复制给目标项目 AI 的任务 / Copyable task for the target agent

将下列模板中的入口替换为当前部署的 `/llms.txt` 地址，并填写业务需求。Key 通过目标项目的运行环境提供，不放进提示词。

Replace the entry URL and use case below. Provide the key through the target runtime, not the prompt.

```text
请在当前项目中接入 ModelDock，遵循当前项目开发规范。
文档入口：<ModelDock 服务根地址>/llms.txt
业务需求：<需要的能力、输入输出、同步或后台执行方式>

先读取索引和链接中的对接流程、AI 接入说明及业务 OpenAPI。
通过服务端环境变量 MODELDock_BASE_URL / MODELDock_API_KEY 配置连接。
实现所需客户端、业务调用、错误处理和测试，再报告配置方法与验证结果。
不要回显或提交 Key，不自动重试生成请求，不擅自修改 ModelDock 管理配置。
缺少网络、Key、模型授权或需求时，请列出缺项，并如实区分离线测试与真实连通验证。

Integrate ModelDock in this project, following its development instructions.
Documentation entry: <ModelDock service origin>/llms.txt
Use case: <capabilities, input/output and sync/background requirements>

Read the index, workflow, agent handoff and deployed business OpenAPI.
Configure MODELDock_BASE_URL / MODELDock_API_KEY on the server.
Implement the needed client, business calls, error handling and tests.
Do not disclose keys, automatically retry generation, or change ModelDock administration.
Report missing inputs, configuration steps, validation evidence and unverified behavior.
```
