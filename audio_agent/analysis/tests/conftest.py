# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/tests/conftest.py
"""pytest 全局测试配置（analysis 子目录）。

主要作用：
- 把项目根目录加入 `sys.path`；
- 保证在直接运行 `pytest audio_agent/analysis/tests` 时，
  也能正常导入 `audio_agent` 包。
"""

import sys
from pathlib import Path

# 当前文件路径：.../audio_agent/analysis/tests/conftest.py
# parents[3] 对应项目根目录（根据当前仓库结构约定）。
ROOT = Path(__file__).resolve().parents[3]

# 将项目根目录插入导入路径最前面，确保优先使用本地源码。
sys.path.insert(0, str(ROOT))
