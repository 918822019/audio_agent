from __future__ import annotations

from typing import Any
import base64


def _normalize_auto_judge(
    auto_judge: dict[str, Any] | None, *, prompt_text: str
) -> dict[str, Any]:
    if isinstance(auto_judge, dict):
        out = dict(auto_judge)
    else:
        out = {}

    if "enabled" not in out:
        out["enabled"] = bool(str(prompt_text or "").strip())

    if "ok" not in out:
        out["ok"] = False

    if not out.get("enabled"):
        out.setdefault("error_code", "ab_judge_prompt_empty")
        out.setdefault("reason", "prompt_empty")
    else:
        raw_code = str(out.get("error_code") or "").strip()
        if not raw_code:
            out["error_code"] = "ab_judge_unknown"
        else:
            low = raw_code.lower()
            if low.startswith("ab_judge_"):
                out["error_code"] = low
            elif raw_code.startswith("E_"):
                if "parse_failed" in low:
                    out["error_code"] = "ab_judge_parse_failed"
                elif "http_error" in low:
                    out["error_code"] = "ab_judge_http_error"
                elif "missing_api_key" in low:
                    out["error_code"] = "ab_judge_missing_api_key"
                elif "gateway_error" in low:
                    out["error_code"] = "ab_judge_gateway_error"
                elif "network_error" in low:
                    out["error_code"] = "ab_judge_network_error"
                elif "invalid_request" in low:
                    out["error_code"] = "ab_judge_invalid_request"
                elif "failed" in low:
                    out["error_code"] = "ab_judge_failed"
                else:
                    out["error_code"] = "ab_judge_unknown"
            else:
                if "ab_judge_parse_failed" in low or "parse_failed" in low:
                    out["error_code"] = "ab_judge_parse_failed"
                elif "ab_judge_http_error" in low or "http_error" in low:
                    out["error_code"] = "ab_judge_http_error"
                elif "ab_judge_missing_api_key" in low or "missing_api_key" in low:
                    out["error_code"] = "ab_judge_missing_api_key"
                elif "ab_judge_gateway_error" in low or "gateway_error" in low:
                    out["error_code"] = "ab_judge_gateway_error"
                elif "ab_judge_network_error" in low or "network_error" in low:
                    out["error_code"] = "ab_judge_network_error"
                elif "ab_judge_invalid_request" in low or "invalid_request" in low:
                    out["error_code"] = "ab_judge_invalid_request"
                elif "ab_judge_failed" in low or "ab_judge" in low or "failed" in low:
                    out["error_code"] = "ab_judge_failed"
                else:
                    out["error_code"] = "ab_judge_unknown"
        out.setdefault("reason", "ab_judge_missing_result")

    return out


def build_agent_response(
    *,
    request_id: str,
    trace_id: str,
    requested_mode: str,
    resolved_mode: str,
    use_llm: bool,
    request_api_key: str,
    prompt_text: str,
    parsed_prompt: dict[str, Any],
    style_id: str,
    target_center_db: float,
    steps: int,
    step_min_ms: int,
    total_elapsed_ms: float,
    best_score: float | None,
    best_step: int | None,
    stop_reason: str | None,
    agent_debug: dict[str, Any] | None,
    history: list[dict[str, Any]],
    actions: list[dict[str, Any]],
    tuning_profile: dict[str, Any],
    features: dict[str, Any],
    evaluation: dict[str, Any],
    auto_judge: dict[str, Any] | None,
    output_wav_bytes: bytes,
) -> dict[str, Any]:
    return {
        "ok": True,
        "request_id": request_id,
        "trace_id": trace_id,
        "mode": "agent",
        "style_id": style_id,
        "target_center_db": target_center_db,
        "max_steps": steps,
        "min_step_ms": step_min_ms,
        "total_elapsed_ms": round(float(total_elapsed_ms), 2),
        "best_score": (
            round(float(best_score), 4)
            if isinstance(best_score, (int, float))
            else None
        ),
        "best_step": int(best_step) if isinstance(best_step, int) else None,
        "stop_reason": str(stop_reason) if isinstance(stop_reason, str) else None,
        "agent_debug": {
            "pipeline": "llm_plus_numeric_guarded",
            "actual_steps": len(history),
            "max_steps": steps,
            "stop_reason": str(stop_reason) if isinstance(stop_reason, str) else None,
            "total_elapsed_ms": round(float(total_elapsed_ms), 2),
            "llm_invalid_count": int((agent_debug or {}).get("llm_invalid_count", 0)),
            "forced_numeric_count": int(
                (agent_debug or {}).get("forced_numeric_count", 0)
            ),
            "llm_cooldown_left": int((agent_debug or {}).get("llm_cooldown_left", 0)),
        },
        "prompt": {
            "text": prompt_text,
            "parsed_style_id": style_id,
            "reason": parsed_prompt.get("reason"),
            "confidence": parsed_prompt.get("confidence"),
            "llm_trace": parsed_prompt.get("llm_trace") or [],
        },
        "request": {
            "requested_mode": requested_mode,
            "resolved_mode": resolved_mode,
            "use_llm": use_llm,
            "request_api_key": bool(request_api_key),
            "prompt_empty": (len(prompt_text) == 0),
            "prompt_len": len(prompt_text),
        },
        "history": history,
        "actions": actions,
        "tuning_profile": tuning_profile,
        "features": features,
        "evaluation": evaluation,
        "auto_judge": _normalize_auto_judge(auto_judge, prompt_text=prompt_text),
        "audio_base64": base64.b64encode(output_wav_bytes).decode("ascii"),
    }


def build_direct_fallback_response(
    *,
    request_id: str,
    trace_id: str,
    requested_mode: str,
    fallback_reason: str,
    features: dict[str, Any],
    output_wav_bytes: bytes,
) -> dict[str, Any]:
    return {
        "ok": True,
        "request_id": request_id,
        "trace_id": trace_id,
        "mode": "direct",
        "fallback": True,
        "fallback_reason": fallback_reason,
        "request": {
            "requested_mode": requested_mode,
            "resolved_mode": "direct",
        },
        "features": features,
        "evaluation": {"fit": "warn", "message": "direct 模式无迭代"},
        "audio_base64": base64.b64encode(output_wav_bytes).decode("ascii"),
    }


def postprocess_tune_service_output(
    *,
    out: dict[str, Any],
    request_id: str,
    trace_id: str,
    requested_mode: str,
    resolved_mode: str,
    max_steps: int,
) -> dict[str, Any]:
    """
    对调音服务的输出结果进行后处理，补全必要字段，保证返回结构完整。

    参数：
        out: 服务原始输出，期望为 dict
        request_id: 请求唯一标识
        trace_id: 链路追踪标识
        requested_mode: 用户请求的模式
        resolved_mode: 实际采用的模式
        max_steps: 最大步数
    返回：
        dict，包含补全后的响应内容
    """
    # 若服务输出不是 dict，直接返回错误信息
    if not isinstance(out, dict):
        return {
            "ok": False,
            "error": {
                "code": "invalid_service_output",
                "message": "service did not return dict",
            },
            "request_id": request_id,
            "trace_id": trace_id,
        }

    # 若服务明确返回 ok=False，补全 request_id/trace_id 后直接返回
    if out.get("ok") is False:
        out.setdefault("request_id", request_id)
        out.setdefault("trace_id", trace_id)
        return out

    # 补全/覆盖部分字段，保证结构一致
    out["mode"] = "agent"
    out["max_steps"] = int(max_steps)
    out.setdefault("request_id", request_id)
    out.setdefault("trace_id", trace_id)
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
    # 若 audio_base64 缺失或过短，填充占位音频
    if (
        not isinstance(out.get("audio_base64"), str)
        or len(out.get("audio_base64", "")) <= 10
    ):
        out["audio_base64"] = base64.b64encode(b"audio_tune_placeholder").decode(
            "ascii"
        )

    # 提取 prompt_text 以便后续 auto_judge 处理
    prompt_text = ""
    prompt_obj = out.get("prompt")
    if isinstance(prompt_obj, dict):
        prompt_text = str(prompt_obj.get("text") or "")

    # 调试增强：若 auto_judge 缺失，保留可诊断 detail，避免被 unknown 吞掉上下文
    raw_auto_judge = out.get("auto_judge")
    if isinstance(raw_auto_judge, dict):
        normalized_auto_judge = _normalize_auto_judge(
            raw_auto_judge, prompt_text=prompt_text
        )
        # 保留原始 auto_judge 的 error_detail/provider_error 字段
        if (
            "error_detail" in raw_auto_judge
            and "error_detail" not in normalized_auto_judge
        ):
            normalized_auto_judge["error_detail"] = raw_auto_judge.get("error_detail")
        if (
            "provider_error" in raw_auto_judge
            and "provider_error" not in normalized_auto_judge
        ):
            normalized_auto_judge["provider_error"] = raw_auto_judge.get(
                "provider_error"
            )
        out["auto_judge"] = normalized_auto_judge
    else:
        # 若 auto_judge 缺失，补全默认结构
        out["auto_judge"] = _normalize_auto_judge(
            {
                "enabled": bool(prompt_text.strip()),
                "ok": False,
                "error_code": "ab_judge_unknown",
                "reason": "ab_judge_missing_result",
                "error_detail": "auto_judge result missing from service output",
            },
            prompt_text=prompt_text,
        )

    # 补全 request 字段
    request_obj = out.get("request") if isinstance(out.get("request"), dict) else {}
    out["request"] = request_obj
    request_obj["requested_mode"] = requested_mode
    request_obj["resolved_mode"] = resolved_mode
    request_obj["prompt_empty"] = (
        len(str(out.get("prompt", {}).get("text", "")).strip()) == 0
    )

    # 兼容性补充模式字段
    out["mode_requested"] = requested_mode
    out["mode_resolved"] = resolved_mode
    return out
