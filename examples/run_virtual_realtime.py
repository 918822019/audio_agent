"""Compatibility shim for examples/realtime/run_virtual_realtime.py."""

import runpy
import sys
from pathlib import Path


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    target = Path(__file__).resolve().parent / "realtime" / "run_virtual_realtime.py"
    runpy.run_path(str(target), run_name="__main__")
