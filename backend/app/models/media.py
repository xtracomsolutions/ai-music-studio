import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import JobStatus, LogLevel, SourceKind, db_enum

if TYPE_CHECKING:
    from app.models.project import Project


class SourceMedia(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    """An audio source attached to a project. Bytes live in object storage, never in Postgres."""

    __tablename__ = "source_media"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    kind: Mapped[SourceKind] = mapped_column(db_enum(SourceKind, "source_kind"))
    original_filename: Mapped[str | None] = mapped_column(String(255))
    mime_type: Mapped[str | None] = mapped_column(String(100))
    container_format: Mapped[str | None] = mapped_column(String(32))  # as detected by ffprobe
    codec: Mapped[str | None] = mapped_column(String(32))
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    sample_rate: Mapped[int | None] = mapped_column(Integer)
    channels: Mapped[int | None] = mapped_column(Integer)
    storage_key: Mapped[str | None] = mapped_column(String(512))
    checksum_sha256: Mapped[str | None] = mapped_column(String(64))
    youtube_video_id: Mapped[str | None] = mapped_column(String(32))
    external_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Normalised peak amplitudes (0..1) for drawing the waveform without the audio itself.
    waveform_peaks: Mapped[list[float] | None] = mapped_column(JSONB)
    # The user confirmed they are authorised to use this audio.
    rights_confirmed: Mapped[bool] = mapped_column(default=False, server_default="false")
    retain_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    project: Mapped["Project"] = relationship(back_populates="source_media")


class TranscriptionJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """One run of the transcription pipeline. Retrying reuses the same row (attempt + 1)."""

    __tablename__ = "transcription_jobs"
    __table_args__ = (
        Index("ix_transcription_jobs_status_created", "status", "created_at"),
        CheckConstraint("progress >= 0 AND progress <= 100", "progress_range"),
        # At most one queued or running job per project.
        Index(
            "uq_transcription_jobs_active_project",
            "project_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    source_media_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("source_media.id", ondelete="SET NULL")
    )
    status: Mapped[JobStatus] = mapped_column(
        db_enum(JobStatus, "job_status"), default=JobStatus.QUEUED
    )
    current_stage: Mapped[str | None] = mapped_column(String(64))
    progress: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    attempt: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    options: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    requested_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, server_default="3")
    cancel_requested: Mapped[bool] = mapped_column(default=False, server_default="false")
    # Liveness: the worker updates this while it runs the job; stale jobs are re-queued.
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    worker_id: Mapped[str | None] = mapped_column(String(64))
    # [{key, label, status, started_at, finished_at, seconds}] for the progress UI.
    stages: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    # Summary of the results: counts, artifact storage keys, confidence breakdown.
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    confidence: Mapped[float | None] = mapped_column(Float)

    project: Mapped["Project"] = relationship(back_populates="transcription_jobs")
    logs: Mapped[list["ProcessingLog"]] = relationship(
        back_populates="job", cascade="all, delete-orphan", order_by="ProcessingLog.created_at"
    )


class ProcessingLog(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "processing_logs"

    job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transcription_jobs.id", ondelete="CASCADE"), index=True
    )
    stage: Mapped[str] = mapped_column(String(64))
    level: Mapped[LogLevel] = mapped_column(db_enum(LogLevel, "log_level"), default=LogLevel.INFO)
    message: Mapped[str] = mapped_column(Text)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    job: Mapped[TranscriptionJob] = relationship(back_populates="logs")


class AudioAnalysis(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "audio_analysis"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    job_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("transcription_jobs.id", ondelete="SET NULL"), unique=True
    )
    duration_seconds: Mapped[float | None] = mapped_column(Float)
    tempo_bpm: Mapped[float | None] = mapped_column(Float)
    tempo_confidence: Mapped[float | None] = mapped_column(Float)
    musical_key: Mapped[str | None] = mapped_column(String(16))
    key_confidence: Mapped[float | None] = mapped_column(Float)
    time_signature: Mapped[str | None] = mapped_column(String(8))
    time_signature_confidence: Mapped[float | None] = mapped_column(Float)
    loudness_lufs: Mapped[float | None] = mapped_column(Float)
    overall_confidence: Mapped[float | None] = mapped_column(Float)
    beat_times: Mapped[list[float] | None] = mapped_column(JSONB)
    features: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
