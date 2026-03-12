import sys
from pathlib import Path

# 将项目根目录加入 sys.path，确保测试运行时可以导入 package `audio_agent`
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
