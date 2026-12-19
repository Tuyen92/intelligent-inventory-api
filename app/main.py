import logging
import time
import uuid

from fastapi import FastAPI, Request
from starlette.background import BackgroundTask

from app.api.routes import actions, dashboard, dealerships, health, request_logs, vehicles
from app.config import settings
from app.db import SessionLocal
from app.errors import internal_error_response, register_exception_handlers
from app.logging_config import configure_logging, request_id_ctx
from app.services import request_log_service

logger = logging.getLogger("app.request")


def create_app() -> FastAPI:
    configure_logging(settings.log_level)
    app = FastAPI(title="Inventory Dashboard API", version="0.1.0")
    register_exception_handlers(app)

    # Own sessions for the request log, independent of the session the endpoint used
    app.state.log_session_factory = SessionLocal

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = (request.headers.get("X-Request-ID") or str(uuid.uuid4()))[:100]
        method, path = request.method, request.url.path
        token = request_id_ctx.set(request_id)
        start = time.perf_counter()
        try:
            try:
                response = await call_next(request)
            except Exception:
                logger.exception("request_failed", extra={"method": method, "path": path})
                response = internal_error_response(request)
            duration_ms = round((time.perf_counter() - start) * 1000, 1)
            logger.info(
                "request_completed",
                extra={
                    "method": method,
                    "path": path,
                    "status": response.status_code,
                    "duration_ms": duration_ms,
                },
            )
            response.headers["X-Request-ID"] = request_id
            if request_log_service.should_record(path):
                # Runs after the response is sent, so it does not slow the caller down
                response.background = BackgroundTask(
                    request_log_service.record,
                    app.state.log_session_factory,
                    request_id=request_id,
                    method=method,
                    path=path,
                    query=request.url.query,
                    status=response.status_code,
                    duration_ms=duration_ms,
                )
            return response
        finally:
            request_id_ctx.reset(token)

    app.include_router(health.router)
    app.include_router(vehicles.router)
    app.include_router(actions.router)
    app.include_router(dashboard.router)
    app.include_router(dealerships.router)
    app.include_router(request_logs.router)
    return app


app = create_app()