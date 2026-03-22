from fastapi import APIRouter, File, Form, UploadFile

from audio_agent.api.routes.audio_tune_handlers import (
    handle_audio_ab_judge_endpoint,
    handle_audio_tune_endpoint,
)

router = APIRouter()
decision_router = APIRouter()
style_router = APIRouter()
mic_router = APIRouter()


@router.post("/audio/tune", summary="上传音频并调优，返回调优后音频")
@router.post("/tune", summary="上传音频并调优（legacy 路径）")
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
    return handle_audio_tune_endpoint(
        file=file,
        mode=mode,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        prompt=prompt,
        use_llm=use_llm,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
    )


@router.post("/audio/ab_judge", summary="上传两段音频做 AB 评测")
@router.post("/ab_judge", summary="上传两段音频做 AB 评测（legacy 路径）")
async def audio_ab_judge_endpoint(
    before_file: UploadFile = File(...),
    after_file: UploadFile = File(...),
    prompt: str = Form(""),
    mime_type: str = Form("audio/wav"),
    before_mime_type: str = Form(""),
    after_mime_type: str = Form(""),
    llm_api_key: str = Form(""),
    request_id: str = Form(""),
    trace_id: str = Form(""),
):
    return await handle_audio_ab_judge_endpoint(
        before_file=before_file,
        after_file=after_file,
        prompt=prompt,
        mime_type=mime_type,
        before_mime_type=before_mime_type,
        after_mime_type=after_mime_type,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
    )
