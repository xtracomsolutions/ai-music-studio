from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession
from app.core.errors import NotFoundError
from app.models import Instrument, UserPreferences
from app.schemas.auth import PreferencesOut, PreferencesUpdate, ProfileUpdate, UserOut
from app.schemas.project import InstrumentOut
from app.services.auth import to_user_out

router = APIRouter(tags=["Account"])


@router.patch("/users/me", response_model=UserOut, summary="Update your profile")
def update_profile(body: ProfileUpdate, user: CurrentUser, db: DbSession) -> UserOut:
    for field, value in body.model_dump(exclude_unset=True).items():
        if field == "display_name" and value is None:
            continue
        setattr(user.profile, field, value)
    db.commit()
    db.refresh(user)
    return to_user_out(user)


def _prefs(user: CurrentUser, db: DbSession) -> UserPreferences:
    if user.preferences is None:
        user.preferences = UserPreferences()
        db.commit()
    return user.preferences


@router.get(
    "/users/me/preferences", response_model=PreferencesOut, summary="Your studio preferences"
)
def get_preferences(user: CurrentUser, db: DbSession) -> UserPreferences:
    return _prefs(user, db)


@router.patch(
    "/users/me/preferences", response_model=PreferencesOut, summary="Update studio preferences"
)
def update_preferences(
    body: PreferencesUpdate, user: CurrentUser, db: DbSession
) -> UserPreferences:
    prefs = _prefs(user, db)
    changes = body.model_dump(exclude_unset=True)
    nullable = {"default_instrument_id", "source_audio_retention_days"}
    if (iid := changes.get("default_instrument_id")) is not None and db.get(
        Instrument, iid
    ) is None:
        raise NotFoundError("Instrument")
    for field, value in changes.items():
        if value is None and field not in nullable:
            continue
        setattr(prefs, field, value)
    db.commit()
    db.refresh(prefs)
    return prefs


@router.get("/instruments", response_model=list[InstrumentOut], summary="Playback instruments")
def list_instruments(_: CurrentUser, db: DbSession) -> list[Instrument]:
    return list(
        db.scalars(
            select(Instrument).where(Instrument.is_active.is_(True)).order_by(Instrument.name)
        )
    )
