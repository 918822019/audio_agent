"""
音频调优服务模块

本模块为应用提供一组工具函数，用于：
- 从音频流或文件中采集基础音频特征（RMS、峰值、频段电平等）
- 对虚拟/真实麦克风进行快速测试（采样、循环、分块读取）
- 根据预设风格（STYLE_PRESETS）评估采样结果并给出调整建议
- 将麦克风测量结果投影到给定的 profile（如增益、EQ、压缩器）并生成下一步 profile
- 将与 LLM（大型语言模型）相关的调优流程代理到 tuning_llm 服务

注：此文件只负责计算/评估与结果包装，不直接修改音频流或持久化配置。
"""

import os
import time
from typing import Any

import numpy as np
from scipy.io import wavfile  # type: ignore[import-untyped]

from audio_agent.analysis.dynamics import peak_db, rms_db
from audio_agent.analysis.metrics import band_levels_db
from audio_agent.api.services import tuning_llm
from audio_agent.api.style_presets import STYLE_PRESETS, target_center_db
from audio_agent.api.tune.prompt_parser import (
    style_from_prompt as parse_style_from_prompt,
)


def safe_json_float(value: Any):
    """
    将任意数值转换为 float 并保证可序列化（避免 NaN/Inf）。

    输入:
        value: 任意可以被 float() 转换的值
    返回:
        如果值是有限数值，返回 float(value)，否则返回 None（便于 JSON 序列化/传输）

    这样做可以统一对异常数值的处理，避免上层直接将 NaN/Inf 写入响应。
    """
    val = float(value)
    return val if np.isfinite(val) else None


def clamp_int(value: Any, default: int, min_v: int, max_v: int) -> int:
    """
    将输入尝试解析为整数并限制在[min_v, max_v]区间内。

    输入:
        value: 待解析的值（可能为 None、字符串或数字）
        default: 当解析失败时使用的默认值
        min_v: 最小允许值
        max_v: 最大允许值
    返回:
        规范化后的整数（确保处于[min_v, max_v]）

    注意：这里故意对解析异常使用宽容策略（使用 default），以避免请求参数的轻微错误导致整个流程中断。
    """
    try:
        parsed = int(value)
    except Exception:
        parsed = default
    return max(min_v, min(max_v, parsed))


def extract_stream_params(payload: dict) -> dict:
    """
    从请求负载中提取并规范化流/采样相关参数。

    支持参数及默认值：
      - samplerate: 采样率，默认 48000，允许范围 [8000, 192000]
      - channels: 通道数，默认 1，允许 1 或 2
      - frames_per_block: 每次读取的帧数，默认 4800，允许范围 [256, 96000]
      - loops: 循环读取次数（迭代数），默认 5，允许范围 [1, 20]

    通过 clamp_int 统一保证值在合理区间内，防止单次读帧过多/过少导致内存或延迟问题。
    """
    return {
        "samplerate": clamp_int(payload.get("samplerate", 48000), 48000, 8000, 192000),
        "channels": clamp_int(payload.get("channels", 1), 1, 1, 2),
        "frames_per_block": clamp_int(
            payload.get("frames_per_block", 4800), 4800, 256, 96000
        ),
        "loops": clamp_int(payload.get("loops", 5), 5, 1, 20),
    }


def collect_stream_metrics(stream, frames_per_block: int, loops: int, samplerate: int):
    """
    从输入流中按块读取数据并计算每次迭代的特征值。

    输入:
        stream: 支持 read(frames) 的流对象（大多数后端的 input stream）
        frames_per_block: 每次读取的帧数
        loops: 迭代次数（读取次数）
        samplerate: 采样率，用于频段分析
    返回:
        (iterations, rms_values, peak_values)
        - iterations: 列表，每项为 {'rms_db', 'peak_db', 'bands_db'}
        - rms_values: 每次迭代的 rms 数值（可能包含 None）
        - peak_values: 每次迭代的 peak 数值（可能包含 None）

    关键点：
    - 有些后端返回的 read() 会返回 (data, overflow_flag) 形式的元组，因此这里做了兼容处理
    - 将数据转换为一维 float64 数组以保证后续计算的一致性
    - 所有数值通过 safe_json_float 处理以过滤 NaN/Inf
    """
    iterations = []
    rms_values = []
    peak_values = []

    for _ in range(loops):
        chunk = stream.read(frames_per_block)
        # 一些后端的 read 返回 (data, overflow) 形式，做兼容
        data = chunk[0] if isinstance(chunk, tuple) else chunk
        # 展平并确保为 float64，避免整数溢出或不同 dtype 导致的计算差异
        arr = np.asarray(data, dtype=np.float64).reshape(-1)
        rms_value = safe_json_float(rms_db(arr))
        peak_value = safe_json_float(peak_db(arr))
        # 频段电平计算，返回字典形式（例如 'low','mid','high'）
        bands = band_levels_db(arr, samplerate=samplerate)
        band_values = {k: safe_json_float(v) for k, v in bands.items()}
        iterations.append(
            {"rms_db": rms_value, "peak_db": peak_value, "bands_db": band_values}
        )
        rms_values.append(rms_value)
        peak_values.append(peak_value)

    return iterations, rms_values, peak_values


def build_summary(rms_values: list, peak_values: list, elapsed_ms: float) -> dict:
    """
    根据多次迭代的 RMS 与峰值列表构建汇总信息。

    行为说明：
    - 忽略 None 值后取平均，如果所有值均为 None 则返回 None
    - elapsed_ms 强制转为 float（便于序列化）
    """
    finite_rms = [v for v in rms_values if v is not None]
    finite_peak = [v for v in peak_values if v is not None]
    return {
        "avg_rms_db": (safe_json_float(np.mean(finite_rms)) if finite_rms else None),
        "avg_peak_db": (safe_json_float(np.mean(finite_peak)) if finite_peak else None),
        "elapsed_ms": float(elapsed_ms),
    }


def style_from_prompt(prompt: str) -> dict:
    """
    解析用户输入的风格描述（prompt），并将其转换为内部风格结构。

    该函数只是对底层解析器做一层封装，便于在外部统一调用。
    """
    return parse_style_from_prompt(prompt)


def llm_parse_prompt(prompt: str, api_key_override: str | None = None) -> dict:
    """
    使用 LLM 服务解析 prompt，返回结构化的调优指令或风格描述。

    参数:
        prompt: 原始文本提示
        api_key_override: 可选的 API Key 覆盖（用于测试或不同用户的 key）
    返回:
        tuning_llm.llm_parse_prompt 的结果（一般为 dict）
    """
    return tuning_llm.llm_parse_prompt(prompt=prompt, api_key_override=api_key_override)


def run_audio_tune(
    upload_file,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    logger,
) -> dict:
    """
    启动一个音频自动调优流程（由 tuning_llm 实现具体逻辑），此函数为代理方法。

    输入参数直接透传给 tuning_llm.run_audio_tune。该设计将 LLM/业务流程实现和服务层分离，
    便于在不同环境下替换实现或做单元测试时 mock。
    """
    return tuning_llm.run_audio_tune(
        upload_file=upload_file,
        mode=mode,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        prompt=prompt,
        use_llm=use_llm,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
        logger=logger,
    )


def make_ab_judge_result(
    prompt: str,
    before_bytes: bytes,
    after_bytes: bytes,
    mime_type: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    notify_fn,
    err_builder,
) -> dict:
    """
    基于 A/B 对比的评判流程代理：将 before/after 音频 bytes 及 prompt 传递给 LLM 评判器。

    参数说明：
      - prompt: 用户提供的评判/对比描述
      - before_bytes/after_bytes: 比较的音频数据（二进制）
      - mime_type: 音频 MIME 类型（如 'audio/wav'）
      - llm_api_key: 用于调用 LLM 的 API Key
      - request_id/trace_id: 用于链路追踪和日志关联
      - notify_fn: 回调/通知函数（用于异步通知或进度回调）
      - err_builder: 错误构建器，用于构造错误响应

    返回值：由 tuning_llm.make_ab_judge_result 返回的字典结构（评判结果）
    """
    return tuning_llm.make_ab_judge_result(
        prompt=prompt,
        before_bytes=before_bytes,
        after_bytes=after_bytes,
        mime_type=mime_type,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
        notify_fn=notify_fn,
        err_builder=err_builder,
    )


def run_virtual_test(payload: dict) -> dict:
    """
    使用虚拟音频后端（MiniaudioVirtualBackend）生成合成信号并采集其特征，便于在没有硬件时进行调试。

    支持的合成波形：'sine','noise','sweep'；参数中会进行基本校验和截断。

    返回结构（字典）包括：
      - ok: 布尔，表示是否成功
      - device: 虚拟设备信息
      - config: 用于本次测试的参数
      - summary: 汇总信息（avg_rms_db, avg_peak_db, elapsed_ms）
      - iterations: 每次读取的详细结果列表
    """
    from audio_agent.hardware.backends.miniaudio_virtual import MiniaudioVirtualBackend

    # waveform 字段做白名单校验，避免任意字符串传入导致后端异常
    waveform = str(payload.get("waveform", "sine")).strip().lower()
    if waveform not in {"sine", "noise", "sweep"}:
        waveform = "sine"

    # amplitude 限制在 [0.0, 1.0]
    amplitude = float(payload.get("amplitude", 0.1))
    amplitude = max(0.0, min(1.0, amplitude))
    # 基本频率校验，非正数时回退到默认 1000 Hz
    freq = float(payload.get("freq", 1000.0))
    if freq <= 0:
        freq = 1000.0
    sweep_end = float(payload.get("sweep_end", 8000.0))
    if sweep_end <= 0:
        sweep_end = 8000.0

    params = extract_stream_params(payload)
    samplerate = params["samplerate"]
    channels = params["channels"]
    frames_per_block = params["frames_per_block"]
    loops = params["loops"]

    backend = MiniaudioVirtualBackend(
        waveform=waveform, amplitude=amplitude, freq=freq, sweep_end=sweep_end
    )
    # 获取默认输入（虚拟设备），失败时返回明确错误，避免继续打开流
    dev = backend.get_default_input()
    if dev is None:
        return {"ok": False, "error": "virtual input device not available"}

    start = time.perf_counter()
    # 打开输入流并采集多个块的特征
    with backend.open_input_stream(
        dev["id"], samplerate=samplerate, channels=channels
    ) as stream:
        iterations, rms_values, peak_values = collect_stream_metrics(
            stream=stream,
            frames_per_block=frames_per_block,
            loops=loops,
            samplerate=samplerate,
        )
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    return {
        "ok": True,
        "device": {"id": dev.get("id"), "name": dev.get("name")},
        "config": {
            "waveform": waveform,
            "amplitude": amplitude,
            "freq": freq,
            "sweep_end": sweep_end,
            "samplerate": samplerate,
            "channels": channels,
            "frames_per_block": frames_per_block,
            "loops": loops,
        },
        "summary": build_summary(
            rms_values=rms_values, peak_values=peak_values, elapsed_ms=elapsed_ms
        ),
        "iterations": iterations,
    }


def resolve_mic_device(backend, request_device_id):
    """
    解析并解析请求中的设备 ID，返回最终用于打开流的 device_id 与友好名称。

    行为：
    - 如果 request_device_id 为 None/''/'default'，尝试使用 backend.get_default_input()
    - 如果 request_device_id 为字符串且全为数字，则转换为 int
    - 否则直接调用 backend.get_device_info 获取设备信息，并返回 name 作为友好名称

    返回： (device_id, device_name, error_message)
    当 error_message 为 None 时表示成功，反之表示失败的原因。
    """
    if request_device_id in (None, "", "default"):
        dev = backend.get_default_input()
        if dev is None:
            return None, None, "default microphone not available"
        return (dev.get("id", dev.get("index")), dev.get("name", "default input"), None)

    # 支持数字字符串形式的设备 id（例如来自前端的 '1'）
    if isinstance(request_device_id, str) and request_device_id.strip().isdigit():
        request_device_id = int(request_device_id.strip())
    info = backend.get_device_info(request_device_id)
    return request_device_id, info.get("name", str(request_device_id)), None


def run_mic_test(payload: dict) -> dict:
    """
    使用真实声卡（通过 SoundDeviceBackend）采集麦克风数据并生成测试结果。

    返回结构与 run_virtual_test 类似，包含设备信息、配置、汇总和每次迭代的测量值。
    """
    from audio_agent.hardware.backends.sounddevice_backend import SoundDeviceBackend

    params = extract_stream_params(payload)
    samplerate = params["samplerate"]
    channels = params["channels"]
    frames_per_block = params["frames_per_block"]
    loops = params["loops"]

    backend = SoundDeviceBackend()
    request_device_id = payload.get("device_id", None)
    device_id, device_name, err = resolve_mic_device(backend, request_device_id)
    if err is not None:
        return {"ok": False, "error": err}

    start = time.perf_counter()
    # 打开真实设备并采集
    with backend.open_input_stream(
        device_id, samplerate=samplerate, channels=channels
    ) as stream:
        iterations, rms_values, peak_values = collect_stream_metrics(
            stream=stream,
            frames_per_block=frames_per_block,
            loops=loops,
            samplerate=samplerate,
        )
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    return {
        "ok": True,
        "device": {"id": device_id, "name": device_name},
        "config": {
            "samplerate": samplerate,
            "channels": channels,
            "frames_per_block": frames_per_block,
            "loops": loops,
        },
        "summary": build_summary(
            rms_values=rms_values, peak_values=peak_values, elapsed_ms=elapsed_ms
        ),
        "iterations": iterations,
    }


def run_wav_mic_test(payload: dict) -> dict:
    """
    从本地 wav 文件读取音频并计算其 RMS/峰值/频段等特征，便于用静态文件替代麦克风进行测试。

    行为与注意事项：
    - 支持多通道音频，通过对通道求均值转为单通道分析
    - 如果音频为整数类型，则按其最大值进行归一化（例如 int16 -> 除以 32767）
    - elapsed_ms 固定为 0，因为这是离线文件而非实时采样
    """
    wav_path = str(payload.get("wav_path") or "").strip()
    if not wav_path:
        return {"ok": False, "error": "wav_path is required"}
    if not os.path.exists(wav_path):
        return {"ok": False, "error": f"wav file not found: {wav_path}"}

    sr, data = wavfile.read(wav_path)
    arr = np.asarray(data, dtype=np.float64)
    # 若为多通道，则求通道平均作为单通道信号进行分析
    if arr.ndim > 1:
        arr = np.mean(arr, axis=1)
    # 如果原始数据为整数类型，执行归一化到 [-1.0, 1.0] 区间
    if np.issubdtype(arr.dtype, np.integer):
        max_val = (
            np.iinfo(data.dtype).max if np.issubdtype(data.dtype, np.integer) else 32767
        )
        arr = arr / float(max_val)

    rms_value = safe_json_float(rms_db(arr))
    peak_value = safe_json_float(peak_db(arr))
    bands = band_levels_db(arr, samplerate=int(sr))
    band_values = {k: safe_json_float(v) for k, v in bands.items()}

    return {
        "ok": True,
        "source": {"wav_path": wav_path},
        "summary": {
            "avg_rms_db": rms_value,
            "avg_peak_db": peak_value,
            "elapsed_ms": 0.0,
        },
        "iterations": [
            {"rms_db": rms_value, "peak_db": peak_value, "bands_db": band_values}
        ],
    }


def evaluate_style_result(style_id: str, result: dict) -> dict:
    """
    根据预设风格（STYLE_PRESETS）评估虚拟调试结果的匹配程度并给出建议。

    返回值格式：{ 'fit': 'good'|'warn'|'bad'|'unknown', 'message': str, 'adjustments': [...]}。

    核心规则：
    - 比较 result.summary.avg_rms_db 与 preset.target.rms_min_db / rms_max_db
    - 若缺失 avg_rms_db，则判定为 bad，提示可能未采到信号
    - 若超出上下界则返回 warn，并给出小幅度的调整建议（例如调低/提高 amplitude）
    - 最后附带 preset 中预设的 tuning 建议（gain/eq/compressor/noise_control）
    """
    preset = STYLE_PRESETS.get(style_id)
    if preset is None:
        return {
            "fit": "unknown",
            "message": "style preset not found",
            "adjustments": [],
        }

    avg_rms_db = result.get("summary", {}).get("avg_rms_db")
    target = preset.get("target", {})
    rms_min = target.get("rms_min_db")
    rms_max = target.get("rms_max_db")
    adjustments = []
    fit = "good"
    message = "虚拟调试结果落在目标区间内"

    if avg_rms_db is None:
        fit = "bad"
        message = "没有采到有效虚拟信号"
        adjustments.append("检查虚拟后端配置或提高 amplitude")
    elif avg_rms_db < rms_min:
        fit = "warn"
        message = f"当前风格电平偏低（avg_rms_db={avg_rms_db:.1f}）"
        adjustments.append("提高输入增益或把 amplitude 增加 0.01~0.03")
    elif avg_rms_db > rms_max:
        fit = "warn"
        message = f"当前风格电平偏高（avg_rms_db={avg_rms_db:.1f}）"
        adjustments.append("降低输入增益或把 amplitude 降低 0.01~0.03")

    tuning = preset.get("tuning", {})
    adjustments.extend(
        [
            f"建议增益: +{tuning.get('gain_db', 0)}dB",
            f"建议 EQ: {tuning.get('eq', '-')}",
            f"建议压缩: {tuning.get('compressor', '-')}",
            f"建议降噪: {tuning.get('noise_control', '-')}",
        ]
    )
    return {"fit": fit, "message": message, "adjustments": adjustments}


def evaluate_mic_projection(style_id: str, projected: dict) -> dict:
    """
    将投影后的麦克风特征与目标中心电平进行比较并打分。

    算法：
    - target_center_db 提供目标中心 RMS 电平
    - 计算误差 err = |target - avg_rms|
    - 得分线性映射为 score = 100 - err * 6（并截断在 [0,100]）
      该公式意味着每差 1dB 会导致约 6 分的扣分（经验值，可调整）
    - 根据分数划分 fit 等级：>=80 good, >=40 warn, else bad
    返回结构包含 fit/score/adjustments/target
    """
    target = target_center_db(style_id)
    avg_rms = projected.get("avg_rms_db")
    if target is None or avg_rms is None:
        return {
            "fit": "warn",
            "score": 50.0,
            "adjustments": ["目标或特征缺失"],
            "target": {"center_db": target},
        }
    # 误差与得分的映射系数 6.0 是一个经验值，用来放大 dB 差异的影响
    err = abs(float(target) - float(avg_rms))
    score = max(0.0, 100.0 - err * 6.0)
    fit = "good" if score >= 80 else ("warn" if score >= 40 else "bad")
    adjustments = []
    if fit != "good":
        adjustments.append("根据偏差调整输入增益与压缩参数")
    return {
        "fit": fit,
        "score": round(score, 2),
        "adjustments": adjustments,
        "target": {"center_db": target},
    }


def project_mic_features(result: dict, profile: dict) -> dict:
    """
    将测量结果和 profile（例如 gain/eq）合成为投影后的麦克风特征，用于后续评估与调参。

    规则说明（经验模型）：
    - projected_rms = measured_rms + gain * 0.7
    - projected_peak = measured_peak + gain * 0.4
    这里的系数 0.7 和 0.4 是经验值，用来近似增益对 RMS 与峰值的不同影响。

    返回字段：avg_rms_db, avg_peak_db, dynamic_span_db（peak-rms）以及 profile 中 EQ 的偏移量。
    """
    summary = result.get("summary", {}) if isinstance(result, dict) else {}
    avg_rms = summary.get("avg_rms_db")
    avg_peak = summary.get("avg_peak_db")
    gain = float(profile.get("gain_db", 0.0))
    # 使用经验因子将增益投影到 RMS/Peak 上
    projected_rms = None if avg_rms is None else float(avg_rms) + gain * 0.7
    projected_peak = None if avg_peak is None else float(avg_peak) + gain * 0.4
    dynamic_span = None
    if projected_rms is not None and projected_peak is not None:
        dynamic_span = projected_peak - projected_rms
    return {
        "avg_rms_db": projected_rms,
        "avg_peak_db": projected_peak,
        "dynamic_span_db": dynamic_span,
        "presence_delta_db": float(profile.get("eq_presence_db", 0.0)),
        "warmth_delta_db": float(profile.get("eq_low_db", 0.0)),
    }


def next_mic_profile(profile: dict, style_id: str, projected: dict) -> dict:
    """
    基于当前 profile 与投影特征，生成下一个建议的麦克风 profile（调整 gain/压缩/EQ 等）。

    逻辑要点：
    - 首先根据与目标中心（target_center_db）之间的误差调整增益：err * 0.4，并限制单次调整在 [-2,2] dB
    - 根据动态范围（dynamic_span_db）判断是否需加强或减弱压缩器：
      - 如果动态范围 > 20dB，则增大 ratio 并降低阈值（更积极压缩）
      - 如果动态范围 < 8dB，则略微降低 ratio
    - 最后对关键参数做边界限制，防止出现不合理的极端值（例如负的高 ratio 或超大增益）

    返回新的 profile（字典），不修改原始 profile。
    """
    out = dict(profile)
    target = target_center_db(style_id)
    avg_rms = projected.get("avg_rms_db")
    if target is not None and avg_rms is not None:
        err = float(target) - float(avg_rms)
        # 将误差按 0.4 的比例映射为增益调整，并限制在 [-2,2] dB
        out["gain_db"] = float(out.get("gain_db", 0.0)) + max(-2.0, min(2.0, err * 0.4))

    dyn = projected.get("dynamic_span_db")
    if dyn is not None:
        dyn = float(dyn)
        if dyn > 20:
            # 动态范围过大 -> 更强压缩
            out["compressor_ratio"] = float(out.get("compressor_ratio", 2.0)) + 0.3
            out["compressor_threshold_db"] = (
                float(out.get("compressor_threshold_db", -18.0)) - 0.8
            )
        elif dyn < 8:
            # 动态范围过小 -> 略微减弱压缩
            out["compressor_ratio"] = float(out.get("compressor_ratio", 2.0)) - 0.2

    # 对关键参数施加全局边界限制，保证安全范围
    out["eq_presence_db"] = max(-6.0, min(6.0, float(out.get("eq_presence_db", 0.0))))
    out["eq_low_db"] = max(-6.0, min(6.0, float(out.get("eq_low_db", 0.0))))
    out["compressor_ratio"] = max(
        1.0, min(8.0, float(out.get("compressor_ratio", 2.0)))
    )
    out["compressor_threshold_db"] = max(
        -40.0, min(-4.0, float(out.get("compressor_threshold_db", -18.0)))
    )
    out["gain_db"] = max(-20.0, min(20.0, float(out.get("gain_db", 0.0))))
    return out


def make_ab_judge_result(
    *,
    prompt: str,
    before_bytes: bytes,
    after_bytes: bytes,
    mime_type: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    notify_fn,
    err_builder,
) -> dict:
    """
    （同名函数的另一种签名）基于 A/B 比较使用 LLM 评判结果。

    该函数与上面非关键字参数版本功能相同，仅接受关键字参数风格调用。
    """
    return tuning_llm.make_ab_judge_result(
        prompt=prompt,
        before_bytes=before_bytes,
        after_bytes=after_bytes,
        mime_type=mime_type,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
        notify_fn=notify_fn,
        err_builder=err_builder,
    )
