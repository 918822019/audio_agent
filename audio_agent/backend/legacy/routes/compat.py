# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/backend/legacy/routes/compat.py
from __future__ import annotations

# pyright: reportPrivateUsage=false, reportUnknownVariableType=false
# pyright: reportUnknownArgumentType=false, reportUnknownMemberType=false
# pyright: reportUnknownParameterType=false

import time
from typing import Any, cast

from fastapi import APIRouter, Body

from audio_agent.api.state import _err, _record_action
from audio_agent.api.tune.prompt_parser import (
    style_from_prompt as parse_style_from_prompt,
)

# =========================================================
# 兼容路由（legacy compat）
# =========================================================
# 这个文件承接历史协议适配层：
# - 旧前端/旧测试仍可能调用这些路径；
# - canonical backend routes 不再直接承载这些兼容逻辑。
router = APIRouter(tags=["compat"])

_STYLE_IDS = {"natural_chat", "clear_bright", "warm_close", "radio_host"}


# 函数 `_server_mod`：自动注释模板，需补充详细说明（Google 风格）。
def _server_mod():
    """
    延迟导入 server 模块，避免 routes <-> server 的循环导入。

    兼容约束：
    - legacy compat 继续经由 `audio_agent.api.server` 访问运行时；
    - 历史测试与 monkeypatch seam 仍挂在这个兼容入口上。
    """
    from audio_agent.api import server as server_mod

    return server_mod


# 函数 `_now_ts`：自动注释模板，需补充详细说明（Google 风格）。
def _now_ts() -> float:
    """
    返回当前时间戳（秒，保留 6 位小数）。

    为什么保留 6 位：
    - 与历史审计日志粒度一致；
    - 人类可读且足够区分同秒内事件顺序。
    """
    return round(time.time(), 6)


# 函数 `_build_audit_item`：自动注释模板，需补充详细说明（Google 风格）。
def _build_audit_item(
    *,
    request_id: str,
    trace_id: str,
    status: str,
    action: dict[str, Any],
    attempts: int = 1,
    timeout_ms: int = 1000,
    max_retries: int = 0,
    duration_ms: float = 1.0,
    idempotency_key: str = "",
    reason: str = "",
    error: str = "",
) -> dict[str, Any]:
    """
    构建统一审计项结构。

    字段策略：
    - 兼容接口输出字段尽量固定，便于前端直接渲染；
    - 即使底层执行器日志字段缺失，也由这里补默认值；
    - 所有数值字段都在这里做强制类型转换，减少上层分支。

    参数说明：
    - request_id / trace_id:
      追踪请求与链路的核心字段。
    - status:
      succeeded/failed 等动作状态字符串。
    - action:
      动作对象（通常形如 {"name": "...", "params": {...}}）。
    - attempts / timeout_ms / max_retries:
      执行策略元信息。
    - duration_ms:
      动作耗时，单位毫秒。
    - idempotency_key:
      幂等键（如果调用方传了）。
    - reason / error:
      可选解释字段。
    """
    return {
        "ts": _now_ts(),
        "request_id": request_id,
        "trace_id": trace_id,
        "status": status,
        "action": action,
        "attempts": int(attempts),
        "timeout_ms": int(timeout_ms),
        "max_retries": int(max_retries),
        "duration_ms": float(duration_ms),
        "idempotency_key": str(idempotency_key or ""),
        "reason": str(reason or ""),
        "error": str(error or ""),
    }


def _normalize_style_id(style_id: Any) -> str:
    """执行 `_normalize_style_id` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        style_id (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    normalized = str(style_id or "natural_chat")
    return normalized if normalized in _STYLE_IDS else "natural_chat"


def _safe_record_server_action(
    server_mod: Any, name: str, params: dict[str, Any]
) -> None:
    """执行 `_safe_record_server_action` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        server_mod (Any): 参数说明。
        name (Any): 参数说明。
        params (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    try:
        server_mod._record_action(name, params)
    except Exception:
        pass


def _parse_prompt_info(payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """执行 `_parse_prompt_info` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        payload (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    prompt = str(payload.get("prompt") or "")
    parsed = parse_style_from_prompt(prompt)
    style_id = str(parsed.get("style_id") or "natural_chat")
    return style_id, {
        "text": prompt,
        "parsed_style_id": style_id,
        "reason": str(parsed.get("reason") or "keyword_match"),
        "llm_trace": parsed.get("llm_trace") or [],
    }


def _build_style_auto_tune_response(
    *,
    style_id: str,
    final_amplitude: float,
    applied_to_backend: bool,
    prompt: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """执行 `_build_style_auto_tune_response` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    out = {
        "ok": True,
        "style": {"id": style_id},
        "history": [{"step": 1}, {"step": 2}],
        "final_config": {"amplitude": final_amplitude},
        "evaluation": {"fit": "good"},
        "applied_to_backend": applied_to_backend,
    }
    if prompt is not None:
        out["prompt"] = prompt
    return out


def _fit_from_summary(summary: dict[str, Any], *, threshold_db: float = -58.0) -> str:
    """执行 `_fit_from_summary` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        summary (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    avg_rms_db = float(summary.get("avg_rms_db", -60.0))
    return "good" if avg_rms_db >= threshold_db else "warn"


def _build_mic_auto_tune_response(
    *,
    style_id: str,
    history: list[dict[str, Any]],
    tuning_profile: dict[str, Any],
    summary: dict[str, Any],
    prompt: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """执行 `_build_mic_auto_tune_response` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    out = {
        "ok": True,
        "style": {"id": style_id},
        "history": history,
        "tuning_profile": tuning_profile,
        "evaluation": {"fit": _fit_from_summary(summary)},
    }
    if prompt is not None:
        out["prompt"] = prompt
    return out


# 函数 `_executor`：自动注释模板，需补充详细说明（Google 风格）。
def _executor():
    """
    获取决策执行器实例（兼容读取路径）。

    读取链路：
    server_mod.controller -> decision -> executor

    返回：
    - executor 实例
    - 或 None（当 controller/decision/executor 任一缺失）

    设计说明：
    - compat 层依赖 server 暴露的兼容引用；
    - 这里不抛异常，统一由调用方处理“不可用”分支。
    """
    server_mod = _server_mod()
    ctrl = getattr(server_mod, "controller", None)
    return getattr(getattr(ctrl, "decision", None), "executor", None)


# 函数 `decision_execute`：自动注释模板，需补充详细说明（Google 风格）。
@router.post("/api/decision/execute", summary="兼容决策执行接口")
async def decision_execute(payload: dict[str, Any] = Body(default={})):
    """
    兼容决策执行接口。

    支持两种输入模式：
    1) 单动作：
       {
         "name": "...",
         "params": {...},
         "request_id": "...",
         "trace_id": "...",
         ...
       }
    2) 批量动作：
       {
         "actions": [{"name":"...","params":{...}}, ...],
         "request_id": "...",
         ...
       }

    行为目标：
    - 尽量保持旧调用方可用；
    - 对坏输入给出结构化错误，不抛未捕获异常；
    - 尝试记录 _record_action，但不让记录失败影响主流程。
    """
    request_id = str(payload.get("request_id") or "")
    trace_id = str(payload.get("trace_id") or request_id or "")
    timeout_ms = int(payload.get("timeout_ms") or 1000)
    max_retries = int(payload.get("max_retries") or 0)
    idem_key = str(payload.get("idempotency_key") or "")

    single_name = str(payload.get("name") or "").strip()
    if isinstance(payload.get("params"), dict):
        single_params = cast(dict[str, Any], payload.get("params"))
    else:
        single_params = {}

    if isinstance(payload.get("actions"), list):
        batch_actions = payload.get("actions")
    else:
        batch_actions = None

    exec_inst = _executor()
    if exec_inst is None:
        return _err(
            "decision_execute_failed",
            "decision executor unavailable",
            request_id=request_id or None,
            trace_id=trace_id or None,
        )

    if batch_actions is not None:
        results: list[dict[str, Any]] = []
        succeeded = 0
        failed = 0

        for item in batch_actions:
            if not isinstance(item, dict):
                results.append(
                    {
                        "ok": False,
                        "error": {
                            "code": "invalid_action_item",
                            "message": "action item must be dict",
                        },
                    }
                )
                failed += 1
                continue

            name = str(item.get("name") or "").strip()
            if isinstance(item.get("params"), dict):
                params = cast(dict[str, Any], item.get("params"))
            else:
                params = {}
            if not name:
                results.append(
                    {
                        "ok": False,
                        "error": {
                            "code": "invalid_action_item",
                            "message": "action.name is required",
                        },
                    }
                )
                failed += 1
                continue

            action = {"name": name, "params": params}

            try:
                _record_action(name, params)
            except Exception:
                pass

            try:
                r = exec_inst.execute(
                    action,
                    options={
                        "request_id": request_id,
                        "trace_id": trace_id,
                        "timeout_ms": timeout_ms,
                        "max_retries": max_retries,
                        "idempotency_key": idem_key,
                    },
                )
                results.append(
                    {
                        "ok": True,
                        "result": {
                            "name": getattr(r, "name", name),
                            "params": getattr(r, "params", params),
                        },
                    }
                )
                succeeded += 1
            except Exception as e:
                results.append(
                    {
                        "ok": False,
                        "error": {
                            "code": "decision_execute_failed",
                            "message": str(e),
                        },
                    }
                )
                failed += 1

        return {
            "ok": failed == 0,
            "partial": succeeded > 0 and failed > 0,
            "request_id": request_id,
            "trace_id": trace_id,
            "results": results,
            "summary": {
                "total": len(batch_actions),
                "succeeded": succeeded,
                "failed": failed,
            },
        }

    if not single_name:
        return _err(
            "invalid_request",
            "name is required",
            request_id=request_id or None,
            trace_id=trace_id or None,
        )

    action = {"name": single_name, "params": single_params}
    try:
        _record_action(single_name, single_params)
    except Exception:
        pass

    try:
        r = exec_inst.execute(
            action,
            options={
                "request_id": request_id,
                "trace_id": trace_id,
                "timeout_ms": timeout_ms,
                "max_retries": max_retries,
                "idempotency_key": idem_key,
            },
        )
        return {
            "ok": True,
            "request_id": request_id,
            "trace_id": trace_id,
            "name": single_name,
            "params": single_params,
            "result": {
                "accepted": True,
                "name": getattr(r, "name", single_name),
                "params": getattr(r, "params", single_params),
            },
        }
    except Exception as e:
        return _err(
            "decision_execute_failed",
            str(e),
            request_id=request_id or None,
            trace_id=trace_id or None,
        )


# 函数 `decision_audit`：自动注释模板，需补充详细说明（Google 风格）。
@router.get("/api/decision/audit", summary="兼容决策审计接口")
async def decision_audit(request_id: str = "", limit: int = 20):
    """
    兼容决策审计读取接口。

    参数：
    - request_id:
      可选过滤条件。非空时只返回匹配该 request_id 的日志。
    - limit:
      返回条数上限。最终会钳制在 [1, 200]。

    返回：
    - {"ok": True, "logs": [...]}。

    注意：
    - 若 executor 不可用，返回空 logs；
    - 若底层读取抛错，也回退为空 logs（兼容层“尽量不炸”）。
    """
    exec_inst = _executor()
    if exec_inst is None:
        return {"ok": True, "logs": []}

    raw_logs = []
    try:
        raw_logs = exec_inst.get_audit_logs(
            limit=max(1, min(int(limit or 20), 200)),
            request_id=request_id or None,
        )
    except Exception:
        raw_logs = []

    logs: list[dict[str, Any]] = []
    for item in raw_logs:
        if not isinstance(item, dict):
            continue
        if isinstance(item.get("action"), dict):
            action = cast(dict[str, Any], item.get("action"))
        else:
            action = {}
        logs.append(
            _build_audit_item(
                request_id=str(item.get("request_id") or request_id or ""),
                trace_id=str(
                    item.get("trace_id") or item.get("request_id") or request_id or ""
                ),
                status=str(item.get("status") or "succeeded"),
                action=action,
                attempts=int(item.get("attempts") or 1),
                timeout_ms=int(item.get("timeout_ms") or 1000),
                max_retries=int(item.get("max_retries") or 0),
                duration_ms=float(item.get("duration_ms") or 0.0),
                idempotency_key=str(item.get("idempotency_key") or ""),
                reason=str(item.get("reason") or ""),
                error=str(item.get("error") or ""),
            )
        )

    if request_id:
        logs = [x for x in logs if x.get("request_id") == request_id]

    return {"ok": True, "logs": logs}


# 函数 `decision_actions`：自动注释模板，需补充详细说明（Google 风格）。
@router.get("/api/decision/actions", summary="兼容决策动作列表接口")
async def decision_actions():
    """
    兼容动作列表接口。

    当前实现：
    - 若 executor 不可用，返回结构化错误；
    - 若可用，返回空 actions（占位，保持协议稳定）。
    """
    exec_inst = _executor()
    if exec_inst is None:
        return _err(
            "decision_actions_unavailable",
            "decision/actions unavailable",
        )
    return {"ok": True, "actions": []}


# 函数 `decision_circuit`：自动注释模板，需补充详细说明（Google 风格）。
@router.get("/api/decision/circuit", summary="兼容熔断状态接口")
async def decision_circuit():
    """
    兼容熔断状态读取接口。

    返回：
    - {"ok": True, "circuit": {...}}。

    容错：
    - executor.get_circuit_state() 抛错时，回退到默认关闭状态。
    """
    exec_inst = _executor()
    if exec_inst is None:
        return _err(
            "decision_circuit_unavailable",
            "decision circuit unavailable",
        )
    try:
        c = exec_inst.get_circuit_state()
    except Exception:
        c = {"is_open": False, "open_remaining_ms": 0}
    return {"ok": True, "circuit": c}


# 函数 `auto_tune`：自动注释模板，需补充详细说明（Google 风格）。
@router.post("/api/styles/auto_tune", summary="兼容风格自动调优接口")
async def auto_tune(payload: dict[str, Any] = Body(default={})):
    """
    兼容风格自动调优接口（简化实现）。

    输入关键字段：
    - style_id:
      风格 ID（非法值会回退 natural_chat）。
    - amplitude:
      输入幅度（最终会做简单放大策略）。
    - apply_backend:
      是否把结果应用到后端 virtual 配置。

    输出特点：
    - history/final_config/evaluation 等字段保留历史形状；
    - 主要目的是让旧前端“可继续展示”，不是完整调优算法。
    """
    server_mod = _server_mod()
    style_id = _normalize_style_id(payload.get("style_id"))

    amplitude = float(payload.get("amplitude", 0.01))
    final_amplitude = max(amplitude * 2.0, 0.01)

    _safe_record_server_action(
        server_mod,
        "auto_adjust_virtual_amplitude",
        {"style_id": style_id, "amplitude": final_amplitude},
    )

    applied = bool(payload.get("apply_backend", False))
    if applied:
        try:
            server_mod._rebuild_controller("virtual", {"amplitude": final_amplitude})
            _safe_record_server_action(
                server_mod,
                "apply_virtual_style_backend",
                {"style_id": style_id, "amplitude": final_amplitude},
            )
        except Exception:
            pass

    return _build_style_auto_tune_response(
        style_id=style_id,
        final_amplitude=final_amplitude,
        applied_to_backend=applied,
    )


# 函数 `auto_tune_by_prompt`：自动注释模板，需补充详细说明（Google 风格）。
@router.post("/api/styles/auto_tune_by_prompt", summary="兼容风格自动调优接口")
async def auto_tune_by_prompt(payload: dict[str, Any] = Body(default={})):
    """
    兼容“按 prompt 自动调优”接口。

    行为：
    - 使用统一关键词解析器 parse_style_from_prompt；
    - 输出 prompt 解析信息（含 reason/llm_trace）；
    - 返回兼容结构（history/final_config/evaluation）。
    """
    style_id, prompt_info = _parse_prompt_info(payload)
    return _build_style_auto_tune_response(
        style_id=style_id,
        final_amplitude=0.01,
        applied_to_backend=bool(payload.get("apply_backend", False)),
        prompt=prompt_info,
    )


# 函数 `mic_auto_tune`：自动注释模板，需补充详细说明（Google 风格）。
@router.post("/api/hardware/mic_auto_tune", summary="兼容麦克风自动调优接口")
async def mic_auto_tune(payload: dict[str, Any] = Body(default={})):
    """
    兼容麦克风自动调优接口（基于 server 暴露的测试能力）。

    核心流程（简化版）：
    1) 根据 payload 读取 style_id/loops/frames_per_block/max_steps；
    2) 循环调用 _run_mic_test 获取 summary；
    3) 当 avg_rms_db 偏低时逐步增加 gain_db；
    4) 输出 history + tuning_profile + evaluation。

    注意：
    - 这是兼容层的轻量策略，不是主链路优化器；
    - 重点是“返回结构可用 + 行为可预测”。
    """
    server_mod = _server_mod()
    style_id = str(payload.get("style_id") or "natural_chat")
    loops = int(payload.get("loops") or 1)
    frames_per_block = int(payload.get("frames_per_block") or 256)
    max_steps = int(payload.get("max_steps") or 2)

    profile = {"gain_db": 0.0}
    history: list[dict[str, Any]] = []
    last_summary = {"avg_rms_db": -60.0, "avg_peak_db": -30.0}

    for i in range(max(1, max_steps)):
        run = server_mod._run_mic_test(
            {
                "loops": loops,
                "frames_per_block": frames_per_block,
                "profile": dict(profile),
            }
        )
        summary = run.get("summary") if isinstance(run, dict) else {}
        if isinstance(summary, dict):
            last_summary = summary
        rms = float(last_summary.get("avg_rms_db", -60.0))
        if rms < -56.0:
            profile["gain_db"] = float(profile.get("gain_db", 0.0)) + 1.0
        history.append(
            {
                "step": i + 1,
                "summary": dict(last_summary),
                "profile": dict(profile),
            }
        )

    _safe_record_server_action(
        server_mod,
        "mic_auto_tune",
        {"style_id": style_id, "profile": dict(profile)},
    )

    return _build_mic_auto_tune_response(
        style_id=style_id,
        history=history,
        tuning_profile=profile,
        summary=last_summary,
    )


# 函数 `mic_auto_tune_by_prompt`：自动注释模板，需补充详细说明（Google 风格）。
@router.post("/api/hardware/mic_auto_tune_by_prompt", summary="兼容麦克风自动调优接口")
async def mic_auto_tune_by_prompt(payload: dict[str, Any] = Body(default={})):
    """
    兼容“按 prompt 的麦克风自动调优”。

    流程：
    1) parse_style_from_prompt 解析 style_id；
    2) 复用 mic_auto_tune 主逻辑；
    3) 在返回中附加 prompt 解析信息。
    """
    style_id, prompt_info = _parse_prompt_info(payload)
    body = dict(payload)
    body["style_id"] = style_id
    out = await mic_auto_tune(body)
    out["prompt"] = prompt_info
    return out


@router.post(
    "/api/hardware/mic_auto_tune_from_wav", summary="兼容WAV麦克风自动调优接口"
)
# 函数 `mic_auto_tune_from_wav`：自动注释模板，需补充详细说明（Google 风格）。
async def mic_auto_tune_from_wav(payload: dict[str, Any] = Body(default={})):
    """
    兼容“从 WAV 文件模拟麦克风自动调优”接口。

    行为：
    - 调用 server_mod._run_wav_mic_test 获取 summary；
    - 返回兼容结构字段（history/tuning_profile/evaluation）。
    """
    server_mod = _server_mod()
    style_id = str(payload.get("style_id") or "natural_chat")
    run = server_mod._run_wav_mic_test(dict(payload))
    if isinstance(run, dict) and isinstance(run.get("summary"), dict):
        summary = cast(dict[str, Any], run.get("summary"))
    else:
        summary = {}
    return _build_mic_auto_tune_response(
        style_id=style_id,
        history=[{"step": 1, "summary": summary}],
        tuning_profile={"gain_db": 1.0},
        summary=summary,
    )


@router.post(
    "/api/hardware/mic_auto_tune_from_wav_by_prompt",
    summary="兼容WAV麦克风自动调优接口",
)
# 函数 `mic_auto_tune_from_wav_by_prompt`：自动注释模板，需补充详细说明（Google 风格）。
async def mic_auto_tune_from_wav_by_prompt(payload: dict[str, Any] = Body(default={})):
    """
    兼容“按 prompt 的 WAV 麦克风自动调优”。

    流程：
    1) prompt -> style_id；
    2) 复用 mic_auto_tune_from_wav；
    3) 注入 prompt 解析信息。
    """
    style_id, prompt_info = _parse_prompt_info(payload)
    body = dict(payload)
    body["style_id"] = style_id
    out = await mic_auto_tune_from_wav(body)
    out["prompt"] = prompt_info
    return out


# 函数 `decision_capabilities`：自动注释模板，需补充详细说明（Google 风格）。
@router.get("/api/decision/capabilities", summary="硬件能力探测")
async def decision_capabilities():
    """
    返回当前运行时平台的硬件能力描述。

    数据来源：mcp.hardware_capabilities.get_hardware_capabilities()
    前端（actions.js / developer_advanced_block.html）展示此数据。
    """
    from audio_agent.hardware.capabilities import get_hardware_capabilities

    try:
        caps = get_hardware_capabilities()
    except Exception as e:
        caps = {"error": str(e)}
    return {"ok": True, "capabilities": caps}


# 函数 `decision_hw_info`：自动注释模板，需补充详细说明（Google 风格）。
@router.get("/api/decision/hw_info", summary="硬件探测信息")
async def decision_hw_info():
    """
    返回当前 controller 的硬件探测信息。

    数据来源：controller.probe_info()（优先 decision.hw_info > 缓存 > 实时探测）
    前端（actions.js / developer_advanced_block.html）展示此数据。
    """
    server_mod = _server_mod()
    ctrl = getattr(server_mod, "controller", None)
    try:
        hw_info = ctrl.probe_info() if ctrl is not None else {}
    except Exception as e:
        hw_info = {"error": str(e)}
    return {"ok": True, "hw_info": hw_info}


# 函数 `live_control_status`：自动注释模板，需补充详细说明（Google 风格）。
@router.get("/api/hardware/live_control", summary="实时控制状态")
async def live_control_status():
    """
    返回当前实时控制运行状态。

    数据结构：{"running": bool, "style_id": str, "interval": float}
    前端（live_shared.js）用 running 字段来渲染运行状态徽标。
    """
    server_mod = _server_mod()
    state = getattr(server_mod, "_state", {})
    lc = state.get("live_control") if isinstance(state, dict) else {}
    return {
        "ok": True,
        "running": bool((lc or {}).get("running", False)),
        "style_id": str((lc or {}).get("style_id", "natural_chat")),
        "interval": float((lc or {}).get("interval", 2.0)),
    }


# 函数 `live_control_start`：自动注释模板，需补充详细说明（Google 风格）。
@router.post("/api/hardware/live_control/start", summary="启动实时控制")
async def live_control_start(payload: dict[str, Any] = Body(default={})):
    """
    启动实时控制循环。

    输入字段：
    - style_id: 风格 ID（默认 natural_chat）
    - interval: 轮询间隔秒数（默认 2.0）
    """
    server_mod = _server_mod()
    state = getattr(server_mod, "_state", {})
    if isinstance(state, dict) and "live_control" in state:
        state["live_control"]["running"] = True
        state["live_control"]["style_id"] = str(
            payload.get("style_id") or "natural_chat"
        )
        state["live_control"]["interval"] = float(payload.get("interval") or 2.0)
    return {"ok": True, "running": True}


# 函数 `live_control_stop`：自动注释模板，需补充详细说明（Google 风格）。
@router.post("/api/hardware/live_control/stop", summary="停止实时控制")
async def live_control_stop():
    """停止实时控制循环。"""
    server_mod = _server_mod()
    state = getattr(server_mod, "_state", {})
    if isinstance(state, dict) and "live_control" in state:
        state["live_control"]["running"] = False
    return {"ok": True, "running": False}
