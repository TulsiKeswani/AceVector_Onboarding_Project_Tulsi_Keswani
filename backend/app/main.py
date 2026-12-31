import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

from app.api import (
    assistant,
    auth,
    candidate_sheets,
    company_documents,
    company_settings,
    demo,
    hr,
    joiner,
    manager,
    mentoring,
    sharing,
    tasks,
)
from app.api.deps import DbSession
from app.core.errors import DomainError, RateLimitedError
from app.core.middleware import RequestGuard, error_body
from app.core.settings import get_settings
from app.daily_jobs import DailyJobs

logger = logging.getLogger("app.error")


def _error(
    status: int, code: str, message: str, details: list[dict[str, str]] | None = None
) -> Response:
    body = error_body(code, message, details)
    return Response(body, status_code=status, media_type="application/json")


def _add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    def domain(_: Request, exc: DomainError) -> Response:
        response = _error(exc.status_code, exc.code, str(exc))
        if isinstance(exc, RateLimitedError):
            response.headers["Retry-After"] = str(exc.retry_after)
        return response

    @app.exception_handler(RequestValidationError)
    def validation(_: Request, exc: RequestValidationError) -> Response:
        # Names the field and problem, never the submitted value.
        details = [
            {"field": ".".join(str(part) for part in e["loc"][1:]), "message": e["msg"]}
            for e in exc.errors()
        ]
        return _error(422, "VALIDATION_ERROR", "Please check the details you entered.", details)

    @app.exception_handler(IntegrityError)
    def integrity(_: Request, exc: IntegrityError) -> Response:
        logger.warning("Rejected by a database rule: %s", type(exc.orig).__name__)
        return _error(409, "CONFLICT", "This has already changed. Refresh and try again.")

    @app.exception_handler(HTTPException)
    def http(_: Request, exc: HTTPException) -> Response:
        return _error(exc.status_code, "HTTP_ERROR", str(exc.detail))

    @app.exception_handler(Exception)
    def unexpected(_: Request, exc: Exception) -> Response:
        logger.error("Unexpected error: %s", type(exc).__name__, exc_info=exc)
        return _error(500, "SERVER_ERROR", "Something went wrong on our side. Please try again.")


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=logging.INFO)
    if settings.can_store_files and settings.document_key is None:
        logger.warning("DOCUMENT_KEY is not set, so new files are stored without a lock.")
    show_docs = settings.app_env != "production"

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        jobs = DailyJobs(settings)
        if settings.app_env != "test":
            jobs.start()
        yield
        jobs.stop()

    app = FastAPI(
        title="AceVector Onboarding API",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if show_docs else None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=[
            "Content-Type",
            "Idempotency-Key",
            "X-File-Name",
            "X-File-Title",
            "X-Document-Name",
        ],
    )
    app.add_middleware(RequestGuard, allowed_origins=settings.allowed_origins)
    _add_error_handlers(app)

    @app.get("/api/health", tags=["health"])
    def health(session: DbSession) -> dict[str, str]:
        session.execute(text("SELECT 1"))
        return {"status": "ok"}

    for module in (
        auth,
        joiner,
        mentoring,
        sharing,
        candidate_sheets,
        company_documents,
        company_settings,
        manager,
        demo,
        hr,
        tasks,
        assistant,
    ):
        app.include_router(module.router, prefix="/api")
    return app
