# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/services/error_utils.py
from __future__ import annotations

from typing import Any


JsonDict = dict[str, Any]


ERROR_CODE_MAP: dict[str, str] = {
    "unknown_error": "E_UNKNOWN_ERROR",
    "audio_tune_failed": "E_AUDIO_TUNE_FAILED",
    "invalid_service_output": "E_INVALID_SERVICE_OUTPUT",
    "upload_read_failed": "E_UPLOAD_READ_FAILED",
    "empty_upload": "E_EMPTY_UPLOAD",
    "audio_decode_failed": "E_AUDIO_DECODE_FAILED",
    "orchestrator_failed": "E_ORCHESTRATOR_FAILED",
    "ab_judge_invalid_request": "E_AB_JUDGE_INVALID_REQUEST",
    "ab_judge_missing_api_key": "E_AB_JUDGE_MISSING_API_KEY",
    "ab_judge_gateway_error": "E_AB_JUDGE_GATEWAY_ERROR",
    "ab_judge_http_error": "E_AB_JUDGE_HTTP_ERROR",
    "ab_judge_network_error": "E_AB_JUDGE_NETWORK_ERROR",
    "ab_judge_parse_failed": "E_AB_JUDGE_PARSE_FAILED",
    "ab_judge_failed": "E_AB_JUDGE_FAILED",
    "llm_missing_api_key": "E_LLM_MISSING_API_KEY",
    "llm_http_error": "E_LLM_HTTP_ERROR",
    "llm_parse_failed": "E_LLM_PARSE_FAILED",
    "llm_invalid_tool_name": "E_LLM_INVALID_TOOL_NAME",
    "llm_invalid_tool_args": "E_LLM_INVALID_TOOL_ARGS",
    "llm_exception": "E_LLM_EXCEPTION",
}


def normalize_error_code(code: str | None) -> str:
    """执行 `normalize_error_code` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        code (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    raw = str(code or "").strip()
    if not raw:
        return ERROR_CODE_MAP["unknown_error"]
    if raw.startswith("E_"):
        return raw
    if raw in ERROR_CODE_MAP:
        return ERROR_CODE_MAP[raw]
    return raw.upper().replace("-", "_")


def build_error(*, code: str, message: str, request_id: str, trace_id: str) -> JsonDict:
    """构建error。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return {
        "ok": False,
        "error": {
            "code": str(code or "unknown_error"),
            "message": str(message or ""),
        },
        "request_id": str(request_id),
        "trace_id": str(trace_id),
    }
