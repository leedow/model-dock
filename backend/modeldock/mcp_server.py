"""Optional stdio MCP bridge to the authenticated ModelDock business API."""

import os
import re
from typing import Any
from uuid import UUID

import httpx
from pydantic import ValidationError

from modeldock.schemas import ModelList, PronunciationLanguage, PronunciationParams, ReferenceText, TaskOutput


def create_server(base_url: str, api_key: str) -> Any:
    from mcp.server.fastmcp import FastMCP
    from mcp.server.fastmcp.exceptions import ToolError

    server = FastMCP("ModelDock")

    async def request(method: str, path: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        async with httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=30,
            follow_redirects=False,
        ) as client:
            try:
                response = await client.request(method, path, json=payload)
            except httpx.RequestError:
                raise ToolError("Could not reach the ModelDock API") from None
        try:
            data = response.json()
        except ValueError:
            data = None
        if not response.is_success:
            error = data.get("error") if isinstance(data, dict) else None
            code = error.get("code") if isinstance(error, dict) else None
            if isinstance(code, str) and re.fullmatch(r"[a-z0-9_]{1,80}", code):
                raise ToolError(f"ModelDock HTTP {response.status_code} ({code})")
            raise ToolError(f"ModelDock HTTP {response.status_code}")
        if not isinstance(data, dict):
            raise ToolError("Invalid response from the ModelDock API")
        return data

    async def task(method: str, path: str, payload: dict[str, Any] | None = None) -> TaskOutput:
        try:
            value = TaskOutput.model_validate(await request(method, path, payload))
        except ValidationError:
            raise ToolError("Invalid task response from ModelDock") from None
        if value.capability != "pronunciation":
            raise ToolError("Pronunciation task not found")
        return value

    @server.tool()
    async def list_pronunciation_models() -> ModelList:
        """List enabled Mandarin and English pronunciation models available to this API key."""
        try:
            models = ModelList.model_validate(await request("GET", "/v1/models"))
        except ValidationError:
            raise ToolError("Invalid model list from ModelDock") from None
        return ModelList(data=[model for model in models.data if model.capability == "pronunciation"])

    @server.tool()
    async def assess_pronunciation(
        model: str, reference_text: ReferenceText, file_id: UUID, language: PronunciationLanguage = "zh"
    ) -> TaskOutput:
        """Assess Mandarin (zh, default, 1–32 Han characters) or English (en, up to 200 characters). Upload PCM WAV with POST /v1/files first. Poll the returned task ID with get_pronunciation_task."""
        try:
            parameters = PronunciationParams(
                file_id=str(file_id), reference_text=reference_text, language=language
            )
        except ValidationError:
            raise ToolError("Invalid reference text for the selected language") from None
        return await task(
            "POST",
            "/v1/tasks",
            {
                "model": model,
                "capability": "pronunciation",
                "parameters": parameters.model_dump(exclude_defaults=True),
            },
        )

    @server.tool()
    async def get_pronunciation_task(task_id: UUID) -> TaskOutput:
        """Read the current status and result of an owned pronunciation assessment task."""
        return await task("GET", f"/v1/tasks/{task_id}")

    return server


def run() -> None:
    api_key = os.getenv("MODELDock_API_KEY")
    if not api_key:
        raise SystemExit("Set MODELDock_API_KEY to a ModelDock business API key")
    base_url = os.getenv("MODELDock_BASE_URL", "http://127.0.0.1:8000")
    try:
        create_server(base_url, api_key).run(transport="stdio")
    except ModuleNotFoundError as exc:
        if exc.name == "mcp":
            raise SystemExit("Install ModelDock with the mcp extra") from None
        raise
