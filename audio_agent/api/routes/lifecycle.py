from fastapi import APIRouter

from audio_agent.api.state import _err, get_store

router = APIRouter(tags=["lifecycle"])


def _store_controller_and_state():
    store = get_store()
    return store.controller, store.state


@router.post("/api/start", summary="启动 Agent", description="启动应用生命周期（尝试打开硬件流并进入 running 状态）。")
async def start_agent():
    controller, state = _store_controller_and_state()
    try:
        controller.start()
        state["status"] = "running"
        return {"status": "running"}
    except Exception as e:
        return {"error": str(e)}


@router.post("/api/stop", summary="停止 Agent", description="停止应用生命周期（尝试关闭硬件流并进入 stopped 状态）。")
async def stop_agent():
    controller, state = _store_controller_and_state()
    try:
        controller.stop()
        state["status"] = "stopped"
        return {"status": "stopped"}
    except Exception as e:
        return {"error": str(e)}


@router.get("/api/status", summary="读取运行状态", description="返回当前 Agent 状态：running / stopped / unknown。")
async def status():
    _, state = _store_controller_and_state()
    return {"status": state.get("status", "unknown")}


@router.get("/api/health", summary="健康检查", description="用于探活与网关检测，返回 `ok=true` 表示服务可达。", tags=["system"])
async def health():
    return {"ok": True}


@router.get("/api/logs", summary="读取内存日志", description="读取 Application 环形缓冲中的最近日志（按时间倒序）。", tags=["system"])
async def get_logs(limit: int = 200):
    controller, _ = _store_controller_and_state()
    try:
        logs = controller.get_logs(limit=limit) if hasattr(controller, "get_logs") else []
        return {"ok": True, "logs": logs}
    except Exception as e:
        return _err("logs_get_failed", str(e))


@router.post("/api/logs/clear", summary="清空内存日志", description="清空 Application 环形缓冲日志，不影响外部日志文件。", tags=["system"])
async def clear_logs():
    controller, _ = _store_controller_and_state()
    try:
        if hasattr(controller, "clear_logs"):
            controller.clear_logs()
        return {"ok": True}
    except Exception as e:
        return _err("logs_clear_failed", str(e))
