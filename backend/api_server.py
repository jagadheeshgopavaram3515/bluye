"""
Bluye API server entrypoint (ADDITIVE).

Starts the FastAPI surface (api.fastapi_app) WITHOUT touching the voice/CLI
entrypoint (main.py). Run from backend/:

    python api_server.py

Env:
    BLUYE_API_HOST (default 0.0.0.0)
    BLUYE_API_PORT (default 8000)

The voice assistant (main.py / run_bluye.bat / Docker) is unaffected — this is a
separate process exposing the same frozen brain over HTTP.
"""
from __future__ import annotations

import os

import uvicorn


def main() -> None:
    host = os.getenv("BLUYE_API_HOST", "0.0.0.0")
    port = int(os.getenv("BLUYE_API_PORT", "8080"))
    uvicorn.run("api.fastapi_app:app", host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
