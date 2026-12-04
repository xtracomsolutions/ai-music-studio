import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.enums import JobStatus, LogLevel, TrackRole
from app.schemas.common import ORMModel


class TranscriptionCreate(BaseModel):
    project_id: uuid.UUID
    source_id: uuid.UUID | None = Field(
        default=None, description="Audio source to transcribe. Defaults to the newest upload."
    )
    lyrics: bool = Field(default=False, description="Also transcribe lyrics with Whisper.")
    lyrics_permitted: bool = Field(
        default=False,
        description="Required with `lyrics`: the user may store this song's lyrics.",
    )


class TranscriptionConfig(BaseModel):
    lyrics_provider: str  # local | openai | none
    lyrics_available: bool
    lyrics_unavailable_reason: str | None
    whisper_model: str | None


class LyricOut(ORMModel):
    id: uuid.UUID
    text: str
    start_beat: float | None
    language: str | None
    source: str
    section_id: uuid.UUID | None


class StageOut(BaseModel):
    key: str
    label: str
    status: str  # pending | running | done | failed
    started_at: datetime | None = None
    finished_at: datetime | None = None
    seconds: float | None = None


class TranscriptionOut(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    source_media_id: uuid.UUID | None
    status: JobStatus
    current_stage: str | None
    progress: int
    attempt: int
    max_attempts: int
    cancel_requested: bool
    error_message: str | None
    stages: list[StageOut] | None
    result: dict[str, Any] | None
    confidence: float | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ProcessingLogOut(ORMModel):
    id: uuid.UUID
    stage: str
    level: LogLevel
    message: str
    details: dict[str, Any] | None
    created_at: datetime


class TranscriptionDetail(TranscriptionOut):
    logs: list[ProcessingLogOut]


class AnalysisOut(ORMModel):
    id: uuid.UUID
    job_id: uuid.UUID | None
    duration_seconds: float | None
    tempo_bpm: float | None
    tempo_confidence: float | None
    musical_key: str | None
    key_confidence: float | None
    time_signature: str | None
    time_signature_confidence: float | None
    loudness_lufs: float | None
    overall_confidence: float | None
    beat_times: list[float] | None
    features: dict[str, Any] | None
    created_at: datetime


class NoteOut(ORMModel):
    id: uuid.UUID
    pitch: int
    start_beat: float
    duration_beats: float
    velocity: int
    confidence: float | None
    spelling: str | None


class TrackOut(ORMModel):
    id: uuid.UUID
    name: str
    role: TrackRole
    position: int
    midi_channel: int
    clef: str | None
    volume: float
    pan: float
    is_muted: bool
    is_solo: bool
    instrument_id: uuid.UUID | None
    job_id: uuid.UUID | None
    confidence: float | None
    notes: list[NoteOut]


class ChordOut(ORMModel):
    id: uuid.UUID
    start_beat: float
    duration_beats: float
    symbol: str
    root: str
    quality: str
    bass: str | None
    confidence: float | None
    is_user_edited: bool
    section_id: uuid.UUID | None
