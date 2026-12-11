"""Add editable descriptions and describe existing model configurations.

Revision ID: c82d6f1a904e
Revises: b7d3a582910e
"""

import sqlalchemy as sa
from alembic import op

revision = "c82d6f1a904e"
down_revision = "b7d3a582910e"
branch_labels = None
depends_on = None

# Frozen migration data: independent of future changes to runtime defaults.
DESCRIPTIONS = {
    "mock.chat": "文本对话模拟模型，返回确定性示例回复，用于验证聊天接口与流式交互。",
    "mock.image": "图像生成模拟模型，输出示例 PNG 图片，用于验证生图接口与文件流程。",
    "mock.tts": "语音合成模拟模型，输出 WAV 提示音，不代表真实语音合成。",
    "mock.asr": "语音识别模拟模型，接受 PCM WAV 并返回固定示例转写，不执行真实识别。",
    "local.sensevoice.asr": "本地 SenseVoice 语音识别模型，支持多语言音频转写，需部署对应权重与语音依赖。",
    "local.paraformer.asr": "本地 Paraformer 中文语音识别模型，用于音频转写，需部署对应权重与语音依赖。",
    "local.faster_whisper.asr": "基于 Faster-Whisper 的本地多语言语音识别模型，需部署对应权重与语音依赖。",
    "local.kokoro.tts": "本地 Kokoro 语音合成模型，支持配置音色与语速，需部署对应权重与语音依赖。",
    "openai_compatible.chat": "通过 OpenAI 兼容服务进行文本对话，支持普通与流式响应，能力取决于上游模型。",
    "anthropic.chat": "通过 Anthropic Messages 协议进行文本对话，支持普通与流式响应，需配置厂商连接。",
    "edge.tts": "通过 Edge 在线语音服务将文字转换为语音，需可用网络，音色取决于服务支持。",
    "zipvoice.tts": "连接 ZipVoice 语音服务进行语音合成，需自行配置上游服务与参考音频。",
    "cosyvoice.tts": "连接自部署 CosyVoice 服务进行语音合成，支持的音色与克隆模式取决于上游配置。",
    "volcengine.tts": "通过火山引擎语音服务合成音频，需配置服务凭据与可用音色。",
    "runninghub.image": "通过 RunningHub 服务生成或编辑图像，可用操作取决于模型端点配置。",
    "runninghub.video": "通过 RunningHub 服务执行视频生成任务，可用操作取决于模型端点配置。",
    "runninghub.workflow.video": "通过 RunningHub 工作流执行视频任务，需配置工作流与输入节点映射。",
    "comfyui.image": "连接 ComfyUI 服务运行图像工作流，生成能力取决于部署的工作流与节点。",
    "comfyui.video": "连接 ComfyUI 服务运行视频工作流，生成能力取决于部署的工作流与节点。",
    "whisperx.subtitle": "连接 WhisperX 服务进行音频转写与字幕生成，需自行部署上游服务。",
    "template.local": "本地模型适配器开发模板，尚未实现推理，只能保存为停用配置。",
    "template.remote": "远程模型适配器开发模板，尚未实现推理，只能保存为停用配置。",
}


def upgrade() -> None:
    op.add_column("models", sa.Column("description", sa.String(1000), nullable=False, server_default=""))
    models = sa.table("models", sa.column("adapter", sa.String), sa.column("description", sa.String))
    op.execute(
        models.update().values(description="自定义模型配置，具体能力与使用条件请参考适配器和部署配置。")
    )
    for adapter, description in DESCRIPTIONS.items():
        op.execute(models.update().where(models.c.adapter == adapter).values(description=description))


def downgrade() -> None:
    with op.batch_alter_table("models") as batch:
        batch.drop_column("description")
