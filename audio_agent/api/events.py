import asyncio
import time
import uuid
from typing import Any, Set
from fastapi import WebSocket

# =========================
# 模块级全局状态说明
# =========================
# _connections:
#   当前所有已注册的 WebSocket 连接集合。
#   每个连接对象由 FastAPI/Starlette 提供，用于 send_json 广播事件。
_connections: Set[WebSocket] = set()

# _lock:
#   用于保护 _connections 与 _loop 的并发读写。
#   由于 register/unregister/broadcast 可能并发执行，这里使用 asyncio.Lock。
_lock = asyncio.Lock()

# _loop:
#   记录“当前事件分发应优先投递到哪个事件循环”。
#   典型场景：WebSocket 在某个运行中的 loop 注册后，后台线程调用 notify()，
#   需要通过 run_coroutine_threadsafe 把协程投递回该 loop。
_loop: asyncio.AbstractEventLoop | None = None


def _normalize_event(event: Any) -> dict:
    """
    将任意输入事件归一化为统一结构，确保前后端协议稳定。

    目标统一字段：
      - event_type: 事件类型（新标准字段）
      - type:       与 event_type 同值（兼容旧前端）
      - ts:         时间戳（秒，float）
      - request_id: 请求级 ID
      - trace_id:   链路级 ID（默认与 request_id 相同）
      - source:     事件来源（默认 "api"）
      - payload:    业务内容对象（dict）

    兼容策略：
      1) 如果传入的是 dict，优先读取其中已有字段；
      2) 如果不是 dict，包装为 {"payload": event}；
      3) 若 payload 未显式提供，则把“非标准字段”自动收敛进 payload；
      4) 为兼容旧测试/旧前端，在顶层镜像部分常见字段（metrics/evaluation...）。

    参数:
      event: 任意类型。可以是 dict，也可以是字符串/对象等。

    返回:
      归一化后的标准 dict，保证可 JSON 序列化（前提是 payload 本身可序列化）。
    """
    # 生成当前时间，用于缺省 ts 填充
    now_ts = time.time()

    # 将输入统一处理为 dict 结构
    if isinstance(event, dict):
        # 注意：复制一份，避免调用方后续修改原对象影响广播内容
        raw = dict(event)
    else:
        # 非 dict 输入统一塞进 payload
        raw = {"payload": event}

    # 事件类型优先级：
    # event_type（新） > type（旧） > 默认 unknown_event
    event_type = raw.get("event_type") or raw.get("type") or "unknown_event"

    # request_id / trace_id 缺省生成策略：
    # - request_id 缺省为随机 UUID hex
    # - trace_id 缺省回退 request_id，确保链路最小可追踪
    request_id = raw.get("request_id") or uuid.uuid4().hex
    trace_id = raw.get("trace_id") or request_id

    # source 缺省值为 api，避免下游处理时出现空来源
    source = raw.get("source") or "api"

    # ts 若调用方提供则沿用，否则使用当前时间
    ts = raw.get("ts", now_ts)

    # payload 生成规则：
    # - 若 raw["payload"] 是 dict，则直接用它（最标准）
    # - 否则从 raw 中剔除标准元字段，把其余字段全部归并进 payload
    if "payload" in raw and isinstance(raw.get("payload"), dict):
        payload = raw.get("payload") or {}
    else:
        payload = {
            k: v
            for k, v in raw.items()
            if k
            not in {
                "event_type",
                "type",
                "ts",
                "request_id",
                "trace_id",
                "source",
            }
        }

    # 生成标准化对象
    normalized = {
        "event_type": str(event_type),
        "type": str(event_type),  # 向后兼容旧前端（旧前端通常读取 type）
        "ts": float(ts),
        "request_id": str(request_id),
        "trace_id": str(trace_id),
        "source": str(source),
        "payload": payload,
    }

    # =========================
    # 顶层兼容镜像字段
    # =========================
    # 设计原因：
    # 某些旧代码直接读取 data.metrics/data.evaluation 等顶层字段，
    # 而不是 data.payload.metrics。
    # 为兼容历史逻辑，这里把常见字段从 payload 镜像到顶层（若顶层尚无）。
    if "action" not in normalized and isinstance(payload.get("action"), dict):
        normalized["action"] = payload.get("action")

    for key in (
        "metrics",
        "evaluation",
        "projection",
        "result",
        "route",
        "stage",
        "fit",
        "reason",
        "error",
    ):
        if key in payload and key not in normalized:
            normalized[key] = payload[key]

    return normalized


async def register(ws: WebSocket) -> None:
    """
    注册一个新的 WebSocket 连接到广播池。

    行为：
      1) 在锁保护下把 ws 加入 _connections；
      2) 记录当前运行循环到 _loop，供 notify() 跨线程投递时优先使用。

    参数:
      ws: 已 accept 的 WebSocket 对象。
    """
    global _loop
    async with _lock:
        _connections.add(ws)
    try:
        _loop = asyncio.get_running_loop()
    except Exception:
        # 理论上在 FastAPI ws handler 中应能拿到 running loop，
        # 这里 best-effort，失败也不阻断注册流程
        pass


async def unregister(ws: WebSocket) -> None:
    """
    反注册一个 WebSocket 连接。

    行为：
      1) 在锁保护下从 _connections 移除；
      2) 若连接池清空，则重置 _loop，避免后续向已失效 loop 投递。

    参数:
      ws: 需要移除的 WebSocket 对象。
    """
    global _loop
    async with _lock:
        _connections.discard(ws)
        if not _connections:
            _loop = None


async def broadcast(event: Any) -> None:
    """
    向所有当前连接广播一条事件（JSON）。

    核心流程：
      1) 先做事件归一化，确保结构稳定；
      2) 拿到连接快照，避免发送期间持锁导致阻塞；
      3) 逐个 send_json；
      4) 对发送异常连接进行“延迟清理”（批量从连接池剔除）。

    参数:
      event: 任意事件对象（建议 dict）。

    注意:
      - 某个连接发送失败不会影响其它连接；
      - 死连接会在本次广播后清理。
    """
    normalized = _normalize_event(event)

    # 取快照：减少锁持有时间，避免并发 register/unregister 被阻塞过久
    async with _lock:
        conns = list(_connections)

    dead = []
    for ws in conns:
        try:
            await ws.send_json(normalized)
        except Exception:
            # 发送失败连接标记为 dead，稍后统一剔除
            dead.append(ws)

    if dead:
        async with _lock:
            for d in dead:
                _connections.discard(d)


def notify(event: Any) -> None:
    """
    同步上下文可调用的通知入口（线程安全 best-effort）。

    使用场景：
      - 业务代码可能在普通函数/后台线程中调用 notify(event)；
      - 该函数负责把 event 尽量投递到异步 broadcast()，并避免抛异常影响主流程。

    投递策略（按优先级）：
      1) 若存在已记录且运行中的 _loop：
         使用 run_coroutine_threadsafe(broadcast(event), _loop)
      2) 若当前线程本身已有 running loop：
         使用 create_task(broadcast(event))
      3) 都不可用：
         开 daemon 线程，内部 asyncio.run(broadcast(event))

    设计原则：
      - “尽量送达，不阻断主业务”；
      - 任一步骤异常都吞掉，不向上抛。
    """
    global _loop

    # ====================================
    # 路径 1：优先向已记录 loop 跨线程投递
    # ====================================
    if _loop is not None and _loop.is_running():
        try:
            fut = asyncio.run_coroutine_threadsafe(broadcast(event), _loop)
            try:
                # 等待极短时间，尽量让错误尽早暴露并被吞掉，避免长期悬挂
                fut.result(timeout=0.5)
            except Exception:
                pass
            return
        except Exception:
            pass

    # ====================================
    # 路径 2：当前线程已有运行中 loop
    # ====================================
    try:
        loop = asyncio.get_running_loop()
        task = loop.create_task(broadcast(event))

        # 给 task 挂一个 done callback，吞掉潜在异常，避免 "Task exception was never retrieved"
        def _swallow_task_error(t: asyncio.Task):
            try:
                t.result()
            except Exception:
                pass

        task.add_done_callback(_swallow_task_error)

        # 尝试轻量唤醒 loop（best-effort）
        if not task.done():
            try:
                loop.call_soon_threadsafe(lambda: None)
            except Exception:
                pass
        return
    except Exception:
        pass

    # ====================================
    # 路径 3：无 loop，开线程临时运行
    # ====================================
    def _run_in_thread():
        try:
            asyncio.run(broadcast(event))
        except Exception:
            pass

    try:
        import threading

        t = threading.Thread(target=_run_in_thread, daemon=True)
        t.start()
        # 最多等待 0.5s，避免 notify 长时间阻塞调用方
        t.join(timeout=0.5)
    except Exception:
        pass
