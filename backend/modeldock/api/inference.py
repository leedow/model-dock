import asyncio
import base64
import contextlib
import json
import logging
import time
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import ValidationError
from sqlalchemy import func, select

from modeldock.adapters import operations
from modeldock.entities import Model, StoredFile, Task
from modeldock.errors import DockError
from modeldock.infrastructure.runtime import block_ms, log_delivery, wake
from modeldock.schemas import (
    ASRParams,
    ChatCompletion,
    ChatInput,
    FileList,
    FileOutput,
    ImageInput,
    ImageOutput,
    ImageTaskParams,
    ModelList,
    PronunciationOutput,
    PronunciationParams,
    PronunciationReference,
    SpeechInput,
    SubtitleParams,
    TaskInput,
    TaskList,
    TaskOutput,
    TranscriptionOutput,
    VideoParams,
)
from modeldock.security import Principal, authenticate
from modeldock.services.files import (
    delete_file,
    owned_file,
    public_file,
    save_file,
)
from modeldock.services.tasks import TERMINAL, cancel_task, create_task, get_owned_task, public_task

logger = logging.getLogger("modeldock.inference")
router = APIRouter(prefix="/v1", tags=["Inference"])


@router.get(
    "/models",
    summary="列出可调用模型 / List callable models",
    description="接入前确认当前 Key 能调用哪些已启用模型，以及各模型支持的能力和操作。此接口只读目录，不加载模型或发起推理。\n\nBefore calling inference, discover enabled models available to the current key and their capabilities/operations. This reads the catalog without loading models or running inference.\n\n选取 data[].id 作为后续请求的 model（模型名称，不是管理端 UUID）；列表为空时请管理员检查模型启用状态及用户和 Key 的授权。\n\nUse data[].id as model in the next request (the API name, not the management UUID). For an empty list, ask the administrator to check enabled models and user/key grants.",
    response_model=ModelList,
)
async def models(request: Request, principal: Principal = Depends(authenticate)):
    async with request.app.state.sessions() as session:
        query = select(Model).where(Model.enabled.is_(True))
        if principal.key_id or principal.role != "admin":
            query = query.where(Model.id.in_(principal.model_ids))
        return {
            "object": "list",
            "data": [
                {
                    "id": m.name,
                    "object": "model",
                    "created": int(m.created_at),
                    "owned_by": "modeldock",
                    "capability": m.capability,
                    "operations": operations(m.adapter, m.config),
                }
                for m in await session.scalars(query)
            ],
        }


async def submitted(
    request: Request,
    principal: Principal,
    model: str,
    capability: str,
    payload: dict[str, Any],
    *,
    recording: UploadFile | None = None,
    realtime: bool = False,
) -> tuple[Task, float]:
    start = time.monotonic()
    state = request.app.state
    audio = None
    if recording is not None:
        audio = (
            recording.filename or "audio.wav",
            await recording.read(state.settings.upload_max_mb * 1024 * 1024 + 1),
        )
    task, timeout, item = await create_task(
        state,
        principal,
        model,
        capability,
        payload,
        request.state.request_id,
        recording=audio,
        realtime=realtime,
    )
    request.state.task_id = task.id
    committed = time.time()
    logger.info(
        "task_submitted",
        extra={
            "task_id": task.id,
            "request_id": task.request_id,
            "submit_ms": round((time.monotonic() - start) * 1000, 3),
        },
    )
    try:
        await wake(
            state.redis, kind=item.kind, target_id=task.id, outbox_id=item.id, committed=str(committed)
        )
    except asyncio.CancelledError:
        if realtime:
            await asyncio.shield(cancel_task(state, task.id))
        raise
    return task, max(0.0, task.created_at + timeout + 10 - time.time())


async def synchronous(
    request: Request,
    principal: Principal,
    model: str,
    capability: str,
    payload: dict[str, Any],
    *,
    recording: UploadFile | None = None,
) -> dict[str, Any]:
    state = request.app.state
    if not (await state.runtime.snapshot()).get("online"):
        raise DockError("Runtime Worker is offline", "worker_unavailable", 503, error_type="server_error")
    task, timeout = await submitted(
        request, principal, model, capability, payload, recording=recording, realtime=True
    )

    async def disconnected() -> None:
        # FastAPI has consumed the body. Uvicorn does not cancel a non-streaming
        # handler when its peer goes away, so wait for the ASGI event directly.
        while (await request.receive())["type"] != "http.disconnect":
            pass

    result = asyncio.create_task(state.runtime.wait(task.id, timeout))
    peer = asyncio.create_task(disconnected())
    try:
        completed, _ = await asyncio.wait((result, peer), return_when=asyncio.FIRST_COMPLETED)
        if result in completed:
            return result.result()
        raise DockError("Client disconnected", "cancelled", 409)
    except (DockError, asyncio.CancelledError):
        await asyncio.shield(cancel_task(state, task.id))
        raise
    finally:
        result.cancel()
        peer.cancel()
        await asyncio.gather(result, peer, return_exceptions=True)


def chat_chunk(task: Task, delta: dict[str, Any], finish: str | None = None) -> dict[str, Any]:
    return {
        "id": f"chatcmpl-{task.id}",
        "object": "chat.completion.chunk",
        "created": int(task.created_at),
        "model": task.model_name,
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
    }


@router.post(
    "/chat/completions",
    summary="文本对话与流式生成 / Generate text or stream a conversation",
    description="用于纯文本问答、摘要和多轮对话。提交 messages 后可等待完整回答，或用 stream=true 逐段接收文字。历史消息由调用方在每次请求中提供。\n\nUse for text questions, summaries and conversations. Submit messages for a complete reply or set stream=true for incremental text. The caller sends conversation history on each request.\n\n普通响应读取 choices[0].message.content；流式响应累积 choices[].delta.content，处理 finish_reason、错误和 [DONE]。文本直接走此接口。\n\nRead choices[0].message.content for a regular reply. For streaming, accumulate choices[].delta.content and handle finish_reason, errors and [DONE]. Send text generation directly to this endpoint.",
    response_model=ChatCompletion,
    responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
async def chat(body: ChatInput, request: Request, principal: Principal = Depends(authenticate)):
    payload = body.model_dump(exclude_none=True)
    if not body.stream:
        result = await synchronous(request, principal, body.model, "chat", payload)
        return {
            "id": f"chatcmpl-{request.state.request_id}",
            "object": "chat.completion",
            "created": int(time.time()),
            "model": body.model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": result["text"]},
                    "finish_reason": result.get("finish_reason", "stop"),
                    "logprobs": None,
                }
            ],
            "usage": result["usage"],
        }
    if not (await request.app.state.runtime.snapshot()).get("online"):
        raise DockError("Runtime Worker is offline", "worker_unavailable", 503, error_type="server_error")
    task, stream_timeout = await submitted(request, principal, body.model, "chat", payload, realtime=True)

    async def events():
        cursor = "0-0"
        finished = False
        first = True
        deadline = time.monotonic() + stream_timeout
        try:
            yield "data: " + json.dumps(chat_chunk(task, {"role": "assistant", "content": ""})) + "\n\n"
            while time.monotonic() < deadline:
                if await request.is_disconnected():
                    return
                batches = await request.app.state.redis.xread(
                    {f"modeldock:events:{task.id}": cursor},
                    count=100,
                    block=block_ms(deadline - time.monotonic()),
                )
                received = time.time()
                committed = None
                terminal = False
                for _, entries in batches:
                    for event_id, entry in entries:
                        cursor = event_id
                        event = json.loads(entry["data"])
                        if "delta" in event:
                            if first:
                                first = False
                                logger.info(
                                    "first_token",
                                    extra={
                                        "task_id": task.id,
                                        "request_id": task.request_id,
                                        "first_token_ms": round(
                                            (time.monotonic() - request.state.started_at) * 1000, 3
                                        ),
                                    },
                                )
                            yield (
                                "data: "
                                + json.dumps(
                                    chat_chunk(task, {"content": event["delta"]}), ensure_ascii=False
                                )
                                + "\n\n"
                            )
                        else:
                            terminal = True
                            committed = event.get("committed")
                if batches and not terminal:
                    continue
                async with request.app.state.sessions() as session:
                    current = await session.get(Task, task.id)
                if current and current.status in TERMINAL:
                    log_delivery(current, received, committed)
                    # A terminal DB write can race the final Redis append; drain remaining deltas once.
                    remaining = (
                        []
                        if terminal
                        else await request.app.state.redis.xrange(
                            f"modeldock:events:{task.id}", min=f"({cursor}", max="+"
                        )
                    )
                    for event_id, entry in remaining:
                        cursor = event_id
                        event = json.loads(entry["data"])
                        if "delta" in event:
                            yield (
                                "data: "
                                + json.dumps(
                                    chat_chunk(task, {"content": event["delta"]}), ensure_ascii=False
                                )
                                + "\n\n"
                            )
                    if current.status != "succeeded":
                        yield (
                            "data: "
                            + json.dumps(
                                {
                                    "error": current.error
                                    or {
                                        "message": "Cancelled",
                                        "type": "server_error",
                                        "param": None,
                                        "code": "cancelled",
                                    }
                                }
                            )
                            + "\n\n"
                        )
                        finished = True
                        return
                    yield (
                        "data: "
                        + json.dumps(
                            chat_chunk(task, {}, (current.result or {}).get("finish_reason", "stop"))
                        )
                        + "\n\n"
                    )
                    if body.stream_options and body.stream_options.include_usage:
                        yield (
                            "data: "
                            + json.dumps(
                                {
                                    **chat_chunk(task, {}),
                                    "choices": [],
                                    "usage": (current.result or {}).get("usage", {}),
                                }
                            )
                            + "\n\n"
                        )
                    yield "data: [DONE]\n\n"
                    finished = True
                    return
            yield 'data: {"error":{"message":"Stream timed out","code":"timeout","type":"server_error","param":null}}\n\n'
        except Exception:
            yield 'data: {"error":{"message":"Stream transport unavailable","code":"stream_unavailable","type":"server_error","param":null}}\n\n'
        finally:
            logger.info(
                "stream_closed",
                extra={
                    "task_id": task.id,
                    "request_id": task.request_id,
                    "total_ms": round((time.monotonic() - request.state.started_at) * 1000, 3),
                },
            )
            if not finished:
                with contextlib.suppress(Exception):
                    await asyncio.shield(cancel_task(request.app.state, task.id))

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post(
    "/images/generations",
    summary="同步生成图片 / Generate images synchronously",
    description="根据 prompt 生成图片，并在本次 HTTP 请求中等待结果；适合能在请求超时内完成的文生图。编辑图片或耗时生成使用异步任务。\n\nGenerate images from prompt and wait for results in this HTTP request. Use for text-to-image calls that fit your request timeout; use async tasks for editing or longer jobs.\n\n读取 data[].url 并带同一 Key 下载，或解码 data[].b64_json。需要后台执行时改为 POST /v1/tasks，capability=image。\n\nDownload data[].url with the same key, or decode data[].b64_json. For background execution use POST /v1/tasks with capability=image.",
    response_model=ImageOutput,
    response_model_exclude_none=True,
)
async def image(body: ImageInput, request: Request, principal: Principal = Depends(authenticate)):
    result = await synchronous(request, principal, body.model, "image", body.model_dump())
    data = []
    for file in result["files"]:
        item = {"file_id": file["id"]}
        if body.response_format == "b64_json":
            item["b64_json"] = base64.b64encode(await request.app.state.storage.read(file["id"])).decode()
        else:
            item["url"] = str(request.base_url).rstrip("/") + file["url"]
        data.append(item)
    return {"created": int(time.time()), "data": data, "mock": result.get("mock", False)}


@router.post(
    "/audio/speech",
    summary="同步将文字合成为语音 / Synthesize speech synchronously",
    description="把 input 文本转换为音频，适合播报、朗读和语音回复；本次请求等待并直接返回音频内容。Mock 返回提示音，真实语音取决于所选模型。\n\nConvert input text to audio for narration, reading or voice replies. This request waits and returns audio bytes directly. Mock returns a tone; real speech depends on the selected model.\n\n按 Content-Type 保存或播放二进制；X-File-ID 可用于后续文件查询。需要后台执行时使用 capability=tts 的异步任务。\n\nSave or play the bytes according to Content-Type. X-File-ID can be used for later file lookup. Use an async task with capability=tts for background processing.",
    response_class=Response,
    responses={
        200: {
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in ("audio/wav", "audio/mpeg")
            }
        }
    },
)
async def speech(body: SpeechInput, request: Request, principal: Principal = Depends(authenticate)):
    result = await synchronous(request, principal, body.model, "tts", body.model_dump())
    file = result["files"][0]
    return Response(
        await request.app.state.storage.read(file["id"]),
        media_type=file["media_type"],
        headers={
            "X-File-ID": file["id"],
            "Content-Disposition": f'attachment; filename="{file["filename"]}"',
        },
    )


@router.post(
    "/audio/transcriptions",
    summary="同步把音频识别为文字 / Transcribe audio synchronously",
    description="将一个 PCM WAV 文件识别成文字，适合短音频或录音分段识别。直接在 multipart 中提交文件，无需先调用上传接口。\n\nConvert a PCM WAV file into text, suitable for short clips or independent recording segments. Submit the file directly as multipart; a separate upload call is unnecessary.\n\nJSON 响应读取 text，text 格式响应读取正文。需要后台识别时先 POST /v1/files，再提交 capability=asr 的任务。\n\nRead text from a JSON response or the body for text output. For background transcription, upload with POST /v1/files, then submit capability=asr.",
    response_model=TranscriptionOutput,
    responses={200: {"content": {"text/plain": {"schema": {"type": "string"}}}}},
)
async def transcription(
    request: Request,
    model: str = Form(...),
    file: UploadFile = File(...),
    language: str | None = Form(None),
    response_format: str = Form("json"),
    principal: Principal = Depends(authenticate),
):
    if response_format not in {"json", "text"}:
        raise DockError(
            "Supported response formats: json, text", "unsupported_format", param="response_format"
        )
    result = await synchronous(request, principal, model, "asr", {"language": language}, recording=file)
    return Response(result["text"], media_type="text/plain") if response_format == "text" else result


class PronunciationForm(PronunciationReference):
    model: str
    file: UploadFile


@router.post(
    "/audio/pronunciation",
    summary="同步评测普通话或英语发音 / Assess Mandarin or English pronunciation synchronously",
    description=(
        "提交模型名、目标文本（默认 zh 为 1–32 个汉字，en 为 1–200 个英文字符）和最长 15 秒的单声道或双声道 PCM WAV（8–96 kHz）。"
        "直接读取评分、中文声调或英文音素和重音。retry_recommended 为 true 时请重录。\n\n"
        "Send the model name, text (zh by default: 1–32 Han characters, en: 1–200 characters) and a mono or stereo PCM WAV "
        "(8–96 kHz, up to 15 seconds). Read scores, Mandarin tones or English phones and stress. "
        "Ask for a new recording when retry_recommended is true."
    ),
    response_model=PronunciationOutput,
)
async def pronunciation(
    request: Request,
    body: PronunciationForm = Form(media_type="multipart/form-data"),
    principal: Principal = Depends(authenticate),
):
    return await synchronous(
        request,
        principal,
        body.model,
        "pronunciation",
        {"reference_text": body.reference_text, "language": body.language},
        recording=body.file,
    )


@router.post(
    "/tasks",
    summary="提交后台推理任务 / Submit a background inference task",
    description="创建可持久化的图片、语音、视频或字幕任务，适合耗时调用或提交后离开页面的场景。需文件输入时先上传；202 表示接收，尚未得到推理结果。\n\nCreate a durable image, speech, video or subtitle job for long calls or processing that continues after leaving the page. Upload required input files first. HTTP 202 means accepted, not completed.\n\n保存 id 和 request_id，再调用 GET /v1/tasks/{task_id} 轮询。文本生成使用 chat/completions。\n\nSave id and request_id, then poll GET /v1/tasks/{task_id}. Use chat/completions for text generation.",
    status_code=202,
    response_model=TaskOutput,
)
async def task_create(body: TaskInput, request: Request, principal: Principal = Depends(authenticate)):
    try:
        if body.capability == "image":
            parameters = ImageTaskParams.model_validate({**body.parameters, "model": body.model}).model_dump()
        elif body.capability == "tts":
            parameters = SpeechInput.model_validate({**body.parameters, "model": body.model}).model_dump()
        elif body.capability == "video":
            parameters = VideoParams.model_validate(body.parameters).model_dump()
        elif body.capability == "subtitle":
            parameters = SubtitleParams.model_validate(body.parameters).model_dump()
        elif body.capability == "pronunciation":
            parameters = PronunciationParams.model_validate(body.parameters).model_dump()
        else:
            parameters = ASRParams.model_validate(body.parameters).model_dump()
    except ValidationError as exc:
        raise DockError(
            str(exc.errors(include_input=False, include_url=False)), "validation_error", 422
        ) from None
    task, _ = await submitted(request, principal, body.model, body.capability, parameters)
    return public_task(task)


@router.get(
    "/tasks",
    summary="查找和恢复任务记录 / Find and recover task records",
    description="分页查看自己的媒体任务，用于任务中心、页面刷新后恢复记录，或按状态筛选待处理工作。此接口只查记录，不会创建或重新执行任务。\n\nList your media jobs for a task center, recovery after page reload, or filtering work by status. This reads records without creating or re-executing jobs.\n\n从 data[] 找到目标 id，再查单个任务获取最新状态或执行取消/重试；使用 total 判断是否继续分页。\n\nTake the target id from data[], then fetch the task or cancel/retry it as appropriate. Use total to determine whether more pages remain.",
    response_model=TaskList,
)
async def tasks(
    request: Request,
    status: str | None = None,
    offset: int = 0,
    limit: int = 50,
    principal: Principal = Depends(authenticate),
):
    if offset < 0 or not 1 <= limit <= 200:
        raise DockError("Invalid pagination", "invalid_pagination")
    query = select(Task).where(
        Task.user_id == principal.user_id, Task.expires_at > time.time(), Task.capability != "chat"
    )
    if status:
        query = query.where(Task.status == status)
    async with request.app.state.sessions() as session:
        total = await session.scalar(select(func.count()).select_from(query.subquery()))
        rows = await session.scalars(query.order_by(Task.created_at.desc()).offset(offset).limit(limit))
        return {"data": [public_task(t) for t in rows], "total": total}


@router.get(
    "/tasks/{task_id}",
    summary="查询任务状态和结果 / Read task status and results",
    description="读取已提交任务的当前状态、进度、结果及执行错误，是异步对接的轮询接口。查询成功的 HTTP 200 不代表推理成功。\n\nRead a submitted job’s current state, progress, result and execution error. This is the async polling endpoint. HTTP 200 means the query worked, not that inference succeeded.\n\nqueued/running 时间隔轮询；succeeded 时读取 result.text 或下载 result.files；failed/cancelled 时结束等待并处理 error。\n\nPoll at intervals while queued/running. On succeeded, read result.text or download result.files. Stop waiting and handle error when failed/cancelled.",
    response_model=TaskOutput,
)
async def task_get(task_id: str, request: Request, principal: Principal = Depends(authenticate)):
    return public_task(await get_owned_task(request.app.state, principal, task_id))


@router.post(
    "/tasks/{task_id}/cancel",
    summary="请求取消任务 / Request task cancellation",
    description="用户放弃操作或业务等待超时时，请求取消自己的排队/运行任务。运行中的取消是协作式操作，不等同于立即停止。\n\nRequest cancellation of your queued/running job when the user abandons work or your application stops waiting. Cancellation of a running job is cooperative, not immediate.\n\n继续查询原任务直到终态；检查 cancel_requested 和 execution_metadata.cancellation。远端执行或计费不保证停止。\n\nKeep querying the original task until terminal. Inspect cancel_requested and execution_metadata.cancellation; remote execution or billing may continue.",
    status_code=202,
    response_model=TaskOutput,
)
async def task_cancel(task_id: str, request: Request, principal: Principal = Depends(authenticate)):
    await get_owned_task(request.app.state, principal, task_id)
    await cancel_task(request.app.state, task_id)
    return public_task(await get_owned_task(request.app.state, principal, task_id))


@router.post(
    "/tasks/{task_id}/retry",
    summary="用原参数创建重试任务 / Create a retry using the original inputs",
    description="为 failed/cancelled 任务重新提交同一模型和输入；用于排除故障后显式重试。它创建新任务，保留原记录，并重新校验当前权限、模型及输入文件。\n\nExplicitly resubmit a failed/cancelled job using its original model and inputs after resolving the cause. It creates a new job, preserves the original and rechecks current grants, model and input files.\n\n保存返回的新 id 并轮询新任务；输入已过期或需修改参数时，应重新上传并创建任务。远端重试可能再次计费。\n\nSave and poll the new id. If inputs expired or parameters must change, upload again and create a fresh task. Remote retries may incur another charge.",
    status_code=202,
    response_model=TaskOutput,
)
async def task_retry(task_id: str, request: Request, principal: Principal = Depends(authenticate)):
    original = await get_owned_task(request.app.state, principal, task_id)
    if original.status not in {"failed", "cancelled"}:
        raise DockError("Only failed or cancelled tasks can be retried", "invalid_task_state", 409)
    task, _ = await submitted(request, principal, original.model_name, original.capability, original.payload)
    return public_task(task)


@router.get(
    "/files",
    summary="浏览当前用户的文件 / Browse your files",
    description="分页查找自己尚未过期的上传文件和生成结果，适合文件选择器、重复使用输入和文件管理。这里只返回元数据，不返回文件内容。\n\nFind your unexpired uploads and generated outputs for a file picker, input reuse or file management. This returns metadata, not file bytes.\n\n选择 data[].id 引用到任务；需要确认单个文件时查详情，需要内容时调用对应 content 接口。\n\nUse data[].id as a task input. Fetch file details to inspect one file, or use its content endpoint to read bytes.",
    response_model=FileList,
)
async def files(
    request: Request,
    media_type: str | None = None,
    offset: int = 0,
    limit: int = 50,
    principal: Principal = Depends(authenticate),
):
    if offset < 0 or not 1 <= limit <= 200:
        raise DockError("Invalid pagination", "invalid_pagination")
    query = select(StoredFile).where(
        StoredFile.user_id == principal.user_id, StoredFile.expires_at > time.time()
    )
    if media_type:
        query = query.where(StoredFile.media_type == media_type)
    async with request.app.state.sessions() as session:
        total = await session.scalar(select(func.count()).select_from(query.subquery()))
        rows = await session.scalars(query.order_by(StoredFile.created_at.desc()).offset(offset).limit(limit))
        return {"data": [public_file(f) for f in rows], "total": total}


@router.post(
    "/files",
    summary="上传可复用的输入文件 / Upload a reusable input file",
    description="将本地图片、音频、视频或文本保存为当前用户的文件资源，供异步 ASR、发音评测、图片编辑、视频和字幕任务引用。上传本身不发起推理。\n\nStore local image, audio, video or text as an owned file for async ASR, pronunciation assessment, image editing, video or subtitles. Uploading alone does not start inference.\n\n保存返回的 id，填入下一次任务的 file_id、image_file_id 等对应字段；url 用于鉴权预览或下载。\n\nSave the returned id and pass it as file_id, image_file_id or the appropriate task input. The url is for authenticated preview/download.",
    status_code=201,
    response_model=FileOutput,
)
async def file_upload(
    request: Request, file: UploadFile = File(...), principal: Principal = Depends(authenticate)
):
    content = await file.read(request.app.state.settings.upload_max_mb * 1024 * 1024 + 1)
    import os
    import tempfile
    from pathlib import Path

    from modeldock.services.files import validate_media

    if not content or len(content) > request.app.state.settings.upload_max_mb * 1024 * 1024:
        raise DockError("File is empty or exceeds upload size limit", "file_size", 413)
    fd, name = tempfile.mkstemp(prefix="modeldock-upload-")
    os.close(fd)
    path = Path(name)
    try:
        path.write_bytes(content)
        media_type = await validate_media(path, file.filename or "file")
        stored = await save_file(
            request.app.state, principal.user_id, file.filename or "file", media_type, path
        )
    finally:
        path.unlink(missing_ok=True)
    return public_file(stored)


@router.get(
    "/files/{file_id}",
    summary="查看单个文件信息 / Inspect one file’s metadata",
    description="按 file_id 读取文件名、MIME 类型、大小、所属任务和过期时间，用于展示信息或检查待引用的文件是否仍可访问。不会下载文件内容。\n\nRead filename, MIME type, size, related task and expiration by file_id. Use it to display details or check whether an input remains accessible. This does not download bytes.\n\n读取返回的 url，再调用 content 接口获取内容；过期或删除的文件返回 404，应重新上传或重新生成。\n\nRead the returned url and call the content endpoint for bytes. Expired/deleted files return 404 and must be uploaded or generated again.",
    response_model=FileOutput,
)
async def file_get(file_id: str, request: Request, principal: Principal = Depends(authenticate)):
    return public_file(await owned_file(request.app.state, principal.user_id, file_id))


@router.get(
    "/files/{file_id}/content",
    summary="下载或预览文件内容 / Download or preview file bytes",
    description="读取已上传文件或推理产物的原始内容，供应用保存图片、播放音频、获取视频或导出字幕。结果 URL 是鉴权入口。\n\nRead raw uploaded or generated content to save images, play audio, retrieve video or export subtitles. Result URLs are authenticated endpoints.\n\n在请求中携带同一用户的 API Key；根据 Content-Type 保存或播放正文，浏览器前端可先鉴权 fetch 再生成 Blob URL。\n\nSend an API key belonging to the same user. Save/play the body according to Content-Type; browser clients can fetch with authorization and create a Blob URL.",
    response_class=FileResponse,
    responses={
        200: {
            "description": "File bytes; Content-Type follows File.media_type. / 文件二进制，类型取自文件记录。",
            "content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
async def file_content(file_id: str, request: Request, principal: Principal = Depends(authenticate)):
    file = await owned_file(request.app.state, principal.user_id, file_id)
    return FileResponse(
        request.app.state.storage.path(file.id),
        media_type=file.media_type,
        headers={
            "Content-Disposition": f'inline; filename="{file.id}"',
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete(
    "/files/{file_id}",
    summary="删除不再需要的文件 / Delete an unneeded file",
    description="删除自己不再需要的文件及其内容，用于业务清理。删除后依赖该文件的下载链接失效，历史任务中的文件引用可能仍保留。\n\nDelete an owned file and its bytes when no longer needed. Its download URL becomes unavailable, although historical task records may retain the reference.\n\n204 表示完成且无正文；409 file_busy 时先等待引用它的排队/运行任务结束。需要继续使用的结果应先下载保存。\n\nHTTP 204 means deletion completed without a body. For 409 file_busy, wait for referencing queued/running jobs to finish. Download results you still need before deleting.",
    status_code=204,
)
async def file_delete(file_id: str, request: Request, principal: Principal = Depends(authenticate)):
    await delete_file(request.app.state, principal.user_id, file_id)
