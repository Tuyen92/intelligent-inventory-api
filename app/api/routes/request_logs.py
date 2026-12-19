from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import SessionDep
from app.schemas.common import Page
from app.schemas.request_log import RequestLogParams, RequestLogRead
from app.services import request_log_service

router = APIRouter(prefix="/request-logs", tags=["request logs"])


@router.get("", response_model=Page[RequestLogRead])
def list_request_logs(session: SessionDep, params: Annotated[RequestLogParams, Query()]):
    """Calls made to this API, newest first. Health checks, the docs pages and calls to this
    endpoint are not recorded. Request bodies are never stored."""
    return request_log_service.list_logs(session, params)
