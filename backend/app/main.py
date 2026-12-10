"""FastAPI application entrypoint.

Wires the feature routers into a single app. Cross-cutting concerns live in their
own modules (session auth behind get_request_context, logging, redaction and
error handlers in app.security.logs); keep this file to app assembly only.

Run locally with:  uvicorn app.main:app --reload
"""
import asyncio
import contextlib
import os

from fastapi import FastAPI

from app.documents import (
    analyses,
    certificates,
    diagnostics,
    other_med_info,
    patient_info,
    prescriptions,
)
from app.auth.router import router as auth_router
from app.auth.mailer import dev_router as email_dev_router, mock_enabled as email_mock_enabled
from app.auth import oauth as external_auth
from app.auth.oauth_router import dev_router as oauth_dev_router, router as oauth_router
from app.caregivers.router import router as caregivers_router
from app.documents import router as documents_router
from app.exports import router as exports_router
from app.exports.service import cleanup_periodically
from app.institutions.router import router as institutions_router
from app.ocr.router import router as ocr_router
from app.security import headers, logs

API_PREFIX = "/api/v1"

@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    # Expired export files are deleted every few minutes (Story 2.9). Skipped when no
    # database is configured (unit tests import the app without one).
    task = None
    if os.getenv("DATABASE_URL_ASYNC"):
        task = asyncio.create_task(cleanup_periodically())
    yield
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task


def create_app() -> FastAPI:
    logs.configure_logging()
    # The interactive API docs map every endpoint for an attacker; development only.
    docs = {} if not headers.is_production() else {"docs_url": None, "redoc_url": None, "openapi_url": None}
    app = FastAPI(title="MedVault API", lifespan=lifespan, **docs)
    logs.install(app)
    headers.install(app)

    # Every API route lives under one prefix, so the browser (through the Vite proxy)
    # and API clients such as Postman call the very same URLs.
    routers = [
        auth_router,
        oauth_router,
        documents_router.router,
        diagnostics.router,
        prescriptions.router,
        certificates.router,
        analyses.router,
        other_med_info.router,
        patient_info.router,
        caregivers_router,
        exports_router.router,
        institutions_router,
        ocr_router,
    ]
    if email_mock_enabled():
        routers.append(email_dev_router)
    if external_auth.mock_enabled():
        routers.append(oauth_dev_router)
    for router in routers:
        app.include_router(router, prefix=API_PREFIX)

    @app.get("/health", tags=["meta"])
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
