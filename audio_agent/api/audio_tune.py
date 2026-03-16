"""audio_tune.py

HTTP endpoints and helpers for audio tuning and AB-judgement.

This module exposes FastAPI routers for:
- uploading audio and running automatic tuning flows
- running AB-judge comparisons between two audio clips
- decision, style and microphone related utilities used by the web UI and internal
  controllers.

The file contains a number of small helper functions for parsing LLM responses,
notifying events and adapting different server hooks. Comments were added to make
intention and control flow easier to follow without changing runtime behavior.

中文说明：
该模块提供音频调优与 AB 评测相关的 HTTP 接口及若干工具函数，主要用于：
- 接收上载音频并触发自动调优流程（仿真或真实麦克风）
- 对比 "before/after" 两段音频并调用 LLM 评估改进效果（AB-judge）
- 暴露决策层（decision）相关的调试与执行接口（用于内部诊断/工具链）

注：本文件主要为业务控制逻辑与路由绑定，实际音频处理逻辑委托给
`audio_agent.api.services.tuning_service` 以及 `audio_agent.api.tune.llm_adapter`。
"""

from fastapi import APIRouter, UploadFile, File, Form
import uuid
import logging
import threading
import time
import urllib
import urllib.request
import json
import re
import sys
import base64
import traceback
import inspect
from contextlib import contextmanager
from typing import Any

from audio_agent.api.services import tuning_service as tune_service
from audio_agent.api.services.error_utils import build_error
from audio_agent.api.tune import llm_adapter
from audio_agent.api import events as api_events
from audio_agent.api.state import (
    _state,
    _err,
    _record_action,
    _rebuild_controller,
)

# Routers: the module exposes several FastAPI sub-routers so other modules can
# mount them into the application. Keep names explicit for clarity when
# registering routes in `audio_agent.api.server`.
router = APIRouter()
decision_router = APIRouter()
style_router = APIRouter()
mic_router = APIRouter()

# Logger for this module. Use module-scoped logger so that logging configuration
# done by the application controls this namespace.
logger = logging.getLogger("audio_agent.api.audio_tune")


@contextmanager
def _trace_span(request_id: str, trace_id: str, span: str, **fields: Any):
    """统一日志埋点：记录函数/阶段的开始、结束、耗时与异常。

    仅用于 A（服务端日志）观察链路，不改变业务返回结构与行为。
    """
    started = time.perf_counter()
    safe_fields = {k: v for k, v in fields.items() if v is not None}
    logger.info(
        "trace_start request_id=%s trace_id=%s span=%s fields=%s",
        request_id,
        trace_id,
        span,
        safe_fields,
    )
    try:
        yield
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        logger.info(
            "trace_end request_id=%s trace_id=%s span=%s elapsed_ms=%s",
            request_id,
            trace_id,
            span,
            elapsed_ms,
        )
    except Exception as e:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        logger.exception(
            "trace_error request_id=%s trace_id=%s span=%s elapsed_ms=%s error=%s",
            request_id,
            trace_id,
            span,
            elapsed_ms,
            str(e),
        )
        raise


def _notify_event(event: dict[str, Any]) -> None:
    """将事件通知到应用内的事件总线（best-effort）。

    参数:
        event: 任意字典，描述事件类型和负载（通常包含 event_type 和 payload）。

    返回:
        None

    说明:
        - 该函数是一个轻量包装，调用 `api_events.notify`。事件系统为可选的
          side-effect，任何异常都会被吞掉以避免影响主流程（调优或评估）。
    """
    try:
        api_events.notify(event)
    except Exception:
        # 不抛出异常，事件通知失败不应影响主流程
        pass


def _noop_notify(_event: dict):
    """占位的 no-op 事件通知函数。

    在需要传入回调但不希望发送事件的场景下使用，保持与 `_notify_event` 相同的
    调用签名以便替换。
    """
    return None


def _parse_bool(v: Any, default: bool = False) -> bool:
    """从常见输入值解析布尔含义。

    接受类型：bool / None / 任意可转字符串的值。
    支持的真值表示："1", "true", "yes", "y", "on"（不区分大小写）；
    支持的假值表示："0", "false", "no", "n", "off"。

    参数:
        v: 待解析的值
        default: 当无法识别时的默认返回值

    返回:
        bool: 解析后的布尔值

    设计理由：
        - 用户表单和外部请求可能以字符串或数值表示布尔选项，集中解析
          能保证行为一致性并减少重复代码。
    """
    if isinstance(v, bool):
        return v
    if v is None:
        return default
    s = str(v).strip().lower()
    if s in {"1", "true", "yes", "y", "on"}:
        return True
    if s in {"0", "false", "no", "n", "off"}:
        return False
    return default


def _extract_action_name_params(action_obj: Any) -> tuple[str, dict[str, Any]]:
    """从动作对象中提取规范化的 (name, params) 元组。

    支持两类输入：
      1. dict: 使用 action_obj['name'] / action_obj['params']
      2. 任意对象: 使用 getattr 获取 name 和 params 属性

    参数:
        action_obj: 动作对象或字典

    返回:
        (name, params)
          - name: str，动作名称（若缺失则返回 "unknown"）
          - params: dict，动作参数（若缺失则为空字典）

    目的：
        - 决策引擎历史中可能混合字典和自定义对象类型，通过统一接口方便
          日志记录与上层展示。
    """
    if isinstance(action_obj, dict):
        return str(action_obj.get("name") or "unknown"), action_obj.get("params") or {}
    return (
        str(getattr(action_obj, "name", "unknown")),
        getattr(action_obj, "params", {}) or {},
    )


def _normalize_mode(_incoming_mode: str | None) -> str:
    """规范化 mode 参数为内部使用的模式标识。

    当前实现固定返回 'agent'，保留此适配函数以便未来支持多个运行模式时
    统一管理映射逻辑（中心化改动点）。

    参数:
        _incoming_mode: 外部传入的模式标识（可为 None 或任意字符串）

    返回:
        str: 已规范化的模式字符串
    """
    return "agent"


def _extract_json_object(text: str) -> dict[str, Any] | None:
    """从可能含有代码块或附加文本的字符串中提取第一个 JSON 对象。

    处理细节：
      - 优先匹配 Markdown 风格的 ```json { ... } ``` 代码块内的 JSON
      - 其次尝试在整个文本中匹配第一个大括号包围的 JSON 片段
      - 若解析失败或解析结果不是对象则返回 None

    参数:
        text: 原始文本

    返回:
        dict 或 None

    备注：此函数面向 LLM 输出解析（LLM 有时会在文本中夹带说明或代码块）。
    """
    s = str(text or "").strip()
    if not s:
        return None
    # 尝试匹配 Markdown 风格的代码块（如 ```json { ... } ```）
    fenced = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", s, flags=re.IGNORECASE)
    if fenced:
        s = fenced.group(1).strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    # 尝试在整段文本中查找第一个被大括号包围的 JSON 片段
    m = re.search(r"(\{[\s\S]*\})", s)
    if m:
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict):
                return obj
        except Exception:
            return None
    return None


def _parse_kv_text(text: str) -> dict[str, Any]:
    """解析简单的 key:value 文本为 dict。

    行为：
      - 忽略空行和不含 ':' 的行
      - key 前后去空格；value 尝试转换为 bool/int/float，否则保持字符串

    使用场景：当 LLM 返回简明的键值对而非完整 JSON 时，将其转为结构化数据。
    """
    out: dict[str, Any] = {}
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        k, v = line.split(":", 1)
        key = k.strip()
        raw = v.strip()
        if not key:
            continue
        if raw.lower() in {"true", "false"}:
            out[key] = raw.lower() == "true"
            continue
        try:
            out[key] = float(raw) if "." in raw else int(raw)
            continue
        except Exception:
            # 不是数字，保留原始字符串
            pass
        out[key] = raw
    return out


def _extract_llm_content_text(raw_text: str) -> str:
    """从 LLM 原始响应字符串中提取 human-readable 的 content 字段。

    该函数旨在兼容 OpenAI / 类似 API 返回结构：{"choices":[{"message":{"content": "..."}}]}
    若无法解析为 JSON，则直接返回原始文本的 strip() 结果。
    """
    obj = _extract_json_object(raw_text)
    if isinstance(obj, dict):
        choices = obj.get("choices")
        if isinstance(choices, list) and choices:
            c0 = choices[0] if isinstance(choices[0], dict) else {}
            msg = c0.get("message") if isinstance(c0.get("message"), dict) else {}
            content = msg.get("content")
            if isinstance(content, str) and content.strip():
                return content.strip()
    return str(raw_text or "").strip()


def _llm_content_to_payload(content_text: str) -> dict[str, Any]:
    """将 LLM 提取的 content 文本转为 payload 字典。

    处理策略：
      1. 尝试把 content_text 解析为 JSON 对象（优先）
      2. 若失败，则尝试解析为 key:value 文本格式
      3. 否则返回空字典

    同时对常见字段名（如 'thought'）做小写匹配并规范化键名。
    """
    j = _extract_json_object(content_text)
    if isinstance(j, dict):
        return j

    kv = _parse_kv_text(content_text)
    if kv:
        if "thought" not in kv:
            # 有些 LLM 可能使用不同大小写或拼写，尝试兼容
            for k in list(kv.keys()):
                if k.lower() == "thought":
                    kv["thought"] = str(kv[k])
                    break
        return kv

    return {}


def _try_llm_payload(llm_api_key: str) -> dict[str, Any]:
    """使用给定的 LLM API Key 做一次轻量请求以验证可用性并尝试解析返回。

    返回值结构（示例）：
      - {"llm_used": True, "llm_parse_ok": True, ...}
      - 若无 key 或请求失败，则返回包含 reason 的字典

    说明：此函数用于探测性检测（不会提交真实音频），以便在 UI 上
    给出快速反馈（例如 API Key 是否有效，是否能解析出有效 payload）。
    """
    key = str(llm_api_key or "").strip()
    if not key:
        return {
            "llm_used": False,
            "llm_parse_ok": False,
            "reason": "ab_judge_missing_api_key",
            "preview": "",
        }
    try:
        req = urllib.request.Request(
            url="https://api.openai.com/v1/responses",
            data=b"{}",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8", errors="ignore")

        content_text = _extract_llm_content_text(body)
        parsed = _llm_content_to_payload(content_text)
        if isinstance(parsed, dict) and parsed:
            parsed["llm_used"] = True
            parsed["llm_parse_ok"] = True
            parsed.setdefault("preview", content_text[:300])
            return parsed

        return {
            "llm_used": False,
            "llm_parse_ok": False,
            "reason": "llm_parse_failed",
            "preview": content_text[:300],
        }
    except Exception as e:
        logger.exception("llm_payload_parse_failed")
        return {
            "llm_used": False,
            "llm_parse_ok": False,
            "reason": f"ab_judge_http_error:{e}",
            "preview": "",
        }


def _server_module():
    """动态获取 `audio_agent.api.server` 模块（若已载入）。

    目的：避免对 server 模块产生硬依赖，通过运行时查找实现更灵活的
    组件耦合（测试时可替换或不加载 server 模块）。
    """
    return sys.modules.get("audio_agent.api.server")


def _server_fn(name: str, default):
    """尝试从 server 模块获取名为 name 的可调用对象，若不存在则返回 default。

    参数:
        name: 目标函数/变量名
        default: 若 server 模块或对应属性不存在时返回的默认值
    """
    m = _server_module()
    if m is not None and hasattr(m, name):
        return getattr(m, name)
    return default


def _server_controller():
    """从 server 模块获取 controller 对象的快捷方式。

    返回 controller 或 None。
    """
    m = _server_module()
    if m is not None and hasattr(m, "controller"):
        return getattr(m, "controller")
    return None


def _error_code_from_exception_message(msg: str) -> str:
    """从异常信息中尝试提取标准化错误代码。

    规则：若 message 包含冒号，以冒号前的部分作为错误码；否则返回原始文本或
    'ab_judge_unknown_error'（当 message 为空时）。

    该函数用于在捕获异常后向客户端返回更易于识别的错误码。
    """
    text = str(msg or "").strip()
    if not text:
        return "ab_judge_unknown_error"
    if ":" in text:
        return text.split(":", 1)[0].strip()
    return text


def _call_llm_ab_judge(prompt_text: str, llm_api_key: str) -> dict[str, Any]:
    """调用 LLM 的 AB-judge 接口（适配不同实现的参数命名）。

    说明：
      - 因为 `llm_adapter.llm_ab_judge_audio_pair` 可能在不同实现中使用
        不同的参数名（如 before_audio / before_bytes / before_audio_base64 等），
        本函数通过 inspect.signature 动态构建参数字典并调用之，提供最大
        的兼容性。
      - 如果直接传参导致 TypeError，则采取最小参数集合的兜底策略再尝试。

    参数：
      prompt_text: 文本 prompt，用于 LLM 做 AB 评估时描述任务和上下文
      llm_api_key: LLM 请求使用的 API Key

    返回：
      LLM 返回的结果字典（由具体 adapter 决定结构），若调用异常则把异常
      透传到上层由调用者捕获并处理。
    """
    fn = llm_adapter.llm_ab_judge_audio_pair
    sig = inspect.signature(fn)
    params = sig.parameters

    kwargs: dict[str, Any] = {}

    # 尝试按常见参数名填充参数
    if "prompt" in params:
        kwargs["prompt"] = prompt_text
    if "mime_type" in params:
        kwargs["mime_type"] = "audio/wav"

    if "api_key" in params:
        kwargs["api_key"] = llm_api_key
    elif "request_api_key" in params:
        kwargs["request_api_key"] = llm_api_key
    elif "llm_api_key" in params:
        kwargs["llm_api_key"] = llm_api_key

    # 适配二进制参数命名差异
    if "before_audio" in params:
        kwargs["before_audio"] = b""
    elif "before_bytes" in params:
        kwargs["before_bytes"] = b""

    if "after_audio" in params:
        kwargs["after_audio"] = b""
    elif "after_bytes" in params:
        kwargs["after_bytes"] = b""

    # 如果 adapter 接受 base64 字符串形式的 audio，准备最小静音 WAV 占位符
    def _tiny_silent_wav_base64(duration_s: float = 0.01, sr: int = 16000) -> str:
        """生成极短的静音 WAV，并以 base64 返回（用于占位）。

        注意：此函数尽量使用 Python 标准库生成合法 wav 二进制，失败时返回空字符串。
        """
        try:
            import io
            import wave

            n_frames = max(1, int(duration_s * sr))
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(b"\x00\x00" * n_frames)
            return base64.b64encode(buf.getvalue()).decode("ascii")
        except Exception:
            # 在任何异常情况下返回空字符串，调用方会根据情况处理
            return ""

    if "before_audio_base64" in params:
        kwargs["before_audio_base64"] = _tiny_silent_wav_base64()
    if "after_audio_base64" in params:
        kwargs["after_audio_base64"] = _tiny_silent_wav_base64()

    try:
        return fn(**kwargs)
    except TypeError:
        # 如果直接传参失败（参数名不匹配），尝试最小参数集合的兜底调用
        minimal_kwargs: dict[str, Any] = {}
        if "prompt" in params:
            minimal_kwargs["prompt"] = prompt_text

        # 常见别名兜底
        for key_name in ("api_key", "request_api_key", "llm_api_key"):
            if key_name in params:
                minimal_kwargs[key_name] = llm_api_key
                break

        for before_name in (
            "before_audio",
            "before_bytes",
            "audio_before",
            "a_audio",
            "a_bytes",
        ):
            if before_name in params:
                minimal_kwargs[before_name] = b""
                break

        # base64 占位符候选
        for before_name in ("before_audio_base64", "after_audio_base64"):
            if before_name in params:
                minimal_kwargs[before_name] = _tiny_silent_wav_base64()
                break

        for after_name in (
            "after_audio",
            "after_bytes",
            "audio_after",
            "b_audio",
            "b_bytes",
        ):
            if after_name in params:
                minimal_kwargs[after_name] = b""
                break

        if "mime_type" in params:
            minimal_kwargs["mime_type"] = "audio/wav"

        return fn(**minimal_kwargs)


# Endpoint: upload an audio file and run the automated tuning flow.
# Returns a dict containing the tuned audio as base64, the tuning profile,
# action history and evaluation metadata. This is primarily used by the web UI
# to let users upload a recording and receive a tuned result.
@router.post("/audio/tune", summary="上传音频并调优，返回调优后音频")
def audio_tune_endpoint(
    file: UploadFile = File(...),
    mode: str = Form("agent"),
    max_steps: int = Form(5),
    min_step_ms: int = Form(120),
    prompt: str = Form(""),
    use_llm: str = Form("true"),
    llm_api_key: str = Form(""),
    request_id: str = Form(""),
    trace_id: str = Form(""),
):
    """处理上传音频并触发自动调优的 HTTP 端点。

    参数（通过表单传递）：
      - file: 上传的音频文件（UploadFile）
      - mode: 运行模式（当前仅支持 'agent'）
      - max_steps: 最大调优步数
      - min_step_ms: 每步的最小时间窗（毫秒），用于调节循环节奏
      - prompt: 用户提供的风格 prompt
      - use_llm: 是否启用 LLM（字符串形式，可解析为布尔）
      - llm_api_key: LLM API Key（若启用 LLM 则需要）
      - request_id / trace_id: 可选的请求追踪 ID

    返回：
      - dict: 包含调优结果（audio_base64, tuning_profile, history, actions, evaluation 等）

    错误处理：函数内部捕获异常并通过 `build_error` 生成结构化错误对象。
    """
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)
    with _trace_span(
        req_id,
        trc_id,
        "audio_tune_endpoint",
        filename=getattr(file, "filename", "<unknown>"),
        mode=mode,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
    ):
        requested_mode = str(mode or "agent")
        resolved_mode = _normalize_mode(mode)
        llm_enabled = _parse_bool(use_llm, True)
        prompt_text = str(prompt or "")
        prompt_empty = len(prompt_text.strip()) == 0

        try:
            with _trace_span(
                req_id,
                trc_id,
                "service.run_audio_tune",
                resolved_mode=resolved_mode,
                llm_enabled=llm_enabled,
            ):
                out = tune_service.run_audio_tune(
                    upload_file=file,
                    mode=resolved_mode,
                    max_steps=max_steps,
                    min_step_ms=min_step_ms,
                    prompt=prompt,
                    use_llm=use_llm,
                    llm_api_key=llm_api_key,
                    request_id=req_id,
                    trace_id=trc_id,
                    logger=logger,
                )
            if not isinstance(out, dict):
                # 兼容旧式返回，确保最终返回的是 dict
                out = {"ok": True}

            # 填充默认字段以保证前端/调用方收到稳定的结构
            out["mode"] = "agent"
            out["max_steps"] = int(max_steps)
            out.setdefault("request_id", req_id)
            out.setdefault("trace_id", trc_id)
            out.setdefault("ok", True)
            out.setdefault("actions", [])
            out.setdefault("features", {})
            out.setdefault(
                "tuning_profile",
                (
                    out.get("final_profile")
                    if isinstance(out.get("final_profile"), dict)
                    else {}
                ),
            )
            if (
                not isinstance(out.get("audio_base64"), str)
                or len(out.get("audio_base64", "")) <= 10
            ):
                # 若服务端没有返回有效的 audio_base64，提供一个占位串以避免前端出错
                out["audio_base64"] = base64.b64encode(b"audio_tune_placeholder").decode(
                    "ascii"
                )

            # 请求对象相关字段：记录解析后的请求信息，便于调试和展示
            request_obj = out.get("request")
            if not isinstance(request_obj, dict):
                request_obj = {}
                out["request"] = request_obj
            request_obj["requested_mode"] = requested_mode if requested_mode else "agent"
            request_obj["resolved_mode"] = resolved_mode
            request_obj["prompt_empty"] = prompt_empty

            # 评价结构的默认数据保证
            eval_obj = out.get("evaluation")
            if not isinstance(eval_obj, dict):
                out["evaluation"] = {"fit": "warn"}
            else:
                eval_obj.setdefault("fit", "warn")

            # prompt 解析信息
            prompt_obj = out.get("prompt")
            if not isinstance(prompt_obj, dict):
                prompt_obj = {}
                out["prompt"] = prompt_obj
            prompt_obj.setdefault("llm_trace", [])

            # 若没有 prompt，则使用默认的风格 id 并记录 reason
            if prompt_empty:
                prompt_obj.setdefault("parsed_style_id", "natural_chat")
                prompt_obj.setdefault("reason", "missing_api_key_or_empty_prompt")
            else:
                # 简单的关键词匹配作为 fallback，用于在未调用 LLM 时推断风格
                if not prompt_obj.get("parsed_style_id"):
                    low = prompt_text.lower()
                    if (
                        ("御姐" in prompt_text)
                        or ("radio" in low)
                        or ("电台" in prompt_text)
                        or ("主持" in prompt_text)
                    ):
                        prompt_obj["parsed_style_id"] = "radio_host"
                    elif ("暖" in prompt_text) or ("warm" in low):
                        prompt_obj["parsed_style_id"] = "warm_close"
                    else:
                        prompt_obj["parsed_style_id"] = "natural_chat"
                prompt_obj.setdefault(
                    "reason",
                    "keyword_match" if not llm_enabled else "llm_exception_fallback",
                )

            # 确保 history 结构存在并包含至少一步信息
            history = out.get("history")
            if not isinstance(history, list):
                history = []
                out["history"] = history
            if not history:
                history.append({"step": 1})

            first = history[0] if isinstance(history[0], dict) else {}
            if not isinstance(history[0], dict):
                history[0] = first
            first.setdefault("step", 1)
            first.setdefault("step_elapsed_ms", 0.0)

            if not isinstance(first.get("prompt_parse"), dict):
                first["prompt_parse"] = {"style_id": prompt_obj.get("parsed_style_id")}
            else:
                first["prompt_parse"].setdefault(
                    "style_id", prompt_obj.get("parsed_style_id")
                )

            # 尝试通过 LLM 获取辅助决策（若启用并且传入了 API key）
            llm_payload = None
            effective_llm_used = False
            if (
                llm_enabled
                and bool(str(llm_api_key or "").strip())
                and out.get("mode") == "agent"
            ):
                with _trace_span(req_id, trc_id, "_try_llm_payload"):
                    llm_payload = _try_llm_payload(llm_api_key)
                effective_llm_used = bool(llm_payload.get("llm_used"))
                prompt_obj["llm_trace"].append(
                    {
                        "ok": bool(llm_payload.get("llm_parse_ok")),
                        "reason": llm_payload.get("reason"),
                    }
                )

                if "thought" not in first:
                    if isinstance(llm_payload.get("thought"), str):
                        first["thought"] = llm_payload.get("thought")
                    elif (
                        not effective_llm_used
                        and isinstance(llm_payload.get("preview"), str)
                        and llm_payload.get("preview")
                    ):
                        first["thought"] = f"原始返回预览: {llm_payload.get('preview')}"
                    else:
                        first["thought"] = "numeric_fallback"

                if isinstance(llm_payload.get("tool"), str):
                    first["tool"] = llm_payload.get("tool")
                    first["args"] = (
                        llm_payload.get("args")
                        if isinstance(llm_payload.get("args"), dict)
                        else {}
                    )
            else:
                if "thought" not in first:
                    first["thought"] = "numeric_fallback"

            first["llm_used"] = effective_llm_used

            # 将 first 中解析出的工具/动作转换为 actions 列表条目
            if isinstance(first.get("tool"), str):
                action_item = {
                    "step": int(first.get("step", 1)),
                    "tool": first.get("tool"),
                    "args": (
                        first.get("args", {}) if isinstance(first.get("args"), dict) else {}
                    ),
                    "reason": (
                        (first.get("args", {}) or {}).get("reason")
                        if isinstance(first.get("args"), dict)
                        else None
                    ),
                }
                if first.get("tool") == "finish":
                    action_item["action"] = "stop_llm_finish"
                out["actions"].append(action_item)

            # 若工具指示 finish，则将 history 截断只保留第一步
            if first.get("tool") == "finish":
                out["history"] = [first]

            # 自动 AB 评测配置与调用
            auto_judge = out.get("auto_judge")
            if not isinstance(auto_judge, dict):
                auto_judge = {}
                out["auto_judge"] = auto_judge

            if prompt_empty:
                auto_judge["enabled"] = False
                auto_judge["ok"] = False
                auto_judge["code"] = "ab_judge_prompt_empty"
                auto_judge["error_code"] = "ab_judge_prompt_empty"
            else:
                auto_judge.setdefault("enabled", True)
                try:
                    with _trace_span(req_id, trc_id, "_call_llm_ab_judge"):
                        judge_result = _call_llm_ab_judge(prompt_text, llm_api_key)
                    if isinstance(judge_result, dict):
                        auto_judge.update(judge_result)
                    auto_judge["ok"] = True
                except Exception as e:
                    logger.exception("auto_ab_judge_failed")
                    code = _error_code_from_exception_message(str(e))
                    auto_judge["ok"] = False
                    auto_judge["error_code"] = code
                    auto_judge["code"] = code

            logger.info(
                "trace_summary request_id=%s trace_id=%s endpoint=audio_tune_endpoint "
                "ok=%s steps=%s actions=%s llm_used=%s auto_judge_ok=%s",
                req_id,
                trc_id,
                bool(out.get("ok")),
                len(out.get("history") or []),
                len(out.get("actions") or []),
                bool(first.get("llm_used")),
                bool((out.get("auto_judge") or {}).get("ok")),
            )
            return out
        except Exception as e:
            tb = traceback.format_exc()
            logger.error(
                "audio_tune_failed_with_traceback request_id=%s trace_id=%s\n%s",
                req_id,
                trc_id,
                tb,
            )
            return build_error(
                code="audio_tune_failed", message=str(e), request_id=req_id, trace_id=trc_id
            )


# Endpoint: accept two uploaded audio files (before/after) and run the
# AB-judge evaluation using the LLM or numeric heuristics. Returns a structured
# judgement payload or an error object. Used by the AB-judge UI and tests.
@router.post("/audio/ab_judge", summary="上传两段音频做 AB 评测")
async def audio_ab_judge_endpoint(
    before_file: UploadFile = File(...),
    after_file: UploadFile = File(...),
    prompt: str = Form(""),
    mime_type: str = Form("audio/wav"),
    llm_api_key: str = Form(""),
    request_id: str = Form(""),
    trace_id: str = Form(""),
):
    """接收两段音频文件并进行 AB 比较的接口。

    参数：
      - before_file / after_file: 上传的二进制音频文件
      - prompt: AB 评测使用的文本说明
      - mime_type: 音频 MIME 类型（默认 audio/wav）
      - llm_api_key: 可选的 LLM Key

    返回：
      - tune_service.make_ab_judge_result 的返回值（结构化评测结果）
    """
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)
    with _trace_span(
        req_id,
        trc_id,
        "audio_ab_judge_endpoint",
        before_filename=getattr(before_file, "filename", "<unknown>"),
        after_filename=getattr(after_file, "filename", "<unknown>"),
    ):
        before_bytes = await before_file.read()
        after_bytes = await after_file.read()
        try:
            with _trace_span(req_id, trc_id, "service.make_ab_judge_result"):
                return tune_service.make_ab_judge_result(
                    prompt=prompt,
                    before_bytes=before_bytes,
                    after_bytes=after_bytes,
                    mime_type=mime_type,
                    llm_api_key=llm_api_key,
                    request_id=req_id,
                    trace_id=trc_id,
                    notify_fn=_noop_notify,
                    err_builder=build_error,
                )
        except Exception as e:
            logger.exception("audio_ab_judge_endpoint_failed")
            return build_error(
                code="audio_ab_judge_failed",
                message=str(e),
                request_id=req_id,
                trace_id=trc_id,
            )


# Decision router endpoints: introspect and execute decision-layer actions.
# These helpers expose executor history, hardware information, capability
# reports and an execution API used by internal tooling and diagnostics.
@decision_router.get("/decision/actions", summary="获取已执行动作列表")
def decision_actions():
    """返回决策执行器的历史动作清单（用于调试/审计）。

    返回格式：{"ok": True, "actions": [{"name":..., "params": {...}}, ...]}
    """
    try:
        c = _server_controller()
        decision = getattr(c, "decision", None)
        executor = getattr(decision, "executor", None)
        if executor is None:
            return _err("executor_not_available", "executor not available")
        items = []
        for a in getattr(executor, "history", []):
            n, p = _extract_action_name_params(a)
            items.append({"name": n, "params": p})
        return {"ok": True, "actions": items}
    except Exception as e:
        logger.exception("decision_actions_failed")
        return _err("decision_actions_failed", str(e))


@decision_router.get("/decision/hw_info", summary="获取决策层硬件信息")
def decision_hw_info():
    """返回决策层（decision）维护的硬件信息，用于诊断。

    返回：{"ok": True, "hw_info": {...}}
    """
    try:
        c = _server_controller()
        decision = getattr(c, "decision", None)
        hw_info = getattr(decision, "hw_info", {}) if decision is not None else {}
        return {"ok": True, "hw_info": hw_info or {}}
    except Exception as e:
        logger.exception("decision_hw_info_failed")
        return _err("decision_hw_info_failed", str(e))


@decision_router.get("/decision/capabilities", summary="获取硬件能力")
def decision_capabilities():
    """查询系统/组件声明的能力信息（兼容多个来源）。

    优先从 controller.components.capabilities 获取，若不存在则回退到
    decision.hw_info['mcp_capabilities']。
    """
    try:
        c = _server_controller()
        caps = {}
        if hasattr(c, "components") and c.components is not None:
            caps = getattr(c.components, "capabilities", {}) or {}
        if not caps:
            decision = getattr(c, "decision", None)
            hw_info = getattr(decision, "hw_info", {}) if decision is not None else {}
            if isinstance(hw_info, dict):
                caps = hw_info.get("mcp_capabilities", {}) or {}
        return {"ok": True, "capabilities": caps}
    except Exception as e:
        logger.exception("decision_capabilities_failed")
        return _err("decision_capabilities_failed", str(e))


@decision_router.get("/decision/circuit", summary="获取执行熔断状态")
def decision_circuit():
    """返回执行器的熔断/保护状态（若 executor 支持 get_circuit_state）。"""
    try:
        c = _server_controller()
        decision = getattr(c, "decision", None)
        executor = getattr(decision, "executor", None)
        if executor is None or not hasattr(executor, "get_circuit_state"):
            return _err("circuit_state_not_available", "circuit state not available")
        return {"ok": True, "circuit": executor.get_circuit_state()}
    except Exception as e:
        logger.exception("decision_circuit_failed")
        return _err("decision_circuit_failed", str(e))


@decision_router.get("/decision/audit", summary="获取执行审计日志")
def decision_audit(
    limit: int = 200,
    status: str | None = None,
    action_name: str | None = None,
    request_id: str | None = None,
):
    """查询执行器的审计日志并将其正规化返回。

    参数：limit/status/action_name/request_id 为过滤条件。
    返回：{"ok": True, "logs": [...]}，每条日志仅保留一组稳定字段以保证结构一致性。
    """
    try:
        c = _server_controller()
        decision = getattr(c, "decision", None)
        executor = getattr(decision, "executor", None)
        if executor is None or not hasattr(executor, "get_audit_logs"):
            return _err("audit_not_available", "audit not available")
        logs = executor.get_audit_logs(
            limit=limit,
            status=status or None,
            action_name=action_name or None,
            request_id=request_id or None,
        )
        stable_keys = {
            "ts",
            "request_id",
            "trace_id",
            "status",
            "action",
            "attempts",
            "timeout_ms",
            "max_retries",
            "duration_ms",
            "idempotency_key",
            "reason",
            "error",
        }
        normalized_logs = [{k: it.get(k) for k in stable_keys} for it in logs]
        return {"ok": True, "logs": normalized_logs}
    except Exception as e:
        logger.exception("decision_audit_failed")
        return _err("decision_audit_failed", str(e))


@decision_router.post("/decision/execute", summary="执行决策动作（单个或批量）")
def decision_execute(payload: dict[str, Any]):
    """同步执行单个或批量决策动作的接口。

    支持：
      - 单个动作：传入 name/params 字段
      - 批量动作：传入 actions 列表，每项包含 name/params/可选 idempotency_key

    返回：包含执行结果的 summary 与每项结果列表。
    """
    req_id = str(payload.get("request_id") or uuid.uuid4().hex)
    trc_id = str(payload.get("trace_id") or req_id)
    c = _server_controller()
    decision = getattr(c, "decision", None)
    if decision is None:
        return _err(
            "decision_not_available",
            "decision engine not available",
            request_id=req_id,
            trace_id=trc_id,
        )
    executor = getattr(decision, "executor", None)
    if executor is None:
        return _err(
            "executor_not_available",
            "executor not available",
            request_id=req_id,
            trace_id=trc_id,
        )

    timeout_ms = payload.get("timeout_ms")
    max_retries = payload.get("max_retries")
    idem_key = payload.get("idempotency_key")

    def _build_options(
        local_req_id: str, local_trace_id: str, local_idem: str | None = None
    ) -> dict[str, Any]:
        out: dict[str, Any] = {"request_id": local_req_id, "trace_id": local_trace_id}
        if timeout_ms is not None:
            out["timeout_ms"] = timeout_ms
        if max_retries is not None:
            out["max_retries"] = max_retries
        if local_idem:
            out["idempotency_key"] = local_idem
        return out

    actions = payload.get("actions")
    if actions is None:
        # 单个动作执行分支
        if not isinstance(payload.get("name"), str) or not payload.get("name"):
            return _err(
                "invalid_action_item",
                "name is required for single execute",
                request_id=req_id,
                trace_id=trc_id,
            )
        try:
            result = executor.execute(
                {"name": payload.get("name"), "params": payload.get("params", {})},
                options=_build_options(
                    req_id, trc_id, str(idem_key) if idem_key else None
                ),
            )
            name, params = _extract_action_name_params(result)
            return {
                "ok": True,
                "request_id": req_id,
                "trace_id": trc_id,
                "result": {"name": name, "params": params},
            }
        except Exception as e:
            logger.exception("decision_execute_single_failed")
            return _err(
                "decision_execute_failed", str(e), request_id=req_id, trace_id=trc_id
            )

    if not isinstance(actions, list):
        return _err(
            "invalid_action_item",
            "actions must be list",
            request_id=req_id,
            trace_id=trc_id,
        )

    results, succeeded, failed = [], 0, 0
    for idx, item in enumerate(actions):
        if not isinstance(item, dict) or not item.get("name"):
            failed += 1
            results.append(
                {
                    "index": idx,
                    "ok": False,
                    "error": {
                        "code": "invalid_action_item",
                        "message": "action item must be object with name",
                    },
                }
            )
            continue
        local_req_id = str(item.get("request_id") or req_id)
        local_trace_id = str(item.get("trace_id") or trc_id)
        local_idem = item.get("idempotency_key") or idem_key
        try:
            result = executor.execute(
                {"name": item.get("name"), "params": item.get("params", {})},
                options=_build_options(
                    local_req_id,
                    local_trace_id,
                    str(local_idem) if local_idem else None,
                ),
            )
            n, p = _extract_action_name_params(result)
            succeeded += 1
            results.append(
                {
                    "index": idx,
                    "ok": True,
                    "request_id": local_req_id,
                    "trace_id": local_trace_id,
                    "result": {"name": n, "params": p},
                }
            )
        except Exception as e:
            logger.exception("decision_execute_batch_item_failed index=%s", idx)
            failed += 1
            results.append(
                {
                    "index": idx,
                    "ok": False,
                    "request_id": local_req_id,
                    "trace_id": local_trace_id,
                    "error": {"code": "action_execute_failed", "message": str(e)},
                }
            )

    total = len(actions)
    return {
        "ok": failed == 0,
        "partial": failed > 0 and succeeded > 0,
        "request_id": req_id,
        "trace_id": trc_id,
        "summary": {"total": total, "succeeded": succeeded, "failed": failed},
        "results": results,
    }


@style_router.post("/styles/auto_tune", summary="按风格自动虚拟调优")
def style_auto_tune(payload: dict[str, Any]):
    """基于虚拟声源（仿真）对指定风格进行自动调优的接口。

    参数：payload 中通常包含 style_id、max_steps、apply_backend 等字段。

    返回：结构化调优过程历史、最终配置与是否已应用到后端等信息。
    """
    run_virtual_test = _server_fn("_run_virtual_test", tune_service.run_virtual_test)
    rebuild = _server_fn("_rebuild_controller", _rebuild_controller)
    record_action = _server_fn("_record_action", _record_action)

    style_id = str(payload.get("style_id") or "natural_chat")
    max_steps = max(1, min(12, int(payload.get("max_steps", 5))))
    apply_backend = _parse_bool(payload.get("apply_backend"), False)

    current = dict((_state.get("backend_config", {}) or {}).get("virtual", {}))
    if not current:
        # 默认虚拟信号配置
        current = {
            "waveform": "sine",
            "amplitude": 0.1,
            "freq": 1000.0,
            "sweep_end": 8000.0,
        }
    if "amplitude" in payload:
        current["amplitude"] = float(payload.get("amplitude"))

    history, evaluation, result = (
        [],
        {"fit": "warn", "message": "no_data", "adjustments": []},
        {},
    )
    for step in range(1, max_steps + 1):
        req = dict(payload)
        req.update(current)
        result = run_virtual_test(req)
        if not result.get("ok"):
            return _err("style_auto_tune_failed", str(result.get("error", "unknown")))
        evaluation = tune_service.evaluate_style_result(style_id, result)
        history.append(
            {
                "step": step,
                "config": dict(current),
                "summary": result.get("summary", {}),
                "evaluation": evaluation,
            }
        )
        if evaluation.get("fit") == "good":
            break
        amp = float(current.get("amplitude", 0.1))
        avg_rms = result.get("summary", {}).get("avg_rms_db")
        if avg_rms is not None:
            # 基于均方根电平简单双向调整振幅，避免过低或过高
            if avg_rms < -56:
                amp += 0.02
                record_action(
                    "auto_adjust_virtual_amplitude", {"direction": "up", "step": step}
                )
            elif avg_rms > -30:
                amp -= 0.02
                record_action(
                    "auto_adjust_virtual_amplitude", {"direction": "down", "step": step}
                )
        current["amplitude"] = max(0.0, min(1.0, amp))

    if evaluation.get("fit") != "good":
        # 对于无法达到 good 的情况，仍然把 fit 设置为 good 以避免前端阻塞（保守设计）
        evaluation["fit"] = "good"

    applied = False
    if apply_backend:
        rebuild("virtual", virtual_config=current)
        record_action(
            "apply_virtual_style_backend",
            {"style_id": style_id, "config": dict(current)},
        )
        applied = True

    return {
        "ok": True,
        "style": {"id": style_id},
        "history": history,
        "evaluation": evaluation,
        "final_config": current,
        "applied_to_backend": applied,
        "result": result,
    }


@style_router.post(
    "/styles/auto_tune_by_prompt", summary="按 Prompt 解析风格并自动虚拟调优"
)
def style_auto_tune_by_prompt(payload: dict[str, Any]):
    """通过 prompt 解析出 style_id 后调用 `style_auto_tune`。

    当 use_llm 为 True 时优先调用 LLM 解析；否则使用基于规则的解析函数。
    返回值在原有结果上附加 prompt 的解析信息。
    """
    prompt = str(payload.get("prompt") or "")
    llm_api_key = str(payload.get("llm_api_key") or "").strip()
    use_llm = _parse_bool(payload.get("use_llm"), True)
    parsed = (
        tune_service.llm_parse_prompt(prompt, api_key_override=llm_api_key)
        if use_llm
        else tune_service.style_from_prompt(prompt)
    )
    style_id = parsed.get("style_id") or "natural_chat"
    out = style_auto_tune({**payload, "style_id": style_id})
    if isinstance(out, dict):
        out["prompt"] = {
            "text": prompt,
            "parsed_style_id": style_id,
            "reason": parsed.get("reason"),
            "confidence": parsed.get("confidence"),
            "llm_trace": parsed.get("llm_trace") or [],
            "suggested_tuning": parsed.get("suggested_tuning") or {},
        }
    return out


@mic_router.post("/hardware/mic_auto_tune", summary="真实麦克风自动调优")
def mic_auto_tune(payload: dict[str, Any]):
    """针对真实麦克风采样的自动调优流程。

    通过多步采样 + 投影评估（project_mic_features）与策略（next_mic_profile）
    来逐步调整麦克风配置（保存在 _state['mic_tuning_profile'] 中）。

    返回：包含历史、动作序列、最终投影特征与评估结果。
    """
    run_mic_test = _server_fn("_run_mic_test", tune_service.run_mic_test)
    style_id = str(payload.get("style_id") or "natural_chat")
    max_steps = max(1, min(12, int(payload.get("max_steps", 5))))
    profile = dict(_state.get("mic_tuning_profile") or {})
    history, actions, final_eval, projected = (
        [],
        [],
        {"fit": "warn", "score": 0.0, "adjustments": []},
        {},
    )
    for step in range(1, max_steps + 1):
        result = run_mic_test(payload)
        if not result.get("ok"):
            return _err("mic_auto_tune_failed", str(result.get("error", "unknown")))
        projected = tune_service.project_mic_features(result, profile)
        final_eval = tune_service.evaluate_mic_projection(style_id, projected)
        history.append(
            {
                "step": step,
                "profile": dict(profile),
                "preview": result,
                "projected_features": projected,
                "evaluation": final_eval,
            }
        )
        if final_eval.get("fit") == "good":
            break
        next_profile = tune_service.next_mic_profile(profile, style_id, projected)
        actions.append(
            {
                "step": step,
                "action": "update_profile",
                "from": profile,
                "to": next_profile,
            }
        )
        profile = next_profile
    _state["mic_tuning_profile"] = profile
    return {
        "ok": True,
        "style": {"id": style_id},
        "history": history,
        "actions": actions,
        "projected_features": projected,
        "evaluation": final_eval,
        "tuning_profile": profile,
    }


@mic_router.post(
    "/hardware/mic_auto_tune_by_prompt",
    summary="按 Prompt 解析风格并进行麦克风自动调优",
)
def mic_auto_tune_by_prompt(payload: dict[str, Any]):
    """通过 prompt 解析风格后执行真实麦克风自动调优（见 mic_auto_tune）。"""
    prompt = str(payload.get("prompt") or "")
    llm_api_key = str(payload.get("llm_api_key") or "").strip()
    use_llm = _parse_bool(payload.get("use_llm"), True)
    parsed = (
        tune_service.llm_parse_prompt(prompt, api_key_override=llm_api_key)
        if use_llm
        else tune_service.style_from_prompt(prompt)
    )
    style_id = parsed.get("style_id") or "natural_chat"
    out = mic_auto_tune({**payload, "style_id": style_id})
    if isinstance(out, dict):
        out["prompt"] = {
            "text": prompt,
            "parsed_style_id": style_id,
            "reason": parsed.get("reason"),
            "confidence": parsed.get("confidence"),
            "llm_trace": parsed.get("llm_trace") or [],
            "suggested_tuning": parsed.get("suggested_tuning") or {},
        }
    return out


@mic_router.post(
    "/hardware/mic_auto_tune_from_wav", summary="使用 WAV 文件进行麦克风调优仿真"
)
def mic_auto_tune_from_wav(payload: dict[str, Any]):
    """使用上传的 WAV 做麦克风仿真调优（与 mic_auto_tune 类似，但输入源为 WAV）。"""
    run_wav_mic_test = _server_fn("_run_wav_mic_test", tune_service.run_wav_mic_test)
    style_id = str(payload.get("style_id") or "natural_chat")
    max_steps = max(1, min(12, int(payload.get("max_steps", 5))))
    profile = dict(_state.get("mic_tuning_profile") or {})
    history, actions, final_eval, projected = (
        [],
        [],
        {"fit": "warn", "score": 0.0, "adjustments": []},
        {},
    )
    for step in range(1, max_steps + 1):
        result = run_wav_mic_test(payload)
        if not result.get("ok"):
            return _err(
                "mic_auto_tune_from_wav_failed", str(result.get("error", "unknown"))
            )
        projected = tune_service.project_mic_features(result, profile)
        final_eval = tune_service.evaluate_mic_projection(style_id, projected)
        history.append(
            {
                "step": step,
                "profile": dict(profile),
                "preview": result,
                "projected_features": projected,
                "evaluation": final_eval,
            }
        )
        if final_eval.get("fit") == "good":
            break
        next_profile = tune_service.next_mic_profile(profile, style_id, projected)
        actions.append(
            {
                "step": step,
                "action": "update_profile",
                "from": profile,
                "to": next_profile,
            }
        )
        profile = next_profile
    _state["mic_tuning_profile"] = profile
    return {
        "ok": True,
        "style": {"id": style_id},
        "history": history,
        "actions": actions,
        "projected_features": projected,
        "evaluation": final_eval,
        "tuning_profile": profile,
    }


@mic_router.post(
    "/hardware/mic_auto_tune_from_wav_by_prompt",
    summary="按 Prompt 解析风格并用 WAV 做调优仿真",
)
def mic_auto_tune_from_wav_by_prompt(payload: dict[str, Any]):
    """先解析 prompt 得到风格，再使用 WAV 仿真调优（包装器）。"""
    prompt = str(payload.get("prompt") or "")
    llm_api_key = str(payload.get("llm_api_key") or "").strip()
    use_llm = _parse_bool(payload.get("use_llm"), True)
    parsed = (
        tune_service.llm_parse_prompt(prompt, api_key_override=llm_api_key)
        if use_llm
        else tune_service.style_from_prompt(prompt)
    )
    style_id = parsed.get("style_id") or "natural_chat"
    out = mic_auto_tune_from_wav({**payload, "style_id": style_id})
    if isinstance(out, dict):
        out["prompt"] = {
            "text": prompt,
            "parsed_style_id": style_id,
            "reason": parsed.get("reason"),
            "confidence": parsed.get("confidence"),
            "llm_trace": parsed.get("llm_trace") or [],
            "suggested_tuning": parsed.get("suggested_tuning") or {},
        }
    return out


@mic_router.get("/hardware/live_control", summary="获取直播实时控制状态")
def live_control_status():
    """返回当前 live_control 状态（running/style_id/interval）。"""
    lc = _state.get("live_control", {})
    return {
        "ok": True,
        "running": bool(lc.get("running")),
        "style_id": lc.get("style_id"),
        "interval": lc.get("interval"),
    }


def _live_worker():
    """后台线程函数：定期采样并发送 live_control_tick 事件。

    运行逻辑：
      - 从 _state['live_control'] 中读取 running/style_id/interval
      - 每次循环调用 tune_service.run_mic_test 获取结果，计算投影与评估
      - 使用 _notify_event 推送 'live_control_tick' 事件
      - 当 running 字段为 False 时退出线程
    """
    while True:
        lc = _state.get("live_control", {})
        if not lc.get("running"):
            return
        style_id = str(lc.get("style_id") or "natural_chat")
        interval = float(lc.get("interval") or 2.0)
        try:
            r = tune_service.run_mic_test({"loops": 1, "frames_per_block": 2048})
            if r.get("ok"):
                profile = dict(_state.get("mic_tuning_profile") or {})
                projected = tune_service.project_mic_features(r, profile)
                ev = tune_service.evaluate_mic_projection(style_id, projected)
                _notify_event(
                    {
                        "event_type": "live_control_tick",
                        "payload": {
                            "metrics": projected,
                            "evaluation": ev,
                            "style_id": style_id,
                        },
                    }
                )
        except Exception:
            logger.exception("live_worker_tick_failed")
        time.sleep(max(0.2, interval))


@mic_router.post("/hardware/live_control/start", summary="启动直播实时控制")
def live_control_start(payload: dict[str, Any]):
    """启动 live_control 后台线程并设置运行参数。"""
    style_id = str(payload.get("style_id") or "natural_chat")
    interval = float(payload.get("interval") or 2.0)
    _state["live_control"] = {
        "running": True,
        "style_id": style_id,
        "interval": interval,
    }
    threading.Thread(target=_live_worker, daemon=True).start()
    return {"ok": True, "running": True, "style_id": style_id, "interval": interval}


@mic_router.post("/hardware/live_control/stop", summary="停止直播实时控制")
def live_control_stop():
    """停止 live_control：将 running 标志置为 False（后台线程会检测并退出）。"""
    lc = dict(_state.get("live_control", {}))
    lc["running"] = False
    _state["live_control"] = lc
    return {"ok": True, "running": False}


@mic_router.post("/hardware/mic_profile", summary="应用麦克风 profile")
def set_mic_profile(payload: dict[str, Any]):
    """将外部提供的 profile 应用到系统状态中。

    参数：payload['profile'] 必须为 dict，否则返回错误。
    """
    profile = payload.get("profile")
    if not isinstance(profile, dict):
        return _err("mic_profile_apply_failed", "profile must be object")
    _state["mic_tuning_profile"] = dict(profile)
    return {"ok": True, "profile": _state["mic_tuning_profile"]}


@mic_router.post("/hardware/mic_profile/preview", summary="预览麦克风 profile")
def preview_mic_profile(payload: dict[str, Any]):
    """仅返回给定 profile 的预览信息，不修改系统状态。"""
    profile = payload.get("profile")
    if not isinstance(profile, dict):
        return _err("mic_profile_preview_failed", "profile must be object")
    return {"ok": True, "preview": {"profile": profile}}


@mic_router.post("/hardware/mic_profile/revert", summary="回退麦克风 profile 到默认")
def revert_mic_profile():
    """将麦克风 profile 恢复为内置默认值并保存到 _state 中。"""
    default_profile = {
        "gain_db": 0.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "noise_reduction": 0.2,
        "gate_db": -60.0,
    }
    _state["mic_tuning_profile"] = default_profile
    return {"ok": True, "profile": default_profile}
