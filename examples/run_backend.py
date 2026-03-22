"""Compatibility shim for examples/startup/run_backend.py."""

import runpy
import sys
from pathlib import Path


def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    target = Path(__file__).resolve().parent / "startup" / "run_backend.py"
    runpy.run_path(str(target), run_name="__main__")


if __name__ == "__main__":
    main()
