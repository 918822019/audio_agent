# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/decision/decision_demo.py
import sys
from pathlib import Path


# 函数 `_ensure_project_root_on_path`：自动注释模板，需补充详细说明（Google 风格）。
def _ensure_project_root_on_path() -> None:
    project_root = Path(__file__).resolve().parents[2]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


_ensure_project_root_on_path()

# 简单示例：当 RMS 超过阈值或延迟过高触发动作


# 函数 `main`：自动注释模板，需补充详细说明（Google 风格）。
def main():
    from audio_agent.decision import (
        DecisionEngine,
        Rule,
        RuleSet,
        SimplePolicy,
    )

    rules = RuleSet()

    # 当 RMS < -60 dB 时，标记为静音（示例）
    rules.add(
        Rule(
            name="low_rms",
            predicate=lambda m: m.get("rms_db", -999) < -60,
            action={
                "name": "mark_silent",
                "params": {"reason": "low_rms"},
                "priority": 10,
            },
        )
    )

    # 当延迟大于 0.1s 时，触发重新同步动作
    rules.add(
        Rule(
            name="high_latency",
            predicate=lambda m: m.get("latency_s", 0) > 0.1,
            action={
                "name": "resync",
                "params": {"method": "delay_compensation"},
                "priority": 20,
            },
        )
    )

    engine = DecisionEngine(rules=rules, policy=SimplePolicy(max_actions=2))

    metrics = {
        "rms_db": -70.0,
        "latency_s": 0.12,
    }

    actions = engine.process(metrics)
    print("Executed actions:", actions)


if __name__ == "__main__":
    main()
