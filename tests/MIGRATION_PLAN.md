测试迁移计划

目的：将散落在 `tests/` 根目录的测试文件按职责分层到子目录，便于按层选择性运行。

目标目录结构：

- tests/unit/
- tests/integration/
- tests/smoke/
- tests/hardware/

迁移策略：

- 在迁移前将受影响文件复制到 `tests/_backup/`（可回滚）。
- 对于已有目标文件的情况，默认保留目标并将源文件移动到 `_backup/`。对重复文件（如 `test_tune_orchestrator.py`）优先保留 `tests/unit/` 版本。
- 空占位文件（如根目录下的 `test_audio_tune_upload_api.py` 若为空）将被移到 `_backup/` 并在目标位置保留已有的集成测试。

如何运行：

```bash
python tests/migrate_tests.py --apply
```

运行流程：

1. 列出将要移动的文件并询问确认（默认交互）。
2. 创建 `tests/_backup/` 并复制各源文件。
3. 执行移动操作（或在 `--dry-run` 模式下仅打印将做的事情）。
4. 更新并打印 `tests/TEST_LAYERS.md` 建议（手动提交该变更）。

回滚：

- 将 `_backup/` 的文件移回原位即可恢复。

注意：移动测试文件可能影响 CI（尤其是依赖文件路径或目录结构的测试），建议先在分支上运行并在 CI 上验证。
