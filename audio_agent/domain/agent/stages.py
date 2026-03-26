"""Agent stages 分层门面导出。

分层约定（domain 内）：
- runtime: 初始化与收尾（init/finalize）
- evaluate: 当前步评估与 best/counter/history 跟踪
- strategy: 生成候选决策（LLM / numeric / fallback）并维护策略状态
- decision: 提交候选或触发停止（含 finish / 收敛 / 触顶等）
- early_stop: 独立早停判定（达标稳定 / 长期无改进）

对外仅暴露稳定编排所需函数，避免上层直接依赖细粒度模块文件名。
"""

from .stages_commit import stage_commit_or_stop
from .stages_evaluate import stage_evaluate_and_track
from .stages_finalize import finalize_run, init_runtime, stage_try_early_stop
from .stages_strategy import stage_select_strategy_and_candidate

__all__ = [
    "init_runtime",
    "stage_evaluate_and_track",
    "stage_try_early_stop",
    "stage_select_strategy_and_candidate",
    "stage_commit_or_stop",
    "finalize_run",
]
