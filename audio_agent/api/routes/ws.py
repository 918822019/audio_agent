import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from audio_agent.api import events as api_events


# WebSocket 路由分组对象：
# - 通过 tags=["ws"] 让该路由在 OpenAPI 文档中归类到 ws 分组；
# - 当前文件只维护一个实时事件通道 /ws/agent。
router = APIRouter(tags=["ws"])


@router.websocket("/ws/agent")
async def ws_agent(ws: WebSocket):
    """
    Agent 实时事件 WebSocket 入口。

    参数说明：
    - ws:
      FastAPI 注入的 WebSocket 连接对象，代表一个客户端会话。

    函数职责（按执行顺序）：
    1) 接受握手（await ws.accept）；
    2) 注册连接到事件中心（api_events.register）；
    3) 维持连接存活（循环 sleep，等待服务端广播事件）；
    4) 客户端断开时捕获 WebSocketDisconnect；
    5) finally 中反注册连接，避免连接泄漏。

    设计说明：
    - 当前通道是“服务端推送型”，不主动读取客户端消息；
    - 事件实际发送由 audio_agent.api.events.notify/broadcast 完成。
    """
    # 接受 WebSocket 握手请求：
    # - 若不 accept，后续发送/注册都无意义；
    # - 该语句成功后连接进入可用状态。
    await ws.accept()

    # 把连接加入全局连接池：
    # - events 模块会维护 _connections；
    # - 后续 notify() 可向该连接推送事件。
    await api_events.register(ws)

    try:
        # 保活循环：
        # - 本函数本身不消费客户端消息；
        # - 通过 sleep 持续占用协程，直到连接断开。
        while True:
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        # 客户端主动断连是正常行为：
        # - 不需要抛错；
        # - 清理逻辑放在 finally 统一处理。
        pass
    finally:
        # 无论是正常断开还是异常退出，都确保反注册：
        # - 避免 _connections 残留无效 ws；
        # - 避免后续广播时报错或内存泄漏。
        await api_events.unregister(ws)
