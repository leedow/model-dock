"""A Worker-owned llama-server connected over a private local socket."""

import asyncio
import contextlib
import os
import sys
import tempfile
from collections.abc import AsyncGenerator, AsyncIterator
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator

from modeldock.adapters.base import BaseAdapter, InferenceResult, StreamEvent
from modeldock.adapters.remote import OpenAIChatAdapter
from modeldock.config import Settings
from modeldock.errors import DockError
from modeldock.infrastructure import engine_process

LLAMA_CHAT_ADAPTER = "local.llama_cpp.chat"
CONTEXT_TOKENS = 4096
CONTEXT_ERROR = "context_length_exceeded"


class LlamaChatConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model_path: str = Field(min_length=1, max_length=240)
    checkpoint: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,200}\.gguf$")

    @field_validator("model_path")
    @classmethod
    def relative_directory(cls, value: str) -> str:
        if "\\" in value or "\0" in value or any(part in {"", ".", ".."} for part in value.split("/")):
            raise ValueError("Use a relative model directory under MODELDock_MODELS_DIR")
        return value


class _LlamaChatClient(OpenAIChatAdapter):
    @staticmethod
    def _context_error(body: object) -> DockError | None:
        if isinstance(body, dict):
            error = body.get("error", body)
            if isinstance(error, dict) and error.get("type") == "exceed_context_size_error":
                return DockError(
                    "Input exceeds the local model's 4096-token context", CONTEXT_ERROR, param="messages"
                )
        return None

    async def _http_chat_error(self, response: httpx.Response) -> DockError:
        if response.status_code == 400:
            await response.aread()
            with contextlib.suppress(ValueError):
                if error := self._context_error(response.json()):
                    return error
        return await super()._http_chat_error(response)

    def _stream_chat_error(self, item: dict[str, Any]) -> DockError | None:
        return self._context_error(item) or super()._stream_chat_error(item)


class LlamaChatAdapter(BaseAdapter):
    capability = "chat"
    operations = ["chat"]
    supports_cuda = True
    config_model = LlamaChatConfig
    config: LlamaChatConfig

    def __init__(self, config: dict[str, Any]):
        super().__init__(config)
        self.device = "cpu"
        self.settings: Settings | None = None
        self.process: asyncio.subprocess.Process | None = None
        self.interrupted = False
        self.socket_dir: tempfile.TemporaryDirectory[str] | None = None
        self.chat = _LlamaChatClient({"base_url": "http://llama.local/v1", "model": "modeldock"})

    def configure_runtime(self, settings: Settings, device: str) -> None:
        self.settings, self.device = settings, device

    def validate_payload(self, payload: dict[str, Any]) -> None:
        for key in ("max_tokens", "max_completion_tokens"):
            limit = payload.get(key)
            if limit is not None and limit >= CONTEXT_TOKENS:
                raise DockError(
                    "Output limit must leave room in the 4096-token context",
                    CONTEXT_ERROR,
                    param=key,
                )

    def weight_file(self, settings: Settings) -> Path:
        root = settings.models_dir.resolve()
        path = (root / self.config.model_path / self.config.checkpoint).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise DockError("Local GGUF weights are missing", "model_files_missing", 503)
        try:
            with path.open("rb") as weights:
                if weights.read(4) == b"GGUF":
                    return path
        except OSError:
            raise DockError("Local GGUF weights cannot be read", "model_files_missing", 503) from None
        raise DockError("Local checkpoint is not a GGUF file", "llama_weights_invalid", 503)

    async def load(self) -> None:
        if await self.health():
            return
        self.interrupted = False
        assert self.settings is not None
        binary = self.settings.llama_server_path
        if binary is None or not binary.is_file() or not os.access(binary, os.X_OK):
            raise DockError("Configure a llama-server executable for the Worker", "llama_engine_missing", 503)
        weights = await asyncio.to_thread(self.weight_file, self.settings)
        try:
            self.socket_dir = tempfile.TemporaryDirectory(prefix="md-llama-", dir="/tmp")
            socket = str(Path(self.socket_dir.name) / "engine.sock")
            gpu = self.device.startswith("cuda:")
            device = "CUDA" + self.device.split(":", 1)[1] if gpu else "none"
            env = {
                key: os.environ[key]
                for key in ("PATH", "LD_LIBRARY_PATH", "CUDA_VISIBLE_DEVICES", "CUDA_DEVICE_ORDER")
                if key in os.environ
            }
            start = asyncio.create_task(
                asyncio.create_subprocess_exec(
                    sys.executable,
                    str(engine_process.__file__),
                    str(os.getpid()),
                    str(binary.resolve()),
                    "--model",
                    str(weights),
                    "--alias",
                    "modeldock",
                    "--host",
                    socket,
                    "--no-webui",
                    "--ctx-size",
                    str(CONTEXT_TOKENS),
                    "--parallel",
                    "1",
                    "--fit",
                    "off",
                    "--device",
                    device,
                    "--n-gpu-layers",
                    "all" if gpu else "0",
                    "--jinja",
                    "--chat-template-kwargs",
                    '{"enable_thinking":false}',
                    "--reasoning-format",
                    "deepseek",
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                    env=env,
                )
            )
            try:
                self.process = await asyncio.shield(start)
            except asyncio.CancelledError:
                with contextlib.suppress(OSError):
                    self.process = await start
                raise
            self.chat.client = httpx.AsyncClient(
                transport=httpx.AsyncHTTPTransport(uds=socket),
                trust_env=False,
                timeout=httpx.Timeout(None, connect=2),
            )
            while self.process.returncode is None:
                try:
                    response = await self.chat.client.get("http://llama.local/health", timeout=1)
                    if response.is_success:
                        self.loaded = True
                        return
                except httpx.TransportError:
                    pass
                await asyncio.sleep(0.1)
            raise DockError("Local text engine could not load the model", "llama_engine_load_failed", 503)
        except OSError:
            await self.unload()
            raise DockError("Local text engine could not start", "llama_engine_load_failed", 503) from None
        except BaseException:
            await self.unload()
            raise

    async def unload(self) -> None:
        process, self.process = self.process, None
        self.loaded = False
        try:
            if process is not None:
                if process.returncode is None:
                    with contextlib.suppress(ProcessLookupError):
                        process.kill()
                await process.wait()
        finally:
            try:
                await self.chat.unload()
            finally:
                if self.socket_dir is not None:
                    self.socket_dir.cleanup()
                    self.socket_dir = None

    async def health(self) -> bool:
        return bool(self.loaded and self.process and self.process.returncode is None)

    @contextlib.asynccontextmanager
    async def request(self, payload: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
        if not await self.health():
            raise DockError("Local text engine stopped", "llama_engine_unavailable", 503)
        self.validate_payload(payload)
        body = {
            **payload,
            "messages": [
                {**message, "role": "system"} if message["role"] == "developer" else message
                for message in payload["messages"]
            ],
        }
        if body.get("max_tokens") is None and body.get("max_completion_tokens") is None:
            body["max_tokens"] = 512
        try:
            yield body
        except DockError as exc:
            if exc.error["code"] == CONTEXT_ERROR:
                raise
            await self.unload()
            raise DockError("Local text generation failed", "llama_inference_failed", 502) from None
        except (asyncio.CancelledError, GeneratorExit):
            self.interrupted = True
            await self.unload()
            raise

    async def infer(self, payload: dict[str, Any]) -> InferenceResult:
        async with self.request(payload) as body:
            return await self.chat.infer(body)

    async def stream(self, payload: dict[str, Any]) -> AsyncGenerator[str | StreamEvent, None]:
        async with self.request(payload) as body:
            body["stream_options"] = {"include_usage": True}
            async with contextlib.aclosing(self.chat.stream(body)) as events:
                async for event in events:
                    yield event
