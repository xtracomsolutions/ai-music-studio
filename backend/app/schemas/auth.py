import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, EmailStr, Field

from app.models.enums import ChordNotation, EnharmonicPreference, PaperSize, SubscriptionPlan, Theme
from app.schemas.common import CleanStr, NonEmptyStr, ORMModel


def _password_strength(value: str) -> str:
    if not any(c.isalpha() for c in value) or not any(c.isdigit() for c in value):
        raise ValueError("must contain at least one letter and one number")
    return value


Password = Annotated[str, Field(min_length=8, max_length=128), AfterValidator(_password_strength)]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: Password
    display_name: Annotated[NonEmptyStr, Field(max_length=120)]


class LoginRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(min_length=1, max_length=128)]


class ProfileOut(ORMModel):
    display_name: str
    avatar_url: str | None
    bio: str | None
    primary_instrument: str | None


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    is_admin: bool
    created_at: datetime
    profile: ProfileOut
    plan: SubscriptionPlan


class AuthResponse(BaseModel):
    user: UserOut
    access_token: str
    token_type: str = "bearer"  # noqa: S105
    expires_at: datetime


class ProfileUpdate(BaseModel):
    display_name: Annotated[NonEmptyStr, Field(max_length=120)] | None = None
    bio: Annotated[CleanStr, Field(max_length=2000)] | None = None
    primary_instrument: Annotated[CleanStr, Field(max_length=60)] | None = None


class PreferencesOut(ORMModel):
    chord_notation: ChordNotation
    enharmonic_preference: EnharmonicPreference
    theme: Theme
    paper_size: PaperSize
    default_instrument_id: uuid.UUID | None
    source_audio_retention_days: int | None


class PreferencesUpdate(BaseModel):
    chord_notation: ChordNotation | None = None
    enharmonic_preference: EnharmonicPreference | None = None
    theme: Theme | None = None
    paper_size: PaperSize | None = None
    default_instrument_id: uuid.UUID | None = None
    source_audio_retention_days: Annotated[int, Field(ge=1, le=3650)] | None = None
