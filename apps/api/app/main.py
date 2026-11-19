"""FastAPI factory. Importing this module does not read secrets or open connections."""

import logging
from contextlib import ExitStack, asynccontextmanager
from threading import BoundedSemaphore

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException

from app.core.config import ConfigurationError, Settings, load_settings
from app.core.errors import RESPONSE_HEADERS, ErrorResponse, http_error, validation_error
from app.core.logging import event
from app.core.middleware import RequestContextMiddleware
from app.health import health_resources, router
from app.modules.auth.http.limiter import RateLimited
from app.modules.auth.http.middleware import AuthTransportMiddleware
from app.modules.auth.http.protocol import AuthProtocolError
from app.modules.auth.http.resources import auth_resources
from app.modules.auth.http.router import (
    auth_denied,
    auth_forbidden,
    auth_limited,
    auth_unavailable,
)
from app.modules.auth.http.router import (
    router as auth_router,
)
from app.modules.auth.http.staff_router import router as staff_router
from app.modules.auth.sessions.errors import SessionDenied, SessionError
from app.modules.branches.router import router as branch_router
from app.modules.datasets.import_router import router as dataset_import_router
from app.modules.datasets.mapping_router import router as dataset_mapping_router
from app.modules.datasets.preview_router import router as dataset_preview_router
from app.modules.datasets.publication_router import router as release_publication_router
from app.modules.datasets.quality_router import router as dataset_quality_router
from app.modules.datasets.reconciliation_router import router as dataset_reconciliation_router
from app.modules.datasets.release_router import router as data_release_router
from app.modules.datasets.release_validation_router import router as release_validation_router
from app.modules.datasets.upload_router import router as dataset_upload_router
from app.modules.jobs.router import router as jobs_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        stack = ExitStack()
        try:
            resources = stack.enter_context(health_resources(settings))
            authentication = stack.enter_context(auth_resources(settings))
        except OSError, ValueError:
            stack.close()
            event(
                "configuration_invalid", level=logging.ERROR, code="INVALID_DEPENDENCY_CREDENTIALS"
            )
            raise ConfigurationError("API dependency credentials are missing or invalid") from None
        app.state.health_engine = resources.engine
        app.state.health_resources = resources
        app.state.auth_resources = authentication
        event("api_started")
        try:
            yield
        finally:
            stack.close()
            event("api_stopped")

    app = FastAPI(
        title="FinSight AI API",
        version="0.0.0",
        debug=False,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/api/v1/openapi.json",
        redirect_slashes=False,
        responses={
            200: {"headers": RESPONSE_HEADERS},
            **{
                code: {"model": ErrorResponse, "headers": RESPONSE_HEADERS}
                for code in (404, 405, 422, 500)
            },
        },
    )
    app.add_middleware(AuthTransportMiddleware, settings=settings)
    app.add_middleware(RequestContextMiddleware)
    app.state.settings = settings
    app.state.dataset_file_slots = BoundedSemaphore(1)
    app.add_exception_handler(HTTPException, http_error)
    app.add_exception_handler(RequestValidationError, validation_error)
    app.include_router(router)
    app.include_router(auth_router)
    app.include_router(staff_router)
    app.include_router(branch_router)
    app.include_router(dataset_upload_router)
    app.include_router(dataset_preview_router)
    app.include_router(dataset_mapping_router)
    app.include_router(dataset_quality_router)
    app.include_router(dataset_import_router)
    app.include_router(dataset_reconciliation_router)
    app.include_router(data_release_router)
    app.include_router(release_publication_router)
    app.include_router(release_validation_router)
    app.include_router(jobs_router)
    app.add_exception_handler(SessionDenied, auth_denied)
    app.add_exception_handler(SessionError, auth_unavailable)
    app.add_exception_handler(AuthProtocolError, auth_forbidden)
    app.add_exception_handler(RateLimited, auth_limited)
    base_openapi = app.openapi

    def openapi():
        schema = base_openapi()
        schema.setdefault("components", {}).setdefault("securitySchemes", {})["SessionCookie"] = {
            "type": "apiKey",
            "in": "cookie",
            "name": "__Host-finsight-access",
            "description": (
                "Secure HttpOnly session cookie. Explicit local HTTP demo uses finsight_access."
            ),
        }
        return schema

    app.openapi = openapi
    return app
