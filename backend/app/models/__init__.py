"""Import every model so Alembic and the mapper registry see them."""

from app.models.media import AudioAnalysis, ProcessingLog, SourceMedia, TranscriptionJob
from app.models.music import (
    ChordProgression,
    Instrument,
    Lyric,
    MusicalNote,
    MusicalTrack,
    SheetMusic,
    SongSection,
)
from app.models.project import LibraryFolder, Project
from app.models.user import AuthSession, Subscription, User, UserPreferences, UserProfile
from app.models.versioning import ExportedFile, ProjectVersion

__all__ = [
    "AudioAnalysis",
    "AuthSession",
    "ChordProgression",
    "ExportedFile",
    "Instrument",
    "LibraryFolder",
    "Lyric",
    "MusicalNote",
    "MusicalTrack",
    "ProcessingLog",
    "Project",
    "ProjectVersion",
    "SheetMusic",
    "SongSection",
    "SourceMedia",
    "Subscription",
    "TranscriptionJob",
    "User",
    "UserPreferences",
    "UserProfile",
]
