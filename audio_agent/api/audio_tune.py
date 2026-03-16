from fastapi import APIRouter, UploadFile, File, Form
import uuid
import logging

from audio_agent.api.services import tuning_service as tune_service
from audio_agent.api.services.error_utils import build_error
from audio_agent.api.tune import llm_adapter

router = APIRouter()
logger = logging.getLogger("audio_agent.api.audio_tune")


def _noop_notify(_event: dict):
    return None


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
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)

    try:
        return tune_service.run_audio_tune(
            upload_file=file,
            mode=mode,
            max_steps=max_steps,
            min_step_ms=min_step_ms,
            prompt=prompt,
            use_llm=use_llm,
            llm_api_key=llm_api_key,
            request_id=req_id,
            trace_id=trc_id,
            logger=logger,
        )
    except Exception as e:
        logger.exception(
            "audio_tune_failed request_id=%s file=%s mode=%s error=%s",
            req_id,
            getattr(file, "filename", "upload.wav"),
            mode,
            e,
        )
        return build_error(
            code="audio_tune_failed",
            message=str(e),
            request_id=req_id,
            trace_id=trc_id,
        )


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
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)

    before_bytes = await before_file.read()
    after_bytes = await after_file.read()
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
