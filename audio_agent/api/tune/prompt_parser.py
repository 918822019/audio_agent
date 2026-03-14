from __future__ import annotations

from typing import Any

from .contracts import STYLE_PROMPT_HINTS


def style_from_prompt(prompt: str) -> dict[str, Any]:
    text = str(prompt or "").strip().lower()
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

    scores = {key: 0.0 for key in STYLE_PROMPT_HINTS.keys()}
    matched = []
    for style_id, meta in STYLE_PROMPT_HINTS.items():
        weight = float(meta.get("weight", 1.0))
        for keyword in meta.get("keywords", []):
            if keyword and keyword in text:
                scores[style_id] += weight
                matched.append({"style_id": style_id, "keyword": keyword})

    best_style = max(scores, key=lambda item: scores[item])
    top = float(scores.get(best_style, 0.0))
    sorted_scores = sorted(scores.values(), reverse=True)
    second = float(sorted_scores[1]) if len(sorted_scores) > 1 else 0.0
    confidence = min(1.0, (top - second + 1.0) / (top + 1.0)) if top > 0 else 0.0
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
