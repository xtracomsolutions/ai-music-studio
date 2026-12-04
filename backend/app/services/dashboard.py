from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import ExportedFile, Project, SheetMusic, SourceMedia, TranscriptionJob, User
from app.models.enums import JobStatus, ProjectStatus
from app.schemas.project import (
    DashboardOut,
    DashboardStats,
    JobSummary,
    ProjectOut,
    SheetSummary,
    SourceSummary,
    StorageUsage,
)


def storage_usage(db: Session, user: User) -> StorageUsage:
    owned = (Project.owner_id == user.id, Project.deleted_at.is_(None))
    source_bytes = (
        db.scalar(
            select(func.coalesce(func.sum(SourceMedia.size_bytes), 0))
            .join(Project, Project.id == SourceMedia.project_id)
            .where(*owned, SourceMedia.deleted_at.is_(None))
        )
        or 0
    )
    export_bytes = (
        db.scalar(
            select(func.coalesce(func.sum(ExportedFile.size_bytes), 0))
            .join(Project, Project.id == ExportedFile.project_id)
            .where(*owned, ExportedFile.deleted_at.is_(None))
        )
        or 0
    )
    quota = (
        user.subscription.storage_quota_bytes
        if user.subscription
        else get_settings().free_storage_quota_bytes
    )
    return StorageUsage(
        used_bytes=int(source_bytes) + int(export_bytes),
        quota_bytes=quota,
        source_bytes=int(source_bytes),
        export_bytes=int(export_bytes),
    )


def build_dashboard(db: Session, user: User) -> DashboardOut:
    owned = (Project.owner_id == user.id, Project.deleted_at.is_(None))

    def count(*extra: ColumnElement[bool]) -> int:
        return db.scalar(select(func.count()).select_from(Project).where(*owned, *extra)) or 0

    recent = db.scalars(
        select(Project).where(*owned).order_by(Project.updated_at.desc()).limit(6)
    ).all()
    favourites = db.scalars(
        select(Project)
        .where(*owned, Project.is_favourite.is_(True))
        .order_by(Project.updated_at.desc())
        .limit(6)
    ).all()
    jobs = db.execute(
        select(TranscriptionJob, Project.title)
        .join(Project, Project.id == TranscriptionJob.project_id)
        .where(*owned, TranscriptionJob.status.in_([JobStatus.QUEUED, JobStatus.RUNNING]))
        .order_by(TranscriptionJob.created_at)
        .limit(10)
    ).all()
    imports = db.execute(
        select(SourceMedia, Project.title)
        .join(Project, Project.id == SourceMedia.project_id)
        .where(*owned, SourceMedia.deleted_at.is_(None))
        .order_by(SourceMedia.created_at.desc())
        .limit(6)
    ).all()
    sheets = db.execute(
        select(SheetMusic, Project.title)
        .join(Project, Project.id == SheetMusic.project_id)
        .where(*owned)
        .order_by(SheetMusic.updated_at.desc())
        .limit(6)
    ).all()

    return DashboardOut(
        stats=DashboardStats(
            total_projects=count(),
            favourite_count=count(Project.is_favourite.is_(True)),
            ready_count=count(Project.status == ProjectStatus.READY),
            processing_count=count(
                Project.status.in_([ProjectStatus.IMPORTING, ProjectStatus.PROCESSING])
            ),
        ),
        recent_projects=[ProjectOut.model_validate(p) for p in recent],
        favourites=[ProjectOut.model_validate(p) for p in favourites],
        processing_queue=[
            JobSummary(
                id=j.id,
                project_id=j.project_id,
                project_title=title,
                status=j.status,
                current_stage=j.current_stage,
                progress=j.progress,
                created_at=j.created_at,
            )
            for j, title in jobs
        ],
        recent_imports=[
            SourceSummary(
                id=s.id,
                project_id=s.project_id,
                project_title=title,
                kind=s.kind.value,
                original_filename=s.original_filename,
                duration_seconds=s.duration_seconds,
                created_at=s.created_at,
            )
            for s, title in imports
        ],
        saved_sheet_music=[
            SheetSummary(
                id=s.id,
                project_id=s.project_id,
                project_title=title,
                title=s.title,
                kind=s.kind,
                updated_at=s.updated_at,
            )
            for s, title in sheets
        ],
        storage=storage_usage(db, user),
    )
