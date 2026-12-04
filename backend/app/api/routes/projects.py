import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from fastapi.responses import JSONResponse

from app.api.deps import CurrentUser, DbSession
from app.schemas.common import Page
from app.schemas.project import (
    DuplicateRequest,
    ProjectCreate,
    ProjectDetail,
    ProjectExportBundle,
    ProjectOut,
    ProjectSort,
    ProjectUpdate,
)
from app.services import projects as svc

router = APIRouter(prefix="/projects", tags=["Projects"])


@router.get("", response_model=Page[ProjectOut], summary="List, search and filter your projects")
def list_projects(
    user: CurrentUser,
    db: DbSession,
    q: Annotated[str | None, Query(max_length=200, description="Search title or artist")] = None,
    favourite: bool | None = None,
    key: Annotated[str | None, Query(max_length=16)] = None,
    instrument: Annotated[str | None, Query(max_length=60)] = None,
    folder_id: uuid.UUID | None = None,
    unfiled: bool = False,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    sort: ProjectSort = ProjectSort.UPDATED,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 24,
) -> Page[ProjectOut]:
    items, total = svc.list_projects(
        db,
        user,
        q=q,
        favourite=favourite,
        musical_key=key,
        instrument=instrument,
        folder_id=folder_id,
        unfiled=unfiled,
        created_from=created_from,
        created_to=created_to,
        sort=sort,
        page=page,
        page_size=page_size,
    )
    return Page(
        items=[ProjectOut.model_validate(p) for p in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post(
    "", response_model=ProjectDetail, status_code=status.HTTP_201_CREATED, summary="Create project"
)
def create_project(body: ProjectCreate, user: CurrentUser, db: DbSession) -> ProjectDetail:
    return svc.project_detail(db, svc.create_project(db, user, body))


@router.get("/{project_id}", response_model=ProjectDetail, summary="Get one project")
def get_project(project_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ProjectDetail:
    return svc.project_detail(db, svc.get_owned_project(db, user, project_id))


@router.patch(
    "/{project_id}",
    response_model=ProjectDetail,
    summary="Update project (rename, favourite, move to folder, metadata)",
)
def update_project(
    project_id: uuid.UUID, body: ProjectUpdate, user: CurrentUser, db: DbSession
) -> ProjectDetail:
    return svc.project_detail(db, svc.update_project(db, user, project_id, body))


@router.delete(
    "/{project_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete project (soft)"
)
def delete_project(project_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    svc.soft_delete_project(db, user, project_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{project_id}/open", response_model=ProjectDetail, summary="Record that a project was opened"
)
def open_project(project_id: uuid.UUID, user: CurrentUser, db: DbSession) -> ProjectDetail:
    return svc.project_detail(db, svc.mark_opened(db, user, project_id))


@router.post(
    "/{project_id}/duplicate",
    response_model=ProjectDetail,
    status_code=status.HTTP_201_CREATED,
    summary="Duplicate a project's arrangement",
)
def duplicate_project(
    project_id: uuid.UUID, user: CurrentUser, db: DbSession, body: DuplicateRequest | None = None
) -> ProjectDetail:
    title = body.title if body else None
    return svc.project_detail(db, svc.duplicate_project(db, user, project_id, title))


@router.get(
    "/{project_id}/bundle",
    response_model=ProjectExportBundle,
    summary="Download a portable JSON bundle of the project",
)
def export_project_bundle(project_id: uuid.UUID, user: CurrentUser, db: DbSession) -> JSONResponse:
    project = svc.get_owned_project(db, user, project_id)
    bundle = ProjectExportBundle(
        exported_at=datetime.now(UTC),
        project=ProjectOut.model_validate(project),
        data=svc.export_bundle(db, user, project_id),
    )
    safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in project.title)[:60] or "project"
    return JSONResponse(
        content=bundle.model_dump(mode="json"),
        headers={"Content-Disposition": f'attachment; filename="{safe}.ams.json"'},
    )
