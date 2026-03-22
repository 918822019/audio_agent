"""Compatibility shim for examples/api/ab_judge_real_call.py."""

import runpy
from pathlib import Path


if __name__ == "__main__":
    target = Path(__file__).resolve().parent / "api" / "ab_judge_real_call.py"
    runpy.run_path(str(target), run_name="__main__")
