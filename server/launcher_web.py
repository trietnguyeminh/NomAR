"""Serve the original built React frontend and OCR API on the same origin.
Run from the repo root: python -m uvicorn server.launcher_web:app --host 127.0.0.1 --port 8000.
Build web/ first. API routes take precedence over static assets.
"""
from pathlib import Path

from fastapi.staticfiles import StaticFiles

from .app import app

dist = Path(__file__).resolve().parent.parent / "web" / "dist"
if not (dist / "index.html").is_file():
    raise RuntimeError("Build web/ before starting server.launcher_web")
app.mount("/", StaticFiles(directory=dist, html=True), name="web")
