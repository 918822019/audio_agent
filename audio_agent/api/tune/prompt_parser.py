# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/tune/prompt_parser.py
from __future__ import annotations

from typing import Any

from .contracts import STYLE_PROMPT_HINTS


def _empty_prompt_result() -> dict[str, Any]:
    """执行 `_empty_prompt_result` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return {
        "style_id": "natural_chat",
        "confidence": 0.0,
        "reason": "empty_prompt_fallback",
        "matched": [],
        "scores": {key: 0.0 for key in STYLE_PROMPT_HINTS.keys()},
        "llm_trace": [
            {
                "attempted": False,
                "source": "keyword_fallback",
                "reason": "empty_prompt_fallback",
                "elapsed_ms": 0.0,
            }
        ],
    }


def _score_prompt_by_keywords(
    text: str,
) -> tuple[dict[str, float], list[dict[str, str]]]:
    """执行 `_score_prompt_by_keywords` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        text (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    scores = {key: 0.0 for key in STYLE_PROMPT_HINTS.keys()}
    matched: list[dict[str, str]] = []

    for style_id, meta in STYLE_PROMPT_HINTS.items():
        weight = float(meta.get("weight", 1.0))
        for keyword in meta.get("keywords", []):
            if keyword and keyword in text:
                scores[style_id] += weight
                matched.append({"style_id": style_id, "keyword": keyword})

    return scores, matched


def _confidence_from_scores(scores: dict[str, float], best_style: str) -> float:
    """执行 `_confidence_from_scores` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        scores (Any): 参数说明。
        best_style (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    top = float(scores.get(best_style, 0.0))
    sorted_scores = sorted(scores.values(), reverse=True)
    second = float(sorted_scores[1]) if len(sorted_scores) > 1 else 0.0
    if top <= 0:
        return 0.0
    return min(1.0, (top - second + 1.0) / (top + 1.0))


# 函数 `style_from_prompt`：自动注释模板，需补充详细说明（Google 风格）。
def style_from_prompt(prompt: str) -> dict[str, Any]:
    """
    使用“关键词打分”方式，从自然语言 prompt 推断目标风格。

    这是一个**纯规则、零外部依赖**的快速解析器，典型用途：
    1) LLM 不可用（无 key / 网络故障）时作为稳定回退；
    2) 前端输入较短、语义明确（如“电台感”“御姐音”）时快速命中；
    3) 测试场景下确保结果可复现（不受模型随机性影响）。

    解析策略（教学说明）：
    -----------------------------------------
    A. 预处理：
       - 把 prompt 转成小写并去首尾空白，降低大小写影响。
    B. 遍历风格词典 STYLE_PROMPT_HINTS：
       - 每个 style 有关键词列表 + 权重 weight；
       - 命中一个关键词，就给该 style 累加 weight 分。
    C. 选择得分最高 style：
       - top<=0 说明完全没命中关键词，回退 natural_chat。
    D. 置信度估算（简化启发式）：
       - confidence = min(1, (top-second+1)/(top+1))
       - 语义：领先优势越明显，置信度越高。
    E. 输出统一结构：
       - style_id / confidence / reason / matched / scores / llm_trace

    参数:
      prompt: 用户输入的风格描述文本。

    返回:
      dict[str, Any]:
        {
          "style_id": "natural_chat|clear_bright|warm_close|radio_host",
          "confidence": 0~1,
          "reason": "keyword_match|no_keyword_fallback|empty_prompt_fallback",
          "matched": [{"style_id":"...", "keyword":"..."}...],
          "scores": {"style": score ...},
          "llm_trace": [...兼容字段...]
        }

    注意:
      - 这里的 llm_trace 是“统一协议占位”，表示本次走的是关键词回退。
      - 调用方可直接展示 reason 与 confidence，不必区分来源。
    """
    text = str(prompt or "").strip().lower()

    if not text:
        return _empty_prompt_result()

    scores, matched = _score_prompt_by_keywords(text)
    best_style = max(scores, key=lambda item: scores[item])
    top = float(scores.get(best_style, 0.0))
    confidence = _confidence_from_scores(scores, best_style)
    reason = "keyword_match"

    if top <= 0:
        best_style = "natural_chat"
        reason = "no_keyword_fallback"

    return {
        "style_id": best_style,
        "confidence": round(confidence, 3),
        "reason": reason,
        "matched": matched,
        "scores": scores,
        "llm_trace": [
            {
                "attempted": False,
                "source": "keyword_fallback",
                "reason": reason,
                "elapsed_ms": 0.0,
            }
        ],
    }
