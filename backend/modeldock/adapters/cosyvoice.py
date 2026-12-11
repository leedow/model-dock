"""Client for the separately deployed official CosyVoice FastAPI runtime."""

import asyncio
import io
import os
import wave
from typing import Any, Literal, Self

import httpx
from pydantic import Field, field_validator, model_validator

from modeldock.adapters.base import Artifact, BaseAdapter, InferenceResult
from modeldock.adapters.remote import RemoteConfig
from modeldock.adapters.speech import relative_path
from modeldock.config import get_settings
from modeldock.errors import DockError
from modeldock.services.files import validate_audio


class CosyVoiceConfig(RemoteConfig):
    mode: Literal["sft", "zero_shot", "cross_lingual", "instruct", "instruct2"] = "zero_shot"
    sample_rate: Literal[22050, 24000] = 24000
    voices: list[str] = Field(default_factory=list, max_length=100)
    prompt_wav_path: str | None = None
    prompt_text: str | None = Field(default=None, min_length=1, max_length=4096)
    instruct_text: str | None = Field(default=None, min_length=1, max_length=4096)

    @field_validator("prompt_wav_path")
    @classmethod
    def reference_path(cls, value: str | None) -> str | None:
        return relative_path(value) if value is not None else None

    @field_validator("voices")
    @classmethod
    def voice_names(cls, values: list[str]) -> list[str]:
        if any(not value.strip() or len(value) > 128 or value == "alloy" for value in values):
            raise ValueError("Use upstream speaker IDs; alloy is reserved for the default voice")
        if len(values) != len(set(values)):
            raise ValueError("Speaker IDs must be unique")
        return values

    @model_validator(mode="after")
    def mode_fields(self) -> Self:
        reference = self.mode in {"zero_shot", "cross_lingual", "instruct2"}
        instruction = self.mode in {"instruct", "instruct2"}
        if reference != (self.prompt_wav_path is not None):
            raise ValueError("Reference modes require prompt_wav_path; speaker modes must omit it")
        if reference and self.voices or not reference and not self.voices:
            raise ValueError("Only speaker modes require voices")
        if (self.mode == "zero_shot") != (self.prompt_text is not None):
            raise ValueError("Only zero_shot requires prompt_text")
        if instruction != (self.instruct_text is not None):
            raise ValueError("Only instruction modes require instruct_text")
        return self


class CosyVoiceAdapter(BaseAdapter):
    capability = "tts"
    config_model = CosyVoiceConfig
    config: CosyVoiceConfig
    remote = True

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self.client: httpx.AsyncClient | None = None
        self.reference: bytes | None = None
        self.lifecycle_lock = asyncio.Lock()

    async def load(self) -> None:
        async with self.lifecycle_lock:
            await self._load()

    async def _load(self) -> None:
        if self.loaded:
            return
        try:
            if self.config.api_key_env and not os.environ.get(self.config.api_key_env):
                raise DockError("CosyVoice credentials missing", "provider_credentials_missing", 503)
            if self.config.prompt_wav_path:
                root = get_settings().models_dir.resolve()
                path = (root / self.config.prompt_wav_path).resolve()
                if not path.is_relative_to(root):
                    raise DockError("CosyVoice reference unavailable", "model_files_missing", 503)

                def read_reference() -> bytes:
                    with path.open("rb") as source:
                        return source.read(25 * 1024 * 1024 + 1)

                self.reference = await asyncio.to_thread(read_reference)
                if len(self.reference) > 25 * 1024 * 1024:
                    raise DockError("CosyVoice reference exceeds limit", "invalid_audio")
                validate_audio(self.reference)
            self.client = httpx.AsyncClient(
                timeout=httpx.Timeout(self.config.read_timeout, connect=self.config.connect_timeout),
                follow_redirects=False,
            )
            self.loaded = True
        except OSError:
            await self._unload()
            raise DockError("CosyVoice reference unavailable", "model_files_missing", 503) from None
        except BaseException:
            await self._unload()
            raise

    async def unload(self) -> None:
        async with self.lifecycle_lock:
            await self._unload()

    async def _unload(self) -> None:
        client, self.client = self.client, None
        self.loaded = False
        self.reference = None
        if client:
            await client.aclose()

    async def health(self) -> bool:
        # Client readiness only; the official runtime has no health endpoint.
        return bool(self.loaded and self.client and not self.client.is_closed)

    def validate_payload(self, payload: dict[str, Any]) -> None:
        if (
            payload.get("voice", "alloy") not in ["alloy", *self.config.voices]
            or payload.get("response_format", "wav") != "wav"
            or any(
                payload.get(key, default) != default
                for key, default in (("speed", 1), ("volume", 1), ("pitch", 0))
            )
            or not 1 <= len(payload["input"]) <= 4096
        ):
            raise DockError("Unsupported CosyVoice speech parameters", "unsupported_parameter")

    async def infer(self, payload: dict[str, Any]) -> InferenceResult:
        self.validate_payload(payload)
        if not await self.health():
            raise DockError("CosyVoice client is not loaded", "model_not_loaded", 503)
        assert self.client
        fields = {"tts_text": payload["input"]}
        if self.config.voices:
            voice = payload.get("voice", "alloy")
            fields["spk_id"] = self.config.voices[0] if voice == "alloy" else voice
        if self.config.prompt_text is not None:
            fields["prompt_text"] = self.config.prompt_text
        if self.config.instruct_text is not None:
            fields["instruct_text"] = self.config.instruct_text
        files = {"prompt_wav": ("reference.wav", self.reference, "audio/wav")} if self.reference else None
        headers = {}
        if self.config.api_key_env:
            key = os.environ.get(self.config.api_key_env)
            if not key:
                raise DockError("CosyVoice credentials missing", "provider_credentials_missing", 503)
            headers["Authorization"] = f"Bearer {key}"
        try:
            async with self.client.stream(
                "POST",
                f"{self.config.base_url}/inference_{self.config.mode}",
                data=fields,
                files=files,
                headers=headers,
            ) as response:
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").lower()
                if any(kind in content_type for kind in ("json", "text/", "audio/wav", "audio/mpeg")):
                    raise DockError("CosyVoice must return raw PCM16 audio", "invalid_output", 502)
                pcm = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(pcm) + len(chunk) + 44 > self.config.max_output_mb * 1024 * 1024:
                        raise DockError("CosyVoice output exceeds limit", "invalid_output", 502)
                    pcm.extend(chunk)
            if not pcm or len(pcm) % 2:
                raise DockError("CosyVoice returned invalid PCM16 audio", "invalid_output", 502)
            output = io.BytesIO()
            with wave.open(output, "wb") as audio:
                audio.setnchannels(1)
                audio.setsampwidth(2)
                audio.setframerate(self.config.sample_rate)
                audio.writeframes(pcm)
            return InferenceResult(
                {"mock": False}, [Artifact("cosyvoice.wav", "audio/wav", output.getvalue())]
            )
        except httpx.TimeoutException:
            raise DockError("CosyVoice request timed out", "upstream_timeout", 504) from None
        except httpx.HTTPError:
            raise DockError("CosyVoice request failed", "upstream_error", 502) from None

    # Worker cancels the inference coroutine, closing that response without closing
    # the shared client. The official runtime exposes no server-side cancel API.
