import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_KEY_RE = re.compile(r"^[A-G](#|b)?m?$")
_TIME_SIG_RE = re.compile(r"^(\d{1,2})/(1|2|4|8|16|32)$")


def clean_text(value: str) -> str:
    """Strip control characters and surrounding whitespace (input sanitisation)."""
    return _CONTROL_CHARS.sub("", value).strip()


def _non_empty(value: str) -> str:
    value = clean_text(value)
    if not value:
        raise ValueError("must not be empty")
    return value


def _musical_key(value: str) -> str:
    value = value.strip()
    if not _KEY_RE.match(value):
        raise ValueError("must be a key such as C, F#, Bb, Am or C#m")
    return value


def _time_signature(value: str) -> str:
    value = value.strip()
    match = _TIME_SIG_RE.match(value)
    if not match or not 1 <= int(match.group(1)) <= 32:
        raise ValueError("must be a time signature such as 4/4, 3/4 or 6/8")
    return value


CleanStr = Annotated[str, AfterValidator(clean_text)]
NonEmptyStr = Annotated[str, AfterValidator(_non_empty)]
MusicalKey = Annotated[str, AfterValidator(_musical_key)]
TimeSignature = Annotated[str, AfterValidator(_time_signature)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int
