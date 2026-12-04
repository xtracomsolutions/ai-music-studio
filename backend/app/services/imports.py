"""Import Studio: uploads, recordings and YouTube links.

Upload flow: stream to a temp file (enforcing the size limit while reading), verify the real
format with ffprobe, check the storage quota, compute waveform peaks, copy to object storage,
then record a source_media row. The temp file is always removed.
"""

import hashlib
import logging
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import Project, SourceMedia, User, UserPreferences
from app.models.enums import SourceKind
from app.schemas.common import clean_text
from app.schemas.project import ProjectCreate
from app.services import audio, youtube
from app.services import projects as project_svc
from app.services.dashboard import storage_usage
from app.services.storage import get_storage, source_key, temp_dir

log = logging.getLogger(__name__)

ACCEPTED_EXTENSIONS = [
    ".mp3",
    ".wav",
    ".m4a",
    ".aac",
    ".flac",
    ".ogg",
    ".oga",
    ".opus",
    ".webm",
    ".aif",
    ".aiff",
    ".mp4",
]


async def _spool(upload: UploadFile) -> tuple[str, int, str]:
    """Write the upload to a temp file. Returns (path, size, sha256)."""
    limit = get_settings().max_upload_bytes
    digest = hashlib.sha256()
    size = 0
    path = os.path.join(temp_dir(), f"{uuid.uuid4()}.part")
    try:
        with open(path, "wb") as out:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    raise AppError(
                        413,
                        "file_too_large",
                        f"File is larger than the {limit // (1024 * 1024)} MB limit.",
                    )
                digest.update(chunk)
                out.write(chunk)
    except BaseException:
        Path(path).unlink(missing_ok=True)
        raise
    if size == 0:
        Path(path).unlink(missing_ok=True)
        raise AppError(422, "empty_file", "The file is empty.")
    return path, size, digest.hexdigest()


def _resolve_project(
    db: Session, user: User, project_id: uuid.UUID | None, title: str | None, fallback: str
) -> Project:
    if project_id is not None:
        return project_svc.get_owned_project(db, user, project_id)
    name = clean_text(title or "")[:200] or fallback[:200] or "Untitled song"
    return project_svc.create_project(db, user, ProjectCreate(title=name))


def _retention(db: Session, user: User) -> datetime | None:
    prefs = db.scalar(select(UserPreferences).where(UserPreferences.user_id == user.id))
    days = prefs.source_audio_retention_days if prefs else None
    return datetime.now(UTC) + timedelta(days=days) if days else None


def _title_from_filename(filename: str | None) -> str:
    stem = Path(filename or "").stem.replace("_", " ").replace("-", " ").strip()
    return " ".join(stem.split()).title() if stem else "Untitled song"


async def import_audio(
    db: Session,
    user: User,
    upload: UploadFile,
    *,
    kind: SourceKind,
    rights_confirmed: bool,
    project_id: uuid.UUID | None,
    title: str | None,
) -> tuple[Project, SourceMedia]:
    if not rights_confirmed:
        raise AppError(
            422,
            "rights_not_confirmed",
            "Please confirm you own this audio or are authorised to use it.",
        )
    # Fail fast on ownership before reading a large body.
    if project_id is not None:
        project_svc.get_owned_project(db, user, project_id)

    path, size, sha = await _spool(upload)
    try:
        info, peaks = audio.analyse(path)
        usage = storage_usage(db, user)
        if usage.used_bytes + size > usage.quota_bytes:
            raise AppError(
                413,
                "quota_exceeded",
                "This upload would exceed your storage quota. Delete some audio and try again.",
                details={"used_bytes": usage.used_bytes, "quota_bytes": usage.quota_bytes},
            )

        filename = clean_text(upload.filename or "")[:255] or None
        fallback = (
            f"Recording {datetime.now(UTC):%Y-%m-%d %H:%M}"
            if kind == SourceKind.RECORDING
            else _title_from_filename(filename)
        )
        project = _resolve_project(db, user, project_id, title, fallback)
        source = SourceMedia(
            id=uuid.uuid4(),
            project_id=project.id,
            uploaded_by_id=user.id,
            kind=kind,
            original_filename=filename,
            mime_type=info.mime_type,
            container_format=info.container,
            codec=info.codec,
            size_bytes=size,
            duration_seconds=info.duration_seconds,
            sample_rate=info.sample_rate,
            channels=info.channels,
            checksum_sha256=sha,
            waveform_peaks=peaks or None,
            rights_confirmed=True,
            retain_until=_retention(db, user),
        )
        source.storage_key = source_key(user.id, project.id, source.id, info.extension)
        get_storage().put_file(source.storage_key, path, info.mime_type)
        db.add(source)
        try:
            db.commit()
        except Exception:
            db.rollback()
            get_storage().delete(source.storage_key)
            raise
        db.refresh(source)
        db.refresh(project)
        return project, source
    finally:
        Path(path).unlink(missing_ok=True)


def import_youtube(
    db: Session, user: User, url: str, project_id: uuid.UUID | None, title: str | None = None
) -> tuple[Project, SourceMedia]:
    meta = youtube.fetch_metadata(url)
    if project_id is not None:
        project = project_svc.get_owned_project(db, user, project_id)
        existing = db.scalar(
            select(SourceMedia).where(
                SourceMedia.project_id == project.id,
                SourceMedia.youtube_video_id == meta.video_id,
                SourceMedia.deleted_at.is_(None),
            )
        )
        if existing is not None:
            raise ConflictError("This video is already linked to the project.")
    else:
        project = project_svc.create_project(
            db,
            user,
            ProjectCreate(
                title=(clean_text(title or "") or meta.title)[:200],
                artist=meta.channel[:200] if meta.channel else None,
            ),
        )
    source = SourceMedia(
        project_id=project.id,
        uploaded_by_id=user.id,
        kind=SourceKind.YOUTUBE,
        youtube_video_id=meta.video_id,
        duration_seconds=float(meta.duration_seconds) if meta.duration_seconds else None,
        external_metadata=meta.as_dict(),
        size_bytes=0,
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    db.refresh(project)
    return project, source


# ---- Sources ---------------------------------------------------------------------------


def get_owned_source(db: Session, user: User, source_id: uuid.UUID) -> SourceMedia:
    source = db.scalar(
        select(SourceMedia)
        .join(Project, Project.id == SourceMedia.project_id)
        .where(
            SourceMedia.id == source_id,
            SourceMedia.deleted_at.is_(None),
            Project.owner_id == user.id,
            Project.deleted_at.is_(None),
        )
    )
    if source is None:
        raise NotFoundError("Source")
    return source


def list_sources(db: Session, user: User, project_id: uuid.UUID) -> list[SourceMedia]:
    project = project_svc.get_owned_project(db, user, project_id)
    return list(
        db.scalars(
            select(SourceMedia)
            .where(SourceMedia.project_id == project.id, SourceMedia.deleted_at.is_(None))
            .order_by(SourceMedia.created_at.desc())
        )
    )


def purge_source(db: Session, source: SourceMedia) -> None:
    """Delete the stored bytes and soft-delete the row (the audit row remains)."""
    if source.storage_key:
        try:
            get_storage().delete(source.storage_key)
        except Exception:  # storage outage: keep the key so cleanup retries later
            log.exception("Failed to delete %s", source.storage_key)
            source.deleted_at = datetime.now(UTC)
            db.commit()
            return
    source.storage_key = None
    source.size_bytes = 0
    source.waveform_peaks = None
    source.deleted_at = datetime.now(UTC)
    db.commit()


def delete_source(db: Session, user: User, source_id: uuid.UUID) -> None:
    purge_source(db, get_owned_source(db, user, source_id))
