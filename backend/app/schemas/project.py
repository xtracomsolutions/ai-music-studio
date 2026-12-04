import uuid
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, Field

from app.models.enums import JobStatus, ProjectStatus
from app.schemas.common import CleanStr, MusicalKey, NonEmptyStr, ORMModel, TimeSignature

Title = Annotated[NonEmptyStr, Field(max_length=200)]
Tempo = Annotated[float, Field(gt=0, le=400)]


class ProjectCreate(BaseModel):
    title: Title
    artist: Annotated[CleanStr, Field(max_length=200)] | None = None
    description: Annotated[CleanStr, Field(max_length=5000)] | None = None
    folder_id: uuid.UUID | None = None
    musical_key: MusicalKey | None = None
    tempo_bpm: Tempo | None = None
    time_signature: TimeSignature | None = None
    primary_instrument: Annotated[CleanStr, Field(max_length=60)] | None = None


class ProjectUpdate(BaseModel):
    """PATCH body. Only fields that are sent are changed; send null to clear an optional field."""

    title: Title | None = None
    artist: Annotated[CleanStr, Field(max_length=200)] | None = None
    description: Annotated[CleanStr, Field(max_length=5000)] | None = None
    folder_id: uuid.UUID | None = None
    musical_key: MusicalKey | None = None
    tempo_bpm: Tempo | None = None
    time_signature: TimeSignature | None = None
    primary_instrument: Annotated[CleanStr, Field(max_length=60)] | None = None
    is_favourite: bool | None = None


class ProjectOut(ORMModel):
    id: uuid.UUID
    title: str
    artist: str | None
    description: str | None
    status: ProjectStatus
    folder_id: uuid.UUID | None
    duplicated_from_id: uuid.UUID | None
    musical_key: str | None
    tempo_bpm: float | None
    time_signature: str | None
    primary_instrument: str | None
    is_favourite: bool
    last_opened_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ProjectDetail(ProjectOut):
    source_count: int
    track_count: int
    version_count: int
    export_count: int


class ProjectSort(StrEnum):
    UPDATED = "updated"
    CREATED = "created"
    TITLE = "title"
    OPENED = "opened"


class DuplicateRequest(BaseModel):
    title: Title | None = None


class FolderCreate(BaseModel):
    name: Annotated[NonEmptyStr, Field(max_length=120)]
    parent_id: uuid.UUID | None = None
    color: Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")] | None = None


class FolderUpdate(BaseModel):
    name: Annotated[NonEmptyStr, Field(max_length=120)] | None = None
    parent_id: uuid.UUID | None = None
    color: Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")] | None = None


class FolderOut(ORMModel):
    id: uuid.UUID
    name: str
    parent_id: uuid.UUID | None
    color: str | None
    project_count: int = 0
    created_at: datetime


class LibraryFacets(BaseModel):
    keys: list[str]
    instruments: list[str]


class LibraryOut(BaseModel):
    folders: list[FolderOut]
    facets: LibraryFacets
    total_projects: int
    favourite_count: int


class JobSummary(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    project_title: str
    status: JobStatus
    current_stage: str | None
    progress: int
    created_at: datetime


class SourceSummary(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    project_title: str
    kind: str
    original_filename: str | None
    duration_seconds: float | None
    created_at: datetime


class SheetSummary(BaseModel):
    id: uuid.UUID
    project_id: uuid.UUID
    project_title: str
    title: str
    kind: str
    updated_at: datetime


class StorageUsage(BaseModel):
    used_bytes: int
    quota_bytes: int
    source_bytes: int
    export_bytes: int


class DashboardStats(BaseModel):
    total_projects: int
    favourite_count: int
    ready_count: int
    processing_count: int


class DashboardOut(BaseModel):
    stats: DashboardStats
    recent_projects: list[ProjectOut]
    favourites: list[ProjectOut]
    processing_queue: list[JobSummary]
    recent_imports: list[SourceSummary]
    saved_sheet_music: list[SheetSummary]
    storage: StorageUsage


class InstrumentOut(ORMModel):
    id: uuid.UUID
    slug: str
    name: str
    family: str
    gm_program: int | None


class ProjectExportBundle(BaseModel):
    format: str = "ai-music-studio.project/v1"
    exported_at: datetime
    project: ProjectOut
    data: dict[str, Any]
