from __future__ import annotations

from typing import Any

from .contracts import STYLE_PROMPT_HINTS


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
    # -------------------------
    # 1) 预处理输入文本
    # -------------------------
    text = str(prompt or "").strip().lower()

    # -------------------------
    # 2) 空输入快速回退
    # -------------------------
    # 教学点：
    # - 空 prompt 不做复杂推断，直接给默认风格 natural_chat；
    # - 同时返回完整 scores 结构（全 0），保证调用方字段稳定。
    if not text:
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

    # -------------------------
    # 3) 初始化得分与命中记录
    # -------------------------
    # scores:
    #   每个风格初始 0 分，后续按关键词命中累加。
    scores = {key: 0.0 for key in STYLE_PROMPT_HINTS.keys()}

    # matched:
    #   保存命中细节，便于 UI 展示“为什么判定为该风格”。
    matched = []

    # -------------------------
    # 4) 遍历风格词典并打分
    # -------------------------
    for style_id, meta in STYLE_PROMPT_HINTS.items():
        # 每个 style 可配置不同权重：
        # - 权重越高，命中同样关键词时加分越多。
        weight = float(meta.get("weight", 1.0))

        # 遍历关键词列表，做最直接的“子串包含”匹配。
        for keyword in meta.get("keywords", []):
            if keyword and keyword in text:
                scores[style_id] += weight
                matched.append({"style_id": style_id, "keyword": keyword})

    # -------------------------
    # 5) 选择最高分风格
    # -------------------------
    best_style = max(scores, key=lambda item: scores[item])
    top = float(scores.get(best_style, 0.0))

    # second 用于评估“领先优势”
    sorted_scores = sorted(scores.values(), reverse=True)
    second = float(sorted_scores[1]) if len(sorted_scores) > 1 else 0.0

    # -------------------------
    # 6) 计算置信度（启发式）
    # -------------------------
    # 当 top==0（无命中）时置信度为 0。
    # 否则使用 (top-second+1)/(top+1) 让数值落在合理范围，并避免 0 除错误。
    confidence = min(1.0, (top - second + 1.0) / (top + 1.0)) if top > 0 else 0.0

    # 默认认为是关键词命中
    reason = "keyword_match"

    # 若无命中，回退 natural_chat
    if top <= 0:
        best_style = "natural_chat"
        reason = "no_keyword_fallback"

    # -------------------------
    # 7) 输出统一结构
    # -------------------------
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
