from typing import Dict, Any, List
import asyncio

try:
    from audio_agent.api.events import notify
except Exception:
    notify = None


class Action:
    def __init__(self, name: str, params: Dict[str, Any] = None):
        self.name = name
        self.params = params or {}

    def __repr__(self):
        return f"Action(name={self.name!r}, params={self.params!r})"


class ActionExecutor:
    """简单执行器：将动作记录并可在真实系统中扩展执行逻辑。"""

    def __init__(self):
        self.history: List[Action] = []

    def execute(self, action: Dict[str, Any]) -> Action:
        a = Action(action.get("name", "unnamed"), action.get("params", {}))
        # 在这里可以添加真实执行逻辑（API 调用、系统命令等）
        self.history.append(a)
        # broadcast execution event if notifier available
        try:
            if notify is not None:
                notify(
                    {
                        "type": "action_executed",
                        "action": {"name": a.name, "params": a.params},
                    }
                )
        except Exception:
            pass
        return a
