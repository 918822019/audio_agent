# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/server.py
import sys
from pathlib import Path

# 兼容“python audio_agent/api/server.py”直跑方式。
if __package__ is None or __package__ == "":
    _this_file = Path(__file__).resolve()
    _project_root = _this_file.parents[2]
    if str(_project_root) not in sys.path:
        sys.path.insert(0, str(_project_root))

from audio_agent.backend import server as _server


app = _server.app
logger = _server.logger
controller = _server.controller
_state = _server._state
_record_action = _server._record_action
_rebuild_controller = _server._rebuild_controller
_err = _server._err
llm_adapter = _server.llm_adapter
audio_tune = _server.audio_tune
_run_virtual_test = _server._run_virtual_test
_run_mic_test = _server._run_mic_test
_run_wav_mic_test = _server._run_wav_mic_test
main = _server.main


if __name__ == "__main__":
    main()
