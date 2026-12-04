import uuid
from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, Field

from app.models.enums import SourceKind
from app.schemas.common import ORMModel
from app.schemas.project import ProjectDetail


class SourceOut(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    kind: SourceKind
    original_filename: str | None
    mime_type: str | None
    container_format: str | None
    codec: str | None
    size_bytes: int
    duration_seconds: float | None
    sample_rate: int | None
    channels: int | None
    youtube_video_id: str | None
    external_metadata: dict[str, Any] | None
    waveform_peaks: list[float] | None
    rights_confirmed: bool
    retain_until: datetime | None
    created_at: datetime


class ImportResult(BaseModel):
    project: ProjectDetail
    source: SourceOut


class YouTubeRequest(BaseModel):
    url: Annotated[str, Field(min_length=1, max_length=500)]


class YouTubeImportRequest(YouTubeRequest):
    project_id: uuid.UUID | None = None
    title: Annotated[str, Field(max_length=200)] | None = None


class YouTubeMetadataOut(BaseModel):
    video_id: str
    url: str
    title: str
    channel: str | None
    thumbnail_url: str | None
    duration_seconds: int | None
    embeddable: bool
    source: str


class SignedUrlOut(BaseModel):
    url: str
    expires_at: datetime


class ImportLimits(BaseModel):
    max_upload_bytes: int
    max_audio_duration_seconds: int
    accepted_extensions: list[str]
    youtube_metadata_source: str
