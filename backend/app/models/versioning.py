import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import ExportFormat, ExportStatus, db_enum

if TYPE_CHECKING:
    from app.models.project import Project


class ProjectVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "project_versions"
    __table_args__ = (UniqueConstraint("project_id", "version_number", name="uq_project_version"),)

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    version_number: Mapped[int] = mapped_column(Integer)
    label: Mapped[str | None] = mapped_column(String(120))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    # Full snapshot of the shared musical representation at this point in time.
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)

    project: Mapped["Project"] = relationship(back_populates="versions")


class ExportedFile(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "exported_files"

    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    version_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("project_versions.id", ondelete="SET NULL")
    )
    format: Mapped[ExportFormat] = mapped_column(db_enum(ExportFormat, "export_format"))
    status: Mapped[ExportStatus] = mapped_column(
        db_enum(ExportStatus, "export_status"), default=ExportStatus.PENDING
    )
    storage_key: Mapped[str | None] = mapped_column(String(512))
    size_bytes: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    settings: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

    project: Mapped["Project"] = relationship(back_populates="exports")
