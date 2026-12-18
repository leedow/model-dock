# ASR、TTS 与主模型下载 / Speech models and downloads

Luna-Aster 的语音能力通过可选 Adapter 接入。默认启动仍只初始化四个 Mock；API 不导入模型框架、不加载权重，只有单个 Runtime Worker 管理真实引擎。本地引擎支持 CPU 和显式启用的 NVIDIA CUDA；`virtual:0` 指标始终为模拟。

| Adapter | 能力 | 依赖 / 来源 |
|---|---|---|
| `local.sensevoice.asr` | 中、英、日、韩、粤语完整音频转写 | FunASR / SenseVoiceSmall |
| `local.paraformer.asr` | 中文分块解码，对外提交完整 WAV | FunASR / Paraformer streaming |
| `local.faster_whisper.asr` | Whisper 转写 | faster-whisper / CTranslate2 权重 |
| `local.pronunciada.pronunciation` | 普通话和英语发音评测 / Mandarin and English pronunciation assessment | Pronunciada / ZIPA int8 ONNX |
| `local.kokoro.tts` | 语音合成、WAV、拼接全部生成片段 | Kokoro，默认中文 1.1、zf_001 |
| `zipvoice.tts` | HTTP 参考音色合成，WAV / base64 JSON | 另行运行的 ZipVoice 服务 |
| `cosyvoice.tts` | CosyVoice 自部署 HTTP 合成，PCM 转 WAV | 官方 FastAPI runtime，独立部署 |
| `edge.tts` | 在线语音，WAV / MP3 | Microsoft Edge，无本地权重 |

源项目的付费 Whisper API、Google SpeechRecognition、gTTS、系统 pyttsx3 本次未新增为 Adapter。ZipVoice 源项目只有 HTTP 客户端，未包含其服务及权重，因此不提供 ZipVoice 主模型下载。Edge 会将合成文本发送给 Microsoft，需要网络。

<a id="普通话发音评测--mandarin-pronunciation-assessment"></a>

## 中英文发音评测 / Mandarin and English pronunciation assessment

Pronunciada 在 Runtime Worker 的本地 CPU 子进程评估普通话或英语。输入为 1–32 个汉字（默认 `zh`）或 1–200 个字符的英语文本（`en`），另附不超过 15 秒的 PCM WAV。两种语言使用同一份 ZIPA 权重，切换语言会在子进程内重新加载评分器，无需新建模型或再次下载权重。默认 Mock 启动和普通开发无需语音权重。

Pronunciada assesses Mandarin or English in a local CPU subprocess owned by the Runtime Worker. Submit 1–32 Han characters (default `zh`) or 1–200 characters of English text (`en`) and up to 15 seconds of PCM WAV. Changing languages reloads the scorer in the subprocess using the same ZIPA files. No extra model configuration or download is needed. Default Mock startup and regular development require no speech weights.

在 **模型管理 → 主模型下载** 选择 **Pronunciada · INT8、FP16 或 FP32**。下载完成后可创建对应的停用模型配置，也可等待既有模型任务结束并卸载，再编辑它的 **Pronunciada 权重版本**。编辑器会自动为后台下载的权重更新目录。使用自定义共享缓存时保留原路径。旧配置省略 `precision` 时使用 INT8。各版本可并存，切换时请先下载目标版本。

In **Models → Model downloads**, select **Pronunciada · INT8, FP16, or FP32**. After download, create its disabled model configuration, or wait for an existing model's tasks to finish, unload it, and edit **Pronunciada weight version**. The editor updates paths for managed downloads and retains custom shared-cache paths. Existing configurations without `precision` use INT8. Versions can coexist. Download the target version before switching.

已准备好的 INT8 缓存可直接继续使用。若手动把多个版本放在同一个缓存目录，可以在 JSON 配置里填该目录的 `model_path`。

An existing INT8 cache remains usable. If you manually prepared several versions in a shared cache, set `model_path` to that directory in the JSON configuration.

确需启用时，安装 `uv sync --frozen --inexact --extra speech-pronunciation`。管理员显式准备权重，以下命令从 Pronunciada 配置的模型仓库获取 ZIPA int8 和词表，并在指定目录生成缓存。若 `MODELDock_MODELS_DIR` 使用自定义目录，请替换下文的 `./models`。

To enable the feature, install with `uv sync --frozen --inexact --extra speech-pronunciation`. An administrator prepares the cache explicitly. This command fetches ZIPA int8 and its vocabulary from Pronunciada's model source and writes the cache under the given directory. Replace `./models` if using a custom `MODELDock_MODELS_DIR`.

```bash
PRONUNCIADA_CACHE="$PWD/models/pronunciation/pronunciada" \
  .venv/bin/python -c 'from pronunciada import Scorer; Scorer("zh", precision="int8")'
```

Docker 部署在 `.env` 设置 `MODELDock_PRONUNCIATION=true`，构建镜像后运行一次权重准备命令，再启动服务。Compose 只将权重卷挂载给 Worker。

For Docker, set `MODELDock_PRONUNCIATION=true` in `.env`, build the image, run the one-time model preparation, then start the service. Compose mounts the model volume for the Worker.

```bash
docker compose build
docker compose run --rm --no-deps -e PRONUNCIADA_CACHE=/models/pronunciation/pronunciada \
  worker python -c 'from pronunciada import Scorer; Scorer("zh", precision="int8")'
docker compose up -d
```

在 **模型管理** 添加模型 `pronunciada-zh`，能力选 **发音评测**，适配器用 `local.pronunciada.pronunciation`，设备选 `cpu`，配置填 `{"model_path":"pronunciation/pronunciada"}`。准备完成后启用并授权。Worker 从本地缓存加载，缺少依赖或文件时分别返回 `speech_dependencies_missing` 或 `model_files_missing`。在 **在线测试 → 发音评测** 选择评测语言，输入目标文本，录一段或上传 WAV，再提交完整录音。

In **Models**, add `pronunciada-zh` with capability **Pronunciation assessment**, adapter `local.pronunciada.pronunciation`, device `cpu`, and config `{"model_path":"pronunciation/pronunciada"}`. Enable and grant access after preparation. The Worker loads from its local cache and reports `speech_dependencies_missing` or `model_files_missing` when setup is incomplete. In **Playground → Pronunciation assessment**, select the language, enter the reference text, record or upload a WAV, and submit the complete clip.

结果显示整体和逐词评分。中文显示声调，英文显示音素、单词重音、流利度和完整度。音频质量不足时提示重录。多音字由 Pronunciada 根据文本选读音，可以用词语提供上下文。评分阈值需要用目标年龄段的录音验证。需要直接拿到评分时，使用[同步 API](API.md#同步发音评测--synchronous-pronunciation-assessment)，一次提交目标文本和 WAV。后台评测可通过[任务 API](TASKS.md#中英文发音评测--mandarin-and-english-pronunciation) 或 [MCP](MCP.md) 调用。

Results include overall and word scores, plus Mandarin tones or English phones, stress, fluency and completeness. Poor-quality audio prompts another recording. Pronunciada chooses readings from the reference text, so use a word for context if a character has multiple readings. Validate scoring thresholds on recordings from the target age group. For a direct response, send the text and WAV together to the [synchronous API](API.md#同步发音评测--synchronous-pronunciation-assessment). For background assessment, use the [task API](TASKS.md#中英文发音评测--mandarin-and-english-pronunciation) or [MCP](MCP.md).

## 后台下载与启用

1. 管理员进入 **模型管理 → 主模型下载**，选择 SenseVoice、Paraformer、Faster-Whisper base、Kokoro 中文版或 Pronunciada 的精度版本。只有点击下载才联网，启动和加载不会自动下载。
2. Worker 串行下载到 `MODELDock_MODELS_DIR/.downloads/<id>`，获取官方仓库 commit，按固定清单下载，并检查文件大小及 LFS SHA-256 / Git blob SHA-1。进度、当前文件、失败代码和取消状态持久化到数据库。
3. 完整快照原子移动到最终目录，并写入 `.modeldock-manifest.json`。失败或取消清理临时文件；已有同名目录保留并报 `model_path_exists`。传输错误、HTTP 429 和 5xx 自动从头重试，最多两次。Worker 重启将中断下载标为失败，排队下载继续执行。

For transient transport errors, HTTP 429 and 5xx, downloads restart automatically up to twice. The same job can still be cancelled during retry.
4. 点击 **创建模型配置**，生成停用的 CPU 模型。安装对应可选依赖后启用，再通过在线测试或 `/v1` 调用。下载不安装 Python 库，也不验证真实推理质量。

只允许预设，不接受请求自带 URL、仓库、路径或代码。下载管理需要管理员 Web 会话及 CSRF，API Key 无权使用；记录、取消与注册按创建者所有权查询。创建的模型沿用现有授权规则。

默认源为 `https://huggingface.co`。Worker 可通过 `MODELDock_MODEL_HUB_URL` 配置受信任且兼容 Hugging Face API 的 HTTPS 源；不会自动修改代理。默认单次上限 10 GiB、超时 7200 秒，分别通过 `MODELDock_MODEL_DOWNLOAD_MAX_GB`、`MODELDock_MODEL_DOWNLOAD_TIMEOUT_SECONDS` 调整。只接受模型源自身与 Hugging Face 官方域名的 HTTPS 下载重定向。网络、磁盘与校验失败会记录明确代码。

## 可选依赖与部署

```bash
# 需要几类能力就合并几项 --extra，防止 uv sync 移除其他可选依赖。
uv sync --frozen --extra dev --extra speech-asr --extra speech-tts --extra speech-edge
# 本次新增下载记录表；升级现有本地部署后重启 API 和 Worker。
uv run alembic upgrade head
```

这些命令安装依赖，不下载模型。Edge WAV 转换需要 `ffmpeg`，镜像已包含。Kokoro 默认中文 G2P；其他语言可能还需要自行准备语言资源。本地模型子进程关闭网络并设置 Hugging Face 离线模式；权重或词典缺失时明确失败。FunASR 禁止远端代码和自动更新。

Docker 在 `.env` 设置 `MODELDock_SPEECH=true` 后运行 `docker compose build`、`docker compose up -d`，显式安装三类语音依赖。Compose 只有 Worker 挂载可写 `models:/models` 命名卷，API 不挂载权重。卷初始权限属于镜像 UID 10001。宿主开发目录默认 `./models`，与容器命名卷分别管理。改用宿主目录绑定时须确保 Worker UID 10001 可读写；不要将模型复制进镜像。

## NVIDIA GPU / CUDA

默认仍使用 CPU。GPU 支持范围为 Linux 上的 NVIDIA CUDA、本地 SenseVoice、Paraformer、Faster-Whisper 和 Kokoro；暂不包含 ROCm、Apple MPS、多 Worker 或模型跨卡切分。

1. 在宿主安装与依赖兼容的 NVIDIA 驱动；Docker 还需要 NVIDIA Container Toolkit。先确认宿主 `nvidia-smi` 正常。
2. 安装所需语音 extras（沿用锁文件中的 Torch 2.8、CUDA 12 系列和 cuDNN 9 依赖，不下载权重）。宿主运行时设置 `MODELDock_GPU_ENABLED=true` 并重启 Worker。不要用 CPU-only Torch 包启用 CUDA。
3. Docker 在 `.env` 设置 `MODELDock_SPEECH=true`，使用以下覆盖文件，仅给 Worker 透传 GPU：

   ```bash
   docker compose -f compose.yaml -f compose.gpu.yaml up --build -d
   ```

4. 在模型管理中先停用、排空并卸载模型，再编辑运行设备为 `cuda:0`（或其他探测到的设备），填写正数 `memory_mb` 显存预算后启用。下载注册仍创建停用 CPU 配置，可以编辑切换至 GPU。设备编号是 Worker 在 `CUDA_VISIBLE_DEVICES` 过滤后看到的逻辑编号，不一定等于宿主 `nvidia-smi` 编号；环境变量在 Worker 启动前设置。

Faster-Whisper 可配置 `compute_type` 为 `int8`、`float32`、`float16` 或 `int8_float16`；后两种只用于 CUDA。引擎按 CTranslate2 的设备能力验证计算类型，不支持时返回 `unsupported_compute_type`，不会静默降级。CUDA 子进程将锁定依赖中的 NVIDIA 库目录加入 `LD_LIBRARY_PATH`，供 CTranslate2 动态加载 cuBLAS/cuDNN。

资源页区分真实 GPU 与模拟 `virtual:0`，多卡可切换。真实读数由独立 Torch 探测子进程定期获取，包含设备总显存、全设备已用/空闲显存（包括其他应用）。探测不会导入模型权重；心跳只读缓存，不等待驱动。每次新加载重新探测，校验当前空闲显存及该设备已配置预算，另保留 `MODELDock_GPU_RESERVE_MB`（默认 256 MiB）；不足时只回收同设备的空闲非驻留模型。`memory_mb` 是管理员估算的加载及推理峰值预算，不是硬显存上限，也不预留给其他应用；外部程序仍可能竞争显存，需要按实际峰值调大预算。

未启用返回 `gpu_disabled`；设备不可用返回 `gpu_unavailable`，依赖缺失返回 `speech_dependencies_missing`，探测失败返回 `gpu_probe_failed`；不回退 CPU。CUDA OOM 返回 `resource_exhausted`（CTranslate2 原生错误可能返回 `speech_engine_error`）。取消、超时、加载失败和卸载会结束引擎子进程并等待退出以释放 CUDA 上下文。Linux 的父进程死亡信号会在 Worker 退出时杀死引擎，避免孤立模型进程继续占用 GPU。

English: Opt-in NVIDIA CUDA is supported on Linux for the four local speech adapters. Set `MODELDock_GPU_ENABLED=true`, install the required speech extras and a compatible NVIDIA driver. For Docker, also install NVIDIA Container Toolkit, set `MODELDock_SPEECH=true`, then run `docker compose -f compose.yaml -f compose.gpu.yaml up --build -d`. Only the Worker receives GPUs. After draining and unloading a model, select `cuda:N` and set a positive VRAM budget. IDs refer to visible logical CUDA devices, respecting `CUDA_VISIBLE_DEVICES`. Downloads still register disabled CPU models. ROCm, MPS, model sharding and multiple Workers are outside this implementation.

English: Real device readings are sampled in a separate process and displayed separately from `virtual:0`. Loading checks fresh free memory and per-device configured budgets with a default 256 MiB reserve; only idle, non-resident models on the same device may be evicted. Budgets must cover inference peaks and cannot prevent external applications from consuming VRAM. Probe failures clear stale readings and CUDA never silently falls back to CPU. Faster-Whisper additionally accepts `float16` and `int8_float16` on CUDA and validates the compute type against CTranslate2. Child termination releases CUDA contexts after cancellation, timeout or unload; Linux parent-death signaling also terminates engines when their Worker exits. Real hardware inference and container deployment need separate acceptance testing.

References: [Docker GPU reservations](https://docs.docker.com/compose/how-tos/gpu-support/), [PyTorch CUDA visibility](https://docs.pytorch.org/docs/stable/cuda_environment_variables.html), [CTranslate2 compute types](https://opennmt.net/CTranslate2/python/ctranslate2.get_supported_compute_types.html).

## 手动放置权重

路径相对 `MODELDock_MODELS_DIR`，下载目录与默认配置一致：

```text
models/
  asr/SenseVoiceSmall/           # model.pt, config.yaml, configuration.json, tokenizer, am.mvn
  asr/paraformer-zh-streaming/   # model.pt, config.yaml, configuration.json, tokens.json, am.mvn, seg_dict
  asr/faster-whisper-base/       # model.bin, config.json, tokenizer.json, vocabulary.txt
  tts/Kokoro-82M-v1.1-zh/        # kokoro-v1_1-zh.pth, config.json, voices/zf_001.pt
  vad/silero-vad/               # 从 Luna-Aster 复制的辅助 VAD
```

`model_path` 必须为模型目录内的相对路径，不能越界或用符号链接跳出目录。Faster-Whisper 不接受普通 OpenAI Whisper `.pt`。Kokoro 的 `voices` 映射公开音色名到本地 voice 文件；`alloy` 表示第一个配置音色。ZipVoice 的 `prompt_text` 和 `prompt_wav_path` 来自管理员配置，参考音频路径属于上游机器。

ASR 接受单/双声道 PCM WAV，转换为单声道 16 kHz，支持 8/16/24/32 位 PCM。Paraformer 缓存按请求隔离，只有最后一块标记 final；未新增实时音频 WebSocket。Kokoro / ZipVoice 输出 WAV；不支持的音色、音高、音量、格式或语速明确拒绝。调用复用现有任务、所有权与统一文件服务。

## 在线测试录音识别 / Live recording in the playground

在线测试的 **语音识别 → 开始录音识别** 支持 Mock 和本地 ASR 模型。浏览器请求麦克风授权后采集单声道 PCM，通常为 16 kHz；每约 5 秒将一个完整 PCM16 WAV 通过现有 `/v1/audio/transcriptions` 接口提交给当前模型，按录音顺序追加文字。本地模型沿用界面选择的语言。每次录音最长 60 秒，停止后提交剩余音频，并提供完整 WAV 预览，可通过原有发送或提交任务按钮重新识别。

这是分段录音识别，各段使用独立请求，没有跨段解码缓存；切分处可能影响句子连贯性，显示延迟取决于模型加载和推理速度。请求串行处理，模型较慢时会等待前面分段完成。Mock 仍返回固定模拟文本。识别失败停止采集并保留录音供重试；取消或离开页面会释放麦克风、终止浏览器请求并丢弃未提交分段，已经完成的识别任务与文件仍按原有保留规则管理。

录音需要支持 AudioWorklet 的浏览器、HTTPS 或 localhost，以及麦克风权限；远程普通 HTTP 地址可继续上传 WAV。浏览器要求见 [麦克风访问](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia) 和 [AudioWorklet](https://developer.mozilla.org/en-US/docs/Web/API/AudioWorkletNode)。没有使用浏览器厂商的语音识别服务，也没有增加模型依赖或协议端点。

In **Playground → Speech recognition → Start live recording**, both Mock and local ASR models accept microphone input. The browser captures mono PCM and sends complete PCM16 WAV segments about every five seconds through the existing transcription API. Results are appended in recording order, using the selected language for local models. Recording stops automatically after 60 seconds; stopping transcribes the remaining audio and retains a complete WAV for playback or resubmission.

Segments are independent requests without shared decoding state, so sentence boundaries may affect quality. Requests run sequentially; loading and inference determine the display delay. Mock models still return fixed simulated text. Recognition failures stop capture and retain audio for retry. Cancelling or leaving the page releases the microphone, aborts browser requests and discards unsent segments; completed tasks and files retain their existing lifecycle. A browser with AudioWorklet, HTTPS or localhost, and microphone permission is required. WAV upload remains available. No browser speech recognition provider, model dependency, or new protocol endpoint is introduced.

引擎在 Worker 专用子进程运行，不阻塞心跳。每个模型进程串行推理；加载失败、任务取消、超时会终止该进程，后续请求重新加载。取消等待中的请求不会杀掉其他请求。卸载幂等。引擎 stdout/stderr 被隔离，不记录完整输入、转写或合成文本。

## 本机资产核对（2026-11-06）

已检查 `/disk2/Luna-Aster` 和 `/home/leedow/projects/Luna-Aster`；后者实际配置 SenseVoice ASR + Edge TTS。两处没有上述 ASR/TTS 主模型完整快照。仅找到 Silero VAD 的三个 ONNX 文件，已复制到 `models/vad/silero-vad/`，共 4,897,522 字节，SHA-256 与源文件逐一一致，保留 LICENSE。`models/import-manifest.json` 保存本地复制清单。VAD 不能替代 ASR/TTS 主模型。

`models/` 与常见权重扩展名加入 `.gitignore`、`.dockerignore`；本地资产和生成清单不提交、不进入镜像构建上下文。本次未自动下载主模型或调用付费模型。真实权重推理及生产容器部署须单独验收；测试使用明确的离线夹具。

## English

Speech adapters are optional and run in the single Runtime Worker. The API never imports model frameworks or loads weights. Local engines support CPU and opt-in NVIDIA CUDA. `virtual:0` metrics always remain simulated.

Administrators can open **Models → Model downloads**, choose a curated ASR/Kokoro snapshot, monitor progress, cancel/retry, and create a disabled CPU model configuration after completion. Downloads run only after an explicit click. They pin a repository commit, verify file sizes and SHA-256/Git blob checksums, and atomically publish complete snapshots. Existing model directories are preserved. Failed/cancelled transfers remove temporary files. Retries restart the download. API keys cannot manage downloads; records belong to their creating administrator.

Install the required `speech-asr`, `speech-tts`, and/or `speech-edge` extras together with `uv sync --frozen`. For Docker, set `MODELDock_SPEECH=true` before building. Downloads do not install runtime libraries. Only the Worker mounts the writable model volume. Local inference disables networking and fails explicitly when weights or language resources are missing.

The source project's active TTS provider was Edge, an online Microsoft service without local weights. ZipVoice was an HTTP client to a separate service whose implementation and weights were absent. Three auxiliary Silero VAD files were found and copied with matching checksums; complete ASR/TTS snapshots were absent. The backend prepares those main models on request. Real inference and production deployment require separate validation.

References: [FunASR API](https://github.com/modelscope/FunASR/blob/main/docs/python_api.md), [Kokoro model](https://github.com/hexgrad/kokoro/blob/main/kokoro/model.py), [Kokoro pipeline](https://github.com/hexgrad/kokoro/blob/main/kokoro/pipeline.py).


## CosyVoice 自部署服务 / Self-hosted CosyVoice

`cosyvoice.tts` 对接 [CosyVoice 官方 FastAPI runtime](https://github.com/QwenAudio/CosyVoice/blob/main/runtime/python/fastapi/server.py)。这是远程协议 Adapter；CosyVoice 模型由你在独立环境部署的服务持有，ModelDock 的 API 不加载权重，Worker 只持有 HTTP 客户端。默认 Mock 不变，不自动安装 CosyVoice、下载权重、启动服务或创建模型。第三方服务的 GPU 不计入 ModelDock 本地资源预算。

先按上游 README 在独立环境安装依赖、准备完整本地模型，再启动官方 runtime，`--model_dir` 指向已有本地目录，避免隐式下载：

```bash
# 在 CosyVoice 仓库及其独立 Python 环境运行；不是 ModelDock 的 .venv
python runtime/python/fastapi/server.py --port 50000 --model_dir /your/local/CosyVoice2-0.5B
```

在 ModelDock **模型管理 → 创建模型** 中选择 `cosyvoice.tts`、能力 `tts`、设备 `cpu`、显存预算 `0`。示例采用 zero-shot 克隆，配置：

```json
{
  "base_url": "http://127.0.0.1:50000",
  "mode": "zero_shot",
  "sample_rate": 24000,
  "prompt_text": "参考音频中实际说出的文字",
  "prompt_wav_path": "tts/cosyvoice/reference.wav"
}
```

参考 WAV 放在 **Worker 的** `MODELDock_MODELS_DIR/tts/cosyvoice/reference.wav`，不是上游服务器路径。加载时限制为 25 MiB，检查 PCM WAV；路径只能在模型目录内，符号链接也不能越界。Worker 以 multipart 文件上传给上游；普通业务请求不能指定任意参考路径。Docker 中 `127.0.0.1` 指 Worker 容器自身，请使用 Worker 可达的服务名或已配置的宿主网关；不要假定宿主地址会自动映射。

| mode | 必需配置 | 官方端点 |
|---|---|---|
| `sft` | `voices`：上游 `list_available_spks()` 的真实 speaker ID 列表 | `/inference_sft` |
| `zero_shot` | `prompt_wav_path`、`prompt_text` | `/inference_zero_shot` |
| `cross_lingual` | `prompt_wav_path` | `/inference_cross_lingual` |
| `instruct` | `voices`、`instruct_text` | `/inference_instruct` |
| `instruct2` | `prompt_wav_path`、`instruct_text` | `/inference_instruct2` |

每个模型配置固定一种模式，不接受与模式无关的音色、转写或指令字段。模式须与上游模型能力匹配；并非所有版本均支持 SFT 或指令模式。例如预设音色配置可以是 `{"base_url":"http://127.0.0.1:50000","mode":"sft","sample_rate":22050,"voices":["中文女"]}`，仅在该音色确实存在的模型上使用。

官方服务返回单声道原始 PCM16，不携带采样率；必须将 `sample_rate` 设为上游 `cosyvoice.sample_rate`（支持 22050/24000，默认 24000），否则播放速度和音调会错误。Adapter 合并全部响应片段并封装 WAV，通过统一文件存储和所有权检查返回。当前只支持 WAV、speed=1、volume=1、pitch=0 和最长 4096 字符；不支持的参数明确拒绝。`alloy` 表示第一个配置 speaker，参考模式只接受 `alloy`。在线测试自动显示对应音色及 WAV 格式。

可配置 `connect_timeout`、`read_timeout`、`max_output_mb`；上游位于鉴权代理后时可用 `api_key_env` 引用 Worker 环境中的 Bearer 密钥。官方服务自身没有该鉴权逻辑，不应直接暴露公网。加载/health 只表示本地客户端和参考文件就绪，不探测模型能力。取消或任务超时会关闭当前 HTTP 响应，保留其他请求；官方服务没有取消端点，不能保证终止上游已开始的 GPU 计算。卸载只释放客户端和参考音频，不卸载独立服务的模型。

English: `cosyvoice.tts` calls a separately deployed official CosyVoice FastAPI runtime. No weights, dependencies or services are automatically installed. Configure `base_url`, one of the five modes above, and the matching required fields. Reference WAV paths are relative to the Worker's `MODELDock_MODELS_DIR` and are uploaded as multipart files (25 MiB maximum); they are not paths on the upstream machine. Speaker IDs must exist on that model. Capabilities differ by model version.

The official response is raw mono PCM16. Set `sample_rate` to the upstream model's actual rate (22050 or 24000); it cannot be inferred from the response. ModelDock produces WAV artifacts through the existing owned-file service. Requests support up to 4096 characters, WAV only, speed/volume 1 and pitch 0. `alloy` selects the first configured speaker or the configured reference. Timeouts and output limits are configurable; optional `api_key_env` supplies a Bearer token for an authenticated reverse proxy. Loading reports client readiness, not upstream model health. Cancellation closes only the current HTTP response; upstream GPU work may continue because the official runtime has no cancellation endpoint. Unloading does not unload the independent service's model. Use a reachable service hostname from Docker. Real model inference and deployment require separate validation.
