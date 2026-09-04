"""MDT platform API application entrypoint."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import (
    admin,
    agents,
    analytics,
    audit,
    auth,
    configuration,
    evaluation,
    health,
    mdt,
    research,
)
from app.bootstrap import bootstrap
from app.core.config import Settings, get_settings
from app.core.db import SessionLocal, init_db
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging

settings: Settings = get_settings()
logger = logging.getLogger("mdt")

CONSOLE_DIR = Path(__file__).resolve().parent.parent.parent / "web" / "console"


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging(level="DEBUG" if settings.environment == "dev" else "INFO")
    for noisy in ("aiosqlite", "sqlalchemy.engine", "httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    await init_db()
    async with SessionLocal() as session:
        try:
            summary = await bootstrap(session)
            await session.commit()
            logger.info("Bootstrap complete: %s", summary)
        except Exception as exc:  # pragma: no cover - startup diagnostics
            logger.exception("Bootstrap failed: %s", exc)
    if settings.environment != "dev" and not settings.model_provider_configured:
        logger.warning(
            "MDT_MODEL_PROVIDER is not configured. MDT sessions will be refused until "
            "server-side model credentials are provided."
        )
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=(
            "Controlled multidisciplinary multi-agent clinical reasoning platform. "
            "AI-assisted clinical decision support and research software - not an "
            "autonomous diagnostic device."
        ),
        lifespan=lifespan,
    )
    register_exception_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.api_prefix
    app.include_router(health.router, prefix=prefix)
    app.include_router(auth.router, prefix=prefix)
    app.include_router(configuration.router, prefix=prefix)
    app.include_router(agents.router, prefix=prefix)
    app.include_router(mdt.router, prefix=prefix)
    app.include_router(evaluation.router, prefix=prefix)
    app.include_router(analytics.router, prefix=prefix)
    app.include_router(admin.router, prefix=prefix)
    app.include_router(audit.router, prefix=prefix)
    app.include_router(research.router, prefix=prefix)

    if CONSOLE_DIR.exists():
        app.mount("/console", StaticFiles(directory=str(CONSOLE_DIR), html=True), name="console")

        @app.get("/", include_in_schema=False)
        async def root() -> RedirectResponse:
            return RedirectResponse(url="/console/index.html")

        @app.get("/console", include_in_schema=False)
        async def console_index() -> FileResponse:
            return FileResponse(CONSOLE_DIR / "index.html")

    return app


app = create_app()
