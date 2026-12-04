from fastapi import APIRouter, Depends, Request, Response, status

from app.api.deps import CurrentAuth, CurrentUser, DbSession, auth_rate_limit
from app.core.config import get_settings
from app.core.rate_limit import client_ip
from app.models import User
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_session_cookie(response: Response, token: str, max_age: int) -> None:
    s = get_settings()
    response.set_cookie(
        s.session_cookie_name,
        token,
        max_age=max_age,
        httponly=True,
        secure=s.cookie_secure,
        samesite=s.cookie_samesite,
        path="/",
    )


def _issue(request: Request, response: Response, db: DbSession, user: User) -> AuthResponse:
    token, expires_at = auth_service.start_session(
        db, user, request.headers.get("user-agent"), client_ip(request)
    )
    _set_session_cookie(response, token, get_settings().access_token_ttl_minutes * 60)
    return AuthResponse(
        user=auth_service.to_user_out(user), access_token=token, expires_at=expires_at
    )


@router.post(
    "/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(auth_rate_limit)],
    summary="Create an account and start a session",
)
def register(
    body: RegisterRequest, request: Request, response: Response, db: DbSession
) -> AuthResponse:
    user = auth_service.register_user(db, body.email, body.password, body.display_name)
    return _issue(request, response, db, user)


@router.post(
    "/login",
    response_model=AuthResponse,
    dependencies=[Depends(auth_rate_limit)],
    summary="Sign in with email and password",
)
def login(body: LoginRequest, request: Request, response: Response, db: DbSession) -> AuthResponse:
    user = auth_service.authenticate(db, body.email, body.password)
    return _issue(request, response, db, user)


@router.post(
    "/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke the current session"
)
def logout(ctx: CurrentAuth, db: DbSession, response: Response) -> Response:
    auth_service.revoke_session(db, ctx.session_id)
    response.status_code = status.HTTP_204_NO_CONTENT
    response.delete_cookie(get_settings().session_cookie_name, path="/")
    return response


@router.get("/me", response_model=UserOut, summary="The signed-in user")
def me(user: CurrentUser) -> UserOut:
    return auth_service.to_user_out(user)
