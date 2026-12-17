"""Serve the built React app and CPU backend together on loopback."""

import os
from pathlib import Path


def main():
    import uvicorn
    from fastapi.staticfiles import StaticFiles

    port = int(os.environ.get("NOMAR_PORT", "8765"))
    os.environ["NOMAR_OCR_BACKEND"] = "mobile"
    os.environ["NOMAR_CORS_ORIGINS"] = f"http://127.0.0.1:{port},http://localhost:{port}"
    from .app import app

    app.mount(
        "/",
        StaticFiles(
            directory=Path(__file__).resolve().parents[1] / "web" / "dist", html=True
        ),
        name="demo",
    )
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main()
