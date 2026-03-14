import asyncio
import time
import uuid
from typing import Any
import logging

import numpy as np
from scipy.io import wavfile  # type: ignore[import-untyped]

from fastapi import FastAPI
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
import os
import json
import urllib.request
import urllib.error
from audio_agent.analysis.dynamics import peak_db, rms_db
from audio_agent.analysis.metrics import band_levels_db
from audio_agent.app import create_application
from audio_agent.api import events as api_events

app = FastAPI(title="Audio Agent API")
logger = logging.getLogger("audio_agent.api.server")

from audio_agent.api import audio_tune

app.include_router(audio_tune.router, prefix="/api")


def _safe_json_float(value):
    # 将任意数值（包括 numpy 标量）安全地转换为 Python 浮点数，适合 JSON 序列化
    # - 参数：
    #   * value: 可以是 int/float/numpy.float64 等数值类型
    # - 返回：若 value 表示有限数（非 inf、-inf、nan），则返回 float(value)，否则返回 None
    # - 设计缘由：音频处理计算（例如 RMS/峰值）可能产生非有限值，直接序列化会导致 JSON 编码错误或前端解析异常，
    #   因此统一把不可序列化的数值替换为 None，便于前端/上层逻辑做缺失值处理。
    # - 备注：函数不做异常捕获是因为 float() 本身会对大多数数值类型兼容；若传入非数值会抛出异常，调用方应保证类型正确。
    val = float(value)
    return val if np.isfinite(val) else None


def _clamp_int(value, default: int, min_v: int, max_v: int) -> int:
    # 将输入解析为整数并限制到指定闭区间内，常用于解析 HTTP 请求中的数值参数
    # - 参数：
    #   * value: 待解析值，可能为 str/int/None
    #   * default: 当解析失败时使用的默认整数
    #   * min_v/max_v: 允许的最小和最大值（包含端点）
    # - 返回：解析并裁剪后的整数，保证返回值满足 min_v <= result <= max_v
    # - 设计说明：避免外部传入过大或过小值导致资源过度使用（例如设置 frames_per_block 为极大值）或下游抛错。
    try:
        parsed = int(value)
    except Exception:
        parsed = default
    # 使用 min/max 保证返回值在期望区间
    return max(min_v, min(max_v, parsed))


def _extract_stream_params(payload: dict) -> dict:
    # 从请求负载中安全提取流参数（带范围和默认值保护）
    # - samplerate: 采样率（Hz），受限于 8k-192k，默认 48000
    # - channels: 通道数，通常为 1 或 2，默认 1
    # - frames_per_block: 每次读取的帧数（块大小），用于控制测量时间窗口与延迟，默认 4800
    #   * 说明：较小的 frames_per_block 会降低单次测量的时间长度，提高响应性；较大值可用于更稳定的能量估计，但会增加延迟与内存占用
    # - loops: 采样循环次数，用于平均与统计，默认 5
    # - 实现细节：对每个参数使用 _clamp_int 做解析与裁剪，保证后续打开音频流与读取数据时输入是受控的。
    return {
        "samplerate": _clamp_int(payload.get("samplerate", 48000), 48000, 8000, 192000),
        "channels": _clamp_int(payload.get("channels", 1), 1, 1, 2),
        "frames_per_block": _clamp_int(
            payload.get("frames_per_block", 4800), 4800, 256, 96000
        ),
        "loops": _clamp_int(payload.get("loops", 5), 5, 1, 20),
    }


def _collect_stream_metrics(stream, frames_per_block: int, loops: int, samplerate: int):
    # 采样并计算音频度量（RMS、峰值、频段能量）
    # 详细说明：
    # - stream.read(frames_per_block) 的返回值可能存在差异：一些 backend 返回纯数据数组，
    #   另一些可能返回 (data, overflow_flag) 或 (data, status)，因此这里优先取第一个元素作为音频数据。
    # - 将数据转换为一个一维的 np.float64 向量并展平（reshape(-1)），这样无论原始数据是多通道还是单通道，
    #   都能保证分析函数以统一格式接收输入。若需要区分通道，应在上层或 backend 中以另一方式传递。
    # - RMS 和峰值计算函数（rms_db、peak_db）假定输入为线性幅度样本（float），并返回以 dB 为单位的标量。
    # - band_levels_db 计算多段频带能量，返回字典 { "band_label": value, ... }。这些值也通过 _safe_json_float 规范化。
    # - 每次读取的帧数（frames_per_block）决定了时间分辨率与频率稳定性：短窗抖动更大但响应更快，长窗更稳定但延迟更高。
    # - loops 参数控制采样次数，函数返回每次迭代的详细结果（便于显示历史或做方差分析）以及用于汇总的简单数组。
    iterations = []
    rms_values = []
    peak_values = []

    for _ in range(loops):
        chunk = stream.read(frames_per_block)
        # 兼容不同 backend 的返回格式，优先取第一个元素
        data = chunk[0] if isinstance(chunk, tuple) else chunk
        # 将音频样本统一为一维浮点数组，便于后续处理
        arr = np.asarray(data, dtype=np.float64).reshape(-1)
        # 计算并规范化结果，保证可 JSON 序列化
        rms_value = _safe_json_float(rms_db(arr))
        peak_value = _safe_json_float(peak_db(arr))
        bands = band_levels_db(arr, samplerate=samplerate)
        band_values = {k: _safe_json_float(v) for k, v in bands.items()}
        iterations.append(
            {"rms_db": rms_value, "peak_db": peak_value, "bands_db": band_values}
        )
        rms_values.append(rms_value)
        peak_values.append(peak_value)

    return iterations, rms_values, peak_values


def _build_summary(rms_values: list, peak_values: list, elapsed_ms: float) -> dict:
    # 汇总统计：计算平均 RMS 与平均峰值（仅对有效数值进行计算）
    # - 输入列表中可能包含 None（表示不可用或非有限值），因此先过滤，再计算均值
    # - 返回的 avg_rms_db/avg_peak_db 使用 _safe_json_float 规范化，若没有有效值则返回 None
    # - elapsed_ms 表示测量耗时（毫秒），用于前端性能或诊断展示
    finite_rms = [v for v in rms_values if v is not None]
    finite_peak = [v for v in peak_values if v is not None]
    return {
        "avg_rms_db": (_safe_json_float(np.mean(finite_rms)) if finite_rms else None),
        "avg_peak_db": (
            _safe_json_float(np.mean(finite_peak)) if finite_peak else None
        ),
        "elapsed_ms": float(elapsed_ms),
    }


STYLE_PRESETS = {
    "natural_chat": {
        "name": "自然聊天",
        "description": "轻处理，优先自然和耐听。",
        "virtual_config": {
            "waveform": "sine",
            "amplitude": 0.08,
            "freq": 220.0,
            "sweep_end": 4000.0,
        },
        "tuning": {
            "gain_db": 3,
            "eq": "低频轻切，高中频基本保持",
            "compressor": "2:1 轻压缩",
            "noise_control": "轻度降噪",
        },
        "target": {"rms_min_db": -56.0, "rms_max_db": -38.0},
    },
    "clear_bright": {
        "name": "清晰通透",
        "description": "突出咬字和清晰度，适合聊天与带货。",
        "virtual_config": {
            "waveform": "sine",
            "amplitude": 0.1,
            "freq": 1800.0,
            "sweep_end": 6000.0,
        },
        "tuning": {
            "gain_db": 4,
            "eq": "削 200~350Hz，提 2k~4kHz",
            "compressor": "3:1 中等压缩",
            "noise_control": "中度降噪",
        },
        "target": {"rms_min_db": -54.0, "rms_max_db": -34.0},
    },
    "warm_close": {
        "name": "厚重贴耳",
        "description": "强调近讲感和厚度，适合陪伴类直播。",
        "virtual_config": {
            "waveform": "sine",
            "amplitude": 0.12,
            "freq": 180.0,
            "sweep_end": 2500.0,
        },
        "tuning": {
            "gain_db": 5,
            "eq": "补 120~220Hz，压 4kHz 以上尖锐感",
            "compressor": "4:1 中强压缩",
            "noise_control": "门限略高，收环境声",
        },
        "target": {"rms_min_db": -50.0, "rms_max_db": -30.0},
    },
    "radio_host": {
        "name": "直播电台感",
        "description": "稳定、贴耳、存在感强，适合主持型播报。",
        "virtual_config": {
            "waveform": "sweep",
            "amplitude": 0.11,
            "freq": 120.0,
            "sweep_end": 5000.0,
        },
        "tuning": {
            "gain_db": 4,
            "eq": "低切 80Hz，提 1.5k~3kHz，轻压齿音",
            "compressor": "4:1 稳态压缩",
            "noise_control": "中度降噪 + 轻门限",
        },
        "target": {"rms_min_db": -52.0, "rms_max_db": -32.0},
    },
}

STYLE_PROMPT_HINTS: dict[str, dict[str, Any]] = {
    "natural_chat": {
        "keywords": ["自然", "聊天", "轻松", "日常", "clean", "natural", "casual"],
        "weight": 1.0,
    },
    "clear_bright": {
        "keywords": ["清晰", "通透", "带货", "咬字", "明亮", "bright", "clear"],
        "weight": 1.15,
    },
    "warm_close": {
        "keywords": [
            "温暖",
            "厚",
            "贴耳",
            "御姐",
            "御姐音",
            "磁性",
            "陪伴",
            "低沉",
            "warm",
            "close",
            "deep",
        ],
        "weight": 1.15,
    },
    "radio_host": {
        "keywords": [
            "电台",
            "主持",
            "播报",
            "主播",
            "稳定",
            "专业",
            "radio",
            "host",
            "broadcast",
        ],
        "weight": 1.2,
    },
}


def _get_style_preset(style_id: str):
    return STYLE_PRESETS.get(style_id)


def _style_from_prompt(prompt: str) -> dict:
    # 基于关键词的启发式风格解析（本地快速回退策略）
    # - 输入：自由文本 prompt（例如："想要温暖、贴耳的声音"）
    # - 输出：字典包含字段：
    #     * style_id: 选中的风格 id（如 "warm_close"）
    #     * confidence: 置信度（0.0-1.0）
    #     * matched: 列表，记录命中的关键词与对应风格
    #     * scores: 各风格的得分（浮点数）
    #     * reason: 解释（如 "keyword_match" 或 "no_keyword_fallback"）
    # - 算法要点：对每个预设风格维护关键词集合；统计文本中每个关键词的命中数，命中数乘以风格权重得到分数；
    #   取分数最高者为候选风格。
    # - 置信度计算细节：使用 (top - second + 1) / (top + 1) 的归一化公式，目的是：
    #     * 当 top 远大于 second 时置信度接近 1；当 top 与 second 相近时置信度降低，避免误判
    #     * 加 1 的技巧避免了除以 0 的情况并对低分值保持一定保守性
    # - 何时回退：若没有关键词命中（top == 0），函数回退到默认风格 "natural_chat" 并将 reason 标记为 "no_keyword_fallback"。
    text = str(prompt or "").strip().lower()
    if not text:
        return {
            "style_id": "natural_chat",
            "confidence": 0.0,
            "matched": [],
            "scores": {k: 0.0 for k in STYLE_PROMPT_HINTS.keys()},
            "reason": "empty_prompt_fallback",
        }

    scores = {k: 0.0 for k in STYLE_PROMPT_HINTS.keys()}
    matched = []

    for style_id, meta in STYLE_PROMPT_HINTS.items():
        weight_val = meta.get("weight", 1.0)
        weight = float(weight_val) if isinstance(weight_val, (int, float)) else 1.0
        hits = 0
        keywords = meta.get("keywords", [])
        if not isinstance(keywords, list):
            keywords = []
        for keyword in keywords:
            if keyword and keyword in text:
                hits += 1
                matched.append({"style_id": style_id, "keyword": keyword})
        if hits > 0:
            scores[style_id] = float(hits) * weight

    best_style = max(scores, key=lambda style_id: scores[style_id])
    sorted_scores = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    top = sorted_scores[0][1]
    second = sorted_scores[1][1] if len(sorted_scores) > 1 else 0.0
    confidence = 0.0
    if top > 0:
        confidence = min(1.0, (top - second + 1.0) / (top + 1.0))

    reason = "keyword_match"
    if top <= 0:
        best_style = "natural_chat"
        reason = "no_keyword_fallback"

    return {
        "style_id": best_style,
        "confidence": round(confidence, 3),
        "matched": matched,
        "scores": scores,
        "reason": reason,
    }


def _llm_parse_prompt(prompt: str, api_key_override: str | None = None) -> dict:
    # 使用远程 LLM（OpenAI 兼容接口）对自然语言 prompt 进行更精细的风格解析
    # 详细行为说明：
    # - 首先通过 api_key_override 或环境变量查找可用的 API Key 与目标模型与 URL；若未找到 API Key 或 prompt 为空，
    #   会直接回退到本地关键词解析（调用 _style_from_prompt），并在返回结果中包含 llm_trace 以便上层诊断。
    # - 向 LLM 发送 system+user 消息，期望得到仅含 JSON 的响应；但考虑现实环境中 LLM 的输出不稳定，
    #   函数包含多重容错路径：直接解析为 JSON、从 choices/message.content 中提取再解析、以及最终的本地回退。
    # - 对 LLM 响应的解析步骤：
    #   1. 尝试把 HTTP 响应整体解析为 JSON（一些服务返回完整 JSON 包含 choices）。
    #   2. 若第一步失败，尝试从 JSON 的 choices[0].message.content 或 choices[0].text 中提取文本并解析为 JSON。
    #   3. 若仍无法解析，回退到本地关键词解析并在 llm_trace 中记录失败原因与耗时。
    # - 返回结构：{ style_id, confidence, matched, scores, reason, suggested_tuning, llm_trace }
    # - 安全与隐私说明：API key 来源优先级为函数参数 > OPENAI_API_KEY > LLM_API_KEY，调用者应确保密钥管理安全。
    model_name = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    api_key = (
        str(api_key_override or "").strip()
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    api_url = os.environ.get(
        "LLM_API_URL", "https://api.openai.com/v1/chat/completions"
    )
    if not api_key or not prompt.strip():
        fallback = _style_from_prompt(prompt)
        trace = {
            "stage": "llm_parse",
            "provider": "openai_compatible",
            "attempted": False,
            "source": "keyword_fallback",
            "reason": "missing_api_key_or_empty_prompt",
            "elapsed_ms": 0.0,
            "model": model_name,
            "api_url": api_url,
        }
        fallback["llm_trace"] = [trace]
        return fallback

    system_msg = (
        "You are an assistant that maps free-text audio style prompts to a known set of"
        " style IDs: natural_chat, clear_bright, warm_close, radio_host."
        " Respond with JSON only with keys: parsed_style_id, confidence (0-1), reason,"
        " matched (list of keywords you matched), scores (map of style->score),"
        " optional suggested_tuning (gain_db, eq_low_db, eq_presence_db, compressor_ratio, compressor_threshold_db, noise_reduction, gate_db)."
    )
    user_msg = f"Prompt: {prompt}\n\nReturn the JSON object only."

    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ],
        "temperature": 0.2,
        "max_tokens": 300,
    }

    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    started = time.perf_counter()
    try:
        req = urllib.request.Request(
            api_url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            try:
                data = json.loads(raw)
            except Exception:
                text = raw
                try:
                    choices = json.loads(raw).get("choices", [])
                    if choices:
                        text = choices[0].get("message", {}).get("content", "")
                except Exception:
                    text = raw
                try:
                    parsed = json.loads(text)
                except Exception:
                    fallback = _style_from_prompt(prompt)
                    fallback["llm_trace"] = [
                        {
                            "stage": "llm_parse",
                            "provider": "openai_compatible",
                            "attempted": True,
                            "source": "keyword_fallback",
                            "reason": "llm_response_not_json",
                            "elapsed_ms": round(
                                (time.perf_counter() - started) * 1000.0, 2
                            ),
                            "model": model_name,
                            "api_url": api_url,
                        }
                    ]
                    return fallback
            else:
                choices = data.get("choices") or []
                if choices and isinstance(choices, list):
                    content = (
                        choices[0].get("message", {}).get("content")
                        if isinstance(choices[0].get("message"), dict)
                        else choices[0].get("text")
                    )
                    if content:
                        try:
                            parsed = json.loads(content)
                        except Exception:
                            fallback = _style_from_prompt(prompt)
                            fallback["llm_trace"] = [
                                {
                                    "stage": "llm_parse",
                                    "provider": "openai_compatible",
                                    "attempted": True,
                                    "source": "keyword_fallback",
                                    "reason": "llm_content_not_json",
                                    "elapsed_ms": round(
                                        (time.perf_counter() - started) * 1000.0, 2
                                    ),
                                    "model": model_name,
                                    "api_url": api_url,
                                }
                            ]
                            return fallback
                else:
                    fallback = _style_from_prompt(prompt)
                    fallback["llm_trace"] = [
                        {
                            "stage": "llm_parse",
                            "provider": "openai_compatible",
                            "attempted": True,
                            "source": "keyword_fallback",
                            "reason": "llm_no_choices",
                            "elapsed_ms": round(
                                (time.perf_counter() - started) * 1000.0, 2
                            ),
                            "model": model_name,
                            "api_url": api_url,
                        }
                    ]
                    return fallback

        parsed = parsed or {}
        style_id = (
            parsed.get("parsed_style_id")
            or parsed.get("style_id")
            or _style_from_prompt(prompt).get("style_id")
        )
        confidence = float(parsed.get("confidence") or 0.0)
        reason = parsed.get("reason") or "llm_parsed"
        matched = parsed.get("matched") or []
        scores = parsed.get("scores") or {}
        suggested = parsed.get("suggested_tuning") or parsed.get("suggested") or {}
        return {
            "style_id": style_id,
            "confidence": max(0.0, min(1.0, confidence)),
            "matched": matched,
            "scores": scores,
            "reason": reason,
            "suggested_tuning": suggested,
            "llm_trace": [
                {
                    "stage": "llm_parse",
                    "provider": "openai_compatible",
                    "attempted": True,
                    "source": "llm",
                    "reason": "llm_success",
                    "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
                    "model": model_name,
                    "api_url": api_url,
                }
            ],
        }
    except urllib.error.HTTPError as exc:
        fallback = _style_from_prompt(prompt)
        fallback["llm_trace"] = [
            {
                "stage": "llm_parse",
                "provider": "openai_compatible",
                "attempted": True,
                "source": "keyword_fallback",
                "reason": "llm_http_error",
                "error": str(exc),
                "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
                "model": model_name,
                "api_url": api_url,
            }
        ]
        return fallback
    except Exception as exc:
        fallback = _style_from_prompt(prompt)
        fallback["llm_trace"] = [
            {
                "stage": "llm_parse",
                "provider": "openai_compatible",
                "attempted": True,
                "source": "keyword_fallback",
                "reason": "llm_exception",
                "error": str(exc),
                "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
                "model": model_name,
                "api_url": api_url,
            }
        ]
        return fallback


def _run_virtual_test(payload: dict) -> dict:
    # 运行虚拟音频后端进行合成信号的测试（用于不依赖真实麦克风的调试场景）
    # 详细说明：
    # - 功能：使用一个可合成的虚拟音频源（正弦、噪声或扫频）作为输入，代替真实麦克风进行调试或自动化验证。
    # - 可配置项（来自 payload）：waveform/amplitude/freq/sweep_end 以及用于采样的 samplerate/channels/frames_per_block/loops。
    # - 校验逻辑：
    #   * waveform 只接受 'sine'/'noise'/'sweep'，其他值回退为 'sine'；
    #   * amplitude 限制在 [0.0, 1.0] 区间，避免输出过大导致溢出或非线性失真；
    #   * freq/sweep_end 若 <= 0 则使用默认值以保证信号有效。
    # - 工作流程：创建 MiniaudioVirtualBackend -> 获取默认输入设备 -> 打开输入流 -> 读取数据并计算指标 -> 返回聚合结果
    # - 返回值包含：
    #   * ok: 是否成功
    #   * device: 设备 id/name
    #   * config: 实际使用的测试配置
    #   * summary: 汇总统计（平均 RMS/peak 与耗时）
    #   * iterations: 每次循环的详细测量结果（便于绘制曲线或诊断异常）
    from audio_agent.hardware.backends.miniaudio_virtual import MiniaudioVirtualBackend

    waveform = str(payload.get("waveform", "sine")).strip().lower()
    if waveform not in {"sine", "noise", "sweep"}:
        waveform = "sine"

    amplitude = float(payload.get("amplitude", 0.1))
    amplitude = max(0.0, min(1.0, amplitude))
    freq = float(payload.get("freq", 1000.0))
    if freq <= 0:
        freq = 1000.0
    sweep_end = float(payload.get("sweep_end", 8000.0))
    if sweep_end <= 0:
        sweep_end = 8000.0

    params = _extract_stream_params(payload)
    samplerate = params["samplerate"]
    channels = params["channels"]
    frames_per_block = params["frames_per_block"]
    loops = params["loops"]

    backend = MiniaudioVirtualBackend(
        waveform=waveform, amplitude=amplitude, freq=freq, sweep_end=sweep_end
    )
    dev = backend.get_default_input()
    if dev is None:
        return {"ok": False, "error": "virtual input device not available"}

    start = time.perf_counter()
    # 使用上下文管理器确保流被正确打开与关闭
    with backend.open_input_stream(
        dev["id"], samplerate=samplerate, channels=channels
    ) as stream:
        iterations, rms_values, peak_values = _collect_stream_metrics(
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
        "summary": _build_summary(
            rms_values=rms_values, peak_values=peak_values, elapsed_ms=elapsed_ms
        ),
        "iterations": iterations,
    }


def _evaluate_style_result(style_id: str, result: dict) -> dict:
    # 根据风格预设（STYLE_PRESETS）判断虚拟测试结果是否落在目标区间，并给出可操作的调整建议
    # - 返回结构（示例）：{"fit": "good|warn|bad|unknown", "message": "...", "adjustments": [...]}
    # - 判定规则：
    #   * 若找不到风格预设 -> fit = "unknown"
    #   * 若 avg_rms_db 为 None -> fit = "bad"（表示没有采到有效信号）
    #   * 若 avg_rms_db < rms_min -> fit = "warn"（偏低），若 > rms_max -> fit = "warn"（偏高），否则 fit = "good"
    # - 返回的 adjustments 列表包含若干可采取的步骤（文字建议），便于在 UI 中直接展示给操作人员或用于自动化调整策略
    # - 说明：这里只对电平（RMS）做了简要判断，若需要更复杂的适配（例如频段对齐、动态范围分析）可以在此扩展更多度量和规则
    preset = _get_style_preset(style_id)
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
        # 没有有效测量值，提示检查虚拟后端配置
        fit = "bad"
        message = "没有采到有效虚拟信号"
        adjustments.append("检查虚拟后端配置或提高 amplitude")
    elif avg_rms_db < rms_min:
        # 电平偏低，给出提升增益的建议
        fit = "warn"
        message = f"当前风格电平偏低（avg_rms_db={avg_rms_db:.1f}）"
        adjustments.append("提高输入增益或把 amplitude 增加 0.01~0.03")
    elif avg_rms_db > rms_max:
        # 电平偏高，给出降低增益的建议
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


def _record_action(name: str, params: dict):
    # 将动作记录到 decision.executor（若存在），并尽量保证调用不会因异常而影响 API 响应
    # - 参数：name 为动作名，params 为动作参数字典
    # - 行为：如果 controller.decision.executor 存在，则调用其 execute 方法。execute 的具体实现可能会将动作入队、同步执行或触发异步流程，
    #   这里不对其返回值或副作用做假设，仅尝试调用以便记录/触发动作。
    # - 错误处理：为了不影响 API 主流程，任何异常都会被静默捕获（logging 可在未来加强以便排查）
    try:
        decision = getattr(controller, "decision", None)
        executor = getattr(decision, "executor", None)
        if executor is not None:
            executor.execute({"name": name, "params": params})
    except Exception:
        pass


def _target_center_db(style_id: str) -> float | None:
    # 返回指定风格目标区间的中心电平值（若可用）
    # - 用途：在需要以目标中心为参考计算偏差或自动调整时使用
    preset = _get_style_preset(style_id)
    if preset is None:
        return None
    target = preset.get("target", {})
    rms_min = target.get("rms_min_db")
    rms_max = target.get("rms_max_db")
    if rms_min is None or rms_max is None:
        return None
    return float(rms_min + rms_max) / 2.0


def _resolve_mic_device(backend, request_device_id):
    # 根据请求的 device_id 解析并返回实际的设备 id 与名称
    # - 支持的请求形式：None/""/"default"（表示使用默认输入）或具体的数字 id（字符串或整数）
    # - 返回三元组 (device_id, device_name, error_msg)，在发生错误时返回 (None, None, err)
    # - 说明：不同 backend 的设备查询接口返回结构可能不同；这里期望 backend.get_default_input() 返回包含 id/name 的映射，
    #   而 backend.get_device_info(device_id) 返回包含 name 字段的字典或类似结构。如果 backend 的实现不同，应在 backend 层做适配。
    if request_device_id in (None, "", "default"):
        dev = backend.get_default_input()
        if dev is None:
            return None, None, "default microphone not available"
        return (dev.get("id", dev.get("index")), dev.get("name", "default input"), None)

    # 若传入为字符串且仅为数字，转换为 int 以便底层 backend 使用索引查找
    if isinstance(request_device_id, str) and request_device_id.strip().isdigit():
        request_device_id = int(request_device_id.strip())
    info = backend.get_device_info(request_device_id)
    return request_device_id, info.get("name", str(request_device_id)), None


def _run_mic_test(payload: dict) -> dict:
    # 使用真实麦克风（SoundDeviceBackend）运行采样测试并计算指标
    # - 功能：打开指定或默认麦克风，按 frames_per_block/loops 读取音频并计算 RMS/峰值/频段能量
    # - payload 支持字段：device_id, samplerate, channels, frames_per_block, loops
    # - 返回结构与虚拟测试一致（device/config/summary/iterations），并包含 ok / error 信息以便前端处理
    # - 注意：真实麦克风读取可能涉及阻塞/权限/设备丢失等问题，调用处应做好超时与异常处理；本函数会把硬件错误封装为返回值中的 error 字段
    from audio_agent.hardware.backends.sounddevice_backend import SoundDeviceBackend

    params = _extract_stream_params(payload)
    samplerate = params["samplerate"]
    channels = params["channels"]
    frames_per_block = params["frames_per_block"]
    loops = params["loops"]

    backend = SoundDeviceBackend()
    request_device_id = payload.get("device_id", None)
    device_id, device_name, err = _resolve_mic_device(backend, request_device_id)
    if err is not None:
        return {"ok": False, "error": err}

    start = time.perf_counter()
    with backend.open_input_stream(
        device_id, samplerate=samplerate, channels=channels
    ) as stream:
        iterations, rms_values, peak_values = _collect_stream_metrics(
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
        "summary": _build_summary(
            rms_values=rms_values, peak_values=peak_values, elapsed_ms=elapsed_ms
        ),
        "iterations": iterations,
    }


def _default_mic_profile() -> dict:
    # 返回一个用于手动或自动微调的默认麦克风配置模板
    # - 字段含义与典型取值范围：
    #   * gain_db: 增益补偿，单位 dB，通常在 -12.0 ~ +12.0 范围内
    #   * eq_low_db: 低频增益/衰减，单位 dB
    #   * eq_presence_db: 中高频存在感增益/衰减，单位 dB
    #   * compressor_ratio: 压缩比，例如 2.0 表示 2:1
    #   * compressor_threshold_db: 压缩器阈值，单位 dB
    #   * noise_reduction: 降噪强度（0.0-1.0），数值越大代表更强的噪声抑制
    #   * gate_db: 噪声门阈值，单位 dB
    # - 说明：这些参数为建议起点，实际调优应结合测量结果与听感进行迭代调整。
    return {
        "gain_db": 0.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "noise_reduction": 0.2,
        "gate_db": -60.0,
    }


def _err(
    code: str,
    message: str,
    *,
    request_id: str | None = None,
    trace_id: str | None = None,
    **extra: Any,
) -> dict:
    body: dict[str, Any] = {
        "ok": False,
        "error": {"code": str(code), "message": str(message)},
    }
    if request_id is not None:
        body["request_id"] = str(request_id)
    if trace_id is not None:
        body["trace_id"] = str(trace_id)
    if extra:
        body.update(extra)
    return body


# 配置跨域（CORS）中间件：允许本地开发时的前端访问 API
# - 仅允许来自本地开发地址的请求以减少不必要的风险；若需要开放到公网，请在部署时调整此处配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 创建应用控制器并初始化内部状态
# - create_application 返回包含决策引擎、执行器等的控制对象，action_notifier 用于事件推送到前端或日志
controller = create_application(action_notifier=api_events.notify)
_state: dict[str, Any] = {
    "status": "stopped",
    "backend_mode": "auto",
    "mic_tuning_profile": _default_mic_profile(),
    "backend_config": {
        "virtual": {
            "waveform": "sine",
            "amplitude": 0.1,
            "freq": 1000.0,
            "sweep_end": 8000.0,
        }
    },
}


# 自动查找并挂载前端静态文件（若存在）
# - 从当前文件所在目录向上查找 `frontend` 文件夹并挂载为 `/static`，同时为根路径返回 index.html
frontend_dir = None
try:
    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / "frontend"
        if candidate.exists() and candidate.is_dir():
            frontend_dir = candidate
            break
except Exception:
    frontend_dir = None

if frontend_dir is not None:
    app.mount(
        "/static", StaticFiles(directory=str(frontend_dir), html=True), name="frontend"
    )

    @app.get("/")
    async def root_index():
        # 返回前端的 index.html（仅在存在时），否则返回简要错误信息
        index_file = frontend_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return {"ok": False, "error": "index not found"}


# REST 接口：启动 agent
# - 方法：POST /api/start
# - 功能：启动 controller（决策/执行引擎），并更新内部状态
@app.post("/api/start")
async def start_agent():
    try:
        controller.start()
        _state["status"] = "running"
        return {"status": "running"}
    except Exception as e:
        return {"error": str(e)}


# REST 接口：停止 agent
# - 方法：POST /api/stop
# - 功能：停止 controller 并更新内部状态
@app.post("/api/stop")
async def stop_agent():
    try:
        controller.stop()
        _state["status"] = "stopped"
        return {"status": "stopped"}
    except Exception as e:
        return {"error": str(e)}


# REST 接口：查询 agent 运行状态
# - 方法：GET /api/status
# - 返回：{status: "running"|"stopped"|"unknown"}
@app.get("/api/status")
async def status():
    return {"status": _state.get("status", "unknown")}


# REST 接口：列出决策执行器的历史动作
# - 方法：GET /api/decision/actions
# - 返回：{ ok: bool, actions: [...] }
@app.get("/api/decision/actions")
async def decision_actions():
    try:
        decision = getattr(controller, "decision", None)
        if decision is None:
            return _err("decision_not_available", "decision not available")
        executor = getattr(decision, "executor", None)
        if executor is None:
            return _err("executor_not_available", "executor not available")
        actions = []
        for a in getattr(executor, "history", []):
            try:
                actions.append({"name": a.name, "params": a.params})
            except Exception:
                actions.append({"repr": str(a)})
        return {"ok": True, "actions": actions}
    except Exception as e:
        return _err("decision_actions_failed", str(e))


# REST 接口：获取决策执行器的电路/内部状态（用于调试）
# - 方法：GET /api/decision/circuit
# - 依赖 executor.get_circuit_state
@app.get("/api/decision/circuit")
async def decision_circuit():
    try:
        decision = getattr(controller, "decision", None)
        executor = getattr(decision, "executor", None) if decision is not None else None
        if executor is None or not hasattr(executor, "get_circuit_state"):
            return _err("circuit_state_not_available", "circuit state not available")
        return {"ok": True, "circuit": executor.get_circuit_state()}
    except Exception as e:
        return _err("decision_circuit_failed", str(e))


# REST 接口：获取决策执行器的审计日志
# - 方法：GET /api/decision/audit
# - 支持按 limit/status/action_name/request_id 过滤
@app.get("/api/decision/audit")
async def decision_audit(
    limit: int = 200,
    status: str | None = None,
    action_name: str | None = None,
    request_id: str | None = None,
):
    try:
        decision = getattr(controller, "decision", None)
        executor = getattr(decision, "executor", None) if decision is not None else None
        if executor is None or not hasattr(executor, "get_audit_logs"):
            return _err("audit_not_available", "audit not available")
        logs = executor.get_audit_logs(
            limit=limit,
            status=status,
            action_name=action_name,
            request_id=request_id,
        )
        stable_logs = []
        for it in logs:
            if not isinstance(it, dict):
                continue
            stable_logs.append(
                {
                    "ts": it.get("ts"),
                    "request_id": it.get("request_id"),
                    "trace_id": it.get("trace_id"),
                    "status": it.get("status"),
                    "action": it.get("action"),
                    "attempts": it.get("attempts"),
                    "timeout_ms": it.get("timeout_ms"),
                    "max_retries": it.get("max_retries"),
                    "duration_ms": it.get("duration_ms"),
                    "idempotency_key": it.get("idempotency_key"),
                    "reason": it.get("reason"),
                    "error": it.get("error"),
                }
            )
        return {"ok": True, "logs": stable_logs}
    except Exception as e:
        return _err("decision_audit_failed", str(e))


# REST 接口：执行决策动作
# - 方法：POST /api/decision/execute
# - 支持单个 action 或批量 actions；返回执行结果与 summary
# - options 字段说明（放入 executor 的 options）：
#   * request_id: 请求 id，用于链路追踪
#   * trace_id: trace id，可用于聚合多个请求为同一追踪流
#   * timeout_ms: 每项 action 的超时（毫秒），由 executor 实现具体超时策略
#   * max_retries: 最大重试次数（由 executor 解释并实现）
#   * idempotency_key: 幂等键，便于 executor 在重试或重复请求时避免重复副作用
# - 批量模式行为：当请求中包含 actions 列表时，会对每项逐个执行并返回每项的结果；
#   summary 字段汇总成功/失败数，并返回 partial 表示是否部分成功。
@app.post("/api/decision/execute")
async def decision_execute(action: dict):
    req = action if isinstance(action, dict) else {}
    request_id = str(req.get("request_id") or uuid.uuid4().hex)
    trace_id = str(req.get("trace_id") or request_id)
    try:
        decision = getattr(controller, "decision", None)
        if decision is None:
            return _err(
                "decision_not_available",
                "decision not available",
                request_id=request_id,
                trace_id=trace_id,
            )
        executor = getattr(decision, "executor", None)
        if executor is None:
            return _err(
                "executor_not_available",
                "executor not available",
                request_id=request_id,
                trace_id=trace_id,
            )

        options = {
            "request_id": request_id,
            "trace_id": trace_id,
            "timeout_ms": req.get("timeout_ms"),
            "max_retries": req.get("max_retries"),
            "idempotency_key": req.get("idempotency_key"),
        }

        if isinstance(req.get("actions"), list):
            results = []
            for idx, item in enumerate(req.get("actions", [])):
                if not isinstance(item, dict):
                    results.append(
                        {
                            "ok": False,
                            "index": idx,
                            "error": {
                                "code": "invalid_action_item",
                                "message": "invalid action item",
                            },
                        }
                    )
                    continue
                per_item_opts = dict(options)
                if item.get("idempotency_key"):
                    per_item_opts["idempotency_key"] = item.get("idempotency_key")
                if item.get("request_id"):
                    per_item_opts["request_id"] = item.get("request_id")
                if item.get("trace_id"):
                    per_item_opts["trace_id"] = item.get("trace_id")
                try:
                    res = executor.execute(item, options=per_item_opts)
                    results.append(
                        {
                            "ok": True,
                            "index": idx,
                            "result": {
                                "name": getattr(res, "name", None),
                                "params": getattr(res, "params", None),
                            },
                        }
                    )
                except Exception as e:
                    results.append(
                        {
                            "ok": False,
                            "index": idx,
                            "error": {
                                "code": "action_execute_failed",
                                "message": str(e),
                            },
                        }
                    )

            success_count = len([x for x in results if x.get("ok")])
            return {
                "ok": success_count == len(results),
                "partial": success_count != len(results),
                "request_id": request_id,
                "trace_id": trace_id,
                "results": results,
                "summary": {
                    "total": len(results),
                    "succeeded": success_count,
                    "failed": len(results) - success_count,
                },
            }

        payload = req.get("action") if isinstance(req.get("action"), dict) else req
        res = executor.execute(payload, options=options)
        return {
            "ok": True,
            "request_id": request_id,
            "trace_id": trace_id,
            "result": {
                "name": getattr(res, "name", None),
                "params": getattr(res, "params", None),
            },
        }
    except Exception as e:
        return _err(
            "decision_execute_failed", str(e), request_id=request_id, trace_id=trace_id
        )


# WebSocket 接口：用于向前端推送事件并保持连接
# - 方法：WebSocket /ws/agent
# - 行为：在连接期间注册到 api_events（register 会把 websocket 放入订阅列表），服务器可通过 api_events.notify 向所有注册客户端推送事件。
# - 此处的 receive_text() 主要用于维持连接与接收心跳/客户端消息，断开或抛出 WebSocketDisconnect 时会触发注销（unregister）。
@app.websocket("/ws/agent")
async def ws_agent(websocket: WebSocket):
    await websocket.accept()
    await api_events.register(websocket)
    try:
        while True:
            try:
                await websocket.receive_text()
            except WebSocketDisconnect:
                break
            except Exception:
                await asyncio.sleep(0.1)
    finally:
        await api_events.unregister(websocket)


# REST 接口：设置/保存麦克风调音配置
# - 方法：POST /api/hardware/mic_profile
# - 请求体示例：{"profile": {...}, "request_id": "..."}
# - 行为：更新内部 _state 并记录动作，同时触发 action_executed 事件通知前端
@app.post("/api/hardware/mic_profile")
async def hardware_set_mic_profile(payload: dict | None = None):
    body = payload or {}
    profile = body.get("profile") or {}
    req_id = str(body.get("request_id") or uuid.uuid4().hex)
    trace_id = str(body.get("trace_id") or req_id)
    try:
        _state["mic_tuning_profile"] = profile
        _record_action("apply_mic_tuning_profile_manual", {"profile": profile})
        try:
            api_events.notify(
                {
                    "event_type": "action_executed",
                    "request_id": req_id,
                    "trace_id": trace_id,
                    "source": "api.server",
                    "payload": {
                        "action": {
                            "name": "apply_mic_tuning_profile_manual",
                            "params": {"profile": profile},
                        },
                    },
                }
            )
        except Exception:
            pass
        return {
            "ok": True,
            "request_id": req_id,
            "trace_id": trace_id,
            "profile": profile,
        }
    except Exception as e:
        return _err(
            "mic_profile_apply_failed", str(e), request_id=req_id, trace_id=trace_id
        )
