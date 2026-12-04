import uuid

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.project import (
    DashboardOut,
    FolderCreate,
    FolderOut,
    FolderUpdate,
    LibraryFacets,
    LibraryOut,
)
from app.services import projects as svc
from app.services.dashboard import build_dashboard

router = APIRouter(tags=["Library"])


@router.get("/library", response_model=LibraryOut, summary="Folders, filter facets and counts")
def get_library(user: CurrentUser, db: DbSession) -> LibraryOut:
    folders = [
        FolderOut.model_validate(f).model_copy(update={"project_count": n})
        for f, n in svc.list_folders(db, user)
    ]
    keys, instruments = svc.library_facets(db, user)
    _, total = svc.list_projects(db, user, page_size=1)
    _, favourites = svc.list_projects(db, user, favourite=True, page_size=1)
    return LibraryOut(
        folders=folders,
        facets=LibraryFacets(keys=keys, instruments=instruments),
        total_projects=total,
        favourite_count=favourites,
    )


@router.post(
    "/library/folders",
    response_model=FolderOut,
    status_code=status.HTTP_201_CREATED,
    summary="Create a folder",
)
def create_folder(body: FolderCreate, user: CurrentUser, db: DbSession) -> FolderOut:
    return FolderOut.model_validate(svc.create_folder(db, user, body))


@router.patch(
    "/library/folders/{folder_id}", response_model=FolderOut, summary="Rename/move folder"
)
def update_folder(
    folder_id: uuid.UUID, body: FolderUpdate, user: CurrentUser, db: DbSession
) -> FolderOut:
    return FolderOut.model_validate(svc.update_folder(db, user, folder_id, body))


@router.delete(
    "/library/folders/{folder_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete folder (projects move to the library root)",
)
def delete_folder(folder_id: uuid.UUID, user: CurrentUser, db: DbSession) -> Response:
    svc.delete_folder(db, user, folder_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/dashboard", response_model=DashboardOut, tags=["Dashboard"], summary="Dashboard data")
def dashboard(user: CurrentUser, db: DbSession) -> DashboardOut:
    return build_dashboard(db, user)
