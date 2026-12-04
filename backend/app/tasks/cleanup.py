"""Housekeeping: remove source audio past its retention date, audio of projects deleted more
than the grace period ago, failed deletions, and abandoned temp upload files.

Runs periodically inside the API process, and can be run by hand:
    python -m app.tasks.cleanup
"""

import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import Project, SourceMedia
from app.services.imports import purge_source
from app.services.storage import get_storage, temp_dir

log = logging.getLogger(__name__)


@dataclass
class CleanupReport:
    expired_sources: int = 0
    deleted_project_sources: int = 0
    retried_deletions: int = 0
    temp_files: int = 0


def run_cleanup(db: Session, now: datetime | None = None) -> CleanupReport:
    now = now or datetime.now(UTC)
    report = CleanupReport()
    grace = now - timedelta(days=get_settings().deleted_project_grace_days)

    expired = db.scalars(
        select(SourceMedia).where(
            SourceMedia.deleted_at.is_(None),
            SourceMedia.retain_until.is_not(None),
            SourceMedia.retain_until <= now,
        )
    ).all()
    for source in expired:
        purge_source(db, source)
        report.expired_sources += 1

    orphaned = db.scalars(
        select(SourceMedia)
        .join(Project, Project.id == SourceMedia.project_id)
        .where(SourceMedia.deleted_at.is_(None), Project.deleted_at <= grace)
    ).all()
    for source in orphaned:
        purge_source(db, source)
        report.deleted_project_sources += 1

    # Rows soft-deleted while storage was unavailable still hold a key.
    leftovers = db.scalars(
        select(SourceMedia).where(
            SourceMedia.deleted_at.is_not(None), SourceMedia.storage_key.is_not(None)
        )
    ).all()
    for source in leftovers:
        try:
            get_storage().delete(source.storage_key or "")
            source.storage_key = None
            source.size_bytes = 0
            db.commit()
            report.retried_deletions += 1
        except Exception:
            log.exception("Retry delete failed for %s", source.id)

    cutoff = time.time() - 3600
    for path in Path(temp_dir()).glob("*.part"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
                report.temp_files += 1
        except OSError:
            pass
    return report


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    with SessionLocal() as db:
        log.info("Cleanup finished: %s", run_cleanup(db))


if __name__ == "__main__":
    main()
