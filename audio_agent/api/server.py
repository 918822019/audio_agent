import asyncio
import time
import uuid
from typing import Any
import logging

import numpy as np

from fastapi import FastAPI, Body
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
import os
import json
import urllib.request
import urllib.error

from scipy.io import wavfile  # type: ignore[import-untyped]

from audio_agent.analysis.dynamics import peak_db, rms_db
from audio_agent.analysis.metrics import band_levels_db
from audio_agent.app import create_application
from audio_agent.api import events as api_events
from audio_agent.api.tune import llm_adapter

app = FastAPI(
    title="Audio Agent API",
    description=(
        "Audio Agent 的统一后端服务，提供硬件探测、决策执行、音频调优（Agent）、"
        "A/B 听感评测、实时控制与 WebSocket 事件推送能力。"
        "\n\n"
        "## 使用说明（Swagger）\n"
        "- 你可以先用 `/api/health` 与 `/api/status` 验证服务状态。\n"
        "- 决策链路建议从 `/api/decision/execute` + `/api/decision/audit` 开始。\n"
        "- 音频调优主入口是 `/api/audio/tune`（multipart/form-data 上传文件）。\n"
        "- 实时事件订阅可使用 WebSocket `/ws/agent`。\n"
        "\n"
        "## 统一返回约定\n"
        "- 成功：`ok=true`（大多数业务接口）\n"
        "- 失败：`ok=false` + `error.code/error.message`\n"
        "- 建议关注 `request_id/trace_id` 便于排障与链路追踪。"
    ),
    version="0.1.0",
)
logger = logging.getLogger("audio_agent.api.server")

from audio_agent.api import audio_tune

app.include_router(audio_tune.router, prefix="/api")


STYLE_PRESETS = {
    "natural_chat": {
        "name": "自然聊天",
        "description": "轻处理，优先自然和耐听。",
        "virtual_config": {"waveform": "sine", "amplitude": 0.08, "freq": 220.0, "sweep_end": 4000.0},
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
        "virtual_config": {"waveform": "sine", "amplitude": 0.1, "freq": 1800.0, "sweep_end": 6000.0},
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
        "virtual_config": {"waveform": "sine", "amplitude": 0.12, "freq": 180.0, "sweep_end": 2500.0},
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
        "virtual_config": {"waveform": "sweep", "amplitude": 0.11, "freq": 120.0, "sweep_end": 5000.0},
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
        "keywords": ["电台", "主持", "播报", "主播", "稳定", "专业", "radio", "host", "broadcast"],
        "weight": 1.2,
    },
}


def _safe_json_float(value: Any):
    val = float(value)
    return val if np.isfinite(val) else None


def _clamp_int(value: Any, default: int, min_v: int, max_v: int) -> int:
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

    best_style = max(scores, key=lambda sid: scores[sid])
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
            parsed = None
            try:
                data = json.loads(raw)
                choices = data.get("choices") or []
                if choices and isinstance(choices, list):
                    content = choices[0].get("message", {}).get("content")
                    if content:
                        parsed = json.loads(content)
            except Exception:
                parsed = None

            if not isinstance(parsed, dict):
                fallback = _style_from_prompt(prompt)
                fallback["llm_trace"] = [
                    {
                        "stage": "llm_parse",
                        "provider": "openai_compatible",
                        "attempted": True,
                        "source": "keyword_fallback",
                        "reason": "llm_content_not_json",
                        "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
                        "model": model_name,
                        "api_url": api_url,
                    }
                ]
                return fallback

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
    with backend.open_input_stream(dev["id"], samplerate=samplerate, channels=channels) as stream:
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
        "summary": _build_summary(rms_values=rms_values, peak_values=peak_values, elapsed_ms=elapsed_ms),
        "iterations": iterations,
    }


def _evaluate_style_result(style_id: str, result: dict) -> dict:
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


def _record_action(name: str, params: dict):
    try:
        decision = getattr(controller, "decision", None)
        executor = getattr(decision, "executor", None)
        if executor is not None:
            executor.execute({"name": name, "params": params})
    except Exception:
        pass


def _target_center_db(style_id: str) -> float | None:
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
    if request_device_id in (None, "", "default"):
        dev = backend.get_default_input()
        if dev is None:
            return None, None, "default microphone not available"
        return (dev.get("id", dev.get("index")), dev.get("name", "default input"), None)

    if isinstance(request_device_id, str) and request_device_id.strip().isdigit():
        request_device_id = int(request_device_id.strip())
    info = backend.get_device_info(request_device_id)
    return request_device_id, info.get("name", str(request_device_id)), None


def _run_mic_test(payload: dict) -> dict:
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
        "config": {"samplerate": samplerate, "channels": channels, "frames_per_block": frames_per_block, "loops": loops},
        "summary": _build_summary(rms_values=rms_values, peak_values=peak_values, elapsed_ms=elapsed_ms),
        "iterations": iterations,
    }


def _run_wav_mic_test(payload: dict) -> dict:
    wav_path = str(payload.get("wav_path") or "").strip()
    if not wav_path:
        return {"ok": False, "error": "wav_path is required"}
    if not os.path.exists(wav_path):
        return {"ok": False, "error": f"wav file not found: {wav_path}"}

    sr, data = wavfile.read(wav_path)
    arr = np.asarray(data, dtype=np.float64)
    if arr.ndim > 1:
        arr = np.mean(arr, axis=1)
    if np.issubdtype(arr.dtype, np.integer):
        max_val = np.iinfo(data.dtype).max if np.issubdtype(data.dtype, np.integer) else 32767
        arr = arr / float(max_val)

    rms_value = _safe_json_float(rms_db(arr))
    peak_value = _safe_json_float(peak_db(arr))
    bands = band_levels_db(arr, samplerate=int(sr))
    band_values = {k: _safe_json_float(v) for k, v in bands.items()}

    return {
        "ok": True,
        "source": {"wav_path": wav_path},
        "summary": {"avg_rms_db": rms_value, "avg_peak_db": peak_value, "elapsed_ms": 0.0},
        "iterations": [{"rms_db": rms_value, "peak_db": peak_value, "bands_db": band_values}],
    }


def _default_mic_profile() -> dict:
    return {
        "gain_db": 0.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "noise_reduction": 0.2,
        "gate_db": -60.0,
    }


def _rebuild_controller(mode: str, virtual_config: dict | None = None):
    global controller
    controller = create_application(action_notifier=api_events.notify)
    _state["backend_mode"] = mode
    if virtual_config is not None:
        _state.setdefault("backend_config", {})
        _state["backend_config"]["virtual"] = dict(virtual_config)


def _err(code: str, message: str, *, request_id: str | None = None, trace_id: str | None = None, **extra: Any) -> dict:
    body: dict[str, Any] = {"ok": False, "error": {"code": str(code), "message": str(message)}}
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
    "live_control": {"running": False, "style_id": "natural_chat", "interval": 2.0},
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

    @app.get(
        "/",
        summary="前端首页",
        description="返回前端控制台入口页面（frontend/index.html）。",
        tags=["frontend"],
    )
    async def root_index():
        index_file = frontend_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return {"ok": False, "error": "index not found"}


@app.post(
    "/api/start",
    summary="启动 Agent",
    description="启动应用生命周期（尝试打开硬件流并进入 running 状态）。",
    tags=["lifecycle"],
)
async def start_agent():
    try:
        controller.start()
        _state["status"] = "running"
        return {"status": "running"}
    except Exception as e:
        return {"error": str(e)}


@app.post(
    "/api/stop",
    summary="停止 Agent",
    description="停止应用生命周期（尝试关闭硬件流并进入 stopped 状态）。",
    tags=["lifecycle"],
)
async def stop_agent():
    try:
        controller.stop()
        _state["status"] = "stopped"
        return {"status": "stopped"}
    except Exception as e:
        return {"error": str(e)}


@app.get(
    "/api/status",
    summary="读取运行状态",
    description="返回当前 Agent 状态：running / stopped / unknown。",
    tags=["lifecycle"],
)
async def status():
    return {"status": _state.get("status", "unknown")}


@app.get(
    "/api/health",
    summary="健康检查",
    description="用于探活与网关检测，返回 `ok=true` 表示服务可达。",
    tags=["system"],
)
async def health():
    return {"ok": True}


@app.get(
    "/api/logs",
    summary="读取内存日志",
    description="读取 Application 环形缓冲中的最近日志（按时间倒序）。",
    tags=["system"],
)
async def get_logs(limit: int = 200):
    try:
        logs = controller.get_logs(limit=limit) if hasattr(controller, "get_logs") else []
        return {"ok": True, "logs": logs}
    except Exception as e:
        return _err("logs_get_failed", str(e))


@app.post(
    "/api/logs/clear",
    summary="清空内存日志",
    description="清空 Application 环形缓冲日志，不影响外部日志文件。",
    tags=["system"],
)
async def clear_logs():
    try:
        if hasattr(controller, "clear_logs"):
            controller.clear_logs()
        return {"ok": True}
    except Exception as e:
        return _err("logs_clear_failed", str(e))


@app.get(
    "/api/decision/capabilities",
    summary="读取决策能力",
    description="返回决策引擎注入的 capabilities（通常来自 MCP 硬件能力探测）。",
    tags=["decision"],
)
async def decision_capabilities():
    try:
        decision = getattr(controller, "decision", None)
        caps = getattr(decision, "capabilities", {}) if decision is not None else {}
        return {"ok": True, "capabilities": caps or {}}
    except Exception as e:
        return _err("decision_capabilities_failed", str(e))


@app.get(
    "/api/decision/hw_info",
    summary="读取决策层硬件信息",
    description="返回决策引擎缓存的 hw_info（包含设备信息与可选 mcp_capabilities）。",
    tags=["decision"],
)
async def decision_hw_info():
    try:
        decision = getattr(controller, "decision", None)
        hw = getattr(decision, "hw_info", {}) if decision is not None else {}
        return {"ok": True, "hw_info": hw or {}}
    except Exception as e:
        return _err("decision_hw_info_failed", str(e))


@app.get(
    "/api/decision/actions",
    summary="读取动作历史",
    description="返回执行器历史动作列表（仅成功动作对象快照）。",
    tags=["decision"],
)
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
            actions.append({"name": getattr(a, "name", None), "params": getattr(a, "params", None)})
        return {"ok": True, "actions": actions}
    except Exception as e:
        return _err("decision_actions_failed", str(e))


@app.get(
    "/api/decision/circuit",
    summary="读取熔断状态",
    description="返回执行器熔断器状态（是否打开、剩余时长、连续失败次数等）。",
    tags=["decision"],
)
async def decision_circuit():
    try:
        decision = getattr(controller, "decision", None)
        executor = getattr(decision, "executor", None) if decision is not None else None
        if executor is None or not hasattr(executor, "get_circuit_state"):
            return _err("circuit_state_not_available", "circuit state not available")
        return {"ok": True, "circuit": executor.get_circuit_state()}
    except Exception as e:
        return _err("decision_circuit_failed", str(e))


@app.get(
    "/api/decision/audit",
    summary="查询执行审计日志",
    description=(
        "按条件查询执行审计日志，支持 limit/status/action_name/request_id 过滤。"
        "用于排查重试、幂等、熔断与失败原因。"
    ),
    tags=["decision"],
)
async def decision_audit(limit: int = 200, status: str | None = None, action_name: str | None = None, request_id: str | None = None):
    try:
        decision = getattr(controller, "decision", None)
        executor = getattr(decision, "executor", None) if decision is not None else None
        if executor is None or not hasattr(executor, "get_audit_logs"):
            return _err("audit_not_available", "audit not available")
        logs = executor.get_audit_logs(limit=limit, status=status, action_name=action_name, request_id=request_id)
        stable_logs = []
        for it in logs:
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


@app.post(
    "/api/decision/execute",
    summary="执行决策动作",
    description=(
        "执行单条或批量动作。\n\n"
        "- 单条：传 `name/params`（或 `action` 对象）\n"
        "- 批量：传 `actions` 数组\n"
        "- 支持治理参数：`request_id/trace_id/timeout_ms/max_retries/idempotency_key`\n"
        "- 批量场景会返回 `partial` 与每条 `results[index]`。"
    ),
    tags=["decision"],
)
async def decision_execute(
    action: dict = Body(
        ...,
        examples={
            "single_basic": {
                "summary": "单条执行（最简）",
                "description": "执行一个动作，服务端自动生成 request_id/trace_id。",
                "value": {
                    "name": "set_gain",
                    "params": {"db": 2}
                }
            },
            "single_with_governance": {
                "summary": "单条执行（带治理参数）",
                "description": "带 request_id/trace_id/timeout/max_retries/idempotency_key。",
                "value": {
                    "request_id": "req_decision_001",
                    "trace_id": "trace_decision_001",
                    "name": "set_eq",
                    "params": {"eq_low_db": 1.5, "eq_presence_db": 0.8},
                    "timeout_ms": 1500,
                    "max_retries": 1,
                    "idempotency_key": "decide-eq-001"
                }
            },
            "batch_execute": {
                "summary": "批量执行",
                "description": "一次执行多条动作，返回 partial 和逐条结果。",
                "value": {
                    "request_id": "req_batch_001",
                    "trace_id": "trace_batch_001",
                    "timeout_ms": 1200,
                    "max_retries": 1,
                    "actions": [
                        {"name": "set_gain", "params": {"db": 1}},
                        {"name": "set_compressor", "params": {"ratio": 2.5}},
                        {"name": "set_noise_gate", "params": {"gate_db": -55}}
                    ]
                }
            }
        }
    )
):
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
                    results.append({"ok": False, "index": idx, "error": {"code": "invalid_action_item", "message": "invalid action item"}})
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
                    results.append({"ok": True, "index": idx, "result": {"name": getattr(res, "name", None), "params": getattr(res, "params", None)}})
                except Exception as e:
                    results.append({"ok": False, "index": idx, "error": {"code": "action_execute_failed", "message": str(e)}})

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


@app.get(
    "/api/hardware",
    summary="探测硬件信息",
    description="返回当前硬件层探测结果（devices/card_models）。",
    tags=["hardware"],
)
async def hardware_info():
    try:
        hw = getattr(controller, "hardware", None)
        if hw is None:
            return {"ok": True, "hardware": {"devices": [], "card_models": []}}
        probe = {}
        if hasattr(hw, "probe_hardware"):
            probe = hw.probe_hardware() or {}
        devices = probe.get("devices")
        if devices is None and hasattr(hw, "list_devices"):
            devices = list(hw.list_devices())
        return {"ok": True, "hardware": {"devices": devices or [], "card_models": probe.get("card_models", [])}}
    except Exception as e:
        return _err("hardware_probe_failed", str(e))


@app.post(
    "/api/hardware/virtual_test",
    summary="虚拟设备采样测试",
    description="在虚拟音频后端执行采样并返回 RMS/Peak/频带结果。",
    tags=["hardware"],
)
async def hardware_virtual_test(
    payload: dict = Body(
        ...,
        examples={
            "virtual_sine_test": {
                "summary": "虚拟设备测试（正弦波）",
                "description": "用于快速验证采样链路与频带分析。",
                "value": {
                    "waveform": "sine",
                    "amplitude": 0.1,
                    "freq": 1000.0,
                    "sweep_end": 8000.0,
                    "samplerate": 48000,
                    "channels": 1,
                    "frames_per_block": 4800,
                    "loops": 5
                }
            }
        }
    )
):
    try:
        return _run_virtual_test(payload or {})
    except Exception as e:
        return _err("virtual_test_failed", str(e))


@app.post(
    "/api/hardware/mic_test",
    summary="真实麦克风采样测试",
    description="对真实输入设备做短时采样测试并返回统计结果。",
    tags=["hardware"],
)
async def hardware_mic_test(
    payload: dict = Body(
        ...,
        examples={
            "mic_default_device_test": {
                "summary": "真实麦克风测试（默认设备）",
                "description": "使用系统默认输入设备做短时采样。",
                "value": {
                    "samplerate": 48000,
                    "channels": 1,
                    "frames_per_block": 2048,
                    "loops": 3,
                    "device_id": "default"
                }
            }
        }
    )
):
    try:
        return _run_mic_test(payload or {})
    except Exception as e:
        return _err("mic_test_failed", str(e))


@app.get(
    "/api/hardware/mic_profile",
    summary="读取麦克风配置",
    description="读取当前生效的麦克风调优配置（mic_tuning_profile）。",
    tags=["hardware"],
)
async def hardware_get_mic_profile():
    return {"ok": True, "profile": _state.get("mic_tuning_profile", _default_mic_profile())}


@app.post(
    "/api/hardware/mic_profile",
    summary="设置麦克风配置",
    description="写入并应用麦克风调优配置，同时记录动作事件。",
    tags=["hardware"],
)
async def hardware_set_mic_profile(
    payload: dict | None = Body(
        default=None,
        examples={
            "set_profile": {
                "summary": "设置麦克风调优参数",
                "description": "手动写入当前麦克风 profile。",
                "value": {
                    "request_id": "req_mic_profile_001",
                    "trace_id": "trace_mic_profile_001",
                    "profile": {
                        "gain_db": 2.0,
                        "eq_low_db": 0.5,
                        "eq_presence_db": 1.2,
                        "compressor_ratio": 2.4,
                        "compressor_threshold_db": -20.0,
                        "noise_reduction": 0.2,
                        "gate_db": -58.0
                    }
                }
            }
        }
    )
):
    body = payload or {}
    profile = body.get("profile") or {}
    req_id = str(body.get("request_id") or uuid.uuid4().hex)
    trace_id = str(body.get("trace_id") or req_id)
    try:
        _state["mic_tuning_profile"] = profile
        _record_action("apply_mic_tuning_profile_manual", {"profile": profile})
        api_events.notify(
            {
                "event_type": "action_executed",
                "request_id": req_id,
                "trace_id": trace_id,
                "source": "api.server",
                "payload": {"action": {"name": "apply_mic_tuning_profile_manual", "params": {"profile": profile}}},
            }
        )
        return {"ok": True, "request_id": req_id, "trace_id": trace_id, "profile": profile}
    except Exception as e:
        return _err("mic_profile_apply_failed", str(e), request_id=req_id, trace_id=trace_id)


@app.post(
    "/api/hardware/mic_profile/preview",
    summary="预览麦克风配置",
    description="仅回显预览配置，不写入全局状态。",
    tags=["hardware"],
)
async def hardware_preview_mic_profile(
    payload: dict | None = Body(
        default=None,
        examples={
            "preview_profile": {
                "summary": "预览 profile",
                "description": "不落库，仅用于前端试听前确认。",
                "value": {
                    "profile": {
                        "gain_db": 1.5,
                        "eq_low_db": 0.2,
                        "eq_presence_db": 0.9,
                        "compressor_ratio": 2.2,
                        "compressor_threshold_db": -19.0
                    }
                }
            }
        }
    )
):
    body = payload or {}
    profile = body.get("profile") or {}
    return {"ok": True, "preview": profile}


@app.post(
    "/api/hardware/mic_profile/revert",
    summary="回退麦克风配置",
    description="将麦克风配置回退为默认值。",
    tags=["hardware"],
)
async def hardware_revert_mic_profile():
    _state["mic_tuning_profile"] = _default_mic_profile()
    return {"ok": True, "profile": _state["mic_tuning_profile"]}


@app.post(
    "/api/hardware/preflight",
    summary="开播前预检",
    description="执行预检（当前包含 mic_test），返回 ready/checks/advice。",
    tags=["hardware"],
)
async def hardware_preflight(
    payload: dict | None = Body(
        default=None,
        examples={
            "preflight_default": {
                "summary": "开播前预检（默认设备）",
                "description": "执行基础采样检查，判断是否 ready。",
                "value": {
                    "samplerate": 48000,
                    "channels": 1,
                    "frames_per_block": 2048,
                    "loops": 2,
                    "device_id": "default"
                }
            }
        }
    )
):
    body = payload or {}
    mic = _run_mic_test(body)
    checks = [{"name": "mic_test", "ok": bool(mic.get("ok")), "detail": mic.get("summary") if mic.get("ok") else mic.get("error")}]
    ready = all(c["ok"] for c in checks)
    advice = [] if ready else ["请检查麦克风设备与权限"]
    return {"ok": True, "ready": ready, "checks": checks, "advice": advice}


@app.get(
    "/api/backend",
    summary="读取后端状态",
    description="读取当前后端模式、运行状态、虚拟配置与后端类名。",
    tags=["backend"],
)
async def backend_status():
    return {
        "ok": True,
        "mode": _state.get("backend_mode", "auto"),
        "status": _state.get("status", "stopped"),
        "virtual_config": _state.get("backend_config", {}).get("virtual", {}),
        "backend_class": type(getattr(controller, "hardware", object())).__name__,
    }


@app.post(
    "/api/backend/select",
    summary="切换后端模式",
    description="切换后端（如 auto/virtual）并可传入虚拟后端配置。",
    tags=["backend"],
)
async def backend_select(
    payload: dict | None = Body(
        default=None,
        examples={
            "switch_to_virtual": {
                "summary": "切换到虚拟后端",
                "description": "设置虚拟后端参数，便于离线调试。",
                "value": {
                    "mode": "virtual",
                    "virtual_config": {
                        "waveform": "sine",
                        "amplitude": 0.1,
                        "freq": 1000.0,
                        "sweep_end": 8000.0
                    }
                }
            }
        }
    )
):
    body = payload or {}
    mode = str(body.get("mode") or "auto")
    virtual_config = body.get("virtual_config") or None
    _rebuild_controller(mode, virtual_config=virtual_config)
    return await backend_status()


@app.get(
    "/api/styles",
    summary="读取风格预设",
    description="返回内置风格列表（名称、描述、虚拟配置、调优提示）。",
    tags=["style"],
)
async def styles():
    items = []
    for sid, v in STYLE_PRESETS.items():
        items.append({"id": sid, "name": v.get("name"), "description": v.get("description"), "virtual_config": v.get("virtual_config"), "tuning": v.get("tuning")})
    return {"ok": True, "styles": items}


@app.post(
    "/api/styles/virtual_preview",
    summary="风格虚拟预览",
    description="在虚拟后端按 style 配置执行一次采样并给出评估结果。",
    tags=["style"],
)
async def styles_virtual_preview(
    payload: dict | None = Body(
        default=None,
        examples={
            "preview_radio_host": {
                "summary": "风格虚拟预览（radio_host）",
                "description": "按预设风格做一次虚拟采样并返回评估。",
                "value": {
                    "style_id": "radio_host",
                    "samplerate": 48000,
                    "channels": 1,
                    "frames_per_block": 2048,
                    "loops": 3
                }
            }
        }
    )
):
    body = payload or {}
    style_id = str(body.get("style_id") or "natural_chat")
    preset = _get_style_preset(style_id)
    if preset is None:
        return _err("style_not_found", f"style preset not found: {style_id}")
    run_payload = dict(preset.get("virtual_config") or {})
    run_payload.update(_extract_stream_params(body))
    result = _run_virtual_test(run_payload)
    evaluation = _evaluate_style_result(style_id, result)
    return {"ok": bool(result.get("ok")), "style": {"id": style_id, "name": preset.get("name")}, "preview": result, "evaluation": evaluation}


@app.post(
    "/api/styles/auto_tune",
    summary="风格自动调优（虚拟）",
    description="基于 style 目标执行多轮自动调优（虚拟后端），返回 history 与 final_config。",
    tags=["style"],
)
async def styles_auto_tune(
    payload: dict | None = Body(
        default=None,
        examples={
            "auto_tune_virtual": {
                "summary": "虚拟自动调优",
                "description": "按目标风格循环调优 amplitude 等参数。",
                "value": {
                    "style_id": "clear_bright",
                    "max_steps": 4,
                    "apply_backend": False,
                    "samplerate": 48000,
                    "channels": 1,
                    "frames_per_block": 2048,
                    "loops": 2
                }
            }
        }
    )
):
    body = payload or {}
    style_id = str(body.get("style_id") or "natural_chat")
    preset = _get_style_preset(style_id)
    if preset is None:
        return _err("style_not_found", f"style preset not found: {style_id}")

    max_steps = max(1, min(10, int(body.get("max_steps", 4))))
    apply_backend = bool(body.get("apply_backend", False))

    cfg = dict(preset.get("virtual_config") or {})
    cfg.update(_extract_stream_params(body))
    history = []
    for _ in range(max_steps):
        result = _run_virtual_test(cfg)
        eval_result = _evaluate_style_result(style_id, result)
        history.append({"config": dict(cfg), "result": result, "evaluation": eval_result})
        if eval_result.get("fit") == "good":
            break
        if eval_result.get("fit") == "warn":
            msg = str(eval_result.get("message", ""))
            if "偏低" in msg:
                cfg["amplitude"] = min(1.0, float(cfg.get("amplitude", 0.1)) + 0.02)
            elif "偏高" in msg:
                cfg["amplitude"] = max(0.0, float(cfg.get("amplitude", 0.1)) - 0.02)
            _record_action("auto_adjust_virtual_amplitude", {"style_id": style_id, "amplitude": cfg.get("amplitude")})

    final_result = history[-1]["result"]
    final_eval = history[-1]["evaluation"]

    applied_to_backend = False
    if apply_backend:
        _rebuild_controller("virtual", virtual_config=cfg)
        _record_action("apply_virtual_style_backend", {"style_id": style_id, "virtual_config": cfg})
        applied_to_backend = True

    return {
        "ok": bool(final_result.get("ok")),
        "style": {"id": style_id, "name": preset.get("name")},
        "history": history,
        "final_config": cfg,
        "evaluation": final_eval,
        "applied_to_backend": applied_to_backend,
    }


@app.post(
    "/api/styles/auto_tune_by_prompt",
    summary="按 Prompt 自动选择风格并调优（虚拟）",
    description="先解析 prompt 为 style_id，再执行虚拟自动调优。",
    tags=["style"],
)
async def styles_auto_tune_by_prompt(
    payload: dict | None = Body(
        default=None,
        examples={
            "prompt_auto_tune_virtual": {
                "summary": "按 Prompt 自动调优（虚拟）",
                "description": "输入自然语言目标，自动解析风格并调优。",
                "value": {
                    "prompt": "我想要电台主持感，清晰稳定",
                    "llm_api_key": "",
                    "max_steps": 4,
                    "apply_backend": False,
                    "samplerate": 48000,
                    "channels": 1,
                    "frames_per_block": 2048,
                    "loops": 2
                }
            }
        }
    )
):
    body = payload or {}
    prompt = str(body.get("prompt") or "")
    parsed = _llm_parse_prompt(prompt, api_key_override=body.get("llm_api_key"))
    style_id = parsed.get("style_id") or "natural_chat"
    forwarded = dict(body)
    forwarded["style_id"] = style_id
    res = await styles_auto_tune(forwarded)
    if isinstance(res, dict):
        res["prompt"] = {
            "text": prompt,
            "parsed_style_id": style_id,
            "reason": parsed.get("reason"),
            "confidence": parsed.get("confidence"),
            "llm_trace": parsed.get("llm_trace") or [],
        }
    return res


@app.post(
    "/api/audio/ab_judge",
    summary="A/B 听感评测",
    description=(
        "输入 prompt 与前后音频（base64），调用 LLM 判断 before/after/tie，"
        "返回 winner/confidence/reason/scores。"
    ),
    tags=["audio"],
)
async def audio_ab_judge(
    payload: dict | None = Body(
        default=None,
        examples={
            "ab_judge_basic": {
                "summary": "A/B 评测（基础示例）",
                "description": "before/after 传 base64 音频，模型返回 winner 与置信度。",
                "value": {
                    "request_id": "req_ab_001",
                    "trace_id": "trace_ab_001",
                    "prompt": "更清晰、更贴耳，像电台主持人",
                    "before_audio_base64": "UklGRiQAAABXQVZFZm10IBAAAAABAAEAESsAACJWAAACABAAZGF0YQAAAAA=",
                    "after_audio_base64": "UklGRiQAAABXQVZFZm10IBAAAAABAAEAESsAACJWAAACABAAZGF0YQAAAAA=",
                    "mime_type": "audio/wav",
                    "llm_api_key": ""
                }
            }
        }
    )
):
    body = payload or {}
    request_id = str(body.get("request_id") or uuid.uuid4().hex)
    trace_id = str(body.get("trace_id") or request_id)

    prompt = str(body.get("prompt") or "").strip()
    before_audio_base64 = str(body.get("before_audio_base64") or "").strip()
    after_audio_base64 = str(body.get("after_audio_base64") or "").strip()
    mime_type = str(body.get("mime_type") or "audio/wav").strip()
    llm_api_key = str(body.get("llm_api_key") or "").strip()

    if not prompt:
        return _err(
            "ab_judge_invalid_request",
            "prompt is required",
            request_id=request_id,
            trace_id=trace_id,
        )
    if not before_audio_base64 or not after_audio_base64:
        return _err(
            "ab_judge_invalid_request",
            "before_audio_base64 and after_audio_base64 are required",
            request_id=request_id,
            trace_id=trace_id,
        )

    api_events.notify(
        {
            "event_type": "ab_judge_started",
            "request_id": request_id,
            "trace_id": trace_id,
            "source": "api.server",
            "payload": {
                "mime_type": mime_type,
                "prompt_len": len(prompt),
            },
        }
    )

    try:
        judge = llm_adapter.llm_ab_judge_audio_pair(
            prompt=prompt,
            before_audio_base64=before_audio_base64,
            after_audio_base64=after_audio_base64,
            mime_type=mime_type,
            api_key_override=llm_api_key or None,
        )

        winner = str(judge.get("winner") or "tie")
        confidence = float(judge.get("confidence") or 0.0)
        reason = str(judge.get("reason") or "")
        scores = judge.get("scores") or {"before": 0.0, "after": 0.0}
        elapsed_ms = float(judge.get("elapsed_ms") or 0.0)

        api_events.notify(
            {
                "event_type": "ab_judge_completed",
                "request_id": request_id,
                "trace_id": trace_id,
                "source": "api.server",
                "payload": {
                    "ok": True,
                    "winner": winner,
                    "confidence": confidence,
                    "elapsed_ms": elapsed_ms,
                },
            }
        )

        return {
            "ok": True,
            "request_id": request_id,
            "trace_id": trace_id,
            "winner": winner,
            "confidence": confidence,
            "reason": reason,
            "scores": scores,
            "elapsed_ms": elapsed_ms,
            "model": judge.get("model"),
            "api_url": judge.get("api_url"),
        }
    except Exception as e:
        message = str(e)
        if message.startswith("ab_judge_missing_api_key"):
            code = "ab_judge_missing_api_key"
        elif message.startswith("ab_judge_http_error"):
            code = "ab_judge_http_error"
        elif message.startswith("ab_judge_network_error"):
            code = "ab_judge_network_error"
        elif message.startswith("ab_judge_parse_failed"):
            code = "ab_judge_parse_failed"
        else:
            code = "ab_judge_failed"

        api_events.notify(
            {
                "event_type": "ab_judge_completed",
                "request_id": request_id,
                "trace_id": trace_id,
                "source": "api.server",
                "payload": {
                    "ok": False,
                    "error_code": code,
                    "error": message,
                },
            }
        )

        return _err(code, message, request_id=request_id, trace_id=trace_id)


def _evaluate_mic_projection(style_id: str, projected: dict) -> dict:
    target = _target_center_db(style_id)
    avg_rms = projected.get("avg_rms_db")
    if target is None or avg_rms is None:
        return {"fit": "warn", "score": 50.0, "adjustments": ["目标或特征缺失"], "target": {"center_db": target}}
    err = abs(float(target) - float(avg_rms))
    score = max(0.0, 100.0 - err * 6.0)
    fit = "good" if score >= 80 else ("warn" if score >= 40 else "bad")
    adjustments = []
    if fit != "good":
        adjustments.append("根据偏差调整输入增益与压缩参数")
    return {"fit": fit, "score": round(score, 2), "adjustments": adjustments, "target": {"center_db": target}}


def _project_mic_features(result: dict, profile: dict) -> dict:
    summary = result.get("summary", {}) if isinstance(result, dict) else {}
    avg_rms = summary.get("avg_rms_db")
    avg_peak = summary.get("avg_peak_db")
    gain = float(profile.get("gain_db", 0.0))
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


def _next_mic_profile(profile: dict, style_id: str, projected: dict) -> dict:
    out = dict(profile)
    target = _target_center_db(style_id)
    avg_rms = projected.get("avg_rms_db")
    if target is not None and avg_rms is not None:
        err = float(target) - float(avg_rms)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + max(-2.0, min(2.0, err * 0.4))

    dyn = projected.get("dynamic_span_db")
    if dyn is not None:
        dyn = float(dyn)
        if dyn > 20:
            out["compressor_ratio"] = float(out.get("compressor_ratio", 2.0)) + 0.3
            out["compressor_threshold_db"] = float(out.get("compressor_threshold_db", -18.0)) - 0.8
        elif dyn < 8:
            out["compressor_ratio"] = float(out.get("compressor_ratio", 2.0)) - 0.2

    out["eq_presence_db"] = max(-6.0, min(6.0, float(out.get("eq_presence_db", 0.0))))
    out["eq_low_db"] = max(-6.0, min(6.0, float(out.get("eq_low_db", 0.0))))
    out["compressor_ratio"] = max(1.0, min(8.0, float(out.get("compressor_ratio", 2.0))))
    out["compressor_threshold_db"] = max(-40.0, min(-4.0, float(out.get("compressor_threshold_db", -18.0))))
    out["gain_db"] = max(-20.0, min(20.0, float(out.get("gain_db", 0.0))))
    return out


@app.post(
    "/api/hardware/mic_auto_tune",
    summary="真实麦克风自动调优",
    description="基于真实麦克风采样循环调优 profile，返回 history/evaluation。",
    tags=["hardware"],
)
async def hardware_mic_auto_tune(
    payload: dict | None = Body(
        default=None,
        examples={
            "mic_auto_tune": {
                "summary": "真实麦克风自动调优",
                "description": "按目标风格迭代调整麦克风 profile。",
                "value": {
                    "style_id": "radio_host",
                    "max_steps": 4,
                    "apply_profile": True,
                    "samplerate": 48000,
                    "channels": 1,
                    "frames_per_block": 2048,
                    "loops": 3,
                    "device_id": "default"
                }
            }
        }
    )
):
    body = payload or {}
    style_id = str(body.get("style_id") or "natural_chat")
    max_steps = max(1, min(10, int(body.get("max_steps", 4))))
    apply_profile = bool(body.get("apply_profile", False))

    history = []
    profile = dict(_state.get("mic_tuning_profile", _default_mic_profile()))
    result = None
    projected = None
    evaluation = None

    for _ in range(max_steps):
        result = _run_mic_test(body)
        if not result.get("ok"):
            return {"ok": False, "error": result.get("error", "mic test failed")}
        projected = _project_mic_features(result, profile)
        evaluation = _evaluate_mic_projection(style_id, projected)
        history.append(
            {
                "profile": dict(profile),
                "result": result,
                "projected_features": projected,
                "evaluation": evaluation,
            }
        )
        if evaluation.get("fit") == "good":
            break
        next_profile = _next_mic_profile(profile, style_id, projected)
        if next_profile == profile:
            break
        profile = next_profile

    if apply_profile:
        _state["mic_tuning_profile"] = profile
        _record_action("apply_mic_auto_tune_profile", {"style_id": style_id, "profile": profile})

    return {
        "ok": True,
        "style": {"id": style_id, "name": STYLE_PRESETS.get(style_id, {}).get("name", style_id)},
        "history": history,
        "tuning_profile": profile,
        "projected_features": projected,
        "evaluation": evaluation,
        "applied": apply_profile,
    }


@app.post(
    "/api/hardware/mic_auto_tune_by_prompt",
    summary="按 Prompt 真实麦克风自动调优",
    description="先解析 prompt 为 style_id，再执行真实麦克风自动调优。",
    tags=["hardware"],
)
async def hardware_mic_auto_tune_by_prompt(
    payload: dict | None = Body(
        default=None,
        examples={
            "mic_auto_tune_by_prompt": {
                "summary": "按 Prompt 自动调优（真实麦克风）",
                "description": "先解析 prompt，再执行真实麦克风自动调优。",
                "value": {
                    "prompt": "我想要电台主持风格，稳定而专业",
                    "llm_api_key": "",
                    "max_steps": 4,
                    "apply_profile": True,
                    "samplerate": 48000,
                    "channels": 1,
                    "frames_per_block": 2048,
                    "loops": 3,
                    "device_id": "default"
                }
            }
        }
    )
):
    body = payload or {}
    prompt = str(body.get("prompt") or "")
    parsed = _llm_parse_prompt(prompt, api_key_override=body.get("llm_api_key"))
    style_id = parsed.get("style_id") or "natural_chat"

    forwarded = dict(body)
    forwarded["style_id"] = style_id
    res = await hardware_mic_auto_tune(forwarded)

    if isinstance(res, dict):
        res["prompt"] = {
            "text": prompt,
            "parsed_style_id": style_id,
            "reason": parsed.get("reason"),
            "confidence": parsed.get("confidence"),
            "llm_trace": parsed.get("llm_trace") or [],
        }
    return res


@app.post(
    "/api/hardware/mic_auto_tune_from_wav",
    summary="从 WAV 文件自动调优",
    description="读取 wav_path 并模拟麦克风特征，执行自动调优流程。",
    tags=["hardware"],
)
async def hardware_mic_auto_tune_from_wav(
    payload: dict | None = Body(
        default=None,
        examples={
            "mic_auto_tune_from_wav": {
                "summary": "从 WAV 自动调优",
                "description": "离线读取 wav 文件并执行自动调优。",
                "value": {
                    "wav_path": "/tmp/demo.wav",
                    "style_id": "clear_bright",
                    "max_steps": 3,
                    "apply_profile": False,
                    "loops": 1,
                    "frames_per_block": 1024
                }
            }
        }
    )
):
    body = payload or {}
    style_id = str(body.get("style_id") or "natural_chat")
    max_steps = max(1, min(10, int(body.get("max_steps", 4))))
    apply_profile = bool(body.get("apply_profile", False))

    history = []
    profile = dict(_state.get("mic_tuning_profile", _default_mic_profile()))
    result = None
    projected = None
    evaluation = None

    for _ in range(max_steps):
        result = _run_wav_mic_test(body)
        if not result.get("ok"):
            return {"ok": False, "error": result.get("error", "wav mic test failed")}
        projected = _project_mic_features(result, profile)
        evaluation = _evaluate_mic_projection(style_id, projected)
        history.append(
            {
                "profile": dict(profile),
                "result": result,
                "projected_features": projected,
                "evaluation": evaluation,
            }
        )
        if evaluation.get("fit") == "good":
            break
        next_profile = _next_mic_profile(profile, style_id, projected)
        if next_profile == profile:
            break
        profile = next_profile

    if apply_profile:
        _state["mic_tuning_profile"] = profile
        _record_action("apply_mic_auto_tune_profile_from_wav", {"style_id": style_id, "profile": profile})

    return {
        "ok": True,
        "style": {"id": style_id, "name": STYLE_PRESETS.get(style_id, {}).get("name", style_id)},
        "history": history,
        "tuning_profile": profile,
        "projected_features": projected,
        "evaluation": evaluation,
        "applied": apply_profile,
    }


@app.post(
    "/api/hardware/mic_auto_tune_from_wav_by_prompt",
    summary="按 Prompt 从 WAV 自动调优",
    description="先解析 prompt 为 style_id，再对 wav_path 执行自动调优流程。",
    tags=["hardware"],
)
async def hardware_mic_auto_tune_from_wav_by_prompt(
    payload: dict | None = Body(
        default=None,
        examples={
            "mic_auto_tune_from_wav_by_prompt": {
                "summary": "按 Prompt 从 WAV 自动调优",
                "description": "先解析 prompt，再离线调优 WAV。",
                "value": {
                    "wav_path": "/tmp/demo.wav",
                    "prompt": "我想要主持人电台感，稳定、专业",
                    "llm_api_key": "",
                    "max_steps": 3,
                    "apply_profile": False,
                    "loops": 1,
                    "frames_per_block": 1024
                }
            }
        }
    )
):
    body = payload or {}
    prompt = str(body.get("prompt") or "")
    parsed = _llm_parse_prompt(prompt, api_key_override=body.get("llm_api_key"))
    style_id = parsed.get("style_id") or "natural_chat"

    forwarded = dict(body)
    forwarded["style_id"] = style_id
    res = await hardware_mic_auto_tune_from_wav(forwarded)

    if isinstance(res, dict):
        res["prompt"] = {
            "text": prompt,
            "parsed_style_id": style_id,
            "reason": parsed.get("reason"),
            "confidence": parsed.get("confidence"),
            "llm_trace": parsed.get("llm_trace") or [],
        }
    return res


@app.get(
    "/api/hardware/live_control",
    summary="读取实时控制状态",
    description="读取直播实时控制任务状态（running/style_id/interval）。",
    tags=["live_control"],
)
async def live_control_status():
    return {"ok": True, **_state.get("live_control", {"running": False})}


@app.post(
    "/api/hardware/live_control/start",
    summary="启动实时控制",
    description="启动实时控制任务（按 interval 周期执行），可指定 style_id。",
    tags=["live_control"],
)
async def live_control_start(
    payload: dict | None = Body(
        default=None,
        examples={
            "start_live_control": {
                "summary": "启动实时控制",
                "description": "设置风格与周期并启动。",
                "value": {
                    "style_id": "radio_host",
                    "interval": 2.0
                }
            }
        }
    )
):
    body = payload or {}
    live = _state.setdefault("live_control", {"running": False, "style_id": "natural_chat", "interval": 2.0})
    live["running"] = True
    live["style_id"] = str(body.get("style_id") or live.get("style_id", "natural_chat"))
    try:
        live["interval"] = max(0.5, float(body.get("interval", live.get("interval", 2.0))))
    except Exception:
        live["interval"] = 2.0
    return {"ok": True, **live}


@app.post(
    "/api/hardware/live_control/stop",
    summary="停止实时控制",
    description="停止实时控制任务。",
    tags=["live_control"],
)
async def live_control_stop():
    live = _state.setdefault("live_control", {"running": False, "style_id": "natural_chat", "interval": 2.0})
    live["running"] = False
    return {"ok": True, **live}


@app.websocket("/ws/agent")
async def ws_agent(ws: WebSocket):
    await ws.accept()
    await api_events.register(ws)
    try:
        while True:
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        pass
    finally:
        await api_events.unregister(ws)
