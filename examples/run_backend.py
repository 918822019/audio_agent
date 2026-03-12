"""Run the FastAPI backend for local development.

Usage:
    python3 examples/run_backend.py
"""

import uvicorn


if __name__ == "__main__":
    uvicorn.run(
        "audio_agent.api.server:app", host="127.0.0.1", port=9000, log_level="info"
    )
