from fastapi import APIRouter, Request

from evidence_graph import __version__
from evidence_graph.config import Settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(request: Request) -> dict[str, str]:
    settings: Settings = request.app.state.settings
    return {
        "status": "ok",
        "version": __version__,
        "tool_mode": settings.tool_mode,
    }
