# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/api/ab_judge_real_call.py
import argparse
import json
import mimetypes
import os
import sys
from typing import Any

import requests


# 函数 `call_ab_judge`：自动注释模板，需补充详细说明（Google 风格）。
def call_ab_judge(
    *,
    base_url: str,
    prompt: str,
    before_path: str,
    after_path: str,
    mime_type: str = "audio/wav",
    before_mime_type: str = "",
    after_mime_type: str = "",
    llm_api_key: str = "",
    request_id: str = "",
    trace_id: str = "",
    timeout: int = 120,
) -> dict[str, Any]:
    url = base_url.rstrip("/") + "/api/audio/ab_judge"

    data = {
        "prompt": prompt,
        "mime_type": mime_type,
        "before_mime_type": before_mime_type,
        "after_mime_type": after_mime_type,
        "llm_api_key": llm_api_key,
        "request_id": request_id,
        "trace_id": trace_id,
    }

    with open(before_path, "rb") as f_before, open(after_path, "rb") as f_after:
        files = {
            "before_file": (
                os.path.basename(before_path),
                f_before,
                before_mime_type or mime_type,
            ),
            "after_file": (
                os.path.basename(after_path),
                f_after,
                after_mime_type or mime_type,
            ),
        }
        resp = requests.post(url, data=data, files=files, timeout=timeout)

    try:
        body = resp.json()
    except Exception:
        body = {
            "ok": False,
            "error": {"code": "non_json_response", "message": resp.text[:500]},
        }

    return {
        "status_code": resp.status_code,
        "body": body,
    }


# 函数 `main`：自动注释模板，需补充详细说明（Google 风格）。
def main() -> int:
    parser = argparse.ArgumentParser(
        description="真实调用 /api/audio/ab_judge（multipart 文件直传）"
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:9000",
        help="后端地址，例如 http://127.0.0.1:9000",
    )
    parser.add_argument("--prompt", required=True, help="评测目标 Prompt")
    parser.add_argument("--before", required=True, help="调整前音频文件路径")
    parser.add_argument("--after", required=True, help="调整后音频文件路径")
    parser.add_argument(
        "--mime-type", default="", help="共享兜底 mime type；为空时按文件名自动推断"
    )
    parser.add_argument(
        "--before-mime-type", default="", help="可选：调整前音频 mime type"
    )
    parser.add_argument(
        "--after-mime-type", default="", help="可选：调整后音频 mime type"
    )
    parser.add_argument("--llm-api-key", default="", help="可选：请求级 LLM API Key")
    parser.add_argument("--request-id", default="", help="可选：request_id")
    parser.add_argument("--trace-id", default="", help="可选：trace_id")
    parser.add_argument("--timeout", type=int, default=120, help="请求超时秒数")
    args = parser.parse_args()

    if not os.path.exists(args.before):
        print(f"[ERROR] before 文件不存在: {args.before}", file=sys.stderr)
        return 2
    if not os.path.exists(args.after):
        print(f"[ERROR] after 文件不存在: {args.after}", file=sys.stderr)
        return 2

    before_mime_type = (
        str(args.before_mime_type or "").strip()
        or mimetypes.guess_type(args.before)[0]
        or str(args.mime_type or "").strip()
        or "audio/wav"
    )
    after_mime_type = (
        str(args.after_mime_type or "").strip()
        or mimetypes.guess_type(args.after)[0]
        or str(args.mime_type or "").strip()
        or "audio/wav"
    )
    mime_type = str(args.mime_type or "").strip() or before_mime_type or after_mime_type

    result = call_ab_judge(
        base_url=args.base_url,
        prompt=args.prompt,
        before_path=args.before,
        after_path=args.after,
        mime_type=mime_type,
        before_mime_type=before_mime_type,
        after_mime_type=after_mime_type,
        llm_api_key=args.llm_api_key,
        request_id=args.request_id,
        trace_id=args.trace_id,
        timeout=args.timeout,
    )

    status_code = result["status_code"]
    body = result["body"]

    print(f"HTTP {status_code}")
    print(json.dumps(body, ensure_ascii=False, indent=2))

    if status_code != 200 or not body.get("ok"):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
