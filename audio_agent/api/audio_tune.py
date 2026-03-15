from fastapi import APIRouter, UploadFile, File, Form
import uuid
import logging

from audio_agent.api.services import audio_tune_service as tune_service

router = APIRouter()
logger = logging.getLogger("audio_agent.api.audio_tune")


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
        return tune_service.build_error(
            code="audio_tune_failed",
            message=str(e),
            request_id=req_id,
            trace_id=trc_id,
        )
