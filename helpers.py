"""迁移建议：

1. 先补充 import 回归测试
2. 分批迁移（先 model/util，再 stage，最后 orchestrator）
3. 每一步保持 `stages.py` 门面稳定，减少外部影响
"""
