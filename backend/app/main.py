import logging

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.deps import default_rate_limit
from app.api.routes import auth, health, library, projects, users
from app.core.config import get_settings
from app.core.errors import register_error_handlers

API_DESCRIPTION = """
AI Music Studio API. All endpoints live under `/api`.

Authentication uses an HttpOnly session cookie (`ams_session`) set by `/api/auth/login` and
`/api/auth/register`. Non-browser clients can send the returned `access_token` as
`Authorization: Bearer <token>` instead.

Errors always have the shape `{"error": {"code": str, "message": str, "details": any}}`.
"""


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
    for module in (health, auth, users, projects, library):
        api.include_router(module.router)
    app.include_router(api)
    return app


app = create_app()
