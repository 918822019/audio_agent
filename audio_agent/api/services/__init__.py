# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/services/__init__.py
"""Services 高层统一入口（业务侧推荐从这里导入）。"""

import sys
from importlib import import_module
from typing import Any, Protocol, cast

from audio_agent.api.services.tuning import judge_agent_ab
from audio_agent.api.services.tuning import make_ab_judge_result
from audio_agent.api.services.tuning import parse_agent_prompt
from audio_agent.api.services.tuning import run_audio_tune
from audio_agent.api.services.tuning import run_agent_tune
from audio_agent.api.services.tuning.compat import service as tuning_service

# 第一阶段：工具调用 Schema 生成器（便捷重导出）
from audio_agent.api.services.tuning.tools.tool_calling import (
    ToolCallingSchemaGenerator,
    LLMToolIntegration,
)

tool_calling = import_module("audio_agent.api.services.tuning.tools.tool_calling")


    """执行 `TuningServicePort` 相关逻辑。自动生成注释，请校验并补充。
    """运行audio tune。自动生成注释，请校验并补充。
    
    Args:
        **kwargs (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    """

    """执行 `make_ab_judge_result` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        **kwargs (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    def make_ab_judge_result(self, **kwargs: Any) -> dict[str, Any]: ...


class ModuleTuningServiceAdapter:
    """兼容适配器：将 module-like 对象包装为服务端口。"""

    def __init__(self, module: Any) -> None:
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            module (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        self._module = module

    def run_audio_tune(self, **kwargs: Any) -> dict[str, Any]:
        """运行audio tune。自动生成注释，请校验并补充。
        
        Args:
            **kwargs (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        return self._module.run_audio_tune(**kwargs)

    def make_ab_judge_result(self, **kwargs: Any) -> dict[str, Any]:
        """执行 `make_ab_judge_result` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            **kwargs (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        return self._module.make_ab_judge_result(**kwargs)


def _default_tuning_service() -> TuningServicePort:
    """执行 `_default_tuning_service` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    from audio_agent.api.services.tuning.compat import (
        service as tuning_service_impl,
    )

    return cast(TuningServicePort, tuning_service_impl)


_tuning_service_port: TuningServicePort | None = None


def get_tuning_service() -> TuningServicePort:
    """获取tuning service。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    global _tuning_service_port
    if _tuning_service_port is None:
        _tuning_service_port = _default_tuning_service()
    return _tuning_service_port


def set_tuning_service(service: TuningServicePort) -> None:
    """设置tuning service。自动生成注释，请校验并补充。
    
    Args:
        service (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    global _tuning_service_port
    _tuning_service_port = service


def reset_tuning_service() -> None:
    """执行 `reset_tuning_service` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    global _tuning_service_port
    _tuning_service_port = _default_tuning_service()


sys.modules.setdefault(__name__ + ".tuning_service", tuning_service)
sys.modules.setdefault(__name__ + ".tool_calling", tool_calling)
tuning_port = sys.modules[__name__]
sys.modules.setdefault(__name__ + ".tuning_port", tuning_port)

__all__ = [
    "run_agent_tune",
    "run_audio_tune",
    "parse_agent_prompt",
    "judge_agent_ab",
    "make_ab_judge_result",
    "tuning_service",
    "TuningServicePort",
    "ModuleTuningServiceAdapter",
    "get_tuning_service",
    "set_tuning_service",
    "reset_tuning_service",
    "tuning_port",
    "tool_calling",
    "ToolCallingSchemaGenerator",
    "LLMToolIntegration",
]
