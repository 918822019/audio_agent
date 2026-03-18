import time
from typing import Any

import numpy as np

from audio_agent.analysis.dynamics import peak_db, rms_db
from audio_agent.analysis.metrics import band_levels_db
from audio_agent.api.services import tuning_llm
from audio_agent.api.tune.response_builder import postprocess_tune_service_output
from audio_agent.api import events as api_events


def _emit_trace(
    request_id: str, trace_id: str, span: str, stage: str, status: str, **fields: Any
) -> None:
    """
    发送统一 trace 事件（service 层）。

    参数说明（细化到变量）：
    - request_id:
      请求唯一标识。用于把同一请求在不同模块中的日志串起来。
    - trace_id:
      链路标识。用于跨 span 的追踪聚合。
    - span:
      当前追踪节点名，例如：
      - tuning_service.run_audio_tune
      - tuning_service.make_ab_judge_result
    - stage:
      当前阶段，常用值：
      - start: 节点开始
      - end:   节点结束
      - 也可扩展 summary 等阶段
    - status:
      节点状态，常用 ok / error。
    - **fields:
      其余附加字段，会拆分成：
      - io: 输入输出摘要（若传入）
      - payload fields: 其他结构化字段（如 error、elapsed_ms）

    设计说明：
    - 该函数是 service 层最底层 trace 发送器；
    - 上层函数通过 _trace_start/_trace_end_ok/_trace_end_error 复用。
    """
    # 复制一份字段，避免修改外部传入的可变映射。
    payload_fields = dict(fields)

    # io 字段作为输入/输出摘要单独存放，便于前端或追踪系统直观展示。
    # 如果调用方未传 io，则使用空字典；同时校验类型，保证后续调用不会抛出异常。
    io_payload = payload_fields.pop("io", {})
    if not isinstance(io_payload, dict):
        io_payload = {}

    # 构造 trace 事件并通知上层事件系统。api_events.build_trace_event
    # 会把这些字段标准化为统一的 trace 结构（包括 source/span/stage/status 等）。
    api_events.notify(
        api_events.build_trace_event(
            request_id=request_id,
            trace_id=trace_id,
            source="api.tuning_service",
            span=span,
            stage=stage,
            status=status,
            fields=payload_fields,
            io=io_payload,
        )
    )


def _trace_start(
    *,
    request_id: str,
    trace_id: str,
    span: str,
    io_in: dict[str, Any],
    **fields: Any,
) -> float:
    """
    发送 start trace，并返回开始计时点。

    返回值：
    - started (float):
      使用 perf_counter 的起始时间戳，后续用于计算 elapsed_ms。

    参数说明：
    - io_in:
      输入摘要，最终会落到 trace.io.in，便于排查参数问题。
    - **fields:
      额外结构化字段，如 mode/mime_type 等。
    """
    # 使用 perf_counter 提供高精度的相对时间戳，用于测量耗时（而非系统时间）。
    started = time.perf_counter()

    # 发送开始事件：trace 的 io.in 部分记录输入摘要，其他字段可由调用者传入。
    _emit_trace(
        request_id,
        trace_id,
        span,
        "start",
        "ok",
        io={"in": io_in},
        **fields,
    )
    return started


def _trace_end_ok(
    *,
    request_id: str,
    trace_id: str,
    span: str,
    started: float,
    io_out: dict[str, Any],
    **fields: Any,
) -> None:
    """
    发送成功结束 trace。

    参数说明：
    - started:
      与 _trace_start 返回值配对，计算耗时。
    - io_out:
      输出摘要，最终写入 trace.io.out。
    - **fields:
      可附加额外结构化字段。
    """
    # 计算耗时并发送结束事件。将输出摘要写入 trace.io.out，其他结构化字段
    # （例如 elapsed_ms、error）写入 fields 便于后续聚合和告警。
    _emit_trace(
        request_id,
        trace_id,
        span,
        "end",
        "ok",
        elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
        io={"out": io_out},
        **fields,
    )


def _trace_end_error(
    *,
    request_id: str,
    trace_id: str,
    span: str,
    started: float,
    error: Exception,
) -> None:
    """
    发送失败结束 trace。

    参数说明：
    - error:
      捕获到的异常对象，将被转成字符串写入 fields.error。
    """
    # 发生异常时将异常字符串化存入 fields.error，仍然上报耗时，方便定位慢失败场景。
    _emit_trace(
        request_id,
        trace_id,
        span,
        "end",
        "error",
        error=str(error),
        elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
    )


def _build_tune_service_io(
    *,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    upload_file: Any,
) -> dict[str, Any]:
    """
    构建 run_audio_tune 的输入摘要（用于 trace.io.in）。

    字段说明：
    - mode/max_steps/min_step_ms:
      调优流程核心控制参数。
    - prompt_len:
      prompt 长度（不直接放全文，避免日志过大与隐私风险）。
    - use_llm:
      原始字符串开关（便于复盘客户端实际传参）。
    - llm_api_key_present:
      仅记录 key 是否存在，不记录 key 内容。
    - filename:
      上传文件名（用于快速定位请求来源）。
    """
    # 这里只记录输入摘要（长度、开关、是否提供 key、文件名），避免把敏感或过大的内容写入 trace。
    return {
        "mode": mode,
        "max_steps": max_steps,
        "min_step_ms": min_step_ms,
        # 只记录 prompt 长度，避免将全文写入日志导致隐私或日志膨胀问题。
        "prompt_len": len(str(prompt or "")),
        "use_llm": use_llm,
        # 仅记录 API key 是否存在，不记录具体值。
        "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        # 上传对象可能是 werkzeug/FileStorage 或类似对象，尝试读取 filename 属性用于排查。
        "filename": getattr(upload_file, "filename", "<unknown>"),
    }


def safe_json_float(value: Any):
    """
    将输入转换为可 JSON 安全输出的 float。

    规则：
    - 成功转换且 finite（非 NaN/Inf）：返回 float
    - 否则返回 None

    作用：
    - 防止 NaN/Inf 在 JSON 序列化或前端展示时引发异常。
    """
    # 将任意数值转为 Python float，若为 NaN/Inf 则返回 None，以免 JSON 序列化或前端出现问题。
    val = float(value)
    return val if np.isfinite(val) else None


def clamp_int(value: Any, default: int, min_v: int, max_v: int) -> int:
    """
    将任意输入解析为 int，并钳制到 [min_v, max_v]。

    参数说明：
    - value:
      原始输入，可能来自外部请求（类型不可信）。
    - default:
      解析失败时的默认值。
    - min_v/max_v:
      安全范围边界。
    """
    # 尝试把外部不可信输入转为整数，出错时使用默认值；最后钳制到安全范围内。
    try:
        parsed = int(value)
    except Exception:
        parsed = default
    return max(min_v, min(max_v, parsed))


def extract_stream_params(payload: dict) -> dict:
    """
    从 payload 中提取并规范化流参数。

    输出字段：
    - samplerate:
      采样率，范围 [8000, 192000]
    - channels:
      通道数，范围 [1, 2]
    - frames_per_block:
      每次读取帧数，范围 [256, 96000]
    - loops:
      循环次数，范围 [1, 20]
    """
    # 规范化流参数，并应用安全边界，防止用户传入极端值导致内存/CPU 问题。
    return {
        "samplerate": clamp_int(payload.get("samplerate", 48000), 48000, 8000, 192000),
        "channels": clamp_int(payload.get("channels", 1), 1, 1, 2),
        # frames_per_block 决定单次读取大小，过大可能占用大量内存，过小又影响统计稳定性。
        "frames_per_block": clamp_int(
            payload.get("frames_per_block", 4800), 4800, 256, 96000
        ),
        "loops": clamp_int(payload.get("loops", 5), 5, 1, 20),
    }


def collect_stream_metrics(stream, frames_per_block: int, loops: int, samplerate: int):
    """
    从输入流中循环采样并计算基础指标。

    参数说明：
    - stream:
      可读音频流对象，需支持 .read(frames_per_block)。
    - frames_per_block:
      每次读取的帧数。
    - loops:
      采样次数。
    - samplerate:
      用于频段分析函数 band_levels_db。

    返回：
    - iterations:
      每次采样的指标列表，每项包含：
      {rms_db, peak_db, bands_db}
    - rms_values:
      所有循环的 rms_db 列表（用于聚合统计）
    - peak_values:
      所有循环的 peak_db 列表（用于聚合统计）

    兼容细节：
    - stream.read 可能返回 (data, overflow_flag) 或直接 data；
      本函数统一取 data 部分。
    """
    iterations = []
    rms_values = []
    peak_values = []

    for _ in range(loops):
        # stream.read 可能返回原始数组，也可能返回 (data, overflow_flag) 这类元组，兼容两种情况。
        chunk = stream.read(frames_per_block)
        data = chunk[0] if isinstance(chunk, tuple) else chunk

        # 保证转为一维的 float64 numpy 数组，方便后续分析函数统一处理。
        arr = np.asarray(data, dtype=np.float64).reshape(-1)

        # 使用 analysis.dynamics 提供的工具计算 rms/peak，随后用 safe_json_float 过滤 NaN/Inf
        rms_value = safe_json_float(rms_db(arr))
        peak_value = safe_json_float(peak_db(arr))

        # 计算频段能量，band_levels_db 返回 dict，例如 {'low': -10.0, 'mid': -30.0, ...}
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
    构建流采样汇总信息。

    输出字段：
    - avg_rms_db:
      有效 rms 均值（过滤 None）
    - avg_peak_db:
      有效 peak 均值（过滤 None）
    - elapsed_ms:
      总耗时（毫秒）

    备注：
    - 若无有效值，avg_* 返回 None。
    """
    # 过滤掉 None（表示不可用的采样结果），再计算平均值。若所有值均为 None，则返回 None。
    finite_rms = [v for v in rms_values if v is not None]
    finite_peak = [v for v in peak_values if v is not None]
    return {
        "avg_rms_db": (safe_json_float(np.mean(finite_rms)) if finite_rms else None),
        "avg_peak_db": (safe_json_float(np.mean(finite_peak)) if finite_peak else None),
        # 保证 elapsed_ms 为 float 类型，方便 JSON 序列化和前端显示。
        "elapsed_ms": float(elapsed_ms),
    }


def style_from_prompt(prompt: str) -> dict:
    """
    兼容导出：通过 services 层转发 prompt 风格解析。
    """
    # 将解析请求转发到底层 LLM 服务；service 层保留一层代理，便于未来做缓存/鉴权/限流。
    return tuning_llm.parse_style_from_prompt(prompt)


def llm_parse_prompt(prompt: str, api_key_override: str | None = None) -> dict:
    """
    兼容导出：通过 services 层转发 LLM prompt 解析。
    """
    # 统一入口，允许上层覆盖 API key（仅用于特殊调试场景）。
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
    音频调优 service 入口（供 handler 调用）。

    职责边界：
    1) 发 service 层 trace（start/end）；
    2) 调用 tuning_llm.run_audio_tune 执行核心流程；
    3) 对输出做 postprocess（统一字段、兜底结构）；
    4) 失败时补充 error trace 后抛出异常给上层处理。

    参数说明（关键变量）：
    - upload_file:
      上传文件对象。
    - mode/max_steps/min_step_ms/prompt/use_llm/llm_api_key:
      调优控制参数。
    - request_id/trace_id:
      链路追踪标识。
    - logger:
      上层传入 logger（保持日志上下文一致）。

    返回：
    - dict: 标准化后的调优结果对象。
    """
    # Service 层 span 标识，用于链路追踪系统聚合调用链路。
    span = "tuning_service.run_audio_tune"

    # 发送 start trace，并记录输入摘要（使用 _build_tune_service_io 避免敏感信息泄露）。
    started = _trace_start(
        request_id=request_id,
        trace_id=trace_id,
        span=span,
        mode=mode,
        io_in=_build_tune_service_io(
            mode=mode,
            max_steps=max_steps,
            min_step_ms=min_step_ms,
            prompt=prompt,
            use_llm=use_llm,
            llm_api_key=llm_api_key,
            upload_file=upload_file,
        ),
    )
    try:
        # 调用底层 LLM-run 流程执行实际调优逻辑；传入 request/trace id 以便下层继续上报链路信息。
        out = tuning_llm.run_audio_tune(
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

        # 对下层返回的结果做统一化处理：填充默认字段、校验结构、生成历史摘要等，
        # 使上层调用者可直接消费稳定的输出格式。
        out = postprocess_tune_service_output(
            out=out,
            request_id=request_id,
            trace_id=trace_id,
            requested_mode=str(mode or "agent"),
            resolved_mode="agent",
            max_steps=max_steps,
        )

        # 上报成功结束 trace，并在 io.out 中包含若干摘要字段以便快速排查。
        _trace_end_ok(
            request_id=request_id,
            trace_id=trace_id,
            span=span,
            started=started,
            io_out={
                "ok": bool((out or {}).get("ok")),
                "mode_requested": (out or {}).get("mode_requested"),
                "mode_resolved": (out or {}).get("mode_resolved"),
                "history_len": len((out or {}).get("history") or []),
                "actions_len": len((out or {}).get("actions") or []),
            },
        )
        return out
    except Exception as e:
        # 失败时务必记录 error trace，随后向上抛出异常由 handler 层统一处理（返回给客户端或重试）。
        _trace_end_error(
            request_id=request_id,
            trace_id=trace_id,
            span=span,
            started=started,
            error=e,
        )
        raise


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
    AB 评测 service 入口（供 handler 调用）。

    职责边界：
    1) 发送 service 层 trace；
    2) 调用 tuning_llm.make_ab_judge_result；
    3) 返回结果并记录输出摘要；
    4) 失败时记录 error trace 并继续抛出。

    参数说明：
    - prompt:
      用户目标描述。
    - before_bytes/after_bytes:
      两段音频字节。
    - mime_type:
      音频 mime（如 audio/wav）。
    - llm_api_key:
      请求级 API key。
    - request_id/trace_id:
      链路标识。
    - notify_fn:
      事件通知函数（由上层注入，可替换为 noop）。
    - err_builder:
      错误对象构造器（保持统一错误结构）。

    返回：
    - dict: AB 评测结果对象。
    """
    # AB 评测的 service span
    span = "tuning_service.make_ab_judge_result"

    # 上报开始 trace，并记录输入大小/mime/是否提供 key 等关键信息，便于排查大文件或错误格式。
    started = _trace_start(
        request_id=request_id,
        trace_id=trace_id,
        span=span,
        mime_type=mime_type,
        io_in={
            "prompt_len": len(str(prompt or "")),
            "before_bytes_len": len(before_bytes),
            "after_bytes_len": len(after_bytes),
            "mime_type": mime_type,
            "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        },
    )
    try:
        # 转发到 LLM 层进行 AB 判定。notify_fn 用于异步上报中间事件，err_builder 用于统一构建错误对象。
        out = tuning_llm.make_ab_judge_result(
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

        # 上报结束 trace，io.out 包含判定结果摘要（胜者、置信度、耗时等）。
        _trace_end_ok(
            request_id=request_id,
            trace_id=trace_id,
            span=span,
            started=started,
            io_out={
                "ok": bool((out or {}).get("ok")),
                "winner": (out or {}).get("winner"),
                "confidence": (out or {}).get("confidence"),
                "elapsed_ms": (out or {}).get("elapsed_ms"),
            },
        )
        return out
    except Exception as e:
        _trace_end_error(
            request_id=request_id,
            trace_id=trace_id,
            span=span,
            started=started,
            error=e,
        )
        raise
