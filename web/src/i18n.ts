import i18n from "i18next";
import { initReactI18next } from "react-i18next";
export const zh = {
  aiDocsTitle: "让其他项目的 AI 接入",
  aiDocsDescription:
    "把下方入口网址交给对方 AI，即可直接读取对接流程、接口参数、结果结构和示例；无需复制仓库文档。也可以复制已包含入口的接入提示词，再补充业务需求。",
  aiDocsCopyPrompt: "复制 AI 接入提示词",
  aiDocsFull: "完整 AI 文档",
  aiDocsSchema: "业务 OpenAPI",
  aiDocsHandoff: "AI 接入说明",
  aiDocsAccess:
    "文档无需登录即可读取，供目标项目获取接入资料；模型、任务和文件接口仍需业务 Key。文档不包含部署中的密钥或用户数据。",
  aiDocsReachability:
    "请使用对方项目运行环境可访问的服务地址；其他机器或容器中的 localhost 通常不是本服务。复制提示词不会授予调用权限，Key 通过目标项目的服务端环境变量提供。",
  aiDocsCopyFailed: "无法写入剪贴板，请复制上方入口网址。",
  aiDocsPrompt:
    "请在当前项目中接入 ModelDock，遵循当前项目开发规范。\n文档入口：{{entry}}\n业务需求：<填写所需能力、输入输出与同步或后台执行方式>\n\n先读取该索引及链接中的 AI 接入说明、对接流程和本部署业务 OpenAPI。\n通过服务端环境变量 MODELDock_BASE_URL / MODELDock_API_KEY 配置连接；先用 GET /v1/models 确认已授权模型。\n实现所需客户端、业务调用、任务状态处理和测试，再报告配置方法、验证结果与缺项。\n不要回显或提交 Key，不自动重试生成 POST，不擅自更改 ModelDock 管理配置或调用付费模型。\n网络、Key、模型授权或需求缺失时请明确说明；文档可读取不代表业务调用已获授权。",
  docFileUploadRules:
    "multipart/form-data 的 file 字段必填，默认上限 25 MB；返回 201 File 元数据。支持格式由服务校验，ASR 仍只接收 PCM WAV。",
  docFileListRules:
    "无请求体。offset 默认 0（≥0），limit 默认 50（1–200）；media_type 精确匹配，返回 {data:File[],total}，total 为筛选后分页前的总数。",
  docFileGetRules:
    "file_id 为上传或任务结果中的文件 id，无请求体。返回 200 File JSON 元数据；跨用户、过期或已删除文件返回 404。",
  docFileDeleteRules:
    "file_id 必填，无请求体。成功返回 204，无响应体；排队/运行任务引用该文件时返回 409 file_busy，跨用户或失效文件返回 404。",
  docGuideTitle: "业务系统对接流程",
  docGuideIntro:
    "按以下顺序完成一次业务调用。管理员负责准备模型和授权，业务系统使用 ModelDock API Key 调用 /v1；厂商密钥由管理员配置，无需交给业务系统。",
  docGuideReadyTitle: "确认模型已准备并获得授权",
  docGuideReady:
    "请管理员配置并启用目标模型，将模型授权给调用账号；Worker 默认在首次调用时加载，本地模型也可预加载或保持驻留。可先用在线测试确认部署就绪。默认四个 Mock 仅用于跑通流程。",
  docGuideKeyTitle: "创建业务 Key，配置地址与鉴权",
  docGuideKey:
    "在 API Key 页面勾选所需模型并创建 Key，原文只展示一次；存入业务后端环境变量 MODELDock_API_KEY。业务 HTTP 地址用下方服务根地址并拼接 /v1/...；OpenAI SDK 的 base_url 则填服务根地址 + /v1。Key 不要放入前端页面或日志。",
  docGuideDiscoverTitle: "查询模型，选择调用方式",
  docGuideDiscover:
    "携带 Authorization: Bearer <Key> 调用 GET /v1/models。用 data[].id 作为 model，并按 capability/operations 选择下表流程。HTTPX 的 base_url 填服务根地址，不能再追加一次 /v1。",
  docGuideInputTitle: "按需上传输入，再提交推理",
  docGuideInput:
    "纯文本、文生图和 TTS 可直接提交。异步 ASR 和发音评测、图片编辑、视频、字幕先 POST /v1/files，取得 id 后填入对应 *_file_id 或 file_id；同步 ASR 和发音评测直接在 multipart 中带 file。文件必须属于调用账号且未过期。",
  docGuideWaitTitle: "读取同步结果，或轮询异步任务",
  docGuideWait:
    "同步接口直接读取 JSON、SSE 或音频正文。异步提交得到 202 后保存 task.id，每隔约 2 秒 GET /v1/tasks/{task_id}；只有 status=succeeded 才读取结果，failed/cancelled 则停止等待。设置业务截止时间；429 遵守 Retry-After，轮询同样消耗 Key 的 RPM。",
  docGuideResultTitle: "取结果，处理取消、重试与清理",
  docGuideResult:
    "ASR 读取 result.text；图片、TTS、视频、字幕按 result.files[].url 带鉴权下载。等待超时或用户放弃时请求 cancel 并继续确认终态；解决错误后可显式 retry，改为轮询新 id。默认保留 7 天，重要结果及时保存；远端重试可能再次计费。",
  docGuideRoutes: "按业务场景选择接口",
  docGuideScenario: "业务场景",
  docGuideFlow: "调用顺序与结果",
  docGuideChatFlow:
    "POST /v1/chat/completions → 读取完整回答或累积 SSE 文字。文本不经 /v1/tasks。",
  docGuideImageFlow:
    "文生图：POST /v1/images/generations → 鉴权下载；后台生成：POST /v1/tasks (capability=image) → 轮询 → 下载。图片编辑需先上传图片。",
  docGuideSpeechFlow:
    "POST /v1/audio/speech → 保存/播放音频二进制；后台合成：POST /v1/tasks (capability=tts) → 轮询 → 下载音频。",
  docGuideAsrFlow:
    "同步：POST /v1/audio/transcriptions（带 WAV）；后台：上传 WAV → POST /v1/tasks (capability=asr) → 轮询 → result.text。",
  docGuidePronunciationFlow:
    "同步调用 POST /v1/audio/pronunciation，随 WAV 提交目标文本（英文加 language=en），直接读取评分。后台评测先上传 WAV，再提交 POST /v1/tasks（capability=pronunciation）并轮询。",
  docGuideVideoFlow:
    "上传所需图片/音频/视频 → POST /v1/tasks (capability=video) → 轮询 → 下载视频；operation 与输入须匹配。",
  docGuideSubtitleFlow:
    "上传音频，准备 text 或上传文本 → POST /v1/tasks (capability=subtitle) → 轮询 → 下载 ASS 字幕。",
  docGuideExamplesLink: "查看完整对接示例",
  docGuideExampleTitle: "完整对接：上传与异步识别",
  docGuideExampleHint:
    "示例使用 httpx（项目依赖已包含）和本地 input.wav：查模型 → 上传 → 提交 → 限时轮询 → 保存 transcript.txt。请用自己的 Key；mock-asr 只返回固定模拟文字。程序不会自动重试生成任务。",
  docPurpose: "接口用途",
  docNextStep: "调用后做什么",
  docEndpointOtherTitle: "业务接口",
  docEndpointOtherPurpose:
    "该部署新增的接口，请查看下方参数及本地 Swagger 的接口说明。",
  docEndpointOtherNext: "依据返回结构处理结果。",
  docEndpointModelsTitle: "列出可调用模型",
  docEndpointModelsPurpose:
    "接入前确认当前 Key 能调用哪些已启用模型，以及各模型支持的能力和操作。此接口只读目录，不加载模型或发起推理。",
  docEndpointModelsNext:
    "选取 data[].id 作为后续请求的 model（模型名称，不是管理端 UUID）；列表为空时请管理员检查模型启用状态及用户和 Key 的授权。",
  docEndpointChatTitle: "文本对话与流式生成",
  docEndpointChatPurpose:
    "用于纯文本问答、摘要和多轮对话。提交 messages 后可等待完整回答，或用 stream=true 逐段接收文字。历史消息由调用方在每次请求中提供。",
  docEndpointChatNext:
    "普通响应读取 choices[0].message.content；流式响应累积 choices[].delta.content，处理 finish_reason、错误和 [DONE]。文本直接走此接口。",
  docEndpointImageTitle: "同步生成图片",
  docEndpointImagePurpose:
    "根据 prompt 生成图片，并在本次 HTTP 请求中等待结果；适合能在请求超时内完成的文生图。编辑图片或耗时生成使用异步任务。",
  docEndpointImageNext:
    "读取 data[].url 并带同一 Key 下载，或解码 data[].b64_json。需要后台执行时改为 POST /v1/tasks，capability=image。",
  docEndpointSpeechTitle: "同步将文字合成为语音",
  docEndpointSpeechPurpose:
    "把 input 文本转换为音频，适合播报、朗读和语音回复；本次请求等待并直接返回音频内容。Mock 返回提示音，真实语音取决于所选模型。",
  docEndpointSpeechNext:
    "按 Content-Type 保存或播放二进制；X-File-ID 可用于后续文件查询。需要后台执行时使用 capability=tts 的异步任务。",
  docEndpointTranscriptionTitle: "同步把音频识别为文字",
  docEndpointTranscriptionPurpose:
    "将一个 PCM WAV 文件识别成文字，适合短音频或录音分段识别。直接在 multipart 中提交文件，无需先调用上传接口。",
  docEndpointTranscriptionNext:
    "JSON 响应读取 text，text 格式响应读取正文。需要后台识别时先 POST /v1/files，再提交 capability=asr 的任务。",
  docEndpointPronunciationTitle: "同步评测普通话或英语发音",
  docEndpointPronunciationPurpose:
    "一次提交模型名、目标文本和录音，直接获取整体评分、逐词评分以及中文声调或英文音素和重音，无需单独上传或轮询。",
  docEndpointPronunciationNext:
    "先检查 retry_recommended。为 true 时查看 audio_issues 并提示重录，否则读取 score（0–1），中文查看 words[].syllables，英文查看 words[].phones 和 stress_score。",
  docPronunciation:
    "使用 multipart/form-data，必填 model、reference_text（默认 zh 为 1–32 个汉字，language=en 为 1–200 个字符，至少一个英文字母）和 file（最长 15 秒、8–96 kHz 的单声道或双声道 PCM WAV）。",
  docEndpointTaskCreateTitle: "提交后台推理任务",
  docEndpointTaskCreatePurpose:
    "创建可持久化的图片、语音、视频或字幕任务，适合耗时调用或提交后离开页面的场景。需文件输入时先上传；202 表示接收，尚未得到推理结果。",
  docEndpointTaskCreateNext:
    "保存 id 和 request_id，再调用 GET /v1/tasks/{task_id} 轮询。文本生成使用 chat/completions。",
  docEndpointTaskListTitle: "查找和恢复任务记录",
  docEndpointTaskListPurpose:
    "分页查看自己的媒体任务，用于任务中心、页面刷新后恢复记录，或按状态筛选待处理工作。此接口只查记录，不会创建或重新执行任务。",
  docEndpointTaskListNext:
    "从 data[] 找到目标 id，再查单个任务获取最新状态或执行取消/重试；使用 total 判断是否继续分页。",
  docEndpointTaskGetTitle: "查询任务状态和结果",
  docEndpointTaskGetPurpose:
    "读取已提交任务的当前状态、进度、结果及执行错误，是异步对接的轮询接口。查询成功的 HTTP 200 不代表推理成功。",
  docEndpointTaskGetNext:
    "queued/running 时间隔轮询；succeeded 时读取 result.text 或下载 result.files；failed/cancelled 时结束等待并处理 error。",
  docEndpointTaskCancelTitle: "请求取消任务",
  docEndpointTaskCancelPurpose:
    "用户放弃操作或业务等待超时时，请求取消自己的排队/运行任务。运行中的取消是协作式操作，不等同于立即停止。",
  docEndpointTaskCancelNext:
    "继续查询原任务直到终态；检查 cancel_requested 和 execution_metadata.cancellation。远端执行或计费不保证停止。",
  docEndpointTaskRetryTitle: "用原参数创建重试任务",
  docEndpointTaskRetryPurpose:
    "为 failed/cancelled 任务重新提交同一模型和输入；用于排除故障后显式重试。它创建新任务，保留原记录，并重新校验当前权限、模型及输入文件。",
  docEndpointTaskRetryNext:
    "保存返回的新 id 并轮询新任务；输入已过期或需修改参数时，应重新上传并创建任务。远端重试可能再次计费。",
  docEndpointFileUploadTitle: "上传可复用的输入文件",
  docEndpointFileUploadPurpose:
    "将本地图片、音频、视频或文本保存为当前用户的文件资源，供异步 ASR、发音评测、图片编辑、视频和字幕任务引用。上传本身不发起推理。",
  docEndpointFileUploadNext:
    "保存返回的 id，填入下一次任务的 file_id、image_file_id 等对应字段；url 用于鉴权预览或下载。",
  docEndpointFileListTitle: "浏览当前用户的文件",
  docEndpointFileListPurpose:
    "分页查找自己尚未过期的上传文件和生成结果，适合文件选择器、重复使用输入和文件管理。这里只返回元数据，不返回文件内容。",
  docEndpointFileListNext:
    "选择 data[].id 引用到任务；需要确认单个文件时查详情，需要内容时调用对应 content 接口。",
  docEndpointFileGetTitle: "查看单个文件信息",
  docEndpointFileGetPurpose:
    "按 file_id 读取文件名、MIME 类型、大小、所属任务和过期时间，用于展示信息或检查待引用的文件是否仍可访问。不会下载文件内容。",
  docEndpointFileGetNext:
    "读取返回的 url，再调用 content 接口获取内容；过期或删除的文件返回 404，应重新上传或重新生成。",
  docEndpointFileContentTitle: "下载或预览文件内容",
  docEndpointFileContentPurpose:
    "读取已上传文件或推理产物的原始内容，供应用保存图片、播放音频、获取视频或导出字幕。结果 URL 是鉴权入口。",
  docEndpointFileContentNext:
    "在请求中携带同一用户的 API Key；根据 Content-Type 保存或播放正文，浏览器前端可先鉴权 fetch 再生成 Blob URL。",
  docEndpointFileDeleteTitle: "删除不再需要的文件",
  docEndpointFileDeletePurpose:
    "删除自己不再需要的文件及其内容，用于业务清理。删除后依赖该文件的下载链接失效，历史任务中的文件引用可能仍保留。",
  docEndpointFileDeleteNext:
    "204 表示完成且无正文；409 file_busy 时先等待引用它的排队/运行任务结束。需要继续使用的结果应先下载保存。",
  docReference: "接口详情",
  docMoreCapabilities: "更多任务类型",
  docReferenceHint:
    "展开接口查看请求参数、响应字段和任务示例。字段读取当前部署的 OpenAPI；实际可用模型及参数仍受 Adapter 配置限制。",
  docAuth:
    "所有业务接口均需 Authorization: Bearer <API Key> 或有效登录会话；会话写请求还需 X-CSRF-Token。文件和任务仅能由所有者访问。",
  docField: "字段",
  docType: "类型 / 枚举",
  docRequired: "必填",
  docYes: "是",
  docNo: "否",
  docDefault: "默认值",
  docRules: "约束 / 说明",
  docFieldHint:
    "嵌套字段的“必填”表示父对象存在时必须提供；null 表示可空。minimum/maximum 为数值范围，minLength/maxLength 为字符长度，minItems/maxItems 为数组长度。未知 JSON 字段拒绝。",
  docRequest: "请求参数",
  docNoBody: "无请求体；路径与查询参数见上表（如有）。",
  docResponse: "返回结构",
  docNoContent: "无响应体。",
  docTaskParameters: "按能力选择 parameters",
  docTaskParametersHint:
    "model 和 capability 放在顶层，parameters 中无需重复 model。ASR、编辑图片、视频和字幕所需文件须先上传至 POST /v1/files，再传入文件 ID。video/subtitle 示例模型名需替换为已配置且已授权的模型。",
  docRequestExample: "请求示例（JSON）",
  docResponseExample: "响应示例（JSON，示意 ID 与时间）",
  docResult: "成功后的 result",
  docCapability_image:
    "prompt 必填（1–8000 字符）。operation 默认 generate；edit 另需 image_file_id。Mock 仅支持 generate、256x256/512x512/1024x1024，不支持 aspect_ratio/resolution。其他尺寸和编辑能力由 Adapter 决定。",
  docCapability_tts:
    "input 必填。协议上限 100000 字符，Mock 与 v1 语音限制 4096。Mock 仅支持 alloy/echo/nova、wav、volume=1、pitch=0，输出为提示音；真实音色、格式及参数由 Adapter 决定。",
  docCapability_asr:
    "file_id 必填且须为当前用户有效的 PCM WAV。language 可选（最多 20 字符），Mock 不按语言改变结果。response_format 为 json/text（默认 json），异步查询始终返回 JSON 任务对象，文字位于 result.text。",
  docCapability_pronunciation:
    "reference_text 默认接受 1–32 个汉字，language=en 时接受 1–200 个字符，至少一个英文字母，file_id 指向当前用户上传的 PCM WAV，录音最长 15 秒。",
  docCapability_video:
    "operation：image_to_video 需 image_file_id；start_end 另需 end_image_file_id；lip_sync 需 image_file_id + audio_file_id；upscale 需 video_file_id。scale 仅 upscale 可修改；audio_start/audio_end 仅 lip_sync 可设置，单位秒且结束须晚于开始。其他操作不接受多余文件。时长、分辨率与操作须在 Adapter 支持范围内。",
  docCapability_subtitle:
    "file_id 为音频文件。text（1–100000 字符）与 text_file_id 必须且只能提供一个；text_file_id 指向当前用户上传的 UTF-8 文本。需要已配置的字幕 Adapter。",
  docResult_image:
    "{mock: boolean, files: File[]}；url/b64_json 只影响同步生图接口，任务结果始终提供文件记录。",
  docResult_tts:
    "{mock: boolean, files: File[]}；Mock 可能另有 notice。按 files[].media_type 识别实际音频格式。",
  docResult_asr: "{text: string, mock: boolean}；Mock 明确返回模拟转写。",
  docResult_pronunciation:
    "result 包含整体发音分数、逐词评分、中文声调或英文音素和重音。retry_recommended 为 true 时提示重新录音。",
  docResult_video: "{mock: false, files: File[]}；下载 files[].url 获取视频。",
  docResult_subtitle:
    "{mock: false, files: File[]}；字幕文件为 ASS，文件信息见下方 File 结构。",
  docSubmit:
    "JSON 提交成功返回 HTTP 202 和 queued 任务。202 代表已接收，执行结果需轮询；此接口不接受 chat。",
  docTaskList:
    "只列当前用户未过期的媒体任务，按创建时间倒序。status 可用 queued/running/succeeded/failed/cancelled；未知状态匹配空列表。offset 默认 0（≥0），limit 默认 50（1–200）。total 是应用筛选后、分页前的总数。",
  docTaskGet:
    "task_id 为提交响应中的 id。查询返回 HTTP 200；任务失败通过 error 字段表达。跨用户或已过期任务返回 404。",
  docCancel:
    "无需请求体，返回 HTTP 202 和当前任务。排队任务立即进入 cancelled；运行任务先置 cancel_requested=true，继续轮询到终态。终态任务保持原状态。远端任务或计费不保证停止，参见 execution_metadata.cancellation。",
  docRetry:
    "无需请求体。仅 failed/cancelled 任务可重试，否则 409 invalid_task_state。重新校验当前模型及授权，返回 HTTP 202 和新的任务 ID；原任务保留。远端服务可能再次计费。",
  docSpeech:
    "请求为 JSON；成功响应为音频二进制（audio/wav 或 audio/mpeg），不是 JSON。X-File-ID 为保存的文件 ID，Content-Disposition 提供文件名。实际支持的音色与格式由 Adapter 决定。",
  docTranscription:
    "请求为 multipart/form-data，model 和 file 必填；仅接受有效 PCM WAV。response_format 默认 json，返回 {text,mock}；text 时返回 text/plain。上传默认上限 25 MB，可由部署配置修改。",
  docChat:
    "JSON 请求。max_tokens 与 max_completion_tokens 互斥；stop 最多四个非空字符串，每项最多 128 字符。stream=false 返回 JSON，stream=true 返回 SSE：role/content 增量、finish_reason、可选 usage 和 [DONE]；流中错误返回 error 并关闭，不发送成功 [DONE]。不支持 tools、视觉输入或多候选。",
  docImage:
    "JSON 请求。Mock 仅支持 256x256/512x512/1024x1024，n 为 1–4。response_format=url 返回 file_id + 鉴权 URL；b64_json 返回 file_id + Base64。编辑图片使用异步任务。",
  docDownload:
    "成功返回文件原始二进制，Content-Type 为 File.media_type，仍需鉴权。支持视频 Range 请求；不是公开 URL。文件删除或过期返回 404。",
  docFiles:
    "文件上传使用 multipart/form-data 的 file 字段（默认上限 25 MB），支持 PNG/JPEG/WebP、PCM WAV/MP3/FLAC、MP4 和 UTF-8 文本。查询/删除限当前所有者；任务引用中的文件不可删除（409 file_busy）。列表 media_type 为精确匹配，默认 offset=0、limit=50（1–200）。",
  docModels:
    "仅返回当前凭据有权调用的已启用模型。id 是请求中的 model 名称，capability 和 operations 表示能力及操作。",
  docLifecycleHint:
    "queued → running → succeeded / failed / cancelled。progress 为 0–100，并非剩余时间承诺。result/error 未产生时为 null；时间为 UTC Unix 秒。任务与文件默认保留 7 天。execution_metadata 可包含脱敏 upstream_task_id 和 cancellation，不包含凭据。结果文件删除或过期后，历史任务仍可能保留旧引用，下载返回 404。",
  docFileStructure: "File 文件结构（示例）",
  docLifecycle: "任务状态与保留期",
  docErrors: "错误结构与状态码",
  docErrorsHint:
    "HTTP 错误统一为 {error:{message,type,param,code}}。常见状态：400 参数/分页不支持；401 未鉴权；403 权限/CSRF；404 任务、文件或模型不可见；409 状态冲突；413 文件大小；422 字段校验；429 限流（含 Retry-After）；503 Worker/资源故障；504 超时。所有响应带 X-Request-ID；API Key 的轮询也计入 RPM。",
  docFailureHint:
    '异步执行失败时，查询仍为 HTTP 200，status=failed，error 为上述内层对象；例如 {code:"mock_failure",type:"server_error",message:"Configured mock failure",param:null}。请依据稳定 code 与 request_id 诊断，不依赖 message 文案。',
  docLoadError: "接口定义加载失败，请刷新重试。",
  docEmpty: "当前 OpenAPI 中没有业务接口。",
  adapters: "适配器",
  adaptersDescription:
    "查看系统支持的接入方式、能力和配置；同一适配器可供多个模型配置复用。",
  adapterAvailabilityHint:
    "已实现表示系统已提供接入代码，不代表当前环境已就绪。真实推理仍需配置依赖、模型权重或服务连接；Mock 仅返回模拟结果。",
  adapterSearch: "搜索适配器名称",
  adapterDescription: "适配器简介",
  adapterDescriptionEmpty: "暂无适配器简介",
  adapterAllCapabilities: "全部能力",
  adapterAllKinds: "全部类型",
  adapterKind: "类型",
  adapterKind_local: "本地引擎",
  adapterKind_remote: "远程服务",
  adapterKind_mock: "Mock 模拟",
  adapterKind_template: "开发模板",
  adapterImplementation: "实现状态",
  adapterImplemented: "已实现",
  adapterOperations: "支持的操作",
  adapterCount: "共 {{count}} 个适配器",
  adapterEmpty: "暂无匹配的适配器",
  adapterDetailsLabel: "查看 {{name}} 详情",
  adapterConfigExample: "配置示例",
  adapterExampleHint:
    "示例仅展示配置格式，并非已保存的模型配置；请替换占位值，凭据通过厂商连接或环境变量引用配置。",
  adapterInputSchema: "请求参数 JSON Schema",
  adapterInputSchemaHint:
    "这是该能力的通用参数结构；具体支持范围还受适配器配置和上游服务限制。",
  adapterMockHint: "此适配器用于流程测试，输出为模拟结果，不代表真实推理能力。",
  providers: "厂商连接",
  providersDescription: "配置一次地址与密钥，供多个文本模型复用。",
  newConnection: "添加厂商连接",
  editConnection: "编辑厂商连接",
  provider: "厂商",
  providerAPIKey: "厂商 API Key",
  credentialSaved: "已配置",
  credentialMissing: "未配置",
  linkedModels: "关联模型",
  noLinkedModels: "暂无关联模型",
  deleteConnectionConfirm: "删除此厂商连接？",
  providerCredentialHint:
    "密钥加密保存，读取接口不会返回密钥。服务器需配置 MODELDock_PROVIDER_ENCRYPTION_KEY。修改连接前请卸载所有关联模型并完成任务。",
  credentialKeepHint: "留空保留现有密钥；提交后输入框会清空。",
  credentialWriteOnlyHint: "仅写入，不回显。保存不会调用厂商推理。",
  providerOfficialDocs: "厂商官方文档",
  qwenEndpointHint:
    "默认使用北京兼容入口；也可填写账号对应的地域或业务空间专属地址。",
  connectTimeout: "连接超时（秒）",
  readTimeout: "读取超时（秒）",
  providerOperationFailed: "操作失败，请检查配置后重试。",
  providerConnection: "厂商连接",
  manageConnections: "管理厂商连接",
  legacyAdapterConfig: "使用独立 Adapter 配置",
  upstreamModel: "上游模型 ID",
  upstreamModelHint:
    "填写账号可用的模型 ID；豆包也可填写推理接入点 ID。模型列表不会自动拉取。",
  tokenParameter: "上游 Token 上限字段",
  providerDefault: "按厂商默认",
  streamingOutput: "流式输出",
  providerSamplingDefaults: "使用厂商默认采样参数",
  providerError_provider_encryption_unavailable:
    "服务器未正确配置密钥加密主密钥。",
  providerError_provider_decryption_failed:
    "无法解密厂商密钥，请检查服务器主密钥。",
  providerError_provider_connection_busy:
    "请先卸载全部关联模型，并等待排队、运行和加载操作结束。",
  providerError_provider_connection_in_use:
    "连接仍有关联模型，无法删除或更换厂商。",
  providerError_provider_connection_not_found: "厂商连接不存在，请刷新页面。",
  providerError_provider_credentials_missing: "请填写有效的厂商 API Key。",
  providerError_duplicate_connection: "连接名称已存在。",
  providerError_validation_error: "配置格式不正确，请检查各字段。",
  providerError_upstream_authentication_failed:
    "厂商鉴权失败，请检查密钥和账号权限。",
  providerError_upstream_rate_limit: "厂商请求受限，请稍后重试。",
  providerError_upstream_timeout: "厂商响应超时。",
  providerError_upstream_error: "厂商请求失败。",
  providerError_upstream_invalid_response: "厂商返回了无效响应。",
  providerError_upstream_stream_incomplete: "厂商流式响应提前中断。",
  providerError_upstream_unsupported_response:
    "厂商返回了当前不支持的响应类型。",
  providerError_unsupported_parameter: "该模型不支持所提供的参数或消息排列。",
  providerError_llama_engine_missing: "Worker 尚未配置 llama-server。",
  providerError_llama_engine_load_failed:
    "本地推理引擎加载失败，请检查权重、显卡驱动和 Worker 部署。",
  providerError_model_files_missing:
    "Worker 找不到模型权重，请先下载或检查权重位置。",
  providerError_llama_weights_invalid: "模型权重不是有效的 GGUF 文件。",
  providerError_llama_engine_unavailable: "本地推理引擎已停止，请重试。",
  providerError_llama_inference_failed: "本地文本生成失败，请检查请求或重试。",
  providerError_context_length_exceeded:
    "本地模型的上下文上限为 4,096 token。请缩短输入或降低输出上限。",
  providerParameters: "请求参数",
  providerSpeechText: "语音合成文本",
  video: "视频",
  subtitle: "字幕",
  operation: "操作类型",
  generate: "文生图",
  edit: "图像编辑",
  editModel: "编辑",
  image_to_video: "图生视频",
  start_end: "首尾帧视频",
  lip_sync: "音频驱动口型",
  upscale: "视频放大",
  speech: "语音合成",
  align: "字幕对齐",
  selectFile: "选择已有文件",
  image_file_id: "输入图片",
  end_image_file_id: "尾帧图片",
  audio_file_id: "输入音频",
  video_file_id: "输入视频",
  file_id: "音频文件",
  text_file_id: "原文文件",
  subtitleText: "字幕原文",
  textSource: "原文来源",
  aspect_ratio: "宽高比例",
  resolution: "分辨率",
  duration: "时长（秒）",
  scale: "放大倍数",
  audio_start: "音频开始（秒）",
  audio_end: "音频结束（秒）",
  volume: "音量",
  pitch: "音调（半音）",
  responseFormat: "输出格式",
  remoteNotice: "远程推理可能产生费用。重试会提交新任务，可能再次计费。",
  cancelNotice: "本地停止等待不代表上游已停止执行或计费，请查看取消状态。",
  providerConfigHint:
    "只填写凭据的环境变量名称。工作流需配置 API JSON 和节点映射；远程模型使用 CPU、零本地显存。",
  configSchema: "配置 JSON Schema",
  playgroundDescription:
    "测试已授权的模型能力；Mock 结果明确标注，远程调用由 Worker 执行。",

  overview: "概览",
  models: "模型管理",
  playground: "在线测试",
  tasks: "任务中心",
  files: "文件管理",
  keys: "API Key",
  logs: "调用日志",
  users: "用户管理",
  docs: "接入文档",
  navigationMenu: "导航菜单",
  closeNavigation: "关闭导航菜单",
  settings: "个人设置",
  logout: "退出登录",
  workspace: "工作空间",
  manage: "管理",
  resources: "运行资源",
  welcome: "模型服务，尽在掌握。",
  overviewSub: "统一管理模型、资源与调用。为你的业务提供稳定的 AI 能力。",
  newModel: "添加模型",
  tryModel: "开始测试",
  todayCalls: "近 24 小时调用",
  successRate: "成功率",
  averageLatency: "平均耗时",
  pendingTasks: "进行中任务",
  modelFleet: "模型服务",
  viewAll: "查看全部",
  model: "模型",
  modelsResultCount: "共 {{count}} 个模型",
  modelsResultCount_one: "共 {{count}} 个模型",
  modelDescription: "模型简介",
  modelDescriptionPlaceholder: "简要介绍模型能力、适用场景或使用条件…",
  modelDescriptionEmpty: "暂无模型简介",
  modelMoreTypes: "更多模型类型",
  modelsEmpty: "暂无匹配的模型，请尝试其他类型或搜索条件。",
  modelSource: "模型来源",
  modelSource_local: "本地模型",
  modelSource_remote: "三方远程模型",
  modelSource_mock: "Mock 模拟",
  modelSource_unknown: "暂无法识别",
  capability: "能力",
  adapter: "适配器",
  state: "运行状态",
  actions: "操作",
  ready: "已就绪",
  unloaded: "未加载",
  loading: "加载中",
  unloading: "卸载中",
  error: "异常",
  queued: "排队中",
  running: "执行中",
  succeeded: "已完成",
  failed: "失败",
  cancelled: "已取消",
  rejected: "已拒绝",
  chat: "文本对话",
  image: "图像生成",
  tts: "语音合成",
  asr: "语音识别",
  pronunciation: "发音评测",
  pronunciationPrecision: "Pronunciada 权重版本",
  pronunciationPrecisionHint:
    "请先在「主模型下载」下载所选版本。切换已有模型前，请等待任务结束并卸载模型。",
  pronunciationLanguage: "评测语言",
  pronunciationMandarin: "普通话",
  pronunciationEnglish: "英语",
  pronunciationEnglishReference: "目标英文",
  pronunciationEnglishInvalid:
    "请输入 1–200 个字符，至少包含一个英文字母，可用数字、空格和常用英文标点。",
  pronunciationEnglishNotice:
    "Pronunciada 使用 CPU 在本地评估英语朗读，提供单词、音素和重音评分。",
  pronunciationFluency: "流利度",
  pronunciationCompleteness: "完整度",
  pronunciationStress: "重音",
  pronunciationPhones: "音素",
  pronunciationHeard: "听到 /{{sound}}/",
  pronunciationReference: "目标汉字",
  pronunciationReferenceInvalid: "请输入 1–32 个汉字。",
  pronunciationAssess: "评估发音",
  pronunciationNotice: "Pronunciada 使用 CPU 在本地评估普通话发音和声调。",
  pronunciationStartRecording: "开始录音",
  pronunciationStopRecording: "停止录音",
  pronunciationRecordingHint:
    "朗读目标文本，录音最长 15 秒。也可上传 PCM WAV。",
  pronunciationRecordingFinishing: "正在保存完整录音…",
  pronunciationRetry: "这段录音难以评估，请再读一次。",
  pronunciationOverall: "综合发音评分 {{score}}",
  pronunciationToneMismatch: "模型识别的声调与目标声调不同，可以再读一次。",
  pronunciationToneResult:
    "目标 {{expected}} · 听到 {{heard}} · 声调评分 {{score}}",
  pronunciationOmitted: "可能漏读",
  pronunciationTone1: "一声",
  pronunciationTone2: "二声",
  pronunciationTone3: "三声",
  pronunciationTone4: "四声",
  pronunciationTone5: "轻声",
  mcpGuide: "MCP 接入指南",
  enabled: "已启用",
  disabled: "已停用",
  enable: "启用",
  disable: "停用",
  load: "加载",
  unload: "卸载",
  save: "保存",
  cancel: "取消",
  delete: "删除",
  confirm: "确认",
  search: "搜索模型名称…",
  all: "全部",
  name: "名称",
  device: "运行设备",
  memory: "预计显存 (MB)",
  concurrency: "最大并发",
  timeout: "超时 (秒)",
  loadPolicy: "加载策略",
  policy_on_demand: "按需加载",
  policy_preload: "启动预加载",
  policy_resident: "永久驻留",
  policyHint_on_demand: "首次请求时加载，空闲超时后释放。",
  policyHint_preload: "启动或启用时加载一次，空闲释放后等待下次请求。",
  policyHint_resident: "启动或启用时加载，持续占用内存或显存。请先停用再卸载。",
  residentDisable: "永久驻留的模型需先停用，执行中的任务结束后会自动卸载。",
  loadBackoff: "{{seconds}} 秒后重试（{{attempt}}/3）",
  loadContactAdmin: "自动恢复已停止，请联系管理员。",
  loadStopped: "自动恢复已停止，请检查错误并手动重试。",
  idle: "空闲释放 (秒)",
  config: "Adapter 配置 (JSON)",
  virtualGPU: "虚拟 GPU",
  realGPU: "真实 GPU",
  gpuUnavailable: "GPU 探测未就绪，请检查 Worker 的驱动、设备透传和语音依赖。",
  gpuConfigHint:
    "CPU 或 NVIDIA CUDA；GPU 需启用 Worker GPU 支持并填写大于零的显存预算。cuda:N 是 Worker 可见设备的逻辑编号。",
  mockNotice: "模拟运行环境",
  mockDescription:
    "默认 Mock 模型返回模拟结果；virtual:0 为模拟显存。启用 CUDA 后可查看真实 GPU 指标。",
  runtimeOnline: "Runtime 在线",
  runtimeOffline: "Runtime 离线",
  allocated: "已分配",
  available: "可用",
  loadedModels: "已加载模型",
  activeRequests: "在途请求",
  lastUsed: "最近调用",
  lastError: "错误详情",
  noError: "暂无错误",
  username: "用户名",
  password: "密码",
  signIn: "登录工作台",
  loginTitle: "让每一种模型，都有统一的接口。",
  loginSub: "你的本地 AI 服务基础设施。从文本到图像，从声音到更多可能。",
  loginHelp: "使用部署时配置的管理员账号登录。普通用户请联系管理员开通。",
  loginWelcome: "欢迎回来",
  loginCaption: "登录 ModelDock，管理你的模型服务。",
  createKey: "创建 API Key",
  editKey: "编辑 API Key",
  keyName: "Key 名称",
  modelAccess: "模型权限",
  rpm: "每分钟请求上限",
  expires: "过期时间",
  never: "永不过期",
  revoked: "已撤销",
  active: "有效",
  revoke: "撤销",
  secretTitle: "请立即保存你的 API Key",
  secretHint: "此密钥仅展示一次。关闭后无法再次查看，请保存在安全的位置。",
  copy: "复制",
  copied: "已复制",
  createUser: "添加用户",
  role: "角色",
  admin: "管理员",
  user: "普通用户",
  resetPassword: "重置密码",
  newPassword: "新密码",
  currentPassword: "当前密码",
  changePassword: "修改密码",
  passwordHint: "至少 12 个字符",
  changePasswordHint: "修改后将退出所有登录会话，请重新登录。",
  requestId: "请求 ID",
  time: "时间",
  usage: "用量",
  errorCode: "错误码",
  logsHint: "仅记录调用元数据；完整提示词、响应和音频内容不写入日志。",
  filter: "筛选",
  dateRange: "时间范围",
  taskId: "任务 ID",
  taskDuration: "耗时（含排队）",
  progress: "进度",
  result: "结果",
  details: "详情",
  retry: "重试",
  cancelTask: "取消任务",
  taskHint: "异步任务在独立 Worker 中执行，刷新页面不影响任务运行。",
  filename: "文件名",
  size: "大小",
  type: "类型",
  download: "下载",
  preview: "预览",
  upload: "上传文件",
  fileHint:
    "文件默认保留 7 天。支持图像、音频、视频和 UTF-8 文本；文件访问需鉴权。",
  created: "创建时间",
  send: "发送",
  stop: "停止生成",
  prompt: "输入内容",
  promptPlaceholder: "描述你的需求，开始一次模型调用…",
  imagePrompt: "描述你想生成的画面…",
  modelDownloads: "主模型下载",
  downloadModel: "下载模型",
  downloadHistory: "下载记录",
  modelRevision: "模型版本",
  registerDownloadedModel: "创建模型配置",
  downloadHint:
    "Worker 从 Hugging Face 下载权重并保存到本地。完成后可创建停用的模型配置。运行本地文本模型需要启用 GPU Worker，运行语音模型需要安装对应依赖。",
  llamaDownloadDetails: "{{quantization}} · 约 {{size}} GB · 默认 CUDA",
  downloadErrors: {
    download_failed: "下载失败，请检查 Worker 网络和模型源后重试。",
    download_timeout: "下载超时，可重试。",
    download_checksum_failed: "文件校验失败，临时文件已清理，请重试。",
    download_size_limit: "模型大小未知或超过下载上限。",
    download_disk_full: "磁盘空间不足。",
    download_manifest_invalid: "模型仓库缺少必要文件。",
    download_redirect_invalid: "模型源返回了不受信任的下载地址。",
    download_hub_invalid: "模型源须配置为有效的 HTTPS 地址。",
    download_path_invalid: "模型目录无效。",
    model_path_exists: "本地模型目录已存在，已有文件已保留。",
    worker_lost: "Worker 中断，请重新下载。",
    worker_stopped: "Worker 已停止，请重试。",
  },
  speechText: "合成文本",
  referenceVoice: "配置的参考音色",
  localSpeechNotice:
    "本地 {{device}} 语音模型，由 Runtime Worker 按需加载；设备或权重不可用会明确报错。",
  edgeSpeechNotice:
    "Edge 在线语音服务：文本会发送给 Microsoft，需要网络，无本地模型权重。",
  cosySpeechNotice:
    "CosyVoice 使用独立部署的服务及管理员配置的音色或参考音频，仅输出 WAV；采样率须与上游模型一致。",
  zipSpeechNotice:
    "ZipVoice 使用管理员配置的语音服务及参考音色；参考音频路径位于该服务所在机器。",
  ttsPrompt: "输入要合成的文本（Mock 模型返回提示音）…",
  selectModel: "选择模型",
  temperature: "温度",
  maxTokens: "最大 Token",
  imageSize: "图像尺寸",
  voice: "音色",
  speed: "语速",
  async: "异步任务",
  sync: "同步调用",
  submitTask: "提交任务",
  clear: "清空",
  output: "输出",
  testHint: "选择模型并发起调用，结果将在这里显示。",
  uploadHint: "选择 PCM WAV 音频文件",
  startRecording: "开始录音识别",
  stopRecording: "停止录音并完成识别",
  cancelRecording: "取消录音",
  recordingHint:
    "使用麦克风实时录音，每 5 秒分段识别并追加文字，60 秒自动停止。需要 HTTPS 或 localhost 和麦克风权限；Mock 模型仍返回模拟转写。",
  recordingStarting: "等待麦克风授权…",
  recordingProgress: "正在录音 · {{seconds}} / 60 秒",
  recordingFinishing: "正在完成剩余音频识别…",
  recordingPreview: "录音或上传音频预览",
  recordingUnsupported:
    "当前环境不支持录音，请使用支持录音的浏览器通过 HTTPS 或 localhost 访问，也可上传 WAV。",
  recordingDenied: "麦克风权限被拒绝，请在浏览器中允许访问后重试。",
  recordingNoDevice: "未找到麦克风，请连接设备后重试。",
  recordingFailed: "无法启动录音，请检查麦克风是否被占用及浏览器录音支持。",
  recordingEmpty: "没有采集到音频，请重新录音。",
  recordingInterrupted: "录音设备已断开或采集被中断，正在处理已采集音频。",
  recordingRecognitionFailed:
    "分段识别失败：{{message}}。已保留录音，可重新提交。",
  sample: "示例",
  taskSubmitted: "任务已提交，可前往任务中心查看进度。",
  mockOutput: "模拟输出",
  mockAudio: "示例提示音，并非真实语音合成",
  docsTitle: "几行代码，连接你的模型。",
  docsSub:
    "统一协议、统一鉴权。将现有客户端的 base_url 指向 ModelDock 即可开始。",
  baseURL: "服务地址",
  openAPI: "打开 Swagger",
  compatibility: "兼容范围",
  compatibilityText:
    "文本接口支持 OpenAI Chat Completions 核心字段和 SSE。不支持工具调用、视觉输入和 Responses API；不支持的参数会明确报错。Mock Token 用量为估算，远程用量来自厂商；缺失时显示零计数。",
  fileAuth: "文件 URL 同样需要 Bearer Key 或登录会话鉴权，不是公开链接。",
  noData: "暂无数据",
  operationSuccess: "操作成功",
  operationFailed: "操作失败",
  required: "请填写此项",
  invalidJSON: "请输入有效 JSON 对象",
  confirmAction: "确认执行此操作？",
  deleteHint: "此操作无法撤销。",
  theme: "外观",
  language: "语言",
  light: "浅色",
  dark: "深色",
  system: "跟随系统",
  build: "本地部署 · v0.1.0",
  version: "版本",
  mock: "模拟",
  unimplemented: "待接入",
  userAccess: "配置模型授权",
  health: "服务健康",
  database: "数据库",
  queue: "任务队列",
  worker: "推理 Worker",
  online: "在线",
  offline: "离线",
  help: "需要接入真实模型？",
  helpText: "从 Adapter 扩展指南开始，将模型接入统一服务。",
  goDocs: "查看接入文档",
  description: "说明",
  status: "状态",
  modelCount: "可用模型",
  accessDenied: "暂无访问权限",
  loadingData: "加载数据中…",
  show: "查看",
  total: "总计",
  reset: "重置",
  sessionExpired: "登录已过期，请重新登录",
  grantHint: "API Key 权限始终与当前用户授权取交集。",
  draft: "保存为草稿",
  samplePrompt: "你好，请介绍一下 ModelDock。",
  refresh: "刷新",
  notImplementedHint: "模板适配器仅可保存为停用草稿，接入真实引擎后方可运行。",
  busyEdit: "请先卸载模型并等待任务结束，再修改配置。",
  resetDone: "密码已重置，用户需重新登录。",
  modelNameHint: "业务调用使用此唯一名称，例如 custom-chat",
  choose: "选择",
  retention: "文件保留 7 天 · 日志保留 30 天",
  close: "关闭",
  userDisabled: "账号已停用",
  adminOnly: "仅管理员可管理模型配置",
  keyPrefix: "密钥前缀",
  taskResult: "任务结果",
  modelEmpty: "暂无已授权且已启用的模型，请联系管理员。",
};
const en: {
  [K in keyof typeof zh]: (typeof zh)[K] extends object
    ? Record<keyof (typeof zh)[K], string>
    : string;
} = {
  aiDocsTitle: "Connect another project’s AI",
  aiDocsDescription:
    "Give the entry URL below to the other project’s AI to read the workflow, schemas, results and examples directly. Or copy the prompt containing this URL and add your use case.",
  aiDocsCopyPrompt: "Copy AI integration prompt",
  aiDocsFull: "Full AI documentation",
  aiDocsSchema: "Business OpenAPI",
  aiDocsHandoff: "Agent handoff",
  aiDocsAccess:
    "Documents are public for integration. Model, task and file APIs still require a business key. Documentation contains no deployed secrets or user data.",
  aiDocsReachability:
    "Use a service address reachable from the target runtime; localhost in another machine or container usually is not this service. Copying the prompt grants no API access; supply the key through the target server environment.",
  aiDocsCopyFailed:
    "Could not write to the clipboard. Copy the entry URL above.",
  aiDocsPrompt:
    "Integrate ModelDock in this project, following its development instructions.\nDocumentation entry: {{entry}}\nUse case: <fill in capabilities, inputs/outputs and sync/background behavior>\n\nRead the index, agent handoff, workflow and deployed business OpenAPI.\nConfigure MODELDock_BASE_URL / MODELDock_API_KEY on the server and discover authorized models with GET /v1/models.\nImplement the needed client, business calls, task state handling and tests. Report configuration, validation evidence and missing inputs.\nDo not disclose keys, automatically repeat generation POSTs, change ModelDock administration or call paid models without authorization.\nReport missing network access, credentials, grants or requirements. Public documentation does not authorize business calls.",
  docFileUploadRules:
    "The multipart/form-data file field is required, with a default 25 MB limit. Returns HTTP 201 File metadata. The service validates formats; ASR still accepts only PCM WAV.",
  docFileListRules:
    "No request body. offset defaults to 0 (≥0), limit to 50 (1–200). media_type is an exact match. Returns {data:File[],total}, with total counted after filtering and before pagination.",
  docFileGetRules:
    "file_id comes from an upload or task result; no request body. Returns HTTP 200 File JSON metadata. Other users’ files, expired files and deleted files return 404.",
  docFileDeleteRules:
    "file_id is required; no request body. Success returns HTTP 204 with no body. Pending task references return 409 file_busy; inaccessible or expired/deleted files return 404.",
  docGuideTitle: "Integrate your application",
  docGuideIntro:
    "Follow these steps for a complete call. Administrators prepare models and grants; your application calls /v1 with a ModelDock API key. Provider credentials stay in administrator configuration.",
  docGuideReadyTitle: "Confirm model readiness and access",
  docGuideReady:
    "Ask an administrator to configure/enable the model and grant your account access. The Worker loads it on first use by default. Local models can also preload or stay resident. Check readiness in the playground. The four default Mock models exercise the integration flow.",
  docGuideKeyTitle: "Create an application key and configure authentication",
  docGuideKey:
    "Create a key on the API Key page with the required model grants; its secret is shown once. Store it in your server environment as MODELDock_API_KEY. For HTTP use the service origin below plus /v1/...; for the OpenAI SDK use origin + /v1 as base_url. Keep keys out of browser code and logs.",
  docGuideDiscoverTitle: "Discover a model and choose an endpoint",
  docGuideDiscover:
    "Call GET /v1/models with Authorization: Bearer <Key>. Use data[].id as model and choose a flow below by capability/operations. Set HTTPX base_url to the service origin so /v1 is not duplicated.",
  docGuideInputTitle: "Upload inputs when needed, then submit inference",
  docGuideInput:
    "Submit text, text-to-image and TTS directly. For async ASR and pronunciation assessment, image editing, video and subtitles, first POST /v1/files and place its id in the relevant *_file_id or file_id. For synchronous ASR and pronunciation assessment, send the file directly as multipart. Inputs must be unexpired and owned by the calling account.",
  docGuideWaitTitle: "Read a synchronous result or poll an async task",
  docGuideWait:
    "Read JSON, SSE or audio directly for synchronous calls. After async HTTP 202, save task.id and GET /v1/tasks/{task_id} about every two seconds. Read results only on succeeded; stop on failed/cancelled. Set an application deadline, honor Retry-After on 429, and budget polling against the key’s RPM.",
  docGuideResultTitle:
    "Consume results and handle cancellation, retries and cleanup",
  docGuideResult:
    "Read result.text for ASR. Download result.files[].url with authorization for image, TTS, video and subtitle jobs. On timeout/abandonment request cancel and confirm terminal state. Retry explicitly after resolving errors and poll the new id. Save needed outputs before the default seven-day retention expires; remote retries can incur another charge.",
  docGuideRoutes: "Choose endpoints for your use case",
  docGuideScenario: "Use case",
  docGuideFlow: "Call sequence and result",
  docGuideChatFlow:
    "POST /v1/chat/completions → read the complete reply or accumulate SSE text. Text does not use /v1/tasks.",
  docGuideImageFlow:
    "Text-to-image: POST /v1/images/generations → authenticated download. Background: POST /v1/tasks (capability=image) → poll → download. Upload an image first for editing.",
  docGuideSpeechFlow:
    "POST /v1/audio/speech → save/play audio bytes. Background: POST /v1/tasks (capability=tts) → poll → download audio.",
  docGuideAsrFlow:
    "Synchronous: POST /v1/audio/transcriptions with WAV. Background: upload WAV → POST /v1/tasks (capability=asr) → poll → result.text.",
  docGuidePronunciationFlow:
    "POST /v1/audio/pronunciation with the WAV and reference text for a direct score. Set language=en for English. For background assessment, upload the WAV, POST /v1/tasks (capability=pronunciation) and poll.",
  docGuideVideoFlow:
    "Upload the required images/audio/video → POST /v1/tasks (capability=video) → poll → download video. Match operation to its required inputs.",
  docGuideSubtitleFlow:
    "Upload audio, provide text or upload a text file → POST /v1/tasks (capability=subtitle) → poll → download ASS subtitles.",
  docGuideExamplesLink: "View the complete integration example",
  docGuideExampleTitle: "Complete flow: upload and async ASR",
  docGuideExampleHint:
    "This httpx example uses local input.wav: discover → upload → submit → poll with a deadline → save transcript.txt. Use your own key. mock-asr returns a fixed simulated transcript. The program never automatically retries inference.",
  docPurpose: "Purpose",
  docNextStep: "What to do next",
  docEndpointOtherTitle: "Business endpoint",
  docEndpointOtherPurpose:
    "This deployment exposes an additional endpoint. Check its parameters below and the local Swagger description.",
  docEndpointOtherNext: "Handle the result according to its response contract.",
  docEndpointModelsTitle: "List callable models",
  docEndpointModelsPurpose:
    "Before calling inference, discover enabled models available to the current key and their capabilities/operations. This reads the catalog without loading models or running inference.",
  docEndpointModelsNext:
    "Use data[].id as model in the next request (the API name, not the management UUID). For an empty list, ask the administrator to check enabled models and user/key grants.",
  docEndpointChatTitle: "Generate text or stream a conversation",
  docEndpointChatPurpose:
    "Use for text questions, summaries and conversations. Submit messages for a complete reply or set stream=true for incremental text. The caller sends conversation history on each request.",
  docEndpointChatNext:
    "Read choices[0].message.content for a regular reply. For streaming, accumulate choices[].delta.content and handle finish_reason, errors and [DONE]. Send text generation directly to this endpoint.",
  docEndpointImageTitle: "Generate images synchronously",
  docEndpointImagePurpose:
    "Generate images from prompt and wait for results in this HTTP request. Use for text-to-image calls that fit your request timeout; use async tasks for editing or longer jobs.",
  docEndpointImageNext:
    "Download data[].url with the same key, or decode data[].b64_json. For background execution use POST /v1/tasks with capability=image.",
  docEndpointSpeechTitle: "Synthesize speech synchronously",
  docEndpointSpeechPurpose:
    "Convert input text to audio for narration, reading or voice replies. This request waits and returns audio bytes directly. Mock returns a tone; real speech depends on the selected model.",
  docEndpointSpeechNext:
    "Save or play the bytes according to Content-Type. X-File-ID can be used for later file lookup. Use an async task with capability=tts for background processing.",
  docEndpointTranscriptionTitle: "Transcribe audio synchronously",
  docEndpointTranscriptionPurpose:
    "Convert a PCM WAV file into text, suitable for short clips or independent recording segments. Submit the file directly as multipart; a separate upload call is unnecessary.",
  docEndpointTranscriptionNext:
    "Read text from a JSON response or the body for text output. For background transcription, upload with POST /v1/files, then submit capability=asr.",
  docEndpointPronunciationTitle:
    "Assess Mandarin or English pronunciation synchronously",
  docEndpointPronunciationPurpose:
    "Send the model name, reference text and recording together. Receive overall and word scores plus Mandarin tones or English sounds and stress without a separate upload or polling.",
  docEndpointPronunciationNext:
    "Check retry_recommended first. If true, inspect audio_issues and ask for a new recording. Otherwise read score (0–1) and check words[].syllables for Mandarin or words[].phones and stress_score for English.",
  docPronunciation:
    "Send multipart/form-data with model, reference_text (default zh accepts 1–32 Han characters, language=en accepts 1–200 characters with at least one English letter) and file (mono or stereo PCM WAV, 8–96 kHz, up to 15 seconds). All three fields are required.",
  docEndpointTaskCreateTitle: "Submit a background inference task",
  docEndpointTaskCreatePurpose:
    "Create a durable image, speech, video or subtitle job for long calls or processing that continues after leaving the page. Upload required input files first. HTTP 202 means accepted, not completed.",
  docEndpointTaskCreateNext:
    "Save id and request_id, then poll GET /v1/tasks/{task_id}. Use chat/completions for text generation.",
  docEndpointTaskListTitle: "Find and recover task records",
  docEndpointTaskListPurpose:
    "List your media jobs for a task center, recovery after page reload, or filtering work by status. This reads records without creating or re-executing jobs.",
  docEndpointTaskListNext:
    "Take the target id from data[], then fetch the task or cancel/retry it as appropriate. Use total to determine whether more pages remain.",
  docEndpointTaskGetTitle: "Read task status and results",
  docEndpointTaskGetPurpose:
    "Read a submitted job’s current state, progress, result and execution error. This is the async polling endpoint. HTTP 200 means the query worked, not that inference succeeded.",
  docEndpointTaskGetNext:
    "Poll at intervals while queued/running. On succeeded, read result.text or download result.files. Stop waiting and handle error when failed/cancelled.",
  docEndpointTaskCancelTitle: "Request task cancellation",
  docEndpointTaskCancelPurpose:
    "Request cancellation of your queued/running job when the user abandons work or your application stops waiting. Cancellation of a running job is cooperative, not immediate.",
  docEndpointTaskCancelNext:
    "Keep querying the original task until terminal. Inspect cancel_requested and execution_metadata.cancellation; remote execution or billing may continue.",
  docEndpointTaskRetryTitle: "Create a retry using the original inputs",
  docEndpointTaskRetryPurpose:
    "Explicitly resubmit a failed/cancelled job using its original model and inputs after resolving the cause. It creates a new job, preserves the original and rechecks current grants, model and input files.",
  docEndpointTaskRetryNext:
    "Save and poll the new id. If inputs expired or parameters must change, upload again and create a fresh task. Remote retries may incur another charge.",
  docEndpointFileUploadTitle: "Upload a reusable input file",
  docEndpointFileUploadPurpose:
    "Store local image, audio, video or text as an owned file for async ASR, pronunciation assessment, image editing, video or subtitles. Uploading alone does not start inference.",
  docEndpointFileUploadNext:
    "Save the returned id and pass it as file_id, image_file_id or the appropriate task input. The url is for authenticated preview/download.",
  docEndpointFileListTitle: "Browse your files",
  docEndpointFileListPurpose:
    "Find your unexpired uploads and generated outputs for a file picker, input reuse or file management. This returns metadata, not file bytes.",
  docEndpointFileListNext:
    "Use data[].id as a task input. Fetch file details to inspect one file, or use its content endpoint to read bytes.",
  docEndpointFileGetTitle: "Inspect one file’s metadata",
  docEndpointFileGetPurpose:
    "Read filename, MIME type, size, related task and expiration by file_id. Use it to display details or check whether an input remains accessible. This does not download bytes.",
  docEndpointFileGetNext:
    "Read the returned url and call the content endpoint for bytes. Expired/deleted files return 404 and must be uploaded or generated again.",
  docEndpointFileContentTitle: "Download or preview file bytes",
  docEndpointFileContentPurpose:
    "Read raw uploaded or generated content to save images, play audio, retrieve video or export subtitles. Result URLs are authenticated endpoints.",
  docEndpointFileContentNext:
    "Send an API key belonging to the same user. Save/play the body according to Content-Type; browser clients can fetch with authorization and create a Blob URL.",
  docEndpointFileDeleteTitle: "Delete an unneeded file",
  docEndpointFileDeletePurpose:
    "Delete an owned file and its bytes when no longer needed. Its download URL becomes unavailable, although historical task records may retain the reference.",
  docEndpointFileDeleteNext:
    "HTTP 204 means deletion completed without a body. For 409 file_busy, wait for referencing queued/running jobs to finish. Download results you still need before deleting.",
  docReference: "API reference",
  docMoreCapabilities: "More task types",
  docReferenceHint:
    "Expand an endpoint for request parameters, response fields and task examples. Fields come from this deployment’s OpenAPI; model availability and supported parameters depend on adapter configuration.",
  docAuth:
    "All business endpoints require Authorization: Bearer <API Key> or a valid session. Session writes also require X-CSRF-Token. Tasks and files are scoped to their owner.",
  docField: "Field",
  docType: "Type / enum",
  docRequired: "Required",
  docYes: "Yes",
  docNo: "No",
  docDefault: "Default",
  docRules: "Constraints / notes",
  docFieldHint:
    "Nested fields marked required must be present when their parent object is provided; null means nullable. minimum/maximum constrain numbers, minLength/maxLength constrain characters, and minItems/maxItems constrain arrays. Unknown JSON fields are rejected.",
  docRequest: "Request parameters",
  docNoBody:
    "No request body. Path and query parameters are listed above when present.",
  docResponse: "Response structure",
  docNoContent: "No response body.",
  docTaskParameters: "Choose parameters by capability",
  docTaskParametersHint:
    "Keep model and capability at the top level; do not repeat model inside parameters. Upload input files with POST /v1/files and pass their IDs for ASR, image editing, video and subtitles. Replace video/subtitle example model names with configured, authorized models.",
  docRequestExample: "Request example (JSON)",
  docResponseExample: "Response example (JSON, illustrative IDs and times)",
  docResult: "Result on success",
  docCapability_image:
    "prompt is required (1–8000 characters). operation defaults to generate; edit also requires image_file_id. Mock supports only generate and 256x256/512x512/1024x1024, with no aspect_ratio/resolution. Other sizes and editing depend on the adapter.",
  docCapability_tts:
    "input is required. The protocol allows 100000 characters; Mock and v1 speech limit input to 4096. Mock supports alloy/echo/nova, wav, volume=1 and pitch=0 and produces a tone. Real voices, formats and parameters depend on the adapter.",
  docCapability_asr:
    "file_id must identify an unexpired PCM WAV owned by the current user. language is optional (up to 20 characters) and does not change Mock output. response_format accepts json/text (default json); async polling always returns a JSON task, with text in result.text.",
  docCapability_pronunciation:
    "reference_text accepts 1–32 Han characters by default or 1–200 characters with at least one English letter for language=en. file_id must identify an owned PCM WAV recording of up to 15 seconds.",
  docCapability_video:
    "operation: image_to_video requires image_file_id; start_end also requires end_image_file_id; lip_sync requires image_file_id + audio_file_id; upscale requires video_file_id. Only upscale allows a custom scale. Only lip_sync allows audio_start/audio_end, in seconds, with end after start. Other operations reject unrelated input files. Duration, resolution and operation must be supported by the adapter.",
  docCapability_subtitle:
    "file_id identifies audio. Provide exactly one of text (1–100000 characters) or text_file_id, referencing an uploaded UTF-8 text file owned by the current user. Requires a configured subtitle adapter.",
  docResult_image:
    "{mock: boolean, files: File[]}; url/b64_json affects only synchronous image responses. Tasks always return file records.",
  docResult_tts:
    "{mock: boolean, files: File[]}; Mock may also include notice. Use files[].media_type for the actual audio format.",
  docResult_asr:
    "{text: string, mock: boolean}; Mock explicitly returns a simulated transcript.",
  docResult_pronunciation:
    "The result includes overall and word scores, Mandarin tones or English phone and stress scores. Ask for another recording when retry_recommended is true.",
  docResult_video:
    "{mock: false, files: File[]}; download video from files[].url.",
  docResult_subtitle:
    "{mock: false, files: File[]}; subtitles are ASS files. See the File structure below.",
  docSubmit:
    "JSON submission returns HTTP 202 and a queued task. Acceptance does not mean execution succeeded; poll for the outcome. This endpoint does not accept chat.",
  docTaskList:
    "Lists the current user’s unexpired media tasks, newest first. status can be queued/running/succeeded/failed/cancelled; unknown statuses match no tasks. offset defaults to 0 (≥0), limit to 50 (1–200). total counts filtered tasks before pagination.",
  docTaskGet:
    "task_id is the id returned on submission. A successful query returns HTTP 200 even for a failed task; inspect error. Tasks owned by another user or expired tasks return 404.",
  docCancel:
    "No request body. Returns HTTP 202 and the current task. Queued tasks become cancelled immediately; running tasks first set cancel_requested=true. Poll until terminal. Terminal tasks keep their state. Remote execution or billing may continue; inspect execution_metadata.cancellation.",
  docRetry:
    "No request body. Only failed/cancelled tasks can be retried; other states return 409 invalid_task_state. Current model availability and grants are checked again. Returns HTTP 202 with a new task ID; the original is preserved. Remote services may charge again.",
  docSpeech:
    "JSON request; successful output is binary audio (audio/wav or audio/mpeg). X-File-ID identifies the stored file; Content-Disposition provides its filename. Supported voices and formats depend on the adapter.",
  docTranscription:
    "multipart/form-data with required model and file; only valid PCM WAV is accepted. response_format defaults to json ({text,mock}); text returns text/plain. The upload limit defaults to 25 MB and is configurable.",
  docChat:
    "JSON request. max_tokens and max_completion_tokens are mutually exclusive. stop accepts up to four nonempty strings, each up to 128 characters. stream=false returns JSON; stream=true returns SSE role/content deltas, finish_reason, optional usage and [DONE]. Stream errors emit error and close without a success [DONE]. Tools, visual inputs and multiple choices are unsupported.",
  docImage:
    "JSON request. Mock supports 256x256/512x512/1024x1024 and n=1–4. response_format=url returns file_id + authenticated URL; b64_json returns file_id + Base64. Use async tasks for image editing.",
  docDownload:
    "Returns raw file bytes with Content-Type set to File.media_type. Authorization is required; URLs are private. Video Range requests are supported. Deleted or expired files return 404.",
  docFiles:
    "Upload the file multipart/form-data field (default limit 25 MB). Supports PNG/JPEG/WebP, PCM WAV/MP3/FLAC, MP4 and UTF-8 text. Only the owner can read/delete. Pending task references prevent deletion (409 file_busy). List media_type uses exact matching; pagination defaults to offset=0, limit=50 (1–200).",
  docModels:
    "Returns enabled models callable with the current credentials. id is the model name to send in requests; capability and operations describe supported functionality.",
  docLifecycleHint:
    "queued → running → succeeded / failed / cancelled. progress is 0–100 and does not predict time remaining. result/error are null before available. Timestamps are UTC Unix seconds. Tasks and files default to seven-day retention. execution_metadata may include sanitized upstream_task_id and cancellation, never credentials. Historical tasks may retain deleted/expired file references; downloads then return 404.",
  docFileStructure: "File structure (example)",
  docLifecycle: "Task states and retention",
  docErrors: "Errors and status codes",
  docErrorsHint:
    "HTTP errors use {error:{message,type,param,code}}. Common statuses: 400 unsupported parameters/pagination; 401 authentication; 403 permission/CSRF; 404 inaccessible task/file/model; 409 state conflict; 413 file size; 422 field validation; 429 rate limit (Retry-After); 503 Worker/resources; 504 timeout. All responses include X-Request-ID; API key polling counts toward RPM.",
  docFailureHint:
    'When async execution fails, polling still returns HTTP 200 with status=failed and error set to the inner object above, e.g. {code:"mock_failure",type:"server_error",message:"Configured mock failure",param:null}. Diagnose using stable code and request_id rather than message text.',
  docLoadError: "Could not load the API definition. Refresh to retry.",
  docEmpty: "No business endpoints in the current OpenAPI.",
  adapters: "Adapters",
  adaptersDescription:
    "Browse supported integrations, capabilities and configuration. Multiple model configurations can share an adapter.",
  adapterAvailabilityHint:
    "Implemented means integration code is provided, not that this environment is ready. Real inference still requires dependencies, model weights or service connections. Mock adapters return simulated results only.",
  adapterSearch: "Search adapter names",
  adapterDescription: "Adapter description",
  adapterDescriptionEmpty: "No adapter description yet",
  adapterAllCapabilities: "All capabilities",
  adapterAllKinds: "All types",
  adapterKind: "Type",
  adapterKind_local: "Local engine",
  adapterKind_remote: "Remote service",
  adapterKind_mock: "Mock",
  adapterKind_template: "Development template",
  adapterImplementation: "Implementation",
  adapterImplemented: "Implemented",
  adapterOperations: "Supported operations",
  adapterCount: "{{count}} adapters",
  adapterEmpty: "No matching adapters",
  adapterDetailsLabel: "View {{name}} details",
  adapterConfigExample: "Configuration example",
  adapterExampleHint:
    "Examples show the configuration format, not saved model settings. Replace placeholders and configure credentials through a provider connection or environment variable reference.",
  adapterInputSchema: "Request parameter JSON Schema",
  adapterInputSchemaHint:
    "This is the shared parameter structure for the capability. Adapter configuration and upstream services may impose further restrictions.",
  adapterMockHint:
    "This adapter tests application flows with simulated output. It does not perform real inference.",
  providers: "Provider connections",
  providersDescription:
    "Configure an endpoint and credential once for multiple text models.",
  newConnection: "Add provider connection",
  editConnection: "Edit provider connection",
  provider: "Provider",
  providerAPIKey: "Provider API key",
  credentialSaved: "Configured",
  credentialMissing: "Missing",
  linkedModels: "Linked models",
  noLinkedModels: "No linked models",
  deleteConnectionConfirm: "Delete this provider connection?",
  providerCredentialHint:
    "Credentials are encrypted and never returned by read APIs. Configure MODELDock_PROVIDER_ENCRYPTION_KEY on the server. Unload all linked models and finish tasks before editing.",
  credentialKeepHint:
    "Leave blank to keep the existing key. The field is cleared after submission.",
  credentialWriteOnlyHint:
    "Write only, never returned. Saving does not run inference.",
  providerOfficialDocs: "Official provider documentation",
  qwenEndpointHint:
    "The default is the Beijing compatibility endpoint. You can enter your regional or workspace endpoint.",
  connectTimeout: "Connect timeout (seconds)",
  readTimeout: "Read timeout (seconds)",
  providerOperationFailed:
    "Operation failed. Check the configuration and retry.",
  providerConnection: "Provider connection",
  manageConnections: "Manage provider connections",
  legacyAdapterConfig: "Use standalone adapter configuration",
  upstreamModel: "Upstream model ID",
  upstreamModelHint:
    "Enter a model ID available to your account, or a Doubao endpoint ID. Model lists are not fetched automatically.",
  tokenParameter: "Upstream token limit field",
  providerDefault: "Provider default",
  streamingOutput: "Streaming output",
  providerSamplingDefaults: "Use provider sampling defaults",
  providerError_provider_encryption_unavailable:
    "The server encryption key is missing or invalid.",
  providerError_provider_decryption_failed:
    "Cannot decrypt the provider credential. Check the server encryption key.",
  providerError_provider_connection_busy:
    "Unload all linked models and wait for pending tasks and loads to finish.",
  providerError_provider_connection_in_use:
    "The connection is still referenced; deletion or changing provider is blocked.",
  providerError_provider_connection_not_found:
    "Provider connection not found. Refresh the page.",
  providerError_provider_credentials_missing: "Enter a valid provider API key.",
  providerError_duplicate_connection:
    "A connection with this name already exists.",
  providerError_validation_error: "Invalid configuration. Check the fields.",
  providerError_upstream_authentication_failed:
    "Provider authentication failed. Check the credential and account access.",
  providerError_upstream_rate_limit:
    "Provider rate limit exceeded. Retry later.",
  providerError_upstream_timeout: "The provider request timed out.",
  providerError_upstream_error: "The provider request failed.",
  providerError_upstream_invalid_response:
    "The provider returned an invalid response.",
  providerError_upstream_stream_incomplete:
    "The provider stream ended prematurely.",
  providerError_upstream_unsupported_response:
    "The provider returned an unsupported response type.",
  providerError_unsupported_parameter:
    "The model does not support the parameters or message arrangement.",
  providerError_llama_engine_missing: "Configure llama-server for the Worker.",
  providerError_llama_engine_load_failed:
    "The local engine could not load. Check the model weights, GPU driver and Worker deployment.",
  providerError_model_files_missing:
    "The Worker could not find the model weights. Download them or check their location.",
  providerError_llama_weights_invalid: "The weights are not a valid GGUF file.",
  providerError_llama_engine_unavailable:
    "The local engine stopped. Please retry.",
  providerError_llama_inference_failed:
    "Local generation failed. Check the request or retry.",
  providerError_context_length_exceeded:
    "The local model has a 4,096-token context. Shorten the input or lower the output limit.",
  providerParameters: "Request parameters",
  modelDownloads: "Model downloads",
  downloadModel: "Download model",
  downloadHistory: "Download history",
  modelRevision: "Model revision",
  registerDownloadedModel: "Create model configuration",
  downloadHint:
    "The Worker downloads weights from Hugging Face and stores them locally. When the download finishes, you can create a disabled model configuration. Enable the GPU Worker for local text models or install the required dependencies for speech models.",
  llamaDownloadDetails:
    "{{quantization}} · Approx. {{size}} GB · CUDA by default",
  downloadErrors: {
    download_failed:
      "Download failed. Check Worker connectivity and the model source, then retry.",
    download_timeout: "Download timed out. Retry to start again.",
    download_checksum_failed:
      "File checksum failed. Temporary files were removed; please retry.",
    download_size_limit: "Model size is unknown or exceeds the download limit.",
    download_disk_full: "Insufficient disk space.",
    download_manifest_invalid:
      "The model repository is missing required files.",
    download_redirect_invalid:
      "The model source returned an untrusted download URL.",
    download_hub_invalid: "Configure a valid HTTPS model hub origin.",
    download_path_invalid: "Invalid model directory.",
    model_path_exists:
      "The local model directory already exists. Existing files were preserved.",
    worker_lost: "The Worker was interrupted. Start a new download.",
    worker_stopped: "The Worker stopped. Please retry.",
  },
  providerSpeechText: "Speech text",
  video: "Video",
  subtitle: "Subtitles",
  operation: "Operation",
  generate: "Text to image",
  edit: "Image editing",
  editModel: "Edit",
  image_to_video: "Image to video",
  start_end: "Start and end frames",
  lip_sync: "Lip sync",
  upscale: "Video upscale",
  speech: "Speech synthesis",
  align: "Subtitle alignment",
  selectFile: "Select existing file",
  image_file_id: "Input image",
  end_image_file_id: "End frame",
  audio_file_id: "Input audio",
  video_file_id: "Input video",
  file_id: "Audio file",
  text_file_id: "Transcript file",
  subtitleText: "Transcript text",
  textSource: "Transcript source",
  aspect_ratio: "Aspect ratio",
  resolution: "Resolution",
  duration: "Duration (seconds)",
  scale: "Scale factor",
  audio_start: "Audio start (seconds)",
  audio_end: "Audio end (seconds)",
  volume: "Volume",
  pitch: "Pitch (semitones)",
  responseFormat: "Output format",
  remoteNotice:
    "Remote inference may incur charges. Retrying submits a new task and may incur another charge.",
  cancelNotice:
    "Stopping local waiting does not confirm that upstream execution or billing has stopped. Check cancellation status.",
  providerConfigHint:
    "Reference credentials by environment variable name only. Configure API workflow JSON and node bindings. Remote models use CPU with zero local GPU memory.",
  configSchema: "Configuration JSON Schema",
  playgroundDescription:
    "Test authorized models. Mock outputs are labeled; remote requests run in the Worker.",

  overview: "Overview",
  models: "Models",
  playground: "Playground",
  tasks: "Tasks",
  files: "Files",
  keys: "API keys",
  logs: "Request logs",
  users: "Users",
  docs: "Documentation",
  navigationMenu: "Navigation menu",
  closeNavigation: "Close navigation menu",
  settings: "Preferences",
  logout: "Sign out",
  workspace: "WORKSPACE",
  manage: "MANAGEMENT",
  resources: "Runtime resources",
  welcome: "Every model. One command center.",
  overviewSub:
    "Manage models, resources, and requests. Reliable AI infrastructure for your applications.",
  newModel: "Add model",
  tryModel: "Open playground",
  todayCalls: "Requests · last 24h",
  successRate: "Success rate",
  averageLatency: "Average latency",
  pendingTasks: "Active tasks",
  modelFleet: "Model services",
  viewAll: "View all",
  model: "Model",
  modelsResultCount: "{{count}} models",
  modelsResultCount_one: "{{count}} model",
  modelDescription: "Model description",
  modelDescriptionPlaceholder:
    "Describe capabilities, use cases or requirements…",
  modelDescriptionEmpty: "No description yet",
  modelMoreTypes: "More model types",
  modelsEmpty: "No matching models. Try another type or search term.",
  modelSource: "Model source",
  modelSource_local: "Local model",
  modelSource_remote: "Third-party remote model",
  modelSource_mock: "Mock",
  modelSource_unknown: "Unknown",
  capability: "Capability",
  adapter: "Adapter",
  state: "Runtime state",
  actions: "Actions",
  ready: "Ready",
  unloaded: "Unloaded",
  loading: "Loading",
  unloading: "Unloading",
  error: "Error",
  queued: "Queued",
  running: "Running",
  succeeded: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
  rejected: "Rejected",
  chat: "Chat",
  image: "Image generation",
  tts: "Text to speech",
  asr: "Speech recognition",
  pronunciation: "Pronunciation assessment",
  pronunciationPrecision: "Pronunciada weight version",
  pronunciationPrecisionHint:
    "Download the selected version from Model downloads. Before switching an existing model, wait for its tasks to finish and unload it.",
  pronunciationLanguage: "Assessment language",
  pronunciationMandarin: "Mandarin",
  pronunciationEnglish: "English",
  pronunciationEnglishReference: "Target English text",
  pronunciationEnglishInvalid:
    "Enter 1–200 characters with at least one English letter. Numbers, spaces and common punctuation are allowed.",
  pronunciationEnglishNotice:
    "Pronunciada assesses English locally on CPU and scores words, sounds and word stress.",
  pronunciationFluency: "Fluency",
  pronunciationCompleteness: "Completeness",
  pronunciationStress: "Word stress",
  pronunciationPhones: "Sounds",
  pronunciationHeard: "Heard /{{sound}}/",
  pronunciationReference: "Target Chinese text",
  pronunciationReferenceInvalid: "Enter 1–32 Han characters.",
  pronunciationAssess: "Assess pronunciation",
  pronunciationNotice:
    "Pronunciada assesses Mandarin pronunciation and tones locally on CPU.",
  pronunciationStartRecording: "Start recording",
  pronunciationStopRecording: "Stop recording",
  pronunciationRecordingHint:
    "Read the target text. Record for up to 15 seconds or upload a PCM WAV.",
  pronunciationRecordingFinishing: "Saving the complete recording…",
  pronunciationRetry: "This recording is hard to assess. Please read it again.",
  pronunciationOverall: "Overall pronunciation score {{score}}",
  pronunciationToneMismatch:
    "The detected tone differs from the target. Try reading it again.",
  pronunciationToneResult:
    "Expected {{expected}} · Heard {{heard}} · Tone score {{score}}",
  pronunciationOmitted: "Possibly omitted",
  pronunciationTone1: "first tone",
  pronunciationTone2: "second tone",
  pronunciationTone3: "third tone",
  pronunciationTone4: "fourth tone",
  pronunciationTone5: "neutral tone",
  mcpGuide: "MCP integration guide",
  enabled: "Enabled",
  disabled: "Disabled",
  enable: "Enable",
  disable: "Disable",
  load: "Load",
  unload: "Unload",
  save: "Save",
  cancel: "Cancel",
  delete: "Delete",
  confirm: "Confirm",
  search: "Search models…",
  all: "All",
  name: "Name",
  device: "Device",
  memory: "Estimated VRAM (MB)",
  concurrency: "Max concurrency",
  timeout: "Timeout (seconds)",
  loadPolicy: "Load policy",
  policy_on_demand: "On demand",
  policy_preload: "Preload at startup",
  policy_resident: "Keep resident",
  policyHint_on_demand:
    "Load on the first request and release after the idle timeout.",
  policyHint_preload:
    "Load once at startup or when enabled. After idle release, wait for the next request.",
  policyHint_resident:
    "Load at startup or when enabled and retain RAM or VRAM. Disable to unload.",
  residentDisable:
    "Disable this resident model to unload it after active requests finish.",
  loadBackoff: "Retry {{attempt}}/3 in {{seconds}} s",
  loadContactAdmin: "Automatic recovery stopped. Contact an administrator.",
  loadStopped:
    "Automatic recovery stopped. Check the error and retry manually.",
  idle: "Idle timeout (seconds)",
  config: "Adapter configuration (JSON)",
  virtualGPU: "Virtual GPU",
  realGPU: "Real GPU",
  gpuUnavailable:
    "GPU probe unavailable. Check the Worker driver, device access and speech dependencies.",
  gpuConfigHint:
    "CPU or NVIDIA CUDA. GPU requires Worker GPU support and a positive VRAM budget. cuda:N refers to the logical device visible to the Worker.",
  mockNotice: "Simulated runtime",
  mockDescription:
    "Default Mock models return simulated results; virtual:0 reports simulated VRAM. Enable CUDA to view real GPU metrics.",
  runtimeOnline: "Runtime online",
  runtimeOffline: "Runtime offline",
  allocated: "Allocated",
  available: "Available",
  loadedModels: "Loaded models",
  activeRequests: "In-flight requests",
  lastUsed: "Last request",
  lastError: "Error details",
  noError: "No errors",
  username: "Username",
  password: "Password",
  signIn: "Sign in",
  loginTitle: "One interface. Every kind of model.",
  loginSub:
    "Your local AI infrastructure. From text to images, from sound to everything next.",
  loginHelp:
    "Use the administrator account configured at deployment. Contact your administrator for a user account.",
  loginWelcome: "Welcome back",
  loginCaption: "Sign in to manage your model services.",
  createKey: "Create API key",
  editKey: "Edit API key",
  keyName: "Key name",
  modelAccess: "Model access",
  rpm: "Requests per minute",
  expires: "Expires",
  never: "Never",
  revoked: "Revoked",
  active: "Active",
  revoke: "Revoke",
  secretTitle: "Save your API key now",
  secretHint:
    "This key is only shown once. Store it securely before closing this dialog.",
  copy: "Copy",
  copied: "Copied",
  createUser: "Add user",
  role: "Role",
  admin: "Administrator",
  user: "User",
  resetPassword: "Reset password",
  newPassword: "New password",
  currentPassword: "Current password",
  changePassword: "Change password",
  passwordHint: "At least 12 characters",
  changePasswordHint:
    "All sessions will be signed out. Sign in again after changing your password.",
  requestId: "Request ID",
  time: "Time",
  usage: "Usage",
  errorCode: "Error code",
  logsHint:
    "Only request metadata is recorded. Full prompts, responses and audio contents are excluded from logs.",
  filter: "Filter",
  dateRange: "Date range",
  taskId: "Task ID",
  taskDuration: "Duration (incl. queue time)",
  progress: "Progress",
  result: "Result",
  details: "Details",
  retry: "Retry",
  cancelTask: "Cancel task",
  taskHint:
    "Tasks run in an independent Worker and continue when this page is refreshed.",
  filename: "Filename",
  size: "Size",
  type: "Type",
  download: "Download",
  preview: "Preview",
  upload: "Upload file",
  fileHint:
    "Files are retained for 7 days. Supports images, audio, video and UTF-8 text. Downloads require authorization.",
  created: "Created",
  send: "Send",
  stop: "Stop generating",
  prompt: "Input",
  promptPlaceholder: "Describe your request to start a model call…",
  imagePrompt: "Describe the image to generate…",
  speechText: "Speech text",
  referenceVoice: "Configured reference voice",
  localSpeechNotice:
    "Local {{device}} speech model, loaded on demand by the Runtime Worker. Unavailable devices or weights return an explicit error.",
  edgeSpeechNotice:
    "Edge online speech: text is sent to Microsoft. Network access is required; there are no local model weights.",
  cosySpeechNotice:
    "CosyVoice uses a separately deployed service and configured speakers or reference audio. WAV only; the sample rate must match the upstream model.",
  zipSpeechNotice:
    "ZipVoice uses the configured speech service and reference voice. The reference audio path belongs to that service host.",
  ttsPrompt: "Enter text (Mock models return a sample tone)…",
  selectModel: "Select model",
  temperature: "Temperature",
  maxTokens: "Max tokens",
  imageSize: "Image size",
  voice: "Voice",
  speed: "Speed",
  async: "Async task",
  sync: "Synchronous",
  submitTask: "Submit task",
  clear: "Clear",
  output: "Output",
  testHint: "Choose a model and send a request. Results will appear here.",
  uploadHint: "Choose a PCM WAV audio file",
  startRecording: "Start live recording",
  stopRecording: "Stop and finish recognition",
  cancelRecording: "Cancel recording",
  recordingHint:
    "Record with your microphone; transcribe and append text every 5 seconds, with an automatic stop at 60 seconds. Requires HTTPS or localhost and microphone permission. Mock models still return simulated transcripts.",
  recordingStarting: "Waiting for microphone permission…",
  recordingProgress: "Recording · {{seconds}} / 60 seconds",
  recordingFinishing: "Transcribing remaining audio…",
  recordingPreview: "Recorded or uploaded audio preview",
  recordingUnsupported:
    "Recording is unavailable. Use a supported browser over HTTPS or localhost, or upload a WAV file.",
  recordingDenied:
    "Microphone access was denied. Allow access in your browser and try again.",
  recordingNoDevice: "No microphone found. Connect a device and try again.",
  recordingFailed:
    "Could not start recording. Check microphone availability and browser recording support.",
  recordingEmpty: "No audio was captured. Please record again.",
  recordingInterrupted:
    "The recording device disconnected or capture was interrupted. Processing captured audio.",
  recordingRecognitionFailed:
    "Segment recognition failed: {{message}}. Your recording is available to submit again.",
  sample: "Example",
  taskSubmitted: "Task submitted. View progress in the task center.",
  mockOutput: "Simulated output",
  mockAudio: "Sample tone, not synthesized speech",
  docsTitle: "A few lines. All your models.",
  docsSub:
    "One protocol, one authentication flow. Point your existing client at ModelDock to start.",
  baseURL: "Base URL",
  openAPI: "Open Swagger",
  compatibility: "Compatibility",
  compatibilityText:
    "Supports core OpenAI Chat Completions fields and SSE. Tools, vision and Responses API are unsupported and rejected explicitly. Mock token counts are estimates; remote usage comes from the provider, or zero when unavailable.",
  fileAuth:
    "File URLs require a Bearer key or session authentication. They are not public links.",
  noData: "No data yet",
  operationSuccess: "Done",
  operationFailed: "Operation failed",
  required: "This field is required",
  invalidJSON: "Enter a valid JSON object",
  confirmAction: "Confirm this operation?",
  deleteHint: "This cannot be undone.",
  theme: "Appearance",
  language: "Language",
  light: "Light",
  dark: "Dark",
  system: "System",
  build: "Self-hosted · v0.1.0",
  version: "Version",
  mock: "Mock",
  unimplemented: "Not implemented",
  userAccess: "Model grants",
  health: "Service health",
  database: "Database",
  queue: "Task queue",
  worker: "Runtime Worker",
  online: "Online",
  offline: "Offline",
  help: "Ready for a real model?",
  helpText: "Start with the Adapter guide to connect your inference engine.",
  goDocs: "Read documentation",
  description: "Description",
  status: "Status",
  modelCount: "Available models",
  accessDenied: "Access denied",
  loadingData: "Loading…",
  show: "View",
  total: "Total",
  reset: "Reset",
  sessionExpired: "Session expired. Please sign in again.",
  grantHint:
    "API key access is always intersected with the current user’s grants.",
  draft: "Save as draft",
  samplePrompt: "Hello, please introduce ModelDock.",
  refresh: "Refresh",
  notImplementedHint:
    "Template adapters can only be saved as disabled drafts until an engine is implemented.",
  busyEdit: "Unload the model and finish pending tasks before editing.",
  resetDone: "Password reset. The user must sign in again.",
  modelNameHint: "Unique API name, for example custom-chat",
  choose: "Choose",
  retention: "Files: 7 days · Logs: 30 days",
  close: "Close",
  userDisabled: "Account disabled",
  adminOnly: "Only administrators can manage model configurations",
  keyPrefix: "Key prefix",
  taskResult: "Task result",
  modelEmpty: "No enabled models are authorized. Contact your administrator.",
};
void i18n.use(initReactI18next).init({
  resources: { zh: { translation: zh }, en: { translation: en } },
  lng: localStorage.getItem("modeldock.language") || "zh",
  fallbackLng: "zh",
  interpolation: { escapeValue: false },
});
export default i18n;
