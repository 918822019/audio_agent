from audio_agent import request as request_pkg
from audio_agent.extensions.request_tools.ab_judge import (
    generate_test_wav,
    run_ab_judge_test,
)
from audio_agent.extensions.request_tools.audio_tune import test_audio_tune


def test_request_package_exports_extension_request_tools():
    assert request_pkg.test_audio_tune is test_audio_tune
    assert request_pkg.generate_test_wav is generate_test_wav
    assert request_pkg.run_ab_judge_test is run_ab_judge_test