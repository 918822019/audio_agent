from fastapi import APIRouter, UploadFile, File, Form
import urllib.request
import urllib

from audio_agent.api.audio_tune_handlers import (
    handle_audio_ab_judge_endpoint,
    handle_audio_tune_endpoint,
)
from audio_agent.api.tune import llm_adapter

# =========================================================
# 路由对象定义
# =========================================================
# router:
#   当前文件主路由，承载音频调优与 AB 评测接口。
# decision_router/style_router/mic_router:
#   预留的子路由对象（目前可能由其他模块挂载具体接口）。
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
    """
    音频调优接口（同步）。

    参数说明（细化到变量作用）：
    - file:
      用户上传的原始音频文件（FastAPI 的 UploadFile 对象），
      在 handler/service 内部被读取并解码为 numpy 音频数组。
    - mode:
      调优模式（历史上支持多模式，当前主流程会归一化到 agent）。
      这里保留入参是为了兼容旧客户端调用。
    - max_steps:
      最大迭代步数。越大可能拟合更充分，但耗时更长。
    - min_step_ms:
      单步最小时长（毫秒）。用于控制可视化节奏，避免“瞬间跑完”。
    - prompt:
      用户的风格描述文本，供风格解析与 LLM 推断使用。
    - use_llm:
      字符串形式布尔开关，表示是否启用 LLM 决策。
      之所以用 str，是为了兼容表单传参习惯。
    - llm_api_key:
      请求级 API Key。若为空，后续会尝试环境变量。
    - request_id:
      请求标识（可由客户端传入）；为空时服务端会自动生成。
      作用：跨日志/事件串联同一请求。
    - trace_id:
      链路追踪标识；为空时通常退化为 request_id。
      作用：跨 span 的调用链路关联。

    返回：
    - 直接返回 handler 的结果字典（包含 ok/error、音频 base64、history/actions 等）。
    """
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
    llm_api_key: str = Form(""),
    request_id: str = Form(""),
    trace_id: str = Form(""),
):
    """
    AB 音频评测接口（异步）。

    参数说明（细化到变量作用）：
    - before_file:
      调优前音频（A 样本）。
    - after_file:
      调优后音频（B 样本）。
    - prompt:
      用户期望（例如“更清晰更贴耳”），用于指导评测标准。
    - mime_type:
      音频 MIME（默认 audio/wav），用于构造 LLM 音频输入 payload。
    - llm_api_key:
      请求级 key；为空时走环境变量。
    - request_id/trace_id:
      同上，用于日志与链路追踪。

    返回：
    - handler 返回的 AB 判定结果（winner/confidence/reason/scores 等）。
    """
    return await handle_audio_ab_judge_endpoint(
        before_file=before_file,
        after_file=after_file,
        prompt=prompt,
        mime_type=mime_type,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
    )
