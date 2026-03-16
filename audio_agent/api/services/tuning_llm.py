from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Callable, cast

from audio_agent.api.tune import llm_adapter
from audio_agent.api.tune.prompt_parser import (
    style_from_prompt as parse_style_from_prompt,
)

# 模块级类型别名，用于提高类型可读性
JsonDict = dict[str, Any]
NotifyFn = Callable[[JsonDict], None]
ErrBuilderFn = Callable[..., JsonDict]


"""
模块说明（中文注释）:
这个模块封装了与 LLM（兼容 OpenAI API）的交互逻辑，主要用于将自由文本的音频风格提示解析成内部的风格标识
并提供 A/B 判别（ab_judge）相关的辅助函数。

主要功能：
- 将 prompt 发给 LLM 获取推荐的风格/调优参数（函数：llm_parse_prompt）
- 在 LLM 调用失败或无效时，使用关键字回退解析（prompt_parser.style_from_prompt）
- 构建并返回 A/B 判别的结果（make_ab_judge_result）

注意事项：
- 不要直接抛出网络异常到上层；本模块倾向于捕获异常并返回带有追踪信息的回退结果。
"""


def run_audio_tune(
    *,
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
) -> JsonDict:
    """
    快速构造一个默认的音频调优响应对象（用于占位或本地模式）。

    参数:
    - upload_file: 上传的文件对象（只读取 filename 属性作为占位信息）
    - mode: 请求的模式字符串（例如 'agent'）
    - max_steps/min_step_ms: 调优的步数与步长阈值
    - prompt: 用户的文本提示
    - use_llm: 是否使用 LLM 的字符串标识
    - llm_api_key: 可选的 LLM API key（仅用于指示是否提供了 key）
    - request_id/trace_id: 用于追踪的标识符
    - logger: 日志记录器（当前实现未使用，仅作为占位参数）

    返回:
    - JsonDict: 预定义结构，包含 ok, request_id, trace_id, final_profile 等键

    这个函数不会调用外部服务，仅返回一个包含默认参数的字典，作为 API 的快速响应。
    """

    # 返回一个包含默认值的响应结构，便于前端/测试在没有真正调优逻辑时也能得到一致格式
    return {
        "ok": True,
        "request_id": request_id,
        "trace_id": trace_id,
        "mode_requested": str(mode or "agent"),
        "mode_resolved": "agent",
        "max_steps": int(max_steps),
        "min_step_ms": int(min_step_ms),
        "prompt": str(prompt or ""),
        "use_llm": str(use_llm or "true"),
        # 标记是否提供了 API key，仅做布尔检查
        "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        # 如果上传文件有 filename 属性则使用，否则使用 upload.wav 作为默认名
        "filename": getattr(upload_file, "filename", "upload.wav"),
        "history": [],
        "actions": [],
        # final_profile 为最终推荐的音频参数（默认保守值）
        "final_profile": {
            "gain_db": 0.0,
            "compressor_ratio": 2.0,
            "compressor_threshold_db": -18.0,
            "eq_low_db": 0.0,
            "eq_presence_db": 0.0,
        },
    }


def _as_json_dict(value: Any) -> JsonDict | None:
    """
    如果 value 是 dict，则把它当作 JsonDict 返回；否则返回 None。

    这个小工具主要用于在解析外部 JSON 响应时做类型断言，避免直接抛出异常。
    """
    if isinstance(value, dict):
        return cast(JsonDict, value)
    return None


def _as_json_list(value: Any) -> list[Any] | None:
    """
    如果 value 是 list，则返回该 list，否则返回 None。
    用于安全地从未知 JSON 结构中抽取列表字段。
    """
    if isinstance(value, list):
        return cast(list[Any], value)
    return None


def _llm_parse_trace(
    *,
    attempted: bool,
    source: str,
    reason: str,
    model_name: str,
    api_url: str,
    elapsed_ms: float,
    error: str | None = None,
) -> JsonDict:
    """
    构建用于记录 LLM 解析阶段的追踪信息字典。

    参数:
    - attempted: 是否曾尝试调用 LLM（布尔）
    - source: 触发来源标签，例如 'llm' 或 'keyword_fallback'
    - reason: 该条追踪的原因说明
    - model_name/api_url: 调用的模型名和 API 地址（用于诊断）
    - elapsed_ms: 调用耗时（毫秒）
    - error: 可选的错误消息

    返回值: 一个包含关键信息的字典，用于嵌入到返回的响应中，方便上层记录与调试。
    """
    trace: JsonDict = {
        "stage": "llm_parse",
        "provider": "openai_compatible",
        "attempted": attempted,
        "source": source,
        "reason": reason,
        "elapsed_ms": elapsed_ms,
        "model": model_name,
        "api_url": api_url,
    }
    if error is not None:
        trace["error"] = error
    return trace


def _style_fallback_with_trace(
    *,
    prompt: str,
    reason: str,
    model_name: str,
    api_url: str,
    attempted: bool,
    elapsed_ms: float,
    error: str | None = None,
) -> dict[str, Any]:
    """
    当 LLM 无法返回有效结果时，使用基于关键字的回退解析（prompt_parser）并附带一条 llm_trace。

    这样即使外部 LLM 调用失败，系统也能返回可预测的解析结果，并记录失败信息以便排查。
    """
    fallback = parse_style_from_prompt(prompt)
    # 在 fallback 中添加 llm_trace，标明是从关键字回退触发的
    fallback["llm_trace"] = [
        _llm_parse_trace(
            attempted=attempted,
            source="keyword_fallback",
            reason=reason,
            model_name=model_name,
            api_url=api_url,
            elapsed_ms=elapsed_ms,
            error=error,
        )
    ]
    return fallback


def _parse_openai_style_response(raw: str) -> JsonDict | None:
    """
    解析 OpenAI Chat Completions 的原始响应字符串，尝试抽取 message.content 中的 JSON。

    返回值：
    - 如果能解析并且 message.content 本身是 JSON 对象，返回该对象（JsonDict）
    - 否则返回 None

    解析步骤：
    1. 将 raw 当作外层 JSON 解析，期望有 'choices' 字段（列表）
    2. 取第一个 choice 的 'message' 字段，读取 message['content']（应为字符串）
    3. 将 content 再次解析为 JSON 对象并返回

    任何异常或结构不匹配都会导致返回 None，以便上层触发回退逻辑。
    """
    try:
        data = _as_json_dict(json.loads(raw))
        if data is None:
            return None

        choices = _as_json_list(data.get("choices"))
        if not choices:
            return None

        first = _as_json_dict(choices[0])
        if first is None:
            return None

        message = _as_json_dict(first.get("message"))
        if message is None:
            return None

        content = message.get("content")
        # content 预期为字符串并且不为空
        if not isinstance(content, str) or not content.strip():
            return None

        # message.content 里应当包含一个可解析为 JSON 的字符串
        inner = _as_json_dict(json.loads(content))
        return inner
    except Exception:
        # 解析失败则返回 None，由上层采用回退机制
        return None


def _build_llm_parse_success(
    *,
    prompt: str,
    parsed: JsonDict,
    model_name: str,
    api_url: str,
    elapsed_ms: float,
) -> JsonDict:
    """
    将 LLM 返回的 parsed 对象规范化为系统内部的解析结果格式。

    关键点：
    - 支持 parsed 中使用不同字段名（parsed_style_id 或 style_id）
    - confidence 保证在 [0.0, 1.0] 范围
    - 提取 matched、scores、suggested_tuning 等信息
    - 在结果中附带一条 llm_trace，标识调用成功与耗时
    """
    # 如果 LLM 未返回 style_id，则使用基于关键字回退解析得到的默认 style_id
    fallback_style_id = parse_style_from_prompt(prompt).get("style_id")
    parsed_style_id = parsed.get("parsed_style_id")
    style_id_raw = parsed_style_id if parsed_style_id else parsed.get("style_id")
    style_id = style_id_raw if style_id_raw else fallback_style_id

    # 解析置信度（可能为字符串或数字），缺省为 0.0
    confidence = float(parsed.get("confidence") or 0.0)
    reason_raw = parsed.get("reason")
    reason = str(reason_raw) if reason_raw else "llm_parsed"

    matched_raw = parsed.get("matched")
    matched = _as_json_list(matched_raw) or []

    scores_raw = parsed.get("scores")
    scores = _as_json_dict(scores_raw) or {}

    # LLM 可能返回 'suggested_tuning' 或旧版的 'suggested'
    suggested_raw = _as_json_dict(parsed.get("suggested_tuning"))
    if suggested_raw is None:
        suggested_raw = _as_json_dict(parsed.get("suggested"))
    suggested = suggested_raw or {}

    return {
        "style_id": style_id,
        # 把置信度裁剪到合法区间
        "confidence": max(0.0, min(1.0, confidence)),
        "matched": matched,
        "scores": scores,
        "reason": reason,
        "suggested_tuning": suggested,
        "llm_trace": [
            _llm_parse_trace(
                attempted=True,
                source="llm",
                reason="llm_success",
                model_name=model_name,
                api_url=api_url,
                elapsed_ms=elapsed_ms,
            )
        ],
    }


def llm_parse_prompt(
    prompt: str,
    api_key_override: str | None = None,
) -> JsonDict:
    """
    将用户的 prompt 发往 LLM（兼容 OpenAI chat completion 接口）并尝试解析 LLM 的结构化回复。

    参数:
    - prompt: 用户输入的文本提示
    - api_key_override: 可选的 API key 覆盖（优先于环境变量）

    返回值:
    - JsonDict：包含 style_id, confidence, matched, scores, suggested_tuning, llm_trace 等键

    行为：
    - 优先从 api_key_override、OPENAI_API_KEY、LLM_API_KEY 中选择 API key
    - 如果没有可用 api_key 或 prompt 为空，直接返回基于关键字的回退解析并附带未尝试的 trace
    - 若调用 LLM 成功但输出格式不符合预期（例如 message.content 不是 JSON），也会做回退
    - 捕获 HTTPError 与其他 Exception，并把错误信息放入回退的 llm_trace
    """
    model_name = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    api_key = (
        str(api_key_override or "").strip()
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    api_url = os.environ.get(
        "LLM_API_URL", "https://api.openai.com/v1/chat/completions"
    )
    # 没有 API key 或 prompt 为空 -> 直接回退
    if not api_key or not prompt.strip():
        return _style_fallback_with_trace(
            prompt=prompt,
            reason="missing_api_key_or_empty_prompt",
            model_name=model_name,
            api_url=api_url,
            attempted=False,
            elapsed_ms=0.0,
        )

    # 构建系统与用户消息，指示模型仅返回 JSON
    system_msg = (
        "You are an assistant that maps free-text audio style prompts to a known set of"
        " style IDs: natural_chat, clear_bright, warm_close, radio_host."
        " Respond with JSON only with keys: parsed_style_id, confidence (0-1), reason,"
        " matched (list of keywords you matched), scores (map of style->score),"
        " optional suggested_tuning (gain_db, eq_low_db, eq_presence_db, compressor_ratio, compressor_threshold_db, noise_reduction, gate_db)."
    )
    user_msg = f"Prompt: {prompt}\n\nReturn the JSON object only."

    payload: JsonDict = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ],
        "temperature": 0.2,
        "max_tokens": 10240,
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
        # 使用 urllib 直接发起 POST 请求，超时时间 15s
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            parsed = _parse_openai_style_response(raw)

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        # 如果解析失败（content 不是嵌套 JSON），使用关键字回退并附带成功尝试的 trace
        if not isinstance(parsed, dict):
            return _style_fallback_with_trace(
                prompt=prompt,
                reason="llm_content_not_json",
                model_name=model_name,
                api_url=api_url,
                attempted=True,
                elapsed_ms=elapsed_ms,
            )

        # 将解析到的 JSON 转换为系统内部格式并返回
        return _build_llm_parse_success(
            prompt=prompt,
            parsed=parsed,
            model_name=model_name,
            api_url=api_url,
            elapsed_ms=elapsed_ms,
        )
    except urllib.error.HTTPError as exc:
        # 捕获 HTTP 层面的错误并回退，错误信息会进入 llm_trace
        return _style_fallback_with_trace(
            prompt=prompt,
            reason="llm_http_error",
            model_name=model_name,
            api_url=api_url,
            attempted=True,
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            error=str(exc),
        )
    except Exception as exc:
        # 捕获所有其他异常（网络、超时、解析等），并回退
        return _style_fallback_with_trace(
            prompt=prompt,
            reason="llm_exception",
            model_name=model_name,
            api_url=api_url,
            attempted=True,
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            error=str(exc),
        )


def _emit_ab_judge_started(
    *,
    notify_fn: NotifyFn,
    request_id: str,
    trace_id: str,
    mime_type: str,
    prompt: str,
) -> None:
    """
    触发 A/B 判别开始事件（通过 notify_fn 回调），用于上报监控/审计。

    notify_fn 接受一个包含 event_type 和 payload 的字典。
    """
    notify_fn(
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


def _emit_ab_judge_completed(
    *,
    notify_fn: NotifyFn,
    request_id: str,
    trace_id: str,
    payload: JsonDict,
) -> None:
    """
    触发 A/B 判别完成事件（通过 notify_fn 回调），将最终结果或错误信息上报。
    """
    notify_fn(
        {
            "event_type": "ab_judge_completed",
            "request_id": request_id,
            "trace_id": trace_id,
            "source": "api.server",
            "payload": payload,
        }
    )


def _ab_judge_error_code(message: str) -> str:
    """
    根据异常或错误消息的前缀，映射为统一的错误 code。

    我们通过 startswith 判断是因为上层可能抛出带有标识前缀的自定义异常信息。
    """
    if message.startswith("ab_judge_missing_api_key"):
        return "ab_judge_missing_api_key"
    if message.startswith("ab_judge_http_error"):
        return "ab_judge_http_error"
    if message.startswith("ab_judge_network_error"):
        return "ab_judge_network_error"
    if message.startswith("ab_judge_parse_failed"):
        return "ab_judge_parse_failed"
    return "ab_judge_failed"


def _build_ab_judge_success_response(
    *,
    judge: JsonDict,
    request_id: str,
    trace_id: str,
) -> JsonDict:
    """
    将 llm_adapter 返回的 judge 对象规范化为 API 返回结构。

    输入 judge 预期包含键：winner, confidence, reason, scores, elapsed_ms, model, api_url
    返回结构包含 ok、request_id、trace_id 以及 judge 的关键信息。
    """
    winner = str(judge.get("winner") or "tie")
    confidence = float(judge.get("confidence") or 0.0)
    reason = str(judge.get("reason") or "")
    # scores 可能缺失，提供 before/after 的默认值
    scores = judge.get("scores") or {"before": 0.0, "after": 0.0}
    elapsed_ms = float(judge.get("elapsed_ms") or 0.0)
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


def make_ab_judge_result(
    *,
    prompt: str,
    before_bytes: bytes,
    after_bytes: bytes,
    mime_type: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    notify_fn: NotifyFn,
    err_builder: ErrBuilderFn,
) -> JsonDict:
    """
    对一对音频（before/after）基于 prompt 发起 A/B 判别请求，并构建统一的返回值。

    参数:
    - prompt: 判别时的文本提示
    - before_bytes/after_bytes: 原始音频的二进制数据
    - mime_type: 音频 mime 类型（如 audio/wav）
    - llm_api_key: 用于覆盖 LLM 请求的 API key（如果有）
    - request_id/trace_id: 追踪标识
    - notify_fn: 事件通知回调，用于上报开始/完成事件
    - err_builder: 错误构造器函数，接收 code/message/request_id/trace_id 并返回 JsonDict

    返回值：
    - JsonDict：表示成功或失败的结果结构

    行为：
    - 先做输入校验（prompt 与音频数据不能为空）
    - 将音频编码为 base64 后调用 llm_adapter.llm_ab_judge_audio_pair
    - 捕获异常并通过 err_builder 返回统一的错误结构，同时上报完成事件
    """
    import base64

    # 基本请求校验：prompt 与两段音频不能为空
    if not str(prompt or "").strip() or not before_bytes or not after_bytes:
        return err_builder(
            code="ab_judge_invalid_request",
            message="ab_judge_invalid_request: prompt and audio files are required",
            request_id=request_id,
            trace_id=trace_id,
        )

    # 将音频二进制转换为 base64 编码，以便传输给外部 LLM 适配器
    before_b64 = base64.b64encode(before_bytes).decode("ascii")
    after_b64 = base64.b64encode(after_bytes).decode("ascii")

    # 上报判别开始事件
    _emit_ab_judge_started(
        notify_fn=notify_fn,
        request_id=request_id,
        trace_id=trace_id,
        mime_type=mime_type,
        prompt=prompt,
    )

    try:
        # 调用 llm_adapter 提供的 A/B 判别函数（可能会发起网络请求）
        judge = llm_adapter.llm_ab_judge_audio_pair(
            prompt=prompt,
            before_audio_base64=before_b64,
            after_audio_base64=after_b64,
            # 如果 mime_type 为空则默认用 audio/wav
            mime_type=str(mime_type or "audio/wav").strip() or "audio/wav",
            api_key_override=(str(llm_api_key or "").strip() or None),
        )
        out = _build_ab_judge_success_response(
            judge=judge,
            request_id=request_id,
            trace_id=trace_id,
        )
        # 上报判别完成的简要 payload
        _emit_ab_judge_completed(
            notify_fn=notify_fn,
            request_id=request_id,
            trace_id=trace_id,
            payload={
                "ok": True,
                "winner": out["winner"],
                "confidence": out["confidence"],
                "elapsed_ms": out["elapsed_ms"],
            },
        )
        return out
    except Exception as exc:
        # 出现异常时将错误信息格式化并上报，然后使用 err_builder 构建统一错误返回
        message = str(exc)
        code = _ab_judge_error_code(message)
        _emit_ab_judge_completed(
            notify_fn=notify_fn,
            request_id=request_id,
            trace_id=trace_id,
            payload={"ok": False, "error_code": code, "error": message},
        )
        return err_builder(code=code, message=message, request_id=request_id, trace_id=trace_id)
