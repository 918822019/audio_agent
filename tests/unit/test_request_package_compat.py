# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_request_package_compat.py
from audio_agent import request as request_pkg
from audio_agent.extensions.request_tools.ab_judge import (
    generate_test_wav,
    run_ab_judge_test,
)
from audio_agent.extensions.request_tools.audio_tune import test_audio_tune


# 函数 `test_request_package_exports_extension_request_tools`：自动注释模板，需补充详细说明（Google 风格）。
def test_request_package_exports_extension_request_tools():
    assert request_pkg.test_audio_tune is test_audio_tune
    assert request_pkg.generate_test_wav is generate_test_wav
    assert request_pkg.run_ab_judge_test is run_ab_judge_test