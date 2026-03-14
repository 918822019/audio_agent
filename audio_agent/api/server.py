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
    val = float(value)
    return val if np.isfinite(val) else None


def _clamp_int(value, default: int, min_v: int, max_v: int) -> int:
    try:
        parsed = int(value)
    except Exception:
        parsed = default
    return max(min_v, min(max_v, parsed))


def _extract_stream_params(payload: dict) -> dict:
    return {
        "samplerate": _clamp_int(payload.get("samplerate", 48000), 48000, 8000, 192000),
        "channels": _clamp_int(payload.get("channels", 1), 1, 1, 2),
        "frames_per_block": _clamp_int(payload.get("frames_per_block", 4800), 4800, 256, 96000),
        "loops": _clamp_int(payload.get("loops", 5), 5, 1, 20),
    }


def _collect_stream_metrics(stream, frames_per_block: int, loops: int, samplerate: int):
    iterations = []
    rms_values = []
    peak_values = []

    for _ in range(loops):
        chunk = stream.read(frames_per_block)
        data = chunk[0] if isinstance(chunk, tuple) else chunk
        arr = np.asarray(data, dtype=np.float64).reshape(-1)
        rms_value = _safe_json_float(rms_db(arr))
        peak_value = _safe_json_float(peak_db(arr))
        bands = band_levels_db(arr, samplerate=samplerate)
        band_values = {k: _safe_json_float(v) for k, v in bands.items()}
        iterations.append({"rms_db": rms_value, "peak_db": peak_value, "bands_db": band_values})
        rms_values.append(rms_value)
        peak_values.append(peak_value)

    return iterations, rms_values, peak_values


def _build_summary(rms_values: list, peak_values: list, elapsed_ms: float) -> dict:
    finite_rms = [v for v in rms_values if v is not None]
    finite_peak = [v for v in peak_values if v is not None]
    return {
        "avg_rms_db": (_safe_json_float(np.mean(finite_rms)) if finite_rms else None),
        "avg_peak_db": (_safe_json_float(np.mean(finite_peak)) if finite_peak else None),
        "elapsed_ms": float(elapsed_ms),
    }


STYLE_PRESETS = {
    "natural_chat": {
        "name": "自然聊天",
        "description": "轻处理，优先自然和耐听。",
        "virtual_config": {"waveform": "sine", "amplitude": 0.08, "freq": 220.0, "sweep_end": 4000.0},
        "tuning": {"gain_db": 3, "eq": "低频轻切，高中频基本保持", "compressor": "2:1 轻压缩", "noise_control": "轻度降噪"},
        "target": {"rms_min_db": -56.0, "rms_max_db": -38.0},
    },
    "clear_bright": {
        "name": "清晰通透",
        "description": "突出咬字和清晰度，适合聊天与带货。",
        "virtual_config": {"waveform": "sine", "amplitude": 0.1, "freq": 1800.0, "sweep_end": 6000.0},
        "tuning": {"gain_db": 4, "eq": "削 200~350Hz，提 2k~4kHz", "compressor": "3:1 中等压缩", "noise_control": "中度降噪"},
        "target": {"rms_min_db": -54.0, "rms_max_db": -34.0},
    },
    "warm_close": {
        "name": "厚重贴耳",
        "description": "强调近讲感和厚度，适合陪伴类直播。",
        "virtual_config": {"waveform": "sine", "amplitude": 0.12, "freq": 180.0, "sweep_end": 2500.0},
        "tuning": {"gain_db": 5, "eq": "补 120~220Hz，压 4kHz 以上尖锐感", "compressor": "4:1 中强压缩", "noise_control": "门限略高，收环境声"},
        "target": {"rms_min_db": -50.0, "rms_max_db": -30.0},
    },
    "radio_host": {
        "name": "直播电台感",
        "description": "稳定、贴耳、存在感强，适合主持型播报。",
        "virtual_config": {"waveform": "sweep", "amplitude": 0.11, "freq": 120.0, "sweep_end": 5000.0},
        "tuning": {"gain_db": 4, "eq": "低切 80Hz，提 1.5k~3kHz，轻压齿音", "compressor": "4:1 稳态压缩", "noise_control": "中度降噪 + 轻门限"},
        "target": {"rms_min_db": -52.0, "rms_max_db": -32.0},
    },
}

STYLE_PROMPT_HINTS: dict[str, dict[str, Any]] = {
    "natural_chat": {"keywords": ["自然", "聊天", "轻松", "日常", "clean", "natural", "casual"], "weight": 1.0},
    "clear_bright": {"keywords": ["清晰", "通透", "带货", "咬字", "明亮", "bright", "clear"], "weight": 1.15},
    "warm_close": {"keywords": ["温暖", "厚", "贴耳", "御姐", "御姐音", "磁性", "陪伴", "低沉", "warm", "close", "deep"], "weight": 1.15},
    "radio_host": {"keywords": ["电台", "主持", "播报", "主播", "稳定", "专业", "radio", "host", "broadcast"], "weight": 1.2},
}


def _get_style_preset(style_id: str):
    return STYLE_PRESETS.get(style_id)


def _style_from_prompt(prompt: str) -> dict:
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

    return {"style_id": best_style, "confidence": round(confidence, 3), "matched": matched, "scores": scores, "reason": reason}


def _llm_parse_prompt(prompt: str, api_key_override: str | None = None) -> dict:
    model_name = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    api_key = str(api_key_override or "").strip() or os.environ.get("OPENAI_API_KEY") or os.environ.get("LLM_API_KEY")
    api_url = os.environ.get("LLM_API_URL", "https://api.openai.com/v1/chat/completions")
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
        "messages": [{"role": "system", "content": system_msg}, {"role": "user", "content": user_msg}],
        "temperature": 0.2,
        "max_tokens": 300,
    }

    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    started = time.perf_counter()
    try:
        req = urllib.request.Request(api_url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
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
                    fallback["llm_trace"] = [{
                        "stage": "llm_parse",
                        "provider": "openai_compatible",
                        "attempted": True,
                        "source": "keyword_fallback",
                        "reason": "llm_response_not_json",
                        "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
                        "model": model_name,
                        "api_url": api_url,
                    }]
                    return fallback
            else:
                choices = data.get("choices") or []
                if choices and isinstance(choices, list):
                    content = choices[0].get("message", {}).get("content") if isinstance(choices[0].get("message"), dict) else choices[0].get("text")
                    if content:
                        try:
                            parsed = json.loads(content)
                        except Exception:
                            fallback = _style_from_prompt(prompt)
                            fallback["llm_trace"] = [{
                                "stage": "llm_parse",
                                "provider": "openai_compatible",
                                "attempted": True,
                                "source": "keyword_fallback",
                                "reason": "llm_content_not_json",
                                "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
                                "model": model_name,
                                "api_url": api_url,
                            }]
                            return fallback
                else:
                    fallback = _style_from_prompt(prompt)
                    fallback["llm_trace"] = [{
                        "stage": "llm_parse",
                        "provider": "openai_compatible",
                        "attempted": True,
                        "source": "keyword_fallback",
                        "reason": "llm_no_choices",
                        "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
                        "model": model_name,
                        "api_url": api_url,
                    }]
                    return fallback

        parsed = parsed or {}
        style_id = parsed.get("parsed_style_id") or parsed.get("style_id") or _style_from_prompt(prompt).get("style_id")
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
            "llm_trace": [{
                "stage": "llm_parse",
                "provider": "openai_compatible",
                "attempted": True,
                "source": "llm",
                "reason": "llm_success",
                "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
                "model": model_name,
                "api_url": api_url,
            }],
        }
    except urllib.error.HTTPError as exc:
        fallback = _style_from_prompt(prompt)
        fallback["llm_trace"] = [{
            "stage": "llm_parse",
            "provider": "openai_compatible",
            "attempted": True,
            "source": "keyword_fallback",
            "reason": "llm_http_error",
            "error": str(exc),
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
            "model": model_name,
            "api_url": api_url,
        }]
        return fallback
    except Exception as exc:
        fallback = _style_from_prompt(prompt)
        fallback["llm_trace"] = [{
            "stage": "llm_parse",
            "provider": "openai_compatible",
            "attempted": True,
            "source": "keyword_fallback",
            "reason": "llm_exception",
            "error": str(exc),
            "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
            "model": model_name,
            "api_url": api_url,
        }]
        return fallback


def _run_virtual_test(payload: dict) -> dict:
    # 运行虚拟音频后端进行合成信号的测试（用于不依赖真实麦克风的调试场景）
    # - payload 中允许指定 waveform/amplitude/freq/sweep_end 等参数，函数会进行合法性校验与范围限制
    # - 使用 MiniaudioVirtualBackend 生成虚拟输入设备并读取音频数据，随后调用 _collect_stream_metrics 采集统计数据
    # - 返回包含设备信息、配置、summary（平均值）和每次迭代的详细测量结果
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

    backend = MiniaudioVirtualBackend(waveform=waveform, amplitude=amplitude, freq=freq, sweep_end=sweep_end)
    dev = backend.get_default_input()
    if dev is None:
        return {"ok": False, "error": "virtual input device not available"}

    start = time.perf_counter()
    # 使用上下文管理器确保流被正确打开与关闭
    with backend.open_input_stream(dev["id"], samplerate=samplerate, channels=channels) as stream:
        iterations, rms_values, peak_values = _collect_stream_metrics(stream=stream, frames_per_block=frames_per_block, loops=loops, samplerate=samplerate)
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    return {
        "ok": True,
        "device": {"id": dev.get("id"), "name": dev.get("name")},
        "config": {"waveform": waveform, "amplitude": amplitude, "freq": freq, "sweep_end": sweep_end, "samplerate": samplerate, "channels": channels, "frames_per_block": frames_per_block, "loops": loops},
        "summary": _build_summary(rms_values=rms_values, peak_values=peak_values, elapsed_ms=elapsed_ms),
        "iterations": iterations,
    }


def _evaluate_style_result(style_id: str, result: dict) -> dict:
    # 根据预设目标判断虚拟测试结果是否落在目标区间，并给出可操作的调整建议
    # - 若找不到对应的预设风格，返回 unknown
    # - 主要依据 avg_rms_db 与预设的 rms_min_db / rms_max_db 来判定 fit 状态（good/warn/bad）
    preset = _get_style_preset(style_id)
    if preset is None:
        return {"fit": "unknown", "message": "style preset not found", "adjustments": []}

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
    adjustments.extend([f"建议增益: +{tuning.get('gain_db', 0)}dB", f"建议 EQ: {tuning.get('eq', '-')}", f"建议压缩: {tuning.get('compressor', '-')}", f"建议降噪: {tuning.get('noise_control', '-')}" ])
    return {"fit": fit, "message": message, "adjustments": adjustments}


def _record_action(name: str, params: dict):
    # 将动作记录到 decision.executor（若存在），此函数不应抛出异常，因此在异常时静默处理
    # - 说明：用于在 API 层记录用户触发或系统触发的动作，以便决策引擎执行或审计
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
    # - payload 可包含 device_id 指定要测试的设备；若未指定则使用默认输入
    # - 返回结构与虚拟测试一致，包含 device/config/summary/iterations 字段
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
    with backend.open_input_stream(device_id, samplerate=samplerate, channels=channels) as stream:
        iterations, rms_values, peak_values = _collect_stream_metrics(stream=stream, frames_per_block=frames_per_block, loops=loops, samplerate=samplerate)
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    return {
        "ok": True,
        "device": {"id": device_id, "name": device_name},
        "config": {"samplerate": samplerate, "channels": channels, "frames_per_block": frames_per_block, "loops": loops},
        "summary": _build_summary(rms_values=rms_values, peak_values=peak_values, elapsed_ms=elapsed_ms),
        "iterations": iterations,
    }


def _default_mic_profile() -> dict:
    # 返回一个用于手动或自动微调的默认麦克风配置模板
    # - 字段含义：增益、低频/存在感 EQ 调整、压缩比例与阈值、降噪强度、门限等
    return {
        "gain_db": 0.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "noise_reduction": 0.2,
        "gate_db": -60.0,
    }


def _err(code: str, message: str, *, request_id: str | None = None, trace_id: str | None = None, **extra: Any) -> dict:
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


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

controller = create_application(action_notifier=api_events.notify)
_state: dict[str, Any] = {
    "status": "stopped",
    "backend_mode": "auto",
    "mic_tuning_profile": _default_mic_profile(),
    "backend_config": {"virtual": {"waveform": "sine", "amplitude": 0.1, "freq": 1000.0, "sweep_end": 8000.0}},
}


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
    app.mount("/static", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    @app.get("/")
    async def root_index():
        index_file = frontend_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return {"ok": False, "error": "index not found"}


@app.post("/api/start")
async def start_agent():
    try:
        controller.start()
        _state["status"] = "running"
        return {"status": "running"}
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/stop")
async def stop_agent():
    try:
        controller.stop()
        _state["status"] = "stopped"
        return {"status": "stopped"}
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/status")
async def status():
    return {"status": _state.get("status", "unknown")}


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


@app.post("/api/decision/execute")
async def decision_execute(action: dict):
    req = action if isinstance(action, dict) else {}
    request_id = str(req.get("request_id") or uuid.uuid4().hex)
    trace_id = str(req.get("trace_id") or request_id)
    try:
        decision = getattr(controller, "decision", None)
        if decision is None:
            return _err("decision_not_available", "decision not available", request_id=request_id, trace_id=trace_id)
        executor = getattr(decision, "executor", None)
        if executor is None:
            return _err("executor_not_available", "executor not available", request_id=request_id, trace_id=trace_id)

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
                            "error": {"code": "invalid_action_item", "message": "invalid action item"},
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
                            "error": {"code": "action_execute_failed", "message": str(e)},
                        }
                    )

            success_count = len([x for x in results if x.get("ok")])
            return {
                "ok": success_count == len(results),
                "partial": success_count != len(results),
                "request_id": request_id,
                "trace_id": trace_id,
                "results": results,
                "summary": {"total": len(results), "succeeded": success_count, "failed": len(results) - success_count},
            }

        payload = req.get("action") if isinstance(req.get("action"), dict) else req
        res = executor.execute(payload, options=options)
        return {
            "ok": True,
            "request_id": request_id,
            "trace_id": trace_id,
            "result": {"name": getattr(res, "name", None), "params": getattr(res, "params", None)},
        }
    except Exception as e:
        return _err("decision_execute_failed", str(e), request_id=request_id, trace_id=trace_id)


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
                        "action": {"name": "apply_mic_tuning_profile_manual", "params": {"profile": profile}},
                    },
                }
            )
        except Exception:
            pass
        return {"ok": True, "request_id": req_id, "trace_id": trace_id, "profile": profile}
    except Exception as e:
        return _err("mic_profile_apply_failed", str(e), request_id=req_id, trace_id=trace_id)
