import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ConflictError, UnauthorizedError
from app.core.security import create_access_token, hash_password, verify_password
from app.models import AuthSession, Subscription, User, UserPreferences, UserProfile
from app.models.enums import SubscriptionPlan
from app.schemas.auth import ProfileOut, UserOut

# Used to equalise timing when the email does not exist.
_DUMMY_HASH = hash_password("timing-equaliser-not-a-real-password-1")


def normalise_email(email: str) -> str:
    return email.strip().lower()


def register_user(db: Session, email: str, password: str, display_name: str) -> User:
    email = normalise_email(email)
    if db.scalar(select(func.count()).select_from(User).where(User.email == email)):
        raise ConflictError("An account with this email already exists")
    user = User(email=email, password_hash=hash_password(password))
    user.profile = UserProfile(display_name=display_name)
    user.preferences = UserPreferences()
    user.subscription = Subscription(
        plan=SubscriptionPlan.FREE,
        storage_quota_bytes=get_settings().free_storage_quota_bytes,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:  # concurrent registration with the same email
        db.rollback()
        raise ConflictError("An account with this email already exists") from exc
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User:
    user = db.scalar(
        select(User).where(User.email == normalise_email(email), User.deleted_at.is_(None))
    )
    if user is None:
        verify_password(password, _DUMMY_HASH)
        raise UnauthorizedError("Incorrect email or password")
    if not verify_password(password, user.password_hash) or not user.is_active:
        raise UnauthorizedError("Incorrect email or password")
    return user


def start_session(
    db: Session, user: User, user_agent: str | None, ip: str | None
) -> tuple[str, datetime]:
    session_id = uuid.uuid4()
    token, expires_at = create_access_token(user.id, session_id)
    db.add(
        AuthSession(
            id=session_id,
            user_id=user.id,
            expires_at=expires_at,
            user_agent=(user_agent or "")[:512] or None,
            ip_address=ip,
        )
    )
    user.last_login_at = datetime.now(UTC)
    db.commit()
    return token, expires_at


def revoke_session(db: Session, session_id: uuid.UUID) -> None:
    session = db.get(AuthSession, session_id)
    if session is not None and session.revoked_at is None:
        session.revoked_at = datetime.now(UTC)
        db.commit()


def to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        is_admin=user.is_admin,
        created_at=user.created_at,
        profile=ProfileOut.model_validate(user.profile),
        plan=user.subscription.plan if user.subscription else SubscriptionPlan.FREE,
    )
