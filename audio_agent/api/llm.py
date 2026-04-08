# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/llm.py
"""兼容层：转发到 `audio_agent.llm`。"""

from audio_agent import llm as _llm


JsonDict = _llm.JsonDict
infer_api_style_from_url = _llm.infer_api_style_from_url
build_prompt_parse_payload = _llm.build_prompt_parse_payload
extract_llm_message_content = _llm.extract_llm_message_content
parse_openai_style_response = _llm.parse_openai_style_response
http_error_body_preview = _llm.http_error_body_preview
post_json = _llm.post_json
post_json_with_retry = _llm.post_json_with_retry

__all__ = [
    "JsonDict",
    "infer_api_style_from_url",
    "build_prompt_parse_payload",
    "extract_llm_message_content",
    "parse_openai_style_response",
    "http_error_body_preview",
    "post_json",
    "post_json_with_retry",
]
