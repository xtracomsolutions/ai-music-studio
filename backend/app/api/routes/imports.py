import re
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Header, Request, Response, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.deps import CurrentUser, DbSession
from app.core.config import get_settings
from app.core.errors import AppError, NotFoundError
from app.models import Project, SourceMedia
from app.models.enums import SourceKind
from app.schemas.media import (
    ImportLimits,
    ImportResult,
    SignedUrlOut,
    SourceOut,
    YouTubeImportRequest,
    YouTubeMetadataOut,
    YouTubeRequest,
)
from app.services import imports as svc
from app.services import projects as project_svc
from app.services import youtube
from app.services.storage import get_storage, sign_media_url, verify_media_signature

router = APIRouter(tags=["Import"])


def reject_oversized(content_length: Annotated[int | None, Header()] = None) -> None:
    """Refuse obviously oversized uploads before the body is read."""
    limit = get_settings().max_upload_bytes
    if content_length is not None and content_length > limit + 1024 * 1024:
        raise AppError(
            413, "file_too_large", f"File is larger than the {limit // (1024 * 1024)} MB limit."
        )


def _result(db: DbSession, project: Project, source: SourceMedia) -> ImportResult:
    return ImportResult(
        project=project_svc.project_detail(db, project), source=SourceOut.model_validate(source)
    )


@router.get("/import/limits", response_model=ImportLimits, summary="Upload limits and formats")
def limits(_: CurrentUser) -> ImportLimits:
    s = get_settings()
    return ImportLimits(
        max_upload_bytes=s.max_upload_bytes,
        max_audio_duration_seconds=s.max_audio_duration_seconds,
        accepted_extensions=svc.ACCEPTED_EXTENSIONS,
        youtube_metadata_source="data_api" if s.youtube_api_key else "oembed",
    )


async def _import(
    db: DbSession,
    user: CurrentUser,
    file: UploadFile,
    kind: SourceKind,
    rights_confirmed: bool,
    project_id: uuid.UUID | None,
    title: str | None,
) -> ImportResult:
    project, source = await svc.import_audio(
        db,
        user,
        file,
        kind=kind,
        rights_confirmed=rights_confirmed,
        project_id=project_id,
        title=title,
    )
    return _result(db, project, source)


@router.post(
    "/import/upload",
    response_model=ImportResult,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(reject_oversized)],
    summary="Upload an audio file (multipart/form-data)",
)
async def upload(
    db: DbSession,
    user: CurrentUser,
    file: Annotated[UploadFile, File(description="MP3, WAV, M4A/AAC, FLAC, OGG, WebM or AIFF")],
    rights_confirmed: Annotated[bool, Form()] = False,
    project_id: Annotated[uuid.UUID | None, Form()] = None,
    title: Annotated[str | None, Form(max_length=200)] = None,
) -> ImportResult:
    return await _import(db, user, file, SourceKind.UPLOAD, rights_confirmed, project_id, title)


@router.post(
    "/import/recording",
    response_model=ImportResult,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(reject_oversized)],
    summary="Save a microphone recording (multipart/form-data)",
)
async def recording(
    db: DbSession,
    user: CurrentUser,
    file: Annotated[UploadFile, File()],
    rights_confirmed: Annotated[bool, Form()] = False,
    project_id: Annotated[uuid.UUID | None, Form()] = None,
    title: Annotated[str | None, Form(max_length=200)] = None,
) -> ImportResult:
    return await _import(db, user, file, SourceKind.RECORDING, rights_confirmed, project_id, title)


@router.post(
    "/import/youtube/preview",
    response_model=YouTubeMetadataOut,
    summary="Validate a YouTube link and fetch its public metadata",
)
def youtube_preview(body: YouTubeRequest, _: CurrentUser) -> YouTubeMetadataOut:
    return YouTubeMetadataOut(**youtube.fetch_metadata(body.url).as_dict())


@router.post(
    "/import/youtube",
    response_model=ImportResult,
    status_code=status.HTTP_201_CREATED,
    summary="Link a YouTube video to a project (metadata and embed only, no audio)",
)
def youtube_import(body: YouTubeImportRequest, user: CurrentUser, db: DbSession) -> ImportResult:
    project, source = svc.import_youtube(db, user, body.url, body.project_id, body.title)
    return _result(db, project, source)


# ---- Sources ---------------------------------------------------------------------------


@router.get(
    "/projects/{project_id}/sources",
    response_model=list[SourceOut],
    tags=["Sources"],
    summary="Audio sources of a project",
)
def list_sources(project_id: uuid.UUID, user: CurrentUser, db: DbSession) -> list[SourceMedia]:
    return svc.list_sources(db, user, project_id)


@router.delete(
    "/sources/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Sources"],
    summary="Delete a source and its stored audio",
)
def delete_source(source_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    svc.delete_source(db, user, source_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/sources/{source_id}/url",
    response_model=SignedUrlOut,
    tags=["Sources"],
    summary="Short-lived signed URL for playing a source",
)
def source_url(source_id: uuid.UUID, user: CurrentUser, db: DbSession) -> SignedUrlOut:
    source = svc.get_owned_source(db, user, source_id)
    if not source.storage_key:
        raise NotFoundError("Audio for this source")
    signed = sign_media_url(source.id)
    return SignedUrlOut(url=signed.url, expires_at=signed.expires_at)


_RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")


@router.get("/media/{source_id}", tags=["Sources"], summary="Stream audio via a signed URL")
def stream_media(
    source_id: uuid.UUID, exp: int, sig: str, request: Request, db: DbSession
) -> StreamingResponse:
    if not verify_media_signature(source_id, exp, sig):
        raise AppError(403, "invalid_signature", "This link has expired or is invalid.")
    source = db.get(SourceMedia, source_id)
    if source is None or source.deleted_at is not None or not source.storage_key:
        raise NotFoundError("Audio")
    storage = get_storage()
    key = source.storage_key
    size = storage.size(key)
    start, end, code = 0, size - 1, 200
    if (header := request.headers.get("range")) and (m := _RANGE.match(header.strip())):
        a, b = m.groups()
        if a == "" and b:
            start = max(0, size - int(b))
        else:
            start = int(a or 0)
            end = min(int(b), size - 1) if b else size - 1
        if start > end or start >= size:
            raise AppError(
                416,
                "range_not_satisfiable",
                "Invalid range",
                headers={"Content-Range": f"bytes */{size}"},
            )
        code = 206
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(end - start + 1),
        "Cache-Control": "private, max-age=300",
        "Content-Disposition": "inline",
    }
    if code == 206:
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return StreamingResponse(
        storage.iter_range(key, start, end),
        status_code=code,
        media_type=source.mime_type or "application/octet-stream",
        headers=headers,
    )
