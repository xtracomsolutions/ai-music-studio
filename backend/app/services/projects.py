"""Project & library business logic. Every query is scoped to the owner (data isolation)."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.errors import AppError, NotFoundError
from app.models import (
    ChordProgression,
    ExportedFile,
    LibraryFolder,
    Lyric,
    MusicalNote,
    MusicalTrack,
    Project,
    ProjectVersion,
    SongSection,
    SourceMedia,
    User,
)
from app.schemas.project import (
    FolderCreate,
    FolderUpdate,
    ProjectCreate,
    ProjectDetail,
    ProjectOut,
    ProjectSort,
    ProjectUpdate,
)


def _owned_projects(user: User) -> Select[Project]:
    return select(Project).where(Project.owner_id == user.id, Project.deleted_at.is_(None))


def get_owned_project(db: Session, user: User, project_id: uuid.UUID) -> Project:
    project = db.scalar(_owned_projects(user).where(Project.id == project_id))
    if project is None:  # 404 (not 403) so other users' ids are not disclosed
        raise NotFoundError("Project")
    return project


def get_owned_folder(db: Session, user: User, folder_id: uuid.UUID) -> LibraryFolder:
    folder = db.scalar(
        select(LibraryFolder).where(
            LibraryFolder.id == folder_id,
            LibraryFolder.owner_id == user.id,
            LibraryFolder.deleted_at.is_(None),
        )
    )
    if folder is None:
        raise NotFoundError("Folder")
    return folder


def list_projects(
    db: Session,
    user: User,
    *,
    q: str | None = None,
    favourite: bool | None = None,
    musical_key: str | None = None,
    instrument: str | None = None,
    folder_id: uuid.UUID | None = None,
    unfiled: bool = False,
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    sort: ProjectSort = ProjectSort.UPDATED,
    page: int = 1,
    page_size: int = 24,
) -> tuple[list[Project], int]:
    stmt = _owned_projects(user)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(Project.title.ilike(pattern), Project.artist.ilike(pattern)))
    if favourite is not None:
        stmt = stmt.where(Project.is_favourite.is_(favourite))
    if musical_key:
        stmt = stmt.where(Project.musical_key == musical_key)
    if instrument:
        stmt = stmt.where(func.lower(Project.primary_instrument) == instrument.lower())
    if folder_id is not None:
        stmt = stmt.where(Project.folder_id == folder_id)
    elif unfiled:
        stmt = stmt.where(Project.folder_id.is_(None))
    if created_from is not None:
        stmt = stmt.where(Project.created_at >= created_from)
    if created_to is not None:
        stmt = stmt.where(Project.created_at <= created_to)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = {
        ProjectSort.UPDATED: Project.updated_at.desc(),
        ProjectSort.CREATED: Project.created_at.desc(),
        ProjectSort.TITLE: func.lower(Project.title).asc(),
        ProjectSort.OPENED: Project.last_opened_at.desc().nulls_last(),
    }[sort]
    items = db.scalars(
        stmt.order_by(order, Project.id).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), total


def create_project(db: Session, user: User, data: ProjectCreate) -> Project:
    if data.folder_id is not None:
        get_owned_folder(db, user, data.folder_id)
    project = Project(owner_id=user.id, **data.model_dump())
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def update_project(db: Session, user: User, project_id: uuid.UUID, data: ProjectUpdate) -> Project:
    project = get_owned_project(db, user, project_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("title", ...) is None or changes.get("is_favourite", ...) is None:
        raise AppError(422, "validation_error", "title and is_favourite cannot be null")
    if changes.get("folder_id") is not None:
        get_owned_folder(db, user, changes["folder_id"])
    for field, value in changes.items():
        setattr(project, field, value)
    db.commit()
    db.refresh(project)
    return project


def mark_opened(db: Session, user: User, project_id: uuid.UUID) -> Project:
    project = get_owned_project(db, user, project_id)
    # Bypass onupdate so opening a project does not count as editing it.
    db.execute(
        update(Project)
        .where(Project.id == project.id)
        .values(last_opened_at=datetime.now(UTC), updated_at=project.updated_at)
    )
    db.commit()
    db.refresh(project)
    return project


def soft_delete_project(db: Session, user: User, project_id: uuid.UUID) -> None:
    project = get_owned_project(db, user, project_id)
    project.deleted_at = datetime.now(UTC)
    db.commit()


def project_detail(db: Session, project: Project) -> ProjectDetail:
    def count(model: Any, *extra: Any) -> int:
        return (
            db.scalar(
                select(func.count())
                .select_from(model)
                .where(model.project_id == project.id, *extra)
            )
            or 0
        )

    return ProjectDetail(
        **ProjectOut.model_validate(project).model_dump(),
        source_count=count(SourceMedia, SourceMedia.deleted_at.is_(None)),
        track_count=count(MusicalTrack),
        version_count=count(ProjectVersion),
        export_count=count(ExportedFile, ExportedFile.deleted_at.is_(None)),
    )


def _copy_columns(obj: Any, exclude: set[str]) -> dict[str, Any]:
    return {
        c.key: getattr(obj, c.key)
        for c in obj.__table__.columns
        if c.key not in exclude | {"id", "created_at", "updated_at"}
    }


def duplicate_project(
    db: Session, user: User, project_id: uuid.UUID, title: str | None = None
) -> Project:
    """Copy a project's arrangement (tracks, notes, sections, chords, lyrics).

    Source audio and exports are not copied: they belong to the original and are
    regenerated from the copy when needed.
    """
    src = get_owned_project(db, user, project_id)
    copy = Project(
        **_copy_columns(src, {"deleted_at", "last_opened_at", "duplicated_from_id", "title"}),
        title=title or f"{src.title} (copy)"[:200],
        duplicated_from_id=src.id,
    )
    db.add(copy)
    db.flush()

    section_map: dict[uuid.UUID, uuid.UUID] = {}
    for section in db.scalars(select(SongSection).where(SongSection.project_id == src.id)):
        new = SongSection(**_copy_columns(section, {"project_id"}), project_id=copy.id)
        db.add(new)
        db.flush()
        section_map[section.id] = new.id

    for track in db.scalars(select(MusicalTrack).where(MusicalTrack.project_id == src.id)):
        new_track = MusicalTrack(**_copy_columns(track, {"project_id"}), project_id=copy.id)
        db.add(new_track)
        db.flush()
        notes = db.scalars(select(MusicalNote).where(MusicalNote.track_id == track.id))
        db.add_all(
            MusicalNote(**_copy_columns(n, {"track_id"}), track_id=new_track.id) for n in notes
        )

    def remap(section_id: uuid.UUID | None) -> uuid.UUID | None:
        return section_map.get(section_id) if section_id else None

    for chord in db.scalars(select(ChordProgression).where(ChordProgression.project_id == src.id)):
        values = _copy_columns(chord, {"project_id", "section_id"})
        db.add(ChordProgression(**values, project_id=copy.id, section_id=remap(chord.section_id)))
    for lyric in db.scalars(select(Lyric).where(Lyric.project_id == src.id)):
        values = _copy_columns(lyric, {"project_id", "section_id"})
        db.add(Lyric(**values, project_id=copy.id, section_id=remap(lyric.section_id)))
    db.commit()
    db.refresh(copy)
    return copy


def export_bundle(db: Session, user: User, project_id: uuid.UUID) -> dict[str, Any]:
    """Portable JSON snapshot of the project's metadata and musical data."""
    project = get_owned_project(db, user, project_id)

    def rows(model: Any, *where: Any, exclude: set[str] | None = None) -> list[dict[str, Any]]:
        skip = (exclude or set()) | {"project_id"}
        return [
            {c.key: getattr(r, c.key) for c in model.__table__.columns if c.key not in skip}
            for r in db.scalars(select(model).where(*where))
        ]

    tracks = rows(MusicalTrack, MusicalTrack.project_id == project.id)
    for track in tracks:
        track["notes"] = rows(
            MusicalNote, MusicalNote.track_id == track["id"], exclude={"track_id"}
        )
    return {
        "tracks": tracks,
        "sections": rows(SongSection, SongSection.project_id == project.id),
        "chords": rows(ChordProgression, ChordProgression.project_id == project.id),
        "lyrics": rows(Lyric, Lyric.project_id == project.id, Lyric.is_permitted.is_(True)),
        "sources": rows(
            SourceMedia,
            SourceMedia.project_id == project.id,
            SourceMedia.deleted_at.is_(None),
            exclude={"storage_key", "deleted_at"},
        ),
    }


# ---- Folders -------------------------------------------------------------------------


def list_folders(db: Session, user: User) -> list[tuple[LibraryFolder, int]]:
    counts = (
        select(Project.folder_id, func.count().label("n"))
        .where(Project.owner_id == user.id, Project.deleted_at.is_(None))
        .group_by(Project.folder_id)
        .subquery()
    )
    result = db.execute(
        select(LibraryFolder, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.folder_id == LibraryFolder.id)
        .where(LibraryFolder.owner_id == user.id, LibraryFolder.deleted_at.is_(None))
        .order_by(func.lower(LibraryFolder.name))
    )
    return [(folder, int(n)) for folder, n in result.all()]


def _check_parent(
    db: Session, user: User, folder_id: uuid.UUID | None, parent_id: uuid.UUID
) -> None:
    parent: LibraryFolder | None = get_owned_folder(db, user, parent_id)
    while parent is not None:  # prevent cycles
        if folder_id is not None and parent.id == folder_id:
            raise AppError(422, "validation_error", "A folder cannot be moved inside itself")
        parent = db.get(LibraryFolder, parent.parent_id) if parent.parent_id else None


def create_folder(db: Session, user: User, data: FolderCreate) -> LibraryFolder:
    if data.parent_id is not None:
        _check_parent(db, user, None, data.parent_id)
    folder = LibraryFolder(owner_id=user.id, **data.model_dump())
    db.add(folder)
    db.commit()
    db.refresh(folder)
    return folder


def update_folder(
    db: Session, user: User, folder_id: uuid.UUID, data: FolderUpdate
) -> LibraryFolder:
    folder = get_owned_folder(db, user, folder_id)
    changes = data.model_dump(exclude_unset=True)
    if "name" in changes and changes["name"] is None:
        raise AppError(422, "validation_error", "name cannot be null")
    if changes.get("parent_id") is not None:
        _check_parent(db, user, folder.id, changes["parent_id"])
    for field, value in changes.items():
        setattr(folder, field, value)
    db.commit()
    db.refresh(folder)
    return folder


def delete_folder(db: Session, user: User, folder_id: uuid.UUID) -> None:
    """Soft-delete a folder and its sub-folders; their projects move back to the library root."""
    root = get_owned_folder(db, user, folder_id)
    ids = [root.id]
    frontier = [root.id]
    while frontier:
        children = list(
            db.scalars(
                select(LibraryFolder.id).where(
                    LibraryFolder.parent_id.in_(frontier), LibraryFolder.deleted_at.is_(None)
                )
            )
        )
        ids.extend(children)
        frontier = children
    now = datetime.now(UTC)
    db.execute(update(LibraryFolder).where(LibraryFolder.id.in_(ids)).values(deleted_at=now))
    db.execute(
        update(Project)
        .where(Project.owner_id == user.id, Project.folder_id.in_(ids))
        .values(folder_id=None)
    )
    db.commit()


def library_facets(db: Session, user: User) -> tuple[list[str], list[str]]:
    base = (Project.owner_id == user.id, Project.deleted_at.is_(None))
    keys = db.scalars(
        select(Project.musical_key).where(*base, Project.musical_key.is_not(None)).distinct()
    ).all()
    instruments = db.scalars(
        select(Project.primary_instrument)
        .where(*base, Project.primary_instrument.is_not(None))
        .distinct()
    ).all()
    return sorted(k for k in keys if k), sorted(i for i in instruments if i)
