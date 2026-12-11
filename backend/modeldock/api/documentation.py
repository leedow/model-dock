"""Public, read-only integration documentation from an explicit asset allowlist."""

import copy
import json
import re
from importlib.resources import files
from pathlib import Path
from typing import Any, NamedTuple

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, PlainTextResponse

from modeldock.errors import DockError

router = APIRouter(tags=["AI documentation"])
SOURCE_ROOT = Path(__file__).resolve().parents[3]
PACKAGE_ROOT = files("modeldock").joinpath("_documentation")


class Document(NamedTuple):
    source: str
    title: str


DOCUMENTS = {
    "agent.md": Document("docs/AI_INTEGRATION.md", "AI 接入说明 / Agent handoff"),
    "integration.md": Document("docs/INTEGRATION.md", "完整对接流程 / Integration workflow"),
    "api.md": Document("docs/API.md", "接口功能与合约 / API contracts"),
    "tasks.md": Document("docs/TASKS.md", "任务参数与结果 / Task reference"),
    "adapters.md": Document("docs/ADAPTERS.md", "适配器说明 / Adapter guide"),
    "providers.md": Document("docs/PROVIDERS.md", "第三方能力与限制 / Provider capabilities"),
    "speech.md": Document("docs/SPEECH.md", "语音能力与限制 / Speech guide"),
    "mcp.md": Document("docs/MCP.md", "MCP 接入 / MCP integration"),
    "examples/integration_flow.py": Document(
        "examples/integration_flow.py", "完整 Python 示例 / Python example"
    ),
}
PRIMARY = ("agent.md", "integration.md", "tasks.md", "api.md", "mcp.md")
LINK = re.compile(r"(?<!!)\[([^\]\n]+)\]\(([^)\s]+)\)")


def load_document(name: str) -> str:
    document = DOCUMENTS.get(name)
    if document is None:
        raise DockError("Documentation not found", "not_found", 404)
    source = SOURCE_ROOT / document.source
    try:
        if source.is_file():
            return source.read_text(encoding="utf-8")
        return PACKAGE_ROOT.joinpath(*name.split("/")).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        raise DockError("Documentation is unavailable", "documentation_unavailable", 503) from None


def public_url(request: Request, path: str) -> str:
    return str(request.base_url).rstrip("/") + "/" + path.lstrip("/")


def render_document(name: str, request: Request) -> str:
    content = load_document(name)
    aliases = {Path(doc.source).name: "ai-docs/" + key for key, doc in DOCUMENTS.items()}
    aliases.update(
        {"openapi.json": "ai-docs/openapi.json", "llms.txt": "llms.txt", "llms-full.txt": "llms-full.txt"}
    )

    def rewrite(match: re.Match[str]) -> str:
        label, target = match.groups()
        if ":" in target or target.startswith(("/", "#")):
            return match.group(0)
        path, separator, fragment = target.partition("#")
        mapped = aliases.get(Path(path).name)
        if mapped is None:
            return match.group(0)
        url = public_url(request, mapped)
        return f"[{label}]({url}{separator}{fragment})"

    return LINK.sub(rewrite, content)


def business_schema(schema: dict[str, Any], base_path: str = "/") -> dict[str, Any]:
    """Keep the deployed business operations and their transitive schema references."""
    paths = {path: value for path, value in schema["paths"].items() if path.startswith("/v1/")}
    definitions = schema.get("components", {}).get("schemas", {})
    names: set[str] = set()

    def collect(value: Any) -> None:
        if isinstance(value, dict):
            reference = value.get("$ref", "")
            if reference.startswith("#/components/schemas/"):
                name = reference.rsplit("/", 1)[-1]
                if name not in names:
                    names.add(name)
                    collect(definitions.get(name, {}))
            for child in value.values():
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)

    collect(paths)
    return copy.deepcopy(
        {
            "openapi": schema["openapi"],
            "info": schema["info"],
            "servers": [{"url": base_path}],
            "paths": paths,
            "components": {
                "schemas": {name: definitions[name] for name in sorted(names)},
                "securitySchemes": schema.get("components", {}).get("securitySchemes", {}),
            },
        }
    )


def text_response(content: str, request: Request, media_type: str = "text/plain") -> PlainTextResponse:
    return PlainTextResponse(
        content,
        media_type=media_type,
        headers={
            "Cache-Control": "public, max-age=60",
            "Link": f'<{public_url(request, "llms.txt")}>; rel="describedby"',
        },
    )


@router.get("/llms.txt", response_class=PlainTextResponse, summary="AI 文档索引 / AI documentation index")
@router.get("/ai-docs", response_class=PlainTextResponse, include_in_schema=False)
async def index(request: Request):
    lines = [
        "# ModelDock",
        "",
        "> 本地部署的多模态推理网关。/ A locally deployed multimodal inference gateway.",
        "",
        "文档可匿名读取；推理、任务和文件仍需 Bearer Key。/ Documentation is public; business calls require a Bearer key.",
        "模型名称与可用操作以携带 Key 的 GET /v1/models 为准。/ Discover authorized models with GET /v1/models.",
        "请先读取 AI 接入说明和流程，再读取本部署的业务 OpenAPI。/ Read the handoff and workflow, then deployed business OpenAPI.",
        "",
        "## 接入资料 / Integration",
    ]
    for name in PRIMARY:
        lines.append(f"- [{DOCUMENTS[name].title}]({public_url(request, 'ai-docs/' + name)})")
    lines.extend(
        [
            f"- [业务 OpenAPI / Business OpenAPI]({public_url(request, 'ai-docs/openapi.json')}): /v1 only",
            f"- [完整资料 / Full context]({public_url(request, 'llms-full.txt')}): 指南、任务、合约、示例与业务 Schema / guides, example and schema",
            f"- [Python 示例 / Python example]({public_url(request, 'ai-docs/examples/integration_flow.py')})",
            "",
            "## Optional",
        ]
    )
    for name in ("adapters.md", "providers.md", "speech.md"):
        lines.append(f"- [{DOCUMENTS[name].title}]({public_url(request, 'ai-docs/' + name)})")
    return text_response("\n".join(lines) + "\n", request)


@router.get("/ai-docs/openapi.json", summary="业务接口 OpenAPI / Business-only OpenAPI")
async def openapi(request: Request):
    return JSONResponse(
        business_schema(request.app.openapi(), request.scope.get("root_path") or "/"),
        headers={"Link": f'<{public_url(request, "llms.txt")}>; rel="describedby"'},
    )


@router.get("/llms-full.txt", response_class=PlainTextResponse, summary="完整 AI 接入资料 / Full AI context")
async def full(request: Request):
    sections = [
        "# ModelDock — 完整 AI 接入资料 / Full AI integration context",
        f"文档服务地址 / Documentation service origin: {str(request.base_url).rstrip('/')}",
        "目标项目可能运行在其他机器或容器中，请使用其可达地址。/ Use an address reachable from the target runtime.",
    ]
    for name in PRIMARY:
        sections.append(
            f"---\n\nSource: {public_url(request, 'ai-docs/' + name)}\n\n{render_document(name, request)}"
        )
    sections.append(
        "## Python example\n\n```python\n" + load_document("examples/integration_flow.py") + "```\n"
    )
    schema = business_schema(request.app.openapi(), request.scope.get("root_path") or "/")
    sections.append(
        "## Deployed business OpenAPI\n\n```json\n"
        + json.dumps(schema, ensure_ascii=False, indent=2)
        + "\n```"
    )
    return text_response("\n\n".join(sections) + "\n", request)


@router.get("/ai-docs/{name:path}", response_class=PlainTextResponse, include_in_schema=False)
async def document(name: str, request: Request):
    media_type = "text/plain" if name.endswith(".py") else "text/markdown"
    return text_response(render_document(name, request), request, media_type)
