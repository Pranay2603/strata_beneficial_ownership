"""Application entrypoint: lifecycle, error handling, routing, static serving."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import companies, entities, health, insights, meta
from app.config import get_settings
from app.db.driver import GraphClient
from app.errors import AppError

logger = logging.getLogger(__name__)

DESCRIPTION = """
Trace who ultimately owns and controls a company through layered corporate
structures, and screen the result against sanctions and PEP designations.

All data in the demo dataset is synthetic. Entity names are fictional.
"""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
    )

    client = GraphClient(settings)
    await client.connect()
    app.state.graph_client = client
    try:
        yield
    finally:
        await client.close()


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="Strata — Beneficial Ownership Explorer",
        description=DESCRIPTION,
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
    )

    # Only needed when the Vite dev server runs on its own port. In production
    # this process serves the frontend, so requests are same-origin.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    _register_error_handlers(app)

    for router in (
        health.router,
        entities.router,
        companies.router,
        insights.router,
        meta.router,
    ):
        app.include_router(router, prefix="/api")

    _mount_frontend(app, settings.web_dist_dir)
    return app


def _register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content=exc.to_payload())

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Normalised to the same envelope as AppError so the frontend has one
        # error shape to render rather than two.
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "invalid_request",
                    "message": "The request parameters are not valid.",
                    "details": {"issues": exc.errors()},
                }
            },
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        # Log the detail, return none of it: internals should not reach clients.
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={
                "error": {"code": "internal_error", "message": "Something went wrong."}
            },
        )


def _mount_frontend(app: FastAPI, dist_dir: Path) -> None:
    """Serve the built frontend from the API process.

    One origin means no CORS configuration in production and one URL to deploy.
    When ``web/dist`` is absent — during backend-only development — the API runs
    on its own and the Vite dev server handles the frontend.
    """
    index_file = dist_dir / "index.html"
    if not index_file.is_file():
        logger.info("No frontend build at %s; serving API only.", dist_dir)
        return

    assets_dir = dist_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_spa(full_path: str) -> FileResponse:
        # Registered after the API routers, so /api/* never reaches this.
        # Client-side routes have no file on disk and fall through to index.html.
        candidate = (dist_dir / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(dist_dir.resolve()):
            return FileResponse(candidate)
        return FileResponse(index_file)


app = create_app()
