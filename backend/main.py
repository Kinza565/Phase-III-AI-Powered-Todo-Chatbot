"""Compatibility entrypoint for running the Phase-3 FastAPI app with `uvicorn main:app`."""
from src.main import app

__all__ = ["app"]
