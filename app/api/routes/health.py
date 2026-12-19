import logging

from fastapi import APIRouter, HTTPException
from sqlalchemy import text

from app.api.deps import SessionDep

logger = logging.getLogger("app.health")

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live():
    """Is the process running? Does not touch the database. If this fails: restart the app."""
    return {"status": "ok"}


@router.get("/ready")
def ready(session: SessionDep):
    """Can the app serve requests, i.e. is the database reachable?
    If this fails (503): stop sending traffic here, but do not restart the app."""
    try:
        session.execute(text("SELECT 1"))
    except Exception as exc:
        logger.error("database_unavailable", extra={"error": type(exc).__name__})
        raise HTTPException(status_code=503, detail="database unavailable")
    return {"status": "ready"}
