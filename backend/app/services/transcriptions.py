"""Transcription jobs: create, read, retry, cancel, results, and the job queue itself.

The queue is the `transcription_jobs` table. Workers claim the oldest queued job with
`SELECT ... FOR UPDATE SKIP LOCKED`, so several workers never take the same job, a job is
never lost if a worker dies (it is re-queued when its heartbeat goes stale) and no extra
broker is needed. Enqueueing happens in the same transaction as the API request.
"""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.errors import AppError, ConflictError, NotFoundError
from app.models import (
    AudioAnalysis,
    ChordProgression,
    Lyric,
    MusicalTrack,
    ProcessingLog,
    Project,
    SourceMedia,
    TranscriptionJob,
    User,
)
from app.models.enums import JobStatus, LogLevel, ProjectStatus, SourceKind
from app.pipeline import lyrics as lyrics_stage
from app.pipeline.runner import initial_stages
from app.services import projects as project_svc

ACTIVE = (JobStatus.QUEUED, JobStatus.RUNNING)


def _now() -> datetime:
    return datetime.now(UTC)


def get_owned_job(db: Session, user: User, job_id: uuid.UUID) -> TranscriptionJob:
    job = db.scalar(
        select(TranscriptionJob)
        .join(Project, Project.id == TranscriptionJob.project_id)
        .where(
            TranscriptionJob.id == job_id,
            Project.owner_id == user.id,
            Project.deleted_at.is_(None),
        )
    )
    if job is None:
        raise NotFoundError("Transcription")
    return job


def _pick_source(db: Session, project: Project, source_id: uuid.UUID | None) -> SourceMedia:
    query = select(SourceMedia).where(
        SourceMedia.project_id == project.id,
        SourceMedia.deleted_at.is_(None),
        SourceMedia.kind != SourceKind.YOUTUBE,
        SourceMedia.storage_key.is_not(None),
    )
    if source_id is not None:
        source = db.scalar(query.where(SourceMedia.id == source_id))
        if source is None:
            exists = db.scalar(
                select(SourceMedia.id).where(
                    SourceMedia.id == source_id,
                    SourceMedia.project_id == project.id,
                    SourceMedia.deleted_at.is_(None),
                )
            )
            if exists:
                raise AppError(
                    422,
                    "source_not_transcribable",
                    "YouTube links have no audio to transcribe. Upload an authorised copy "
                    "of the audio or record it.",
                )
            raise NotFoundError("Source")
        return source
    source = db.scalar(query.order_by(SourceMedia.created_at.desc()).limit(1))
    if source is None:
        raise AppError(
            422,
            "no_audio",
            "This project has no uploaded or recorded audio to transcribe yet.",
        )
    return source


def _log(db: Session, job: TranscriptionJob, message: str, level: LogLevel = LogLevel.INFO) -> None:
    db.add(ProcessingLog(job_id=job.id, stage="job", level=level, message=message))


def create_job(
    db: Session,
    user: User,
    project_id: uuid.UUID,
    source_id: uuid.UUID | None,
    lyrics: bool = False,
    lyrics_permitted: bool = False,
) -> TranscriptionJob:
    project = project_svc.get_owned_project(db, user, project_id)
    source = _pick_source(db, project, source_id)
    if not source.rights_confirmed:
        raise AppError(
            422, "rights_not_confirmed", "Confirm you are authorised to use this audio first."
        )
    options: dict[str, object] = {}
    if lyrics:
        _, available, reason = lyrics_stage.availability()
        if not available:
            raise AppError(422, "lyrics_unavailable", reason or "Lyrics are not available")
        if not lyrics_permitted:
            raise AppError(
                422,
                "lyrics_permission_required",
                "Confirm you have permission to store this song's lyrics.",
            )
        options = {"lyrics": True, "lyrics_permitted": True}
    job = TranscriptionJob(
        project_id=project.id,
        source_media_id=source.id,
        requested_by_id=user.id,
        status=JobStatus.QUEUED,
        progress=0,
        attempt=1,
        max_attempts=get_settings().job_max_attempts,
        stages=initial_stages(options),
        options=options,
    )
    db.add(job)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A transcription is already queued or running for this project"
        ) from exc
    project.status = ProjectStatus.PROCESSING
    _log(db, job, f"Queued: {source.original_filename or source.kind.value}")
    db.commit()
    db.refresh(job)
    return job


def retry_job(db: Session, user: User, job_id: uuid.UUID) -> TranscriptionJob:
    """Run a failed or cancelled job again: same job, same project, nothing duplicated."""
    job = get_owned_job(db, user, job_id)
    if job.status not in (JobStatus.FAILED, JobStatus.CANCELLED):
        raise ConflictError("Only failed or cancelled transcriptions can be retried")
    project = db.get(Project, job.project_id)
    assert project is not None
    source = db.get(SourceMedia, job.source_media_id) if job.source_media_id else None
    if source is None or source.deleted_at is not None or not source.storage_key:
        raise AppError(
            422,
            "source_missing",
            "The audio for this transcription was deleted. Upload it again to transcribe.",
        )
    job.attempt += 1
    job.max_attempts = job.attempt + get_settings().job_max_attempts - 1
    job.status = JobStatus.QUEUED
    job.progress = 0
    job.current_stage = None
    job.error_message = None
    job.cancel_requested = False
    job.started_at = None
    job.finished_at = None
    job.heartbeat_at = None
    job.worker_id = None
    job.stages = initial_stages(job.options)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError(
            "A transcription is already queued or running for this project"
        ) from exc
    project.status = ProjectStatus.PROCESSING
    _log(db, job, f"Retry requested (attempt {job.attempt})")
    db.commit()
    db.refresh(job)
    return job


def cancel_job(db: Session, user: User, job_id: uuid.UUID) -> TranscriptionJob:
    job = get_owned_job(db, user, job_id)
    if job.status not in ACTIVE:
        raise ConflictError("Only queued or running transcriptions can be cancelled")
    if job.status == JobStatus.QUEUED:
        job.status = JobStatus.CANCELLED
        job.finished_at = _now()
        project = db.get(Project, job.project_id)
        if project is not None:
            has_results = db.scalar(
                select(MusicalTrack.id)
                .where(MusicalTrack.project_id == project.id, MusicalTrack.job_id.is_not(None))
                .limit(1)
            )
            project.status = ProjectStatus.READY if has_results else ProjectStatus.DRAFT
        _log(db, job, "Cancelled before it started", LogLevel.WARNING)
    else:
        job.cancel_requested = True
        _log(db, job, "Cancellation requested; stopping after the current stage", LogLevel.WARNING)
    db.commit()
    db.refresh(job)
    return job


def list_jobs(db: Session, user: User, project_id: uuid.UUID) -> list[TranscriptionJob]:
    project = project_svc.get_owned_project(db, user, project_id)
    return list(
        db.scalars(
            select(TranscriptionJob)
            .where(TranscriptionJob.project_id == project.id)
            .order_by(TranscriptionJob.created_at.desc())
            .limit(50)
        )
    )


def job_logs(db: Session, job_id: uuid.UUID, after: datetime | None = None) -> list[ProcessingLog]:
    query = select(ProcessingLog).where(ProcessingLog.job_id == job_id)
    if after is not None:
        query = query.where(ProcessingLog.created_at > after)
    return list(db.scalars(query.order_by(ProcessingLog.created_at, ProcessingLog.id)))


# ---- Results ------------------------------------------------------------------------------


def latest_analysis(db: Session, user: User, project_id: uuid.UUID) -> AudioAnalysis:
    project = project_svc.get_owned_project(db, user, project_id)
    analysis = db.scalar(
        select(AudioAnalysis)
        .where(AudioAnalysis.project_id == project.id)
        .order_by(AudioAnalysis.created_at.desc())
        .limit(1)
    )
    if analysis is None:
        raise NotFoundError("Analysis")
    return analysis


def project_tracks(db: Session, user: User, project_id: uuid.UUID) -> list[MusicalTrack]:
    project = project_svc.get_owned_project(db, user, project_id)
    return list(
        db.scalars(
            select(MusicalTrack)
            .where(MusicalTrack.project_id == project.id)
            .options(selectinload(MusicalTrack.notes))
            .order_by(MusicalTrack.position)
        )
    )


def project_lyrics(db: Session, user: User, project_id: uuid.UUID) -> list[Lyric]:
    project = project_svc.get_owned_project(db, user, project_id)
    return list(
        db.scalars(
            select(Lyric)
            .where(Lyric.project_id == project.id, Lyric.is_permitted.is_(True))
            .order_by(Lyric.start_beat.nulls_last(), Lyric.created_at)
        )
    )


def project_chords(db: Session, user: User, project_id: uuid.UUID) -> list[ChordProgression]:
    project = project_svc.get_owned_project(db, user, project_id)
    return list(
        db.scalars(
            select(ChordProgression)
            .where(ChordProgression.project_id == project.id)
            .order_by(ChordProgression.start_beat)
        )
    )


def artifact_key(job: TranscriptionJob, kind: str) -> str:
    key = ((job.result or {}).get("artifacts") or {}).get(kind)
    if not key:
        raise NotFoundError("File")
    return str(key)


# ---- Queue (used by the worker) -------------------------------------------------------------


def claim_next_job(db: Session, worker_id: str) -> uuid.UUID | None:
    job = db.scalar(
        select(TranscriptionJob)
        .where(TranscriptionJob.status == JobStatus.QUEUED)
        .order_by(TranscriptionJob.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        db.rollback()
        return None
    job.status = JobStatus.RUNNING
    job.worker_id = worker_id[:64]
    job.started_at = _now()
    job.heartbeat_at = _now()
    job.progress = 0
    job.stages = initial_stages(job.options)
    _log(db, job, f"Started on worker {worker_id} (attempt {job.attempt})")
    db.commit()
    return job.id


def recover_stale_jobs(db: Session) -> int:
    """Re-queue running jobs whose worker stopped reporting; fail them after max attempts."""
    cutoff = _now() - timedelta(seconds=get_settings().worker_stale_after_seconds)
    stale = db.scalars(
        select(TranscriptionJob)
        .where(TranscriptionJob.status == JobStatus.RUNNING, TranscriptionJob.heartbeat_at < cutoff)
        .with_for_update(skip_locked=True)
    ).all()
    for job in stale:
        if job.attempt < job.max_attempts and not job.cancel_requested:
            job.attempt += 1
            job.status = JobStatus.QUEUED
            job.worker_id = None
            job.progress = 0
            job.stages = initial_stages(job.options)
            _log(
                db,
                job,
                f"Worker stopped responding; re-queued (attempt {job.attempt} of "
                f"{job.max_attempts})",
                LogLevel.WARNING,
            )
        else:
            job.status = JobStatus.CANCELLED if job.cancel_requested else JobStatus.FAILED
            job.finished_at = _now()
            job.error_message = (
                None
                if job.cancel_requested
                else "The transcription worker stopped responding. Please retry."
            )
            project = db.get(Project, job.project_id)
            if project is not None:
                project.status = ProjectStatus.FAILED
            _log(db, job, "Worker stopped responding; giving up", LogLevel.ERROR)
    db.commit()
    return len(stale)


def heartbeat(db: Session, job_id: uuid.UUID) -> None:
    job = db.get(TranscriptionJob, job_id)
    if job is not None and job.status == JobStatus.RUNNING:
        job.heartbeat_at = _now()
        db.commit()
