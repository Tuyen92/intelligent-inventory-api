"""Database queries for the API request log."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import RequestLog
from app.schemas.request_log import RequestLogParams


def list_logs(session: Session, p: RequestLogParams) -> tuple[list[RequestLog], int]:
    conditions = []
    if p.method is not None:
        conditions.append(RequestLog.method == p.method.value)
    if p.path:
        conditions.append(RequestLog.path.icontains(p.path, autoescape=True))
    if p.status is not None:
        conditions.append(RequestLog.status == p.status)
    if p.errors_only:
        conditions.append(RequestLog.status >= 400)
    if p.request_id:
        conditions.append(RequestLog.request_id == p.request_id)
    if p.created_from is not None:
        conditions.append(RequestLog.created_at >= p.created_from)
    if p.created_to is not None:
        conditions.append(RequestLog.created_at <= p.created_to)

    total = session.scalar(select(func.count()).select_from(RequestLog).where(*conditions))
    stmt = (
        select(RequestLog)
        .where(*conditions)
        .order_by(RequestLog.created_at.desc(), RequestLog.id.desc())
        .offset((p.page - 1) * p.page_size)
        .limit(p.page_size)
    )
    return list(session.scalars(stmt)), total
