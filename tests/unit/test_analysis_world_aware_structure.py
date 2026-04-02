import importlib

import numpy as np

from audio_agent.analysis.environment import EnvironmentAnalysis
from audio_agent.analysis.environment import EnvironmentAwareProcessor
from audio_agent.analysis.environment import EnvironmentType
from audio_agent.analysis.environment import RealTimeAudioStream
from audio_agent.analysis.environment import SourceSeparationModel


def test_world_aware_compat_module_reexports_environment_symbols():
    compat_module = importlib.import_module("audio_agent.analysis.world_aware")
    environment_module = importlib.import_module(
        "audio_agent.analysis.environment"
    )

    assert compat_module.EnvironmentType is environment_module.EnvironmentType
    assert (
        compat_module.EnvironmentAnalysis
        is environment_module.EnvironmentAnalysis
    )
    assert (
        compat_module.SourceSeparationModel
        is environment_module.SourceSeparationModel
    )
    assert (
        compat_module.EnvironmentAwareProcessor
        is environment_module.EnvironmentAwareProcessor
    )
    assert (
        compat_module.RealTimeAudioStream
        is environment_module.RealTimeAudioStream
    )


def test_analysis_package_exposes_environment_subpackage():
    import audio_agent.analysis as analysis

    assert analysis.environment.EnvironmentType is EnvironmentType
    assert analysis.environment.EnvironmentAnalysis is EnvironmentAnalysis
    assert analysis.environment.SourceSeparationModel is SourceSeparationModel
    assert (
        analysis.environment.EnvironmentAwareProcessor
        is EnvironmentAwareProcessor
    )
    assert analysis.environment.RealTimeAudioStream is RealTimeAudioStream


def test_environment_processor_basic_flow():
    processor = EnvironmentAwareProcessor()
    analysis = processor.analyze_environment_from_context(
        "bedroom room with reflective walls"
    )
    audio = np.linspace(-1.0, 1.0, 40, dtype=np.float32)

    result = processor.process_with_environment_awareness(
        audio,
        sr=44100,
        environment_analysis=analysis,
    )

    assert result["environment_type"] == EnvironmentType.UNTREATED_ROOM.value
    assert result["processed_audio"].shape == audio.shape
    assert result["separated_sources"] == ["vocals", "drums", "bass", "other"]


def test_realtime_audio_stream_flushes_on_fourth_frame():
    stream = RealTimeAudioStream(EnvironmentAwareProcessor())
    frame = np.ones(8, dtype=np.float32)

    assert stream.add_audio_frame(frame) is None
    assert stream.add_audio_frame(frame) is None
    assert stream.add_audio_frame(frame) is None

    buffered = stream.add_audio_frame(frame)
    assert buffered is not None
    assert buffered.shape == (32,)
    assert stream.get_stats()["buffered_frames"] == 0
