"""Public registry descriptions, independent of saved model configurations."""

DESCRIPTIONS: dict[str, tuple[str, str]] = {
    "mock.chat": (
        "模拟文本对话与流式响应，用于接口联调和流程测试，不执行真实模型推理。",
        "Simulates text conversations and streaming responses for integration tests; no real model inference.",
    ),
    "mock.image": (
        "生成示例 PNG 图片，用于验证生图接口与文件流程，不执行真实图像生成。",
        "Produces sample PNG images to test image APIs and file handling; no real image generation.",
    ),
    "mock.tts": (
        "输出 WAV 提示音，用于验证语音接口与播放流程，不合成真实人声。",
        "Produces WAV tones to test speech APIs and playback; does not synthesize real voices.",
    ),
    "mock.asr": (
        "接受 PCM WAV 并返回固定示例转写，用于流程测试，不执行真实语音识别。",
        "Accepts PCM WAV and returns a fixed sample transcript for testing; no real speech recognition.",
    ),
    "local.sensevoice.asr": (
        "对接本地 SenseVoice 引擎进行多语言语音转写，需要安装语音依赖并配置模型权重。",
        "Connects a local SenseVoice engine for multilingual transcription; requires speech dependencies and model weights.",
    ),
    "local.paraformer.asr": (
        "对接本地 Paraformer 引擎进行中文语音转写，需要安装语音依赖并配置模型权重。",
        "Connects a local Paraformer engine for Chinese transcription; requires speech dependencies and model weights.",
    ),
    "local.faster_whisper.asr": (
        "使用本地 Faster-Whisper 引擎进行多语言语音转写，需要安装语音依赖并配置模型权重。",
        "Uses a local Faster-Whisper engine for multilingual transcription; requires speech dependencies and model weights.",
    ),
    "local.pronunciada.pronunciation": (
        "用本地 Pronunciada 评估普通话或英语朗读，提供发音分数、中文声调或英文音素和重音，需预先准备依赖及权重。",
        "Local Pronunciada scores Mandarin and English readings, including Mandarin tones or English phones and word stress. Requires preinstalled dependencies and weights.",
    ),
    "local.kokoro.tts": (
        "对接本地 Kokoro 引擎进行语音合成，可配置音色与语速，需要模型权重及语音依赖。",
        "Connects a local Kokoro speech engine with configurable voices and speed; requires model weights and speech dependencies.",
    ),
    "local.llama_cpp.chat": (
        "由 Worker 启停本地 llama.cpp 引擎，使用 GGUF 权重提供纯文本对话和流式输出。",
        "Runs a Worker-managed llama.cpp engine with local GGUF weights for text chat and streaming.",
    ),
    "openai_compatible.chat": (
        "对接 OpenAI 兼容文本服务，支持普通与流式对话，可通过厂商连接复用凭据；具体能力取决于上游模型。",
        "Connects OpenAI-compatible text services for regular and streaming chat, with reusable provider credentials; capabilities depend on the upstream model.",
    ),
    "anthropic.chat": (
        "通过 Anthropic Messages 协议对接文本服务，支持普通与流式对话，需要配置厂商连接或凭据引用。",
        "Connects text services through the Anthropic Messages protocol for regular and streaming chat; requires a provider connection or credential reference.",
    ),
    "edge.tts": (
        "调用 Edge 在线语音服务将文字转换为语音，需要可用网络，音色取决于服务支持。",
        "Converts text to speech through the online Edge service; requires network access, with voices determined by the service.",
    ),
    "zipvoice.tts": (
        "通过 HTTP 对接 ZipVoice 语音合成服务，需要自行部署或配置上游服务与参考音频。",
        "Connects a ZipVoice speech service over HTTP; requires an upstream service and reference audio configuration.",
    ),
    "cosyvoice.tts": (
        "通过 HTTP 对接自部署 CosyVoice 服务，支持的预设音色与声音克隆模式取决于上游配置。",
        "Connects a self-hosted CosyVoice service over HTTP; preset voices and voice-cloning modes depend on upstream configuration.",
    ),
    "volcengine.tts": (
        "对接火山引擎语音合成服务，需要配置服务地址、凭据、资源标识与可用音色。",
        "Connects Volcengine speech synthesis; requires a service endpoint, credentials, resource ID and supported voices.",
    ),
    "runninghub.image": (
        "对接 RunningHub 图像服务，可按配置执行图像生成或编辑，需要配置对应操作端点与凭据。",
        "Connects RunningHub image services for configured generation or editing operations; requires operation endpoints and credentials.",
    ),
    "runninghub.video": (
        "对接 RunningHub 视频服务，提交并轮询视频任务，可用操作取决于配置的模型端点。",
        "Submits and polls video tasks through RunningHub; available operations depend on configured model endpoints.",
    ),
    "runninghub.workflow.video": (
        "对接 RunningHub 视频工作流，需要配置工作流标识和输入节点映射，支持范围取决于工作流。",
        "Runs RunningHub video workflows; requires a workflow ID and input-node mappings, with capabilities defined by the workflow.",
    ),
    "comfyui.image": (
        "对接 ComfyUI 图像工作流，需要配置服务地址、工作流与节点映射，并在上游安装所需节点和权重。",
        "Runs ComfyUI image workflows; requires a service endpoint, workflow, node mappings and upstream nodes and weights.",
    ),
    "comfyui.video": (
        "对接 ComfyUI 视频工作流，可用视频操作取决于工作流、节点与上游权重配置。",
        "Runs ComfyUI video workflows; available video operations depend on workflow, node and upstream weight configuration.",
    ),
    "whisperx.subtitle": (
        "通过 HTTP 对接 WhisperX 服务进行音频转写与字幕生成，需要自行部署上游服务。",
        "Connects a WhisperX service over HTTP for transcription and subtitle generation; requires an upstream deployment.",
    ),
    "template.local": (
        "本地引擎适配器开发骨架，尚未实现推理；仅供扩展参考，只能保存为停用草稿。",
        "Development scaffold for a local engine adapter; inference is unimplemented and configurations must remain disabled drafts.",
    ),
    "template.remote": (
        "远程服务适配器开发骨架，尚未实现推理；仅供扩展参考，只能保存为停用草稿。",
        "Development scaffold for a remote service adapter; inference is unimplemented and configurations must remain disabled drafts.",
    ),
}


def adapter_descriptions(name: str) -> dict[str, str]:
    zh, en = DESCRIPTIONS.get(
        name,
        (
            "自定义适配器，具体能力与使用条件请参考其配置和部署说明。",
            "Custom adapter; consult its configuration and deployment documentation for capabilities and requirements.",
        ),
    )
    return {"description": zh, "description_en": en}
