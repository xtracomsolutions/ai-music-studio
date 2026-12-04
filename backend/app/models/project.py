import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import ProjectStatus, db_enum

if TYPE_CHECKING:
    from app.models.media import SourceMedia, TranscriptionJob
    from app.models.music import MusicalTrack
    from app.models.user import User
    from app.models.versioning import ExportedFile, ProjectVersion


class LibraryFolder(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "library_folders"
    __table_args__ = (Index("ix_library_folders_owner_parent", "owner_id", "parent_id"),)

    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    parent_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("library_folders.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(120))
    color: Mapped[str | None] = mapped_column(String(16))


class Project(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "projects"
    __table_args__ = (
        Index("ix_projects_owner_updated", "owner_id", "updated_at"),
        Index("ix_projects_owner_favourite", "owner_id", "is_favourite"),
        Index("ix_projects_owner_key", "owner_id", "musical_key"),
        CheckConstraint("tempo_bpm IS NULL OR (tempo_bpm > 0 AND tempo_bpm <= 400)", "tempo"),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    folder_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("library_folders.id", ondelete="SET NULL"), index=True
    )
    duplicated_from_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(200))
    artist: Mapped[str | None] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ProjectStatus] = mapped_column(
        db_enum(ProjectStatus, "project_status"), default=ProjectStatus.DRAFT
    )
    musical_key: Mapped[str | None] = mapped_column(String(16))  # e.g. "C", "F#m", "Bb"
    tempo_bpm: Mapped[float | None] = mapped_column(Float)
    time_signature: Mapped[str | None] = mapped_column(String(8))  # e.g. "4/4"
    primary_instrument: Mapped[str | None] = mapped_column(String(60))
    is_favourite: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    last_opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    owner: Mapped["User"] = relationship(back_populates="projects")
    folder: Mapped[LibraryFolder | None] = relationship()
    source_media: Mapped[list["SourceMedia"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    transcription_jobs: Mapped[list["TranscriptionJob"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    tracks: Mapped[list["MusicalTrack"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="MusicalTrack.position"
    )
    versions: Mapped[list["ProjectVersion"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    exports: Mapped[list["ExportedFile"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
