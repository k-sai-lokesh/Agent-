"""FastAPI application factory."""

import logging
import time
import uuid
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import agents, analytics, auth, dashboard, datasets, documents, health, predictions, reports
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.security.upload_limit import UploadLimit

logger = logging.getLogger("agentiq.api")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)
    app = FastAPI(title=settings.app_name, version=settings.app_version)
    app.add_middleware(UploadLimit)  # added first, so it sits closest to the routes

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        # The default response repeats what was sent, which could include a password.
        details = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in error.errors()]
        return JSONResponse({"detail": details}, status_code=422)

    @app.middleware("http")
    async def block_cross_site_writes(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # CSRF defence: browsers send Origin on writes, so refuse ones from other sites.
        origin = request.headers.get("origin")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and origin:
            same_host = urlsplit(origin).netloc == request.headers.get("host")
            if origin != settings.frontend_url and not same_host:
                return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
        return await call_next(request)

    @app.middleware("http")
    async def log_requests(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = uuid.uuid4().hex
        started = time.perf_counter()
        context = {"request_id": request_id, "method": request.method, "path": request.url.path}
        try:
            response = await call_next(request)
        except Exception:
            # Log the detail, but never send internal error text to the client.
            logger.exception("Unhandled error", extra=context)
            response = JSONResponse(
                {"detail": "Internal server error", "request_id": request_id}, status_code=500
            )
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "Request handled",
            extra=context
            | {
                "status_code": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        return response

    # Added after the logging middleware so CORS headers also reach error responses.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_url],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(datasets.router)
    app.include_router(analytics.router)
    app.include_router(agents.router)
    app.include_router(predictions.router)
    app.include_router(documents.router)
    app.include_router(dashboard.router)
    app.include_router(reports.router)
    return app


app = create_app()
