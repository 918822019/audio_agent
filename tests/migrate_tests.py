#!/usr/bin/env python3
# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/migrate_tests.py
"""迁移 tests 到分层目录的脚本。

用法:
  - Dry run: python tests/migrate_tests.py --dry-run
  - 实际迁移: python tests/migrate_tests.py --apply
"""
from __future__ import annotations
import argparse
import shutil
from pathlib import Path
from typing import Dict, List, Tuple


ROOT = Path(__file__).resolve().parent

MAPPING: Dict[str, str] = {
    # 单元测试
    "test_decision_engine.py": "unit/test_decision_engine.py",
    "test_context_aware_policy.py": "unit/test_context_aware_policy.py",
    "test_decision_engine_history_semantics.py": "unit/test_decision_engine_history_semantics.py",
    "test_decision_actions_executor_extra.py": "unit/test_decision_actions_executor_extra.py",
    "test_decision_engine_context_exec_options.py": "unit/test_decision_engine_context_exec_options.py",
    "test_decision_circuit_recovery.py": "unit/test_decision_circuit_recovery.py",
    "test_tune_prompt_parser.py": "unit/test_tune_prompt_parser.py",
    "test_tune_profile_optimizer.py": "unit/test_tune_profile_optimizer.py",
    "test_analysis_extra_exports.py": "unit/test_analysis_extra_exports.py",
    "test_application_bootstrap.py": "unit/test_application_bootstrap.py",
    "test_application_factory_policy_switch.py": "unit/test_application_factory_policy_switch.py",
    "test_application_logging_and_summary.py": "unit/test_application_logging_and_summary.py",
    "test_backends_set_default.py": "unit/test_backends_set_default.py",
    "test_claudefandai_tools.py": "unit/test_claudefandai_tools.py",
    # 集成 / API 测试
    "test_decision_governance_api.py": "integration/test_decision_governance_api.py",
    "test_mic_auto_tune_api.py": "integration/test_mic_auto_tune_api.py",
    "test_audio_ab_judge_api.py": "integration/test_audio_ab_judge_api.py",
    "test_phase4_api_contract_snapshot.py": "integration/test_phase4_api_contract_snapshot.py",
    "test_style_auto_tune_api.py": "integration/test_style_auto_tune_api.py",
    "test_ws_request_id_trace_integration.py": "integration/test_ws_request_id_trace_integration.py",
    # 冒烟测试
    "test_ab_judge_full_api_smoke.py": "smoke/test_ab_judge_full_api_smoke.py",
    "test_ab_judge_port_alive.py": "smoke/test_ab_judge_port_alive.py",
    # 硬件测试
    "test_hardware_backends.py": "hardware/test_hardware_backends.py",
    "test_miniaudio_backend.py": "hardware/test_miniaudio_backend.py",
    "test_hardware_contract.py": "hardware/test_hardware_contract.py",
    "test_mcp_hardware_capabilities.py": "hardware/test_mcp_hardware_capabilities.py",
    # 额外未归类文件
    "test_tune_llm_adapter.py": "unit/test_tune_llm_adapter.py",
    "test_tune_orchestrator.py": "unit/test_tune_orchestrator.py",
    "test_phase1_exception_consistency.py": "integration/test_phase1_exception_consistency.py",
    "test_api_events_notify.py": "unit/test_api_events_notify.py",
    "test_audio_tune_upload_api.py": "integration/test_audio_tune_upload_api.py",
}


# 函数 `plan_moves`：自动注释模板，需补充详细说明（Google 风格）。
def plan_moves() -> List[Tuple[Path, Path]]:
    moves: List[Tuple[Path, Path]] = []
    for src_name, dst_rel in MAPPING.items():
        src = ROOT / src_name
        dst = ROOT / dst_rel
        if src.exists():
            moves.append((src, dst))
        else:
            # 源文件不存在时跳过
            continue
    return moves


# 函数 `ensure_dirs`：自动注释模板，需补充详细说明（Google 风格）。
def ensure_dirs(paths: List[Path]):
    for p in paths:
        d = p.parent
        d.mkdir(parents=True, exist_ok=True)


# 函数 `apply_moves`：自动注释模板，需补充详细说明（Google 风格）。
def apply_moves(moves: List[Tuple[Path, Path]], dry_run: bool = True):
    # 备份目录放在 tests/ 之外，避免 pytest 导入名冲突
    backup_dir = ROOT.parent / "tests_backup"
    backup_dir.mkdir(exist_ok=True)

    for src, dst in moves:
        dst_abs = dst.resolve()
        backup_path = backup_dir / src.name
        print(f"Moving: {src} -> {dst}")
        if dry_run:
            print(f"  [dry-run] would backup to: {backup_path}")
            continue

        # 先备份原文件
        shutil.copy2(src, backup_path)
        ensure_dirs([dst_abs])

        # 若目标已存在，则保留目标并仅保留源文件备份
        if dst_abs.exists():
            print(
                f"  destination exists: {dst_abs}, leaving destination and keeping backup of source"
            )
            src.unlink()
            continue

        shutil.move(str(src), str(dst_abs))


# 函数 `main`：自动注释模板，需补充详细说明（Google 风格）。
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true", help="执行迁移")
    parser.add_argument("--dry-run", action="store_true", help="仅列出将要做的事情")
    args = parser.parse_args()

    dry = args.dry_run or not args.apply

    moves = plan_moves()
    if not moves:
        print("没有匹配到需要迁移的文件（按当前映射）。")
        return

    print("将要迁移的文件：")
    for s, d in moves:
        print(f" - {s} -> {d}")

    if dry:
        print("\n运行于 dry-run 模式；未做实际改动。要执行迁移请使用 --apply")

    apply_moves(moves, dry_run=dry)


if __name__ == "__main__":
    main()
