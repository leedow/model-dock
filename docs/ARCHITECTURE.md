# 架构与关键语义

## 控制面与执行面

FastAPI 是无模型实例的协议入口，提供管理会话、业务 Key、授权检查和标准化接口。Runtime Worker 是单机部署中的模型实例唯一所有者；独立异步协程处理命令、推理、心跳和维护，因此长调用不会阻塞 API 或资源状态查询。

PostgreSQL 保存用户、模型、授权、会话摘要、Key 摘要、任务、Outbox、文件元数据和调用元数据。文件内容在共享卷。Redis 保存有时限的租约、资源快照、速率计数、命令流和任务增量流，不承担唯一的任务持久化。

## 提交、消费与恢复

1. API 在同一事务中提交 queued 任务和 Outbox。同步 ASR 与发音评测的录音记录随任务提交。提交后立即通过 Redis Streams 发送通知，通知失败不会撤销任务。
2. Redis 通知唤醒 Worker，Worker 一次读取当前未投递的 Outbox 调度信息。每秒核对数据库中的 queued ID 与内存队列，分批补取缺失任务的调度信息，即使原 Outbox 已投递或清理也能恢复领取事务回滚的任务。每轮先登记全部候选任务，再按模型分配名额，最后分批确认本轮读取的 Outbox。取消先写数据库再通知，另有每秒检查。
3. 每个模型按可用名额调度。同步及流式接口为 realtime，后台提交与重试为 background，各类按创建时间排序。两类都排队时连续调度 8 个实时请求后给后台 1 次机会。后台等待满 30 秒时优先获得下一名额，持续超龄积压时两类交替。已经执行的推理不会被抢占。本地语音引擎每进程仅允许一个调用。
4. 取得名额后通过条件更新 queued → running 领取任务，重复通知不会重复推理。模型超时从任务创建时计算，包含排队、加载与推理。同步调用另有 10 秒响应余量。
5. Worker 提交终态后发布 done、error 或 cancelled 事件，然后写调用日志。API 从 0-0 读取任务流，有 delta 就转发，终态事件到达后读库确认。阻塞空读约 1 秒时查库兜底。非流式等待发生传输异常时临时轮询数据库。SSE 传输错误会返回结构化错误并请求取消。
6. 重启后恢复 queued 任务及调度类别，把前任 running 标记为 worker_lost，不自动重复调用上游。

The API commits each task with an outbox row before waking the Worker. A one-second sweep reconciles queued IDs with the in-memory queues, including rolled-back claims whose notifications were already acknowledged. The Worker registers all candidates from the same snapshot before assigning slots and claiming tasks. Sync and streaming calls have priority over background submissions and retries, with FIFO ordering per class. A waiting background job gets a turn after eight interactive admissions or 30 seconds of waiting. Under sustained aging the classes alternate. The timeout includes queueing, loading and inference. A restart recovers queued jobs and fails interrupted jobs without replaying external side effects.

The Worker commits results before sending terminal events. The API reads each task stream from the beginning, forwards deltas directly and checks the database on a terminal event or an idle read. Non-streaming waits fall back to polling during a transport failure. Disconnects request cooperative cancellation.

Redis 命令流有界保留；数据库 queued 扫描负责重启恢复。文本事件流保留一小时、限制长度，用于在线增量读取，不是聊天历史接口。每个任务独立事件流避免跨用户串流，业务客户端只能经所有权校验后的 HTTP 接口访问。

租约默认 20 秒、每秒续约。续约失败达到半个租约周期后 Worker 停止接单并协作取消本地调用。终态更新校验任务 Worker ID，避免已失联执行者覆盖新状态。v1 不支持不可取消的阻塞引擎；接入此类引擎须使用可终止的专用进程并实现设备级 fencing。

## 模型状态与资源

启用状态决定是否接受新调用，运行状态决定是否已有实例。模型独立管理加载和卸载。分配名额时增加活跃引用，完成清理后释放。已加载的模型可以在其他模型启动期间继续推理。每台设备独立核算加载中的显存预留与已加载实例，实际引擎启动在设备锁外执行。加载失败或取消释放预留。

当 CUDA 实测空闲显存和配置预算都足够，但再扣除加载预留会导致容量不足时，Worker 在设备锁外等待预留变动，重新探测后再决定是否需要回收空闲实例。停用引发的卸载在写入卸载状态时再次检查启用标记，已重新启用的模型会跳过旧排空命令。

Each model has its own lifecycle lock. Admission accounts for active references, loaded instances and pending device reservations. Slow engine startup runs outside the device lock. Failed or cancelled loads release their reservations. If the CUDA sample may already include a pending allocation, the Worker waits outside the device lock and samples again when reservations change. An unload triggered by disabling a model checks the current enabled flag atomically, so a delayed drain cannot unload a re-enabled model.

虚拟 GPU 默认 24576 MB。运行在 cpu 的模型不计入虚拟显存。资源不足时按最近使用时间释放同设备上无在途请求的非驻留模型；不足仍返回 `resource_exhausted`。维护循环仅回收空闲、无活跃请求的实例。

停用立即拒绝新提交，Worker 排空在途请求再卸载；已接收但尚未开始的调用可能因停用失败。修改运行配置要求模型未加载，且没有 queued/running 任务，防止任务悄然切换配置。

### 加载任务与恢复 / Loading and recovery

模型策略由 PostgreSQL 持久化。Worker 接管时在同一事务内更新模型的 `runtime_worker_id` 和运行状态。启动后新建的模型在首次绑定时持有行锁并核对 Redis 租约。旧 Worker 退出时仍会释放本地进程，数据库条件更新会跳过已交接的模型。控制命令与配置同事务提交，最新命令 ID 用于检查迟到的操作和加载结果。单 Worker 取得租约并启动心跳后按当前配置重建启动队列，优先加载启用的驻留模型，其次加载预加载模型。空闲释放后的预加载模型保持未加载，直到下一次请求、显式加载、重新启用或 Worker 重启。

停用排空期间暂停该模型的任务调度，待在途调用完成和卸载处理结束后再检查排队任务。巡检也会处理已停用但没有缓存实例的未完成卸载。按模型共享加载任务，每个请求按原截止时间等待，不重置超时。对于按需加载与启动预加载，Worker 按控制命令 ID 和任务创建时间向同轮排队调用返回加载错误。请求取消不会终止其他调用仍需要的加载。巡检覆盖语音子进程与 llama.cpp。驻留恢复只重建引擎，不重放推理。重试次数和截止时间写入数据库，排队任务不能跳过退避期或重试上限。

The single Worker rebuilds the startup list from persisted settings after acquiring its lease and starting the heartbeat. Residents precede preloads. Commands and configuration commit together. The latest command ID guards against stale outcomes. A separate runtime owner ID fences writes from a retiring Worker after takeover. Admission pauses during a drain, and reconciliation covers disabled models without cached engines. Queued callers share the failure of an on-demand load or preload, while later requests may retry. Callers share initialization while retaining independent deadlines. Recovery restarts a speech or llama.cpp engine without replaying inference. Retry state persists across restarts.

## 取消与保留

排队取消用数据库条件更新抢占 Worker 领取；执行中取消先置 cancel_requested，由 Worker 取消协程并调用 Adapter.cancel。只有停止后才进入 cancelled。同步超时、客户端断开及中断文本流同样请求取消。

任务与文件保留期默认 7 天，日志 30 天，每 30 秒维护一次。queued/running 输入文件不会被物理清理或手动删除；过期文件不再对新请求开放。任务结果文件已过期或手动删除时，历史任务仍可能包含旧引用，下载返回 404。

运行任务所需输入保存在 Task.payload，和日志分离。调用日志只记录元数据，不保存完整文本或音频。Worker 分批补齐缺失的终态日志，任务 ID 作为日志主键防止重复记录。已过期的任务仅在日志已写入或日志保留期已过时物理删除。等待补写期间，过期任务对用户仍不可见。

The Worker backfills missing call metadata in batches using the task ID as the log key. Expired tasks are hidden from callers and are physically deleted only after the log has been written or its retention period has elapsed.

## 扩展方向

- 新模型：注册 Adapter，并提供能力与配置 schema。
- 真实 GPU：已提供可选 CUDA ResourceProvider，独立探测子进程按逻辑设备采集实测显存；加载按设备检查空闲显存和配置预算，只回收同设备空闲模型。详见 [CUDA 部署](SPEECH.md#nvidia-gpu--cuda)。
- 对象存储：替换 FileStorage，保留 HTTP 所有权校验，不能直接暴露公共对象 URL。
- 多 Worker：增加任务路由、模型放置、设备租约和远端文件存储；不能直接将当前 Worker 副本数加大。
- 远程转发：Adapter 使用有超时的 HTTP 客户端，按明确协议转换错误及流式事件；远程模型不能宣称已释放外部 GPU。


## 共享厂商连接 / Shared provider connections

厂商连接是部署级管理员配置；模型保存可空连接外键，授权仍以模型为单位。连接密钥以 Fernet 密文独立存储，不进入模型 config、Task.payload、Outbox、Redis 事件或调用日志。API 可以加密写入，但不为校验发起上游网络请求；Worker 解析非敏感配置并将解密凭据注入客户端私有状态。

连接修改、模型绑定及任务提交先锁连接行（多个连接按 ID 排序），再锁模型行；模型绑定在等待锁期间发生变化时返回冲突，调用方刷新后重试。加载命令提交时将模型置为 loading，覆盖命令已投递但尚未执行的窗口。Worker 加载时重新读取并锁定配置。关联模型非 unloaded、有 queued/running 任务或有未投递加载命令时，禁止修改连接。Worker 重启标记历史控制 Outbox 已处理，只恢复推理任务。

Connections are administrator-managed deployment configuration. Model grants remain the authorization boundary. Credentials are encrypted separately and enter only private Worker client state. Locks are acquired in connection-ID order before model locks; stale bindings fail with a conflict. A loading reservation covers queued control commands. Restart discards historical controls while retaining existing task recovery semantics.
