"""Offline browser fixtures for downloads and speech. Never imported by production."""

import asyncio
import hashlib

import httpx
from modeldock.adapters import REGISTRY
from modeldock.adapters.base import BaseAdapter, InferenceResult
from modeldock.adapters.cosyvoice import CosyVoiceAdapter
from modeldock.adapters.mock import MockTTSAdapter
from modeldock.adapters.speech import KokoroAdapter, PronunciadaAdapter, SenseVoiceAdapter
from modeldock.schemas import PronunciationOutput
from modeldock.services.model_downloads import CATALOG, DownloadManager


def install() -> None:
    class SlowBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            await asyncio.sleep(20)
            yield b"cancel fixture"

    def respond(request):
        preset = next(p for p in CATALOG.values() if p.repo in request.url.path)
        names = {name for entry in CATALOG.values() if entry.repo == preset.repo for name in entry.files}
        files = {name: ("browser fixture:" + name).encode() for name in sorted(names)}
        if "/api/models/" in request.url.path:
            return httpx.Response(
                200,
                json={
                    "sha": "b" * 40,
                    "siblings": [
                        {
                            "rfilename": name,
                            "size": len(content),
                            "blobId": hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest(),
                        }
                        for name, content in files.items()
                    ],
                },
            )
        if preset.adapter == "local.paraformer.asr":
            return httpx.Response(200, stream=SlowBody())
        name = request.url.path.split("/resolve/" + "b" * 40 + "/", 1)[1]
        return httpx.Response(200, content=files[name])

    DownloadManager.client = lambda _: httpx.AsyncClient(transport=httpx.MockTransport(respond))

    class BrowserKokoro(BaseAdapter):
        capability = "tts"
        config_model = KokoroAdapter.config_model
        local_speech = True
        validate_payload = KokoroAdapter.validate_payload

        async def infer(self, payload):
            result = await MockTTSAdapter({"delay_ms": 0}).infer(payload)
            result.data = {"mock": False, "fixture": True}
            return result

    class BrowserASR(BaseAdapter):
        capability = "asr"
        config_model = SenseVoiceAdapter.config_model
        local_speech = True

        async def infer(self, payload):
            return InferenceResult({"text": "Browser speech fixture transcript", "mock": False})

    class BrowserCosyVoice(CosyVoiceAdapter):
        async def load(self):
            await super().load()
            await self.client.aclose()
            self.client = httpx.AsyncClient(
                transport=httpx.MockTransport(lambda _: httpx.Response(200, content=b"\x00\x00" * 2400))
            )

    class BrowserPronunciada(BaseAdapter):
        capability = "pronunciation"
        config_model = PronunciadaAdapter.config_model
        local_speech = True
        supports_cuda = False

        async def infer(self, payload):
            text = payload["reference_text"]
            result = PronunciationOutput.model_validate(
                {
                    "reference_text": text,
                    "score": 0.75,
                    "retry_recommended": False,
                    "audio_issues": [],
                    "words": [
                        {
                            "text": text,
                            "score": 0.75,
                            "sounds_score": 0.9,
                            "omitted": False,
                            "syllables": [
                                {"text": text, "expected_tone": 1, "heard_tone": 3, "tone_score": 0.25}
                            ],
                        }
                    ],
                }
            )
            return InferenceResult(result.model_dump())

    REGISTRY["cosyvoice.tts"] = BrowserCosyVoice
    REGISTRY["local.kokoro.tts"] = BrowserKokoro
    REGISTRY["local.sensevoice.asr"] = BrowserASR
    REGISTRY["local.pronunciada.pronunciation"] = BrowserPronunciada
