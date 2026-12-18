import re
from typing import Annotated, Any, Literal
from unicodedata import name as unicode_name

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from modeldock.adapters.llama_chat import LLAMA_CHAT_ADAPTER

Capability = Literal["chat", "image", "tts", "asr", "pronunciation", "video", "subtitle"]


PronunciationLanguage = Literal["zh", "en"]
ReferenceText = Annotated[
    str,
    Field(
        min_length=1,
        max_length=200,
        description="zh: 1–32 Han characters. en: 1–200 characters including at least one English letter.",
    ),
]


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LoginInput(StrictInput):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)


class PasswordInput(StrictInput):
    current_password: str
    new_password: str = Field(min_length=12, max_length=256)


class UserCreate(StrictInput):
    username: str = Field(min_length=2, max_length=80, pattern=r"^[\w.@-]+$")
    password: str = Field(min_length=12, max_length=256)
    role: Literal["admin", "user"] = "user"
    model_ids: list[str] = Field(default_factory=list)


class UserUpdate(StrictInput):
    enabled: bool | None = None
    password: str | None = Field(default=None, min_length=12, max_length=256)
    model_ids: list[str] | None = None


class ModelInput(StrictInput):
    description: str = Field(default="", max_length=1000)
    name: str = Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._/-]*$")
    capability: Capability
    adapter: str
    enabled: bool = False
    config: dict[str, Any] = Field(default_factory=dict)
    provider_connection_id: str | None = None
    device: str = Field(default="virtual:0", pattern=r"^(cpu|virtual:0|cuda:(0|[1-9][0-9]{0,2}))$")
    memory_mb: int = Field(default=1024, ge=0, le=1048576)
    concurrency: int = Field(default=1, ge=1, le=32)
    timeout_seconds: int = Field(default=120, ge=1, le=3600)
    load_policy: Literal["on_demand", "preload", "resident"] = "on_demand"
    idle_seconds: int = Field(default=600, ge=1, le=86400)

    @model_validator(mode="after")
    def local_device(self) -> "ModelInput":
        if self.adapter == "local.pronunciada.pronunciation" and self.device != "cpu":
            raise ValueError("Pronunciada requires the cpu device")
        local_cuda = {
            LLAMA_CHAT_ADAPTER,
            "local.sensevoice.asr",
            "local.paraformer.asr",
            "local.faster_whisper.asr",
            "local.kokoro.tts",
        }
        if self.adapter in local_cuda and self.device == "virtual:0":
            raise ValueError("Local adapters require cpu or cuda:N")
        if self.adapter == LLAMA_CHAT_ADAPTER and self.concurrency != 1:
            raise ValueError("Local text models require concurrency 1")
        if self.device.startswith("cuda:"):
            if self.adapter not in local_cuda:
                raise ValueError("This adapter does not support CUDA")
            if self.memory_mb == 0:
                raise ValueError("CUDA models require a positive memory_mb budget")
        if (
            self.adapter == "local.faster_whisper.asr"
            and self.device == "cpu"
            and self.config.get("compute_type") in {"float16", "int8_float16"}
        ):
            raise ValueError("float16 compute types require CUDA")
        return self


class KeyInput(StrictInput):
    name: str = Field(min_length=1, max_length=80)
    model_ids: list[str] = Field(min_length=1)
    rpm: int = Field(default=60, ge=1, le=10000)
    expires_at: Annotated[float, Field(allow_inf_nan=False)] | None = None


class KeyUpdate(StrictInput):
    name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    model_ids: Annotated[list[str], Field(min_length=1)] | None = None
    rpm: Annotated[int, Field(ge=1, le=10000)] | None = None
    expires_at: Annotated[float, Field(allow_inf_nan=False)] | None = None

    @model_validator(mode="after")
    def reject_null_fields(self) -> "KeyUpdate":
        if any(getattr(self, field) is None for field in self.model_fields_set - {"expires_at"}):
            raise ValueError("Only expires_at can be null")
        return self


class KeyPublic(BaseModel):
    id: str
    name: str
    prefix: str
    model_ids: list[str]
    rpm: int
    expires_at: float | None
    revoked: bool
    created_at: float


class Message(StrictInput):
    role: Literal["system", "developer", "user", "assistant"]
    content: str = Field(max_length=100000)


class StreamOptions(StrictInput):
    include_usage: bool = False


class ChatInput(StrictInput):
    model: str
    messages: list[Message] = Field(min_length=1, max_length=100)
    stream: bool = False
    temperature: float | None = Field(default=None, ge=0, le=2)
    top_p: float | None = Field(default=None, ge=0, le=1)
    max_tokens: int | None = Field(default=None, ge=1, le=8192)
    max_completion_tokens: int | None = Field(default=None, ge=1, le=8192)
    stop: str | list[str] | None = None
    n: Literal[1] = 1
    stream_options: StreamOptions | None = None

    @model_validator(mode="after")
    def token_limit(self) -> "ChatInput":
        if self.max_tokens is not None and self.max_completion_tokens is not None:
            raise ValueError("Provide only one token limit")
        return self

    @field_validator("stop")
    @classmethod
    def validate_stop(cls, value: str | list[str] | None) -> str | list[str] | None:
        values = [value] if isinstance(value, str) else (value or [])
        if len(values) > 4 or any(not part or len(part) > 128 for part in values):
            raise ValueError("stop accepts up to four non-empty strings of at most 128 characters")
        return value


class ImageInput(StrictInput):
    model: str
    prompt: str = Field(min_length=1, max_length=8000)
    n: int = Field(default=1, ge=1, le=4)
    size: str = Field(default="512x512", pattern=r"^\d{2,5}x\d{2,5}$")
    aspect_ratio: str | None = Field(default=None, max_length=16)
    resolution: str | None = Field(default=None, max_length=32)
    response_format: Literal["url", "b64_json"] = "url"


class SpeechInput(StrictInput):
    model: str
    input: str = Field(min_length=1, max_length=100000)
    voice: str = Field(default="alloy", min_length=1, max_length=128)
    response_format: Literal["wav", "mp3"] = "wav"
    volume: float = Field(default=1, ge=0.5, le=2)
    pitch: float = Field(default=0, ge=-12, le=12)
    speed: float = Field(default=1, ge=0.25, le=4)


class ASRParams(StrictInput):
    file_id: str
    language: str | None = Field(default=None, max_length=20)
    response_format: Literal["json", "text"] = "json"


class PronunciationReference(StrictInput):
    language: PronunciationLanguage = "zh"
    reference_text: ReferenceText

    @field_validator("reference_text")
    @classmethod
    def validate_reference(cls, value: str, info: ValidationInfo) -> str:
        if info.data.get("language") == "en":
            if not re.search(r"[A-Za-z]", value) or not re.fullmatch(
                r"""[A-Za-z0-9 .,!?'"’‘“”:;()–—-]+""", value
            ):
                raise ValueError("Enter English text with letters, numbers, spaces and common punctuation")
        elif len(value) > 32 or any(
            character != "〇"
            and not unicode_name(character, "").startswith(
                ("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-")
            )
            for character in value
        ):
            raise ValueError("Enter 1–32 Han characters")
        return value


class PronunciationParams(PronunciationReference):
    file_id: str = Field(min_length=1, max_length=64)


class ImageTaskParams(ImageInput):
    operation: Literal["generate", "edit"] = "generate"
    image_file_id: str | None = None


class VideoParams(StrictInput):
    operation: Literal["image_to_video", "start_end", "lip_sync", "upscale"] = "image_to_video"
    prompt: str = Field(default="", max_length=8000)
    image_file_id: str | None = None
    end_image_file_id: str | None = None
    audio_file_id: str | None = None
    video_file_id: str | None = None
    aspect_ratio: str | None = Field(default=None, max_length=16)
    resolution: str | None = Field(default=None, max_length=32)
    duration: float | None = Field(default=None, gt=0, le=120)
    scale: float = Field(default=2, ge=1, le=8)
    audio_start: float = Field(default=0, ge=0)
    audio_end: float | None = Field(default=None, gt=0)


class SubtitleParams(StrictInput):
    file_id: str
    text: str | None = Field(default=None, min_length=1, max_length=100000)
    text_file_id: str | None = None


class TaskInput(StrictInput):
    model: str
    capability: Literal["image", "tts", "asr", "pronunciation", "video", "subtitle"]
    parameters: dict[str, Any] = Field(default_factory=dict)


# Response schemas also define the public OpenAPI contract. Keep credentials out of these types.
class ErrorDetail(BaseModel):
    message: str
    type: str
    param: str | None = None
    code: str


class ErrorResponse(BaseModel):
    error: ErrorDetail


class ModelDescription(BaseModel):
    id: str
    object: Literal["model"] = "model"
    created: int
    owned_by: str = "modeldock"
    capability: Capability
    operations: list[str] = Field(default_factory=list)


class ModelList(BaseModel):
    object: Literal["list"] = "list"
    data: list[ModelDescription]


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ChatChoice(BaseModel):
    index: int
    message: Message
    finish_reason: str
    logprobs: Any = None


class ChatCompletion(BaseModel):
    id: str
    object: Literal["chat.completion"]
    created: int
    model: str
    choices: list[ChatChoice]
    usage: Usage


class FileOutput(BaseModel):
    id: str
    filename: str
    media_type: str
    size: int
    created_at: float
    expires_at: float
    task_id: str | None
    url: str


class FileList(BaseModel):
    data: list[FileOutput]
    total: int


PronunciationScore = Annotated[float, Field(ge=0, le=1)]
MandarinTone = Annotated[int, Field(ge=1, le=5)]


class PronunciationSyllable(BaseModel):
    text: str
    expected_tone: MandarinTone | None
    heard_tone: MandarinTone | None
    tone_score: PronunciationScore | None


class PronunciationPhone(BaseModel):
    ipa: str
    score: PronunciationScore
    heard: str | None


class PronunciationWord(BaseModel):
    text: str
    score: PronunciationScore
    sounds_score: PronunciationScore | None
    omitted: bool
    syllables: list[PronunciationSyllable]
    phones: list[PronunciationPhone] = Field(default_factory=list, exclude_if=lambda value: not value)
    stress_score: PronunciationScore | None = Field(default=None, exclude_if=lambda value: value is None)


class PronunciationOutput(PronunciationReference):
    engine: Literal["pronunciada"] = "pronunciada"
    mock: Literal[False] = False
    score: PronunciationScore | None
    fluency: PronunciationScore | None = Field(default=None, exclude_if=lambda value: value is None)
    completeness: PronunciationScore | None = Field(default=None, exclude_if=lambda value: value is None)
    retry_recommended: bool
    audio_issues: list[str]
    words: list[PronunciationWord]


class TaskOutput(BaseModel):
    id: str
    model: str
    capability: Capability
    status: Literal["queued", "running", "succeeded", "failed", "cancelled"]
    progress: int
    result: PronunciationOutput | dict[str, Any] | None
    error: ErrorDetail | None
    cancel_requested: bool
    created_at: float
    started_at: float | None
    finished_at: float | None
    expires_at: float
    request_id: str
    execution_metadata: dict[str, Any] = Field(default_factory=dict)


class TaskList(BaseModel):
    data: list[TaskOutput]
    total: int


class GeneratedImage(BaseModel):
    file_id: str
    url: str | None = None
    b64_json: str | None = None


class ImageOutput(BaseModel):
    created: int
    data: list[GeneratedImage]
    mock: bool


class TranscriptionOutput(BaseModel):
    text: str
    mock: bool


class ProviderPresetOutput(BaseModel):
    id: str
    name: str
    base_url: str
    docs_url: str
    adapter: str


class ProviderPresetList(BaseModel):
    data: list[ProviderPresetOutput]


class ConnectedModelOutput(BaseModel):
    id: str
    name: str
    state: str


class ProviderConnectionOutput(BaseModel):
    id: str
    name: str
    provider: str
    base_url: str
    connect_timeout: float
    read_timeout: float
    has_api_key: bool
    created_at: float
    updated_at: float
    models: list[ConnectedModelOutput]


class ProviderConnectionList(BaseModel):
    data: list[ProviderConnectionOutput]
