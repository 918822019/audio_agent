"""Compatibility shim for examples/startup/serve_frontend.py."""

import runpy
from pathlib import Path


if __name__ == "__main__":
    target = Path(__file__).resolve().parent / "startup" / "serve_frontend.py"
    runpy.run_path(str(target), run_name="__main__")
