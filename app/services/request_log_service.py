"""Saves every API call to the database and lets you look the calls up."""
import logging
from collections.abc import Callable

from sqlalchemy.orm import Session

from app.config import settings
from app.models import RequestLog
from app.repositories import request_log_repo
from app.schemas.common import Page
from app.schemas.request_log import RequestLogParams, RequestLogRead

logger = logging.getLogger("app.request_log")

# Not worth keeping: probes that run every few seconds, the docs pages,
# and reading the log itself (it would fill up with its own entries).
_SKIPPED = ("/health", "/docs", "/redoc", "/openapi.json", "/favicon.ico", "/request-logs")
_MAX_TEXT = 2000


def should_record(path: str) -> bool:
    return settings.request_log_enabled and not any(
        path == p or path.startswith(p + "/") for p in _SKIPPED
    )


def record(
    session_factory: Callable[[], Session],
    *,
    request_id: str,
    method: str,
    path: str,
    query: str,
    status: int,
    duration_ms: float,
) -> None:
    """Runs after the response was sent. A failure here is logged and never reaches the caller."""
    try:
        with session_factory() as session:
            session.add(
                RequestLog(
                    request_id=request_id,
                    method=method[:10],
                    path=path.replace("\x00", "")[:_MAX_TEXT],  # PostgreSQL cannot store NUL
                    query=query[:_MAX_TEXT] or None,
                    status=status,
                    duration_ms=duration_ms,
                )
            )
            session.commit()
    except Exception as exc:
        logger.warning(
            "request_log_not_saved",
            extra={"request_id": request_id, "path": path, "error": type(exc).__name__},
        )


def list_logs(session: Session, params: RequestLogParams) -> Page[RequestLogRead]:
    logs, total = request_log_repo.list_logs(session, params)
    items = [RequestLogRead.model_validate(log) for log in logs]
    return Page[RequestLogRead].build(items, total, params.page, params.page_size)
