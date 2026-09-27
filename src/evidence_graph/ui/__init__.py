from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

STATIC_DIR = Path(__file__).resolve().parent / "static"
INDEX = STATIC_DIR / "index.html"


def mount_ui(app: FastAPI) -> None:
    """Serve the thin comparison desk at `/`. API routes stay at `/health` and `/v1`."""

    @app.get("/", include_in_schema=False)
    def ui_index() -> FileResponse:
        return FileResponse(INDEX, media_type="text/html")
