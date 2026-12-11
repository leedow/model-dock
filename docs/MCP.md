# ModelDock MCP 接入 / ModelDock MCP integration

通过本地 stdio MCP 服务调用 ModelDock 的普通话发音评测。MCP 客户端启动 `modeldock-mcp`，服务用业务 API Key 请求 ModelDock。模型在 ModelDock Runtime Worker 中运行。部署和权重准备见 [语音模型指南](SPEECH.md#普通话发音评测--mandarin-pronunciation-assessment)。

The local stdio MCP server lets clients use ModelDock Mandarin pronunciation assessment. The client launches `modeldock-mcp`, which uses a business API key to call ModelDock. Inference runs in the ModelDock Runtime Worker. See the [speech guide](SPEECH.md#普通话发音评测--mandarin-pronunciation-assessment) for deployment and model preparation.

## 安装与连接 / Install and connect

在运行 MCP 客户端的机器上执行 `uv sync --frozen --inexact --extra mcp`。在 ModelDock 创建只授权发音评测模型的业务 Key。将 `MODELDock_API_KEY` 注入 MCP 进程环境，并设置从该进程可达的 `MODELDock_BASE_URL`。缺省地址是 `http://127.0.0.1:8000`。

Run `uv sync --frozen --inexact --extra mcp` on the machine hosting the MCP client. Create a business key scoped to the pronunciation model. Inject `MODELDock_API_KEY` into the MCP process environment and use a `MODELDock_BASE_URL` reachable from that process. The default is `http://127.0.0.1:8000`.

以下配置适用于支持 `mcpServers` 的客户端。把命令换成安装后的绝对路径，密钥通过客户端的密钥配置或启动环境注入。

For clients supporting `mcpServers`, use the absolute path to the installed command. Supply the key through the client's secret store or launch environment.

```json
{
  "mcpServers": {
    "modeldock": {
      "command": "/absolute/path/to/model-dock/.venv/bin/modeldock-mcp",
      "env": {"MODELDock_BASE_URL": "http://127.0.0.1:8000"}
    }
  }
}
```

## 工具与调用顺序 / Tools and call order

| 工具 / Tool | 参数 / Arguments | 返回 / Result |
|---|---|---|
| `list_pronunciation_models` | 无 / None | 当前 Key 可用的评测模型，使用 `data[].id` / Authorized assessment models, use `data[].id` |
| `assess_pronunciation` | `model`, `reference_text`（1–32 个汉字 / Han characters）, `file_id`（UUID） | 已提交的任务，保存 `id` / Submitted task, retain `id` |
| `get_pronunciation_task` | `task_id`（UUID） | 当前状态、评测结果或任务错误 / Current status, assessment result, or task error |

同一账号先通过 Web 或 `POST /v1/files` 上传 WAV，取得 `file_id`。发音评测使用最长 15 秒的单声道或双声道 PCM WAV。HTTP 上传示例在 [任务接口参考](TASKS.md#普通话发音评测--mandarin-pronunciation)。

Upload a mono or stereo PCM WAV of up to 15 seconds through the console or `POST /v1/files` under the same account. Use the returned `file_id`. See the [task reference](TASKS.md#普通话发音评测--mandarin-pronunciation) for an HTTP upload example.

```json
{"model":"pronunciada-zh","reference_text":"妈","file_id":"842bccfc-6724-43ba-be9f-d1f64a4e8d3a"}
```

用上面的参数调用 `assess_pronunciation`，随后用任务的 `id` 调用 `get_pronunciation_task`。在 `queued` 或 `running` 时继续查询。终态 `succeeded` 从 `result` 读取分数和声调。如果 `retry_recommended=true`，请提示重录。如果终态为 `failed`，查看 `error.code`。提交超时后可用 REST 任务列表查找记录。用 REST 任务接口取消任务或显式重试。

Call `assess_pronunciation` with the arguments above, then pass the task `id` to `get_pronunciation_task`. Poll while `queued` or `running`. On `succeeded`, read `result` for scores and tones. When `retry_recommended=true`, request another recording. On `failed`, inspect `error.code`. Use the REST task list to recover after submission timeouts and the REST task endpoints for cancellation or an explicit retry.
