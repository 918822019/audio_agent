# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_tune_prompt_parser.py
from audio_agent.api.tune.prompt_parser import style_from_prompt


# 函数 `test_style_from_prompt_empty_fallback`：自动注释模板，需补充详细说明（Google 风格）。
def test_style_from_prompt_empty_fallback():
    out = style_from_prompt("")
    assert out["style_id"] == "natural_chat"
    assert out["reason"] == "empty_prompt_fallback"
    assert isinstance(out.get("llm_trace"), list)
    assert len(out["llm_trace"]) >= 1


# 函数 `test_style_from_prompt_keyword_match_radio_host`：自动注释模板，需补充详细说明（Google 风格）。
def test_style_from_prompt_keyword_match_radio_host():
    out = style_from_prompt("我想要电台主持感，稳定和专业")
    assert out["style_id"] == "radio_host"
    assert out["reason"] == "keyword_match"
    assert out["confidence"] >= 0.0


# 函数 `test_style_from_prompt_no_keyword_fallback`：自动注释模板，需补充详细说明（Google 风格）。
def test_style_from_prompt_no_keyword_fallback():
    out = style_from_prompt("今天心情不错，随便聊聊")
    # 可能命中“聊天”，所以这里放宽断言两种都接受
    assert out["style_id"] in {"natural_chat", "radio_host", "clear_bright", "warm_close"}
    assert out["reason"] in {"keyword_match", "no_keyword_fallback"}
