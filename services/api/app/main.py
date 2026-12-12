"""TourMind API.

Each feature has its own router in `app/routers/`; every route lives under /api.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from .config import Settings, get_settings
from .db import create_pool
from .routers import ALL_ROUTERS


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.pool = create_pool(settings.database_url)
        await app.state.pool.open(wait=False)
        try:
            yield
        finally:
            await app.state.pool.close()

    app = FastAPI(title="TourMind API", lifespan=lifespan)
    app.state.settings = settings
    for router in ALL_ROUTERS:
        app.include_router(router, prefix="/api")
    if settings.dev_tools:
        from .routers import dev
        app.include_router(dev.router)

    @app.get("/api/health", tags=["health"])
    def health() -> dict:
        return {"status": "ok", "service": "api", "demo_mode": settings.demo_mode}

    return app


app = create_app()
