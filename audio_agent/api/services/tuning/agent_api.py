from __future__ import annotations

from typing import Any, Callable

from audio_agent.api.services import tuning_llm

JsonDict = dict[str, Any]
NotifyFn = Callable[[JsonDict], None]
ErrBuilderFn = Callable[..., JsonDict]
RunAgentTuneFn = Callable[..., JsonDict]

_run_audio_tune: RunAgentTuneFn = tuning_llm.run_audio_tune


def run_agent_tune(
    *,
    upload_file: Any,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    logger: Any,
) -> JsonDict:
    return _run_audio_tune(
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


def parse_agent_prompt(*, prompt: str, api_key_override: str | None = None) -> JsonDict:
    return tuning_llm.llm_parse_prompt(
        prompt=prompt,
        api_key_override=api_key_override,
    )


def judge_agent_ab(
    *,
    prompt: str,
    before_bytes: bytes,
    after_bytes: bytes,
    mime_type: str,
    before_mime_type: str | None,
    after_mime_type: str | None,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    notify_fn: NotifyFn,
    err_builder: ErrBuilderFn,
) -> JsonDict:
    return tuning_llm.make_ab_judge_result(
        prompt=prompt,
        before_bytes=before_bytes,
        after_bytes=after_bytes,
        mime_type=mime_type,
        before_mime_type=before_mime_type,
        after_mime_type=after_mime_type,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
        notify_fn=notify_fn,
        err_builder=err_builder,
    )
