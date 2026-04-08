# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/backend/routes/ws.py
import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from audio_agent.observability import events as obs_events


router = APIRouter(tags=["ws"])


@router.websocket("/ws/agent")
async def ws_agent(ws: WebSocket):
    """执行 `ws_agent` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        ws (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    await ws.accept()
    await obs_events.register(ws)

    try:
        while True:
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        pass
    finally:
        await obs_events.unregister(ws)


__all__ = ["router", "ws_agent"]
