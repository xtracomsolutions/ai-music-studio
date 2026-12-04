import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import default_rate_limit
from app.api.routes import auth, health, imports, library, projects, transcriptions, users
from app.core.config import get_settings
from app.core.errors import register_error_handlers

API_DESCRIPTION = """
AI Music Studio API. All endpoints live under `/api`.

Authentication uses an HttpOnly session cookie (`ams_session`) set by `/api/auth/login` and
`/api/auth/register`. Non-browser clients can send the returned `access_token` as
`Authorization: Bearer <token>` instead.

Errors always have the shape `{"error": {"code": str, "message": str, "details": any}}`.
"""


log = logging.getLogger(__name__)


async def _cleanup_loop(interval_minutes: int) -> None:
    from app.db.session import SessionLocal
    from app.tasks.cleanup import run_cleanup

    while True:
        await asyncio.sleep(interval_minutes * 60)
        try:

            def job() -> None:
                with SessionLocal() as db:
                    log.info("Cleanup: %s", run_cleanup(db))

            await asyncio.to_thread(job)
        except Exception:
            log.exception("Cleanup run failed")


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    from app.services.storage import get_storage

    settings = get_settings()
    get_storage()  # fail fast on bad storage configuration
    task = None
    if settings.cleanup_interval_minutes > 0 and settings.environment != "test":
        task = asyncio.create_task(_cleanup_loop(settings.cleanup_interval_minutes))
    yield
    if task:
        task.cancel()


def create_app() -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=logging.DEBUG if settings.debug else logging.INFO)

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description=API_DESCRIPTION,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    register_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
    )

    @app.middleware("http")
    async def security_headers(request, call_next):  # type: ignore[no-untyped-def]
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=63072000; includeSubDomains"
            )
        return response

    api = APIRouter(prefix="/api", dependencies=[Depends(default_rate_limit)])
    for module in (health, auth, users, projects, library, imports, transcriptions):
        api.include_router(module.router)
    app.include_router(api)
    return app


app = create_app()
