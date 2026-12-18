# Adapter 开发指南

## 查看系统支持的适配器 / Browse supported adapters

登录工作台后进入侧栏 **适配器**（`/adapters`）。所有已登录用户均可查看目录，按名称搜索、按能力或类型筛选，并在详情中查看支持的操作、配置示例、配置 JSON Schema 和通用请求参数 Schema。数据来自 `GET /api/v1/adapters` 的运行时注册表，不包含已保存模型配置或凭据；业务 API Key 不能访问该接口。

列表名称下方和详情抽屉展示适配器简介，概述用途、依赖和使用边界。`GET /api/v1/adapters` 为每项提供 `description`（中文）与 `description_en`（英文），包括 Mock 和开发模板；界面随语言切换。简介属于注册表静态元数据，不是模型的可编辑简介，不需要数据库迁移。新增内置适配器时，在 `backend/modeldock/adapters/descriptions.py` 同步维护两种语言；扩展适配器暂未提供简介时，接口给出自定义适配器通用说明。

Adapter names in the list and the details drawer include a description of purpose, requirements and limits. Each registry entry exposes Chinese `description` and English `description_en`, including Mock adapters and templates. The UI follows the selected language. Descriptions are static registry metadata and require no database migration. Add both languages in `backend/modeldock/adapters/descriptions.py` when adding a built-in adapter; unlisted extensions receive a generic custom-adapter description.

“已实现”仅说明已有接入代码，不代表当前部署已安装依赖、配置权重或连通上游服务。Mock 为显式模拟；`template.local`、`template.remote` 尚未实现，只能保存为停用草稿。

Open **Adapters** (`/adapters`) in the sidebar after signing in. All signed-in users can search the registry, filter by capability or type, and inspect supported operations, configuration examples, configuration JSON Schema and the shared request schema. The page reads `GET /api/v1/adapters`; it exposes no saved model settings or credentials and does not accept business API keys. Implemented adapters may still require dependencies, weights or service configuration. Mock output is simulated; unimplemented templates can only be saved as disabled drafts.

本地语音 Adapter、子进程生命周期、可选依赖和主模型下载见 [语音模型指南](SPEECH.md)。

模型通过 `adapter` 名称关联注册表，`capability` 为 `chat`、`image`、`tts`、`asr`、`pronunciation`、`video`、`subtitle` 之一。API、任务系统、鉴权和文件元数据不应感知具体推理框架。普通话和英语发音评测见 [Pronunciada 配置](SPEECH.md#中英文发音评测--mandarin-and-english-pronunciation-assessment)。

## 必须实现的能力

- 配置校验：定义 Pydantic 配置，拒绝未知字段；在注册表校验入口使用对应 schema。
- `load()` / `unload()`：初始化与彻底释放引擎；加载失败必须释放已分配资源。禁止模块导入时加载权重。
- `health()`：反映引擎就绪状态。
- `infer(payload)`：返回 `InferenceResult(data=..., artifacts=[Artifact(...)])`。图片和音频用 Artifact 交给统一文件服务。
- `stream(payload)`：聊天 Adapter 用异步生成器产生 `str` 或 `StreamEvent` 增量，并在生成器关闭时清理请求。`usage(payload, text)` 返回真实计数或明确说明的估算。
- `cancel(task_id)`：终止对应上游操作。每个取消只影响自身请求，不能卸载仍被其他请求使用的共享实例。

`templates.py` 提供本地模型与远程服务骨架，故意抛出未实现错误；界面只允许将其保存为停用草稿。Mock 实现是测试与集成示范，不是真实模型引擎。

```python
from modeldock.adapters import REGISTRY
from modeldock.adapters.base import BaseAdapter, InferenceResult

class CustomAdapter(BaseAdapter):
    capability = "chat"

    async def load(self):
        # 加载本地模型，或创建异步远程客户端。
        self.loaded = True

    async def infer(self, payload):
        # 转换 payload，再调用你的引擎；这里只展示协议形状。
        return InferenceResult({"text": "your engine response", "usage": {
            "prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2,
        }})

REGISTRY["custom.chat"] = CustomAdapter
```

可在 Adapter 上声明 `config_model: type[BaseModel] = YourConfig`，注册表会自动使用它校验配置，并在 `/api/v1/adapters` 返回对应 JSON Schema；无需改动 API 路由。默认四个 Mock 使用 delay_ms、load_delay_ms、fail 配置。

## 本地加载

手动准备的权重可用只读模型目录挂载。通过后台下载权重时，Worker 对模型卷需要写权限。把预计显存配置为保守值，使用 CPU 或 CUDA ResourceProvider 支持的设备 ID。设备与资源预算写在模型顶层，Worker 传入引擎子进程。卸载须清空引擎引用并验证设备资源释放。

## 本地文本模型 / Local text models

在配有 RTX 4070 的 x86-64 主机上准备兼容 CUDA 12.8 的 NVIDIA 驱动与可将 GPU 分配给 Compose 容器的运行环境。完成 README 的 `.env` 配置后，启用可选的本地文本 Worker。`llama.cpp v1.1.1` 随该 Worker 构建，模型权重由管理员在部署后选择下载。

On an x86-64 RTX 4070 host, install a CUDA 12.8-compatible NVIDIA driver and configure GPU access for Compose containers. Prepare `.env` as described in the README and enable the optional text Worker. The image builds `llama.cpp v1.1.1`. Administrators download the weights after deployment.

```bash
docker compose -f compose.yaml -f compose.gpu.yaml -f compose.llm.yaml up --build -d
```

在 **模型管理 → 主模型下载** 选择预设。下载通过校验后点击 **创建模型配置**，然后启用模型、授予用户访问权限并为业务 Key 勾选该模型。预设使用 `cuda:0`、单并发及 4,096 token 上下文。下表的显存预算是调度用初始值，可在模型卸载后调整。8 GB 显存优先使用 Nanbeige4.3-3B 或 Qwen3.5-4B。

In **Models → Model downloads**, select a preset. Once verification finishes, choose **Create model configuration**, enable the model and grant access to the user and business key. Presets use `cuda:0`, one request at a time and a 4,096-token context. The VRAM figure is the initial admission budget and can be edited while unloaded. For 8 GB cards, start with Nanbeige 3B or Qwen 4B.

| 模型 ID / API model ID | 量化 / Quantization | 下载 / Download | 初始显存预算 / Initial VRAM budget |
|---|---|---:|---:|
| `local-nanbeige4.3-3b` | Nanbeige Q6_K | ~3.70 GB | 5,632 MiB |
| `local-qwen3.5-9b` | Unsloth Q4_K_M | ~5.68 GB | 8,192 MiB |
| `local-qwen3.5-4b` | Unsloth Q4_K_M | ~2.74 GB | 4,608 MiB |

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer $MODELDock_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"local-qwen3.5-4b","messages":[{"role":"user","content":"你好"}],"stream":true}'
```

独立运行 Worker 时可用 `MODELDock_LLAMA_SERVER_PATH` 指定兼容的本机可执行文件。手动创建 `local.llama_cpp.chat` 时，`model_path` 是模型根目录下的相对目录，`checkpoint` 是其中的 `.gguf` 文件名。该 Adapter 也可显式选择 CPU。首次请求可在 Worker 尚未加载模型时提交。引擎仅通过私有 Unix socket 服务 Worker。取消、超时或卸载会回收引擎进程。空闲引擎退出后，Worker 巡检释放显存预留。驻留模型会尝试自动恢复，其他模型可手动或按需重新加载。

For a standalone Worker, point `MODELDock_LLAMA_SERVER_PATH` at a compatible executable. For a manually created `local.llama_cpp.chat` model, set `model_path` to a directory relative to the models root and `checkpoint` to the `.gguf` filename within it. CPU is also an explicit device choice. The first request can trigger model loading. The engine serves the Worker over a private Unix socket. Cancellation, timeout and unload stop the process. If an idle engine exits, the Worker releases its VRAM reservation and attempts recovery for resident models. Other models can reload manually or on demand.

## 远程转发

使用异步 HTTP 客户端、固定连接/读取超时及受信任的端点配置。凭据应引用环境变量或使用厂商连接的加密凭据注入，不进入可展示的模型配置、调用日志或错误。明确上游兼容字段和 SSE 转换；不要默认把所有参数透传。

## 测试清单

配置无效、能力不匹配、并发首次加载、显存不足、请求超时、流式中断、取消后资源释放、加载失败回收和卸载幂等。真实引擎测试应独立标记，普通 CI 无需下载权重。

## 请求上下文与远程实现

`context()` 返回请求独立的 ExecutionContext：任务 ID、已授权 InputFile、元数据更新回调、临时产物清单及流式 usage/finish_reason。ContextVar 避免并发串用；无需把文件正文写进 Task.payload。`validate_payload` 在提交前校验供应商支持范围。远程实现和配置详见 [PROVIDERS.md](PROVIDERS.md)。

Artifact 可使用 bytes 或临时 path；Worker 将产物转入统一存储，失败清理已保存的部分产物和临时文件。stream 可返回字符串或 StreamEvent，后者携带内容、usage 及结束原因。cancel 必须按任务取消，不能影响共享实例其他请求。


`openai_compatible.chat` 和 `anthropic.chat` 可由 `provider_connection_id` 绑定管理员连接；构造及 validate_payload 只使用非敏感配置，Worker 调用 `bind_credentials` 注入私有凭据。不要把解密密钥添加到 Pydantic config 或序列化任务中。连接型模型仅保存 model/token_parameter；原有独立 Adapter 的 api_key_env 方式继续支持。

`cosyvoice.tts` 已实现官方 CosyVoice FastAPI 协议，独立部署模型服务，支持五种配置模式并将 PCM16 转为 WAV。配置、采样率、参考音频和取消边界见 [CosyVoice 指南](SPEECH.md#cosyvoice-自部署服务--self-hosted-cosyvoice)。

`cosyvoice.tts` integrates the official self-hosted CosyVoice FastAPI runtime with five configurable modes and PCM16-to-WAV conversion. See the [CosyVoice guide](SPEECH.md#cosyvoice-自部署服务--self-hosted-cosyvoice) for sample rates, reference files and cancellation limits.
