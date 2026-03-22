测试分层（基于启发式分析）

说明：以下分层基于文件名、导入与测试行为（是否使用 TestClient、是否在 integration/ 目录下、是否使用 Mock/虚拟后端等）进行自动分类。若需更严格划分，可在下一步对每个文件做人工复核。

1. 单元测试 (unit)

- tests/unit/test_tune_llm_adapter.py
- tests/unit/test_tune_orchestrator.py
- tests/test_decision_engine.py
- tests/test_context_aware_policy.py
- tests/test_decision_engine_history_semantics.py
- tests/test_decision_actions_executor_extra.py
- tests/test_decision_engine_context_exec_options.py
- tests/test_decision_circuit_recovery.py
- tests/test_tune_prompt_parser.py
- tests/test_tune_profile_optimizer.py
- tests/test_analysis_extra_exports.py
- tests/test_application_bootstrap.py
- tests/test_application_factory_policy_switch.py
- tests/test_application_logging_and_summary.py
- tests/test_backends_set_default.py
- tests/test_claudefandai_tools.py

2. 集成 / API 测试 (integration / api)

- tests/integration/test_audio_tune_upload_api.py
- tests/test_decision_governance_api.py
- tests/test_mic_auto_tune_api.py
- tests/test_audio_ab_judge_api.py
- tests/test_phase4_api_contract_snapshot.py
- tests/test_style_auto_tune_api.py
- tests/test_ws_request_id_trace_integration.py

3. 冒烟测试 (smoke)

- tests/test_ab_judge_full_api_smoke.py
- tests/test_ab_judge_port_alive.py

4. 硬件 / 后端相关测试 (hardware / backend)

- tests/test_hardware_backends.py
- tests/test_miniaudio_backend.py
- tests/test_hardware_contract.py
- tests/test_mcp_hardware_capabilities.py

5. 需要人工复核或分类冲突的文件 (needs review)

- tests/test_api_events_notify.py # 使用 DummyWS，可能属于单元或集成
- tests/test_tune_orchestrator.py # 根目录与 unit 目录下均有副本，需去重
- tests/test_audio_tune_upload_api.py # 根目录文件为空或占位，需确认用途

下一步建议：

- 生成推荐目录结构（例如 `tests/unit/`, `tests/integration/`, `tests/smoke/`, `tests/hardware/`），并提供迁移映射。
- 在迁移前先运行受影响子集的测试以确保无破坏。

---

兼容层回归（shim/canonical）

- 已引入 `pytest` marker：`compat`
- 典型用例：验证 legacy shim 导出是否与 canonical 实现一致

推荐命令：

- 仅跑兼容层回归子集：`python3 -m pytest -q -m compat`
- 与结构校验组合：`python3 tools/validate_structure.py && python3 -m pytest -q -m compat`
