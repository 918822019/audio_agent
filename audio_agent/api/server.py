from fastapi import FastAPI
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
from audio_agent.app import Application
from . import events as api_events

app = FastAPI(title="Audio Agent API")

# 允许前端在本地开发时访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# 尝试构造一个可用的硬件后端（优先级：sounddevice -> coreaudio -> windows），以便 UI 能展示 probe 信息。
def _make_hardware_backend():
    # 懒加载各后端，按可用性尝试实例化
    backends = [
        "audio_agent.hardware.backends.sounddevice_backend.SoundDeviceBackend",
        "audio_agent.hardware.backends.coreaudio_backend.CoreAudioBackend",
        "audio_agent.hardware.backends.windows_backend.WindowsBackend",
    ]
    for b in backends:
        try:
            module_path, cls_name = b.rsplit(".", 1)
            mod = __import__(module_path, fromlist=[cls_name])
            cls = getattr(mod, cls_name)
            try:
                inst = cls()
                return inst
            except Exception:
                continue
        except Exception:
            continue
    return None


hw = _make_hardware_backend()
controller = Application(hardware=hw, analysis=None, decision=None)
_state = {"status": "stopped"}

# 挂载前端静态文件：向上查找最近的 `frontend` 目录并挂载到根路径
frontend_dir = None
try:
    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / "frontend"
        if candidate.exists() and candidate.is_dir():
            frontend_dir = candidate
            break
except Exception:
    frontend_dir = None

if frontend_dir is not None:
    # 将静态资源挂载到 /static，避免覆盖 API 路径
    app.mount(
        "/static", StaticFiles(directory=str(frontend_dir), html=True), name="frontend"
    )

    # 根路径返回 index.html
    @app.get("/")
    async def root_index():
        index_file = frontend_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return {"ok": False, "error": "index not found"}


@app.post("/api/start")
async def start_agent():
    try:
        controller.start()
        _state["status"] = "running"
        return {"status": "running"}
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/stop")
async def stop_agent():
    try:
        controller.stop()
        _state["status"] = "stopped"
        return {"status": "stopped"}
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/status")
async def status():
    return {"status": _state.get("status", "unknown")}


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.get("/api/hardware")
async def hardware_info():
    # 返回更详细的诊断信息，帮助定位 probe 失败的原因
    try:
        backend = getattr(controller, "hardware", None)
        decision = getattr(controller, "decision", None)

        diag = {
            "backend_present": backend is not None,
            "backend_class": None,
            "backend_probe_cached": None,
            "decision_hw_info": None,
            "probe_via_controller": None,
        }

        if backend is not None:
            try:
                diag["backend_class"] = (
                    f"{type(backend).__module__}.{type(backend).__name__}"
                )
            except Exception:
                diag["backend_class"] = str(type(backend))
            try:
                diag["backend_probe_cached"] = getattr(backend, "probe_info", None)
            except Exception as e:
                diag["backend_probe_cached"] = {"error": str(e)}

        if decision is not None:
            try:
                diag["decision_hw_info"] = getattr(decision, "hw_info", None)
            except Exception as e:
                diag["decision_hw_info"] = {"error": str(e)}

        try:
            diag["probe_via_controller"] = (
                controller.probe_info() if hasattr(controller, "probe_info") else None
            )
        except Exception as e:
            diag["probe_via_controller"] = {"error": str(e)}

        # 向后兼容：同时返回简洁的 `hardware` 字段（如果能获取到 probe 数据）
        hardware_brief = (
            diag.get("probe_via_controller") or diag.get("backend_probe_cached") or None
        )
        return {"ok": True, "hardware": hardware_brief, "diagnostic": diag}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/logs")
async def get_logs(limit: int = 200):
    try:
        if hasattr(controller, "get_logs"):
            return {"ok": True, "logs": controller.get_logs(limit)}
        return {"ok": False, "error": "logs not available"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/logs/clear")
async def clear_logs():
    try:
        if hasattr(controller, "clear_logs"):
            controller.clear_logs()
            return {"ok": True}
        return {"ok": False, "error": "clear not available"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/decision/capabilities")
async def decision_capabilities():
    try:
        decision = getattr(controller, "decision", None)
        if decision is None:
            return {"ok": False, "error": "decision not available"}
        return {"ok": True, "capabilities": getattr(decision, "capabilities", None)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/decision/hw_info")
async def decision_hw_info():
    try:
        decision = getattr(controller, "decision", None)
        if decision is None:
            return {"ok": False, "error": "decision not available"}
        return {"ok": True, "hw_info": getattr(decision, "hw_info", None)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/decision/actions")
async def decision_actions():
    try:
        decision = getattr(controller, "decision", None)
        if decision is None:
            return {"ok": False, "error": "decision not available"}
        executor = getattr(decision, "executor", None)
        if executor is None:
            return {"ok": False, "error": "executor not available"}
        actions = []
        for a in getattr(executor, "history", []):
            try:
                actions.append({"name": a.name, "params": a.params})
            except Exception:
                actions.append({"repr": str(a)})
        return {"ok": True, "actions": actions}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/decision/execute")
async def decision_execute(action: dict):
    try:
        decision = getattr(controller, "decision", None)
        if decision is None:
            return {"ok": False, "error": "decision not available"}
        executor = getattr(decision, "executor", None)
        if executor is None:
            return {"ok": False, "error": "executor not available"}
        res = executor.execute(action)
        return {
            "ok": True,
            "result": {
                "name": getattr(res, "name", None),
                "params": getattr(res, "params", None),
            },
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.websocket("/ws/agent")
async def ws_agent(websocket: WebSocket):
    await websocket.accept()
    await api_events.register(websocket)
    try:
        while True:
            try:
                # keep connection alive; ignore client messages
                await websocket.receive_text()
            except WebSocketDisconnect:
                break
            except Exception:
                # ignore non-disconnect exceptions and continue
                await asyncio.sleep(0.1)
    finally:
        await api_events.unregister(websocket)
