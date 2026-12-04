"""Enumerations shared by models and API schemas. Stored as VARCHAR + CHECK constraints."""

from enum import StrEnum

from sqlalchemy import Enum as SAEnum


class SubscriptionPlan(StrEnum):
    FREE = "free"
    PRO = "pro"
    TEAM = "team"


class SubscriptionStatus(StrEnum):
    ACTIVE = "active"
    TRIALING = "trialing"
    PAST_DUE = "past_due"
    CANCELLED = "cancelled"


class ProjectStatus(StrEnum):
    DRAFT = "draft"
    IMPORTING = "importing"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


class SourceKind(StrEnum):
    UPLOAD = "upload"
    YOUTUBE = "youtube"
    RECORDING = "recording"


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TrackRole(StrEnum):
    MELODY = "melody"
    BASS = "bass"
    HARMONY = "harmony"
    DRUMS = "drums"
    VOCALS = "vocals"
    OTHER = "other"


class SectionType(StrEnum):
    INTRO = "intro"
    VERSE = "verse"
    PRE_CHORUS = "pre_chorus"
    CHORUS = "chorus"
    BRIDGE = "bridge"
    INSTRUMENTAL = "instrumental"
    OUTRO = "outro"
    OTHER = "other"


class ExportFormat(StrEnum):
    PDF_SCORE = "pdf_score"
    PDF_LEAD_SHEET = "pdf_lead_sheet"
    PDF_CHORD_CHART = "pdf_chord_chart"
    MIDI = "midi"
    MUSICXML = "musicxml"
    MP3 = "mp3"
    WAV = "wav"


class ExportStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"
    FAILED = "failed"


class LogLevel(StrEnum):
    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class ChordNotation(StrEnum):
    LETTER = "letter"  # C D E F G A B
    SOLFEGE = "solfege"  # Do Re Mi Fa Sol La Si
    NASHVILLE = "nashville"


class EnharmonicPreference(StrEnum):
    AUTO = "auto"
    SHARPS = "sharps"
    FLATS = "flats"


class Theme(StrEnum):
    DARK = "dark"
    LIGHT = "light"
    SYSTEM = "system"


class PaperSize(StrEnum):
    A4 = "a4"
    LETTER = "letter"


def db_enum(enum_cls: type[StrEnum], name: str) -> SAEnum:
    """VARCHAR column with a CHECK constraint (no native PG enum: easier migrations)."""
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )
