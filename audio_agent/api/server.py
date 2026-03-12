from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from audio_agent.app import Application

app = FastAPI(title="Audio Agent API")

# 允许前端在本地开发时访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 简单控制器实例（示例；可替换为真实实现）
controller = Application(hardware=None, analysis=None, decision=None)
_state = {"status": "stopped"}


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
