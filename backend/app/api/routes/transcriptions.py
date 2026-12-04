import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Request, status
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import ChordProgression, Lyric, MusicalTrack, TranscriptionJob
from app.models.enums import JobStatus
from app.pipeline import lyrics as lyrics_stage
from app.schemas.transcription import (
    AnalysisOut,
    ChordOut,
    LyricOut,
    ProcessingLogOut,
    TrackOut,
    TranscriptionConfig,
    TranscriptionCreate,
    TranscriptionDetail,
    TranscriptionOut,
)
from app.services import transcriptions as svc
from app.services.storage import get_storage

router = APIRouter(tags=["Transcription"])

TERMINAL = {JobStatus.SUCCEEDED, JobStatus.FAILED, JobStatus.CANCELLED}


def _detail(db: DbSession, job: TranscriptionJob) -> TranscriptionDetail:
    return TranscriptionDetail(
        **TranscriptionOut.model_validate(job).model_dump(),
        logs=[ProcessingLogOut.model_validate(entry) for entry in svc.job_logs(db, job.id)],
    )


@router.post(
    "/transcriptions",
    response_model=TranscriptionOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Queue an AI transcription of a project's audio",
)
def create(body: TranscriptionCreate, user: CurrentUser, db: DbSession) -> TranscriptionJob:
    return svc.create_job(
        db, user, body.project_id, body.source_id, body.lyrics, body.lyrics_permitted
    )


@router.get(
    "/transcriptions/config",
    response_model=TranscriptionConfig,
    summary="What this server can transcribe (e.g. whether lyrics are available)",
)
def config(_: CurrentUser) -> TranscriptionConfig:
    provider, available, reason = lyrics_stage.availability()
    return TranscriptionConfig(
        lyrics_provider=provider,
        lyrics_available=available,
        lyrics_unavailable_reason=reason,
        whisper_model=(
            get_settings().whisper_model
            if provider == "local"
            else get_settings().openai_whisper_model
            if provider == "openai"
            else None
        ),
    )


@router.get(
    "/transcriptions/{job_id}",
    response_model=TranscriptionDetail,
    summary="A transcription job with its stages and processing log",
)
def get(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> TranscriptionDetail:
    return _detail(db, svc.get_owned_job(db, user, job_id))


@router.post(
    "/transcriptions/{job_id}/retry",
    response_model=TranscriptionOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Retry a failed or cancelled transcription (same job and project)",
)
def retry(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> TranscriptionJob:
    return svc.retry_job(db, user, job_id)


@router.post(
    "/transcriptions/{job_id}/cancel",
    response_model=TranscriptionOut,
    summary="Cancel a queued or running transcription",
)
def cancel(job_id: uuid.UUID, user: CurrentUser, db: DbSession) -> TranscriptionJob:
    return svc.cancel_job(db, user, job_id)


@router.get(
    "/projects/{project_id}/transcriptions",
    response_model=list[TranscriptionOut],
    summary="Transcription history of a project, newest first",
)
def list_for_project(
    project_id: uuid.UUID, user: CurrentUser, db: DbSession
) -> list[TranscriptionJob]:
    return svc.list_jobs(db, user, project_id)


def _sse(event: str, data: Any, event_id: int | None = None) -> str:
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


@router.get(
    "/transcriptions/{job_id}/progress",
    summary="Live progress as Server-Sent Events",
    response_description=(
        "text/event-stream with `progress` events (the job), `log` events (new log lines) "
        "and a final `done` event."
    ),
)
async def progress(
    job_id: uuid.UUID, user: CurrentUser, db: DbSession, request: Request
) -> StreamingResponse:
    svc.get_owned_job(db, user, job_id)  # ownership check up front
    db.close()
    poll = get_settings().progress_poll_seconds

    def snapshot(after: datetime | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        with SessionLocal() as s:
            job = s.get(TranscriptionJob, job_id)
            assert job is not None
            out = TranscriptionOut.model_validate(job).model_dump(mode="json")
            logs = [
                ProcessingLogOut.model_validate(e).model_dump(mode="json")
                for e in svc.job_logs(s, job_id, after)
            ]
        return out, logs

    async def events() -> AsyncIterator[str]:
        last_state: str | None = None
        last_log: datetime | None = None
        counter = 0
        idle = 0.0
        yield "retry: 3000\n\n"
        while True:
            if await request.is_disconnected():
                return
            job, logs = await asyncio.to_thread(snapshot, last_log)
            for entry in logs:
                counter += 1
                last_log = datetime.fromisoformat(entry["created_at"])
                yield _sse("log", entry, counter)
            state = json.dumps(
                [
                    job["status"],
                    job["progress"],
                    job["current_stage"],
                    job["stages"],
                    job["attempt"],
                ],
                default=str,
            )
            if state != last_state:
                last_state = state
                counter += 1
                idle = 0.0
                yield _sse("progress", job, counter)
            if JobStatus(job["status"]) in TERMINAL:
                yield _sse("done", {"status": job["status"]}, counter + 1)
                return
            await asyncio.sleep(poll)
            idle += poll
            if idle >= 15:
                idle = 0.0
                yield ": keep-alive\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


FILES = {
    "midi": ("audio/midi", "mid"),
    "musicxml": ("application/vnd.recordare.musicxml+xml", "musicxml"),
}


@router.get(
    "/transcriptions/{job_id}/files/{kind}",
    summary="Download the generated MIDI or MusicXML file",
)
def download(
    job_id: uuid.UUID, kind: Literal["midi", "musicxml"], user: CurrentUser, db: DbSession
) -> StreamingResponse:
    job = svc.get_owned_job(db, user, job_id)
    key = svc.artifact_key(job, kind)
    storage = get_storage()
    size = storage.size(key)
    media_type, ext = FILES[kind]
    project_title = job.project.title if job.project else "transcription"
    safe = (
        "".join(c if c.isalnum() or c in " -_" else "_" for c in project_title).strip() or "score"
    )
    return StreamingResponse(
        storage.iter_range(key, 0, size - 1),
        media_type=media_type,
        headers={
            "Content-Length": str(size),
            "Content-Disposition": f'attachment; filename="{safe}.{ext}"',
            "Cache-Control": "private, no-store",
        },
    )


# ---- Results --------------------------------------------------------------------------------


@router.get(
    "/projects/{project_id}/analysis",
    response_model=AnalysisOut,
    tags=["Music"],
    summary="Latest audio analysis (tempo, key, metre, loudness, confidence)",
)
def analysis(project_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Any:
    return svc.latest_analysis(db, user, project_id)


@router.get(
    "/projects/{project_id}/tracks",
    response_model=list[TrackOut],
    tags=["Music"],
    summary="Musical tracks with their notes (beats, MIDI pitch)",
)
def tracks(project_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[MusicalTrack]:
    return svc.project_tracks(db, user, project_id)


@router.get(
    "/projects/{project_id}/lyrics",
    response_model=list[LyricOut],
    tags=["Music"],
    summary="Lyrics (AI-transcribed or typed), only those the user may store",
)
def lyrics(project_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[Lyric]:
    return svc.project_lyrics(db, user, project_id)


@router.get(
    "/projects/{project_id}/chords",
    response_model=list[ChordOut],
    tags=["Music"],
    summary="Chord progression",
)
def chords(project_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[ChordProgression]:
    return svc.project_chords(db, user, project_id)
