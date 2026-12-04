"""Object storage for audio and exports. Bytes never go into PostgreSQL.

Two backends share one small interface: the local filesystem (development, tests, single host)
and S3-compatible storage (AWS S3, Cloudflare R2, MinIO).
"""

import hashlib
import hmac
import os
import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID

from app.core.config import get_settings

CHUNK = 256 * 1024


class Storage(Protocol):
    def put_file(self, key: str, path: str, content_type: str) -> None: ...
    def size(self, key: str) -> int: ...
    def iter_range(self, key: str, start: int, end: int) -> Iterator[bytes]: ...
    def delete(self, key: str) -> None: ...
    def exists(self, key: str) -> bool: ...
    def download_to(self, key: str, path: str) -> None: ...


class LocalStorage:
    def __init__(self, root: str) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        path = (self.root / key).resolve()
        if self.root not in path.parents:
            raise ValueError("Invalid storage key")
        return path

    def put_file(self, key: str, path: str, content_type: str) -> None:
        dest = self._path(key)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)

    def size(self, key: str) -> int:
        return self._path(key).stat().st_size

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def iter_range(self, key: str, start: int, end: int) -> Iterator[bytes]:
        with self._path(key).open("rb") as f:
            f.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = f.read(min(CHUNK, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def download_to(self, key: str, path: str) -> None:
        shutil.copyfile(self._path(key), path)


class S3Storage:
    def __init__(self) -> None:
        import boto3

        s = get_settings()
        self.bucket = s.s3_bucket
        self.client: Any = boto3.client(
            "s3",
            endpoint_url=s.s3_endpoint_url,
            region_name=s.s3_region,
            aws_access_key_id=s.s3_access_key_id,
            aws_secret_access_key=s.s3_secret_access_key,
        )
        if s.s3_create_bucket:
            existing = {b["Name"] for b in self.client.list_buckets().get("Buckets", [])}
            if self.bucket not in existing:
                self.client.create_bucket(Bucket=self.bucket)

    def put_file(self, key: str, path: str, content_type: str) -> None:
        self.client.upload_file(path, self.bucket, key, ExtraArgs={"ContentType": content_type})

    def size(self, key: str) -> int:
        return int(self.client.head_object(Bucket=self.bucket, Key=key)["ContentLength"])

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except self.client.exceptions.ClientError:
            return False

    def iter_range(self, key: str, start: int, end: int) -> Iterator[bytes]:
        obj = self.client.get_object(Bucket=self.bucket, Key=key, Range=f"bytes={start}-{end}")
        yield from obj["Body"].iter_chunks(CHUNK)

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=key)

    def download_to(self, key: str, path: str) -> None:
        self.client.download_file(self.bucket, key, path)


@lru_cache
def get_storage() -> Storage:
    s = get_settings()
    if s.storage_backend == "s3":
        return S3Storage()
    return LocalStorage(s.local_storage_path)


def source_key(user_id: UUID, project_id: UUID, source_id: UUID, ext: str) -> str:
    return f"users/{user_id}/projects/{project_id}/sources/{source_id}.{ext}"


def transcription_key(user_id: UUID, project_id: UUID, job_id: UUID, filename: str) -> str:
    return f"users/{user_id}/projects/{project_id}/transcriptions/{job_id}/{filename}"


# ---- Signed download URLs --------------------------------------------------------------


@dataclass(frozen=True)
class SignedUrl:
    url: str
    expires_at: datetime


def _signature(source_id: UUID, expires: int) -> str:
    secret = get_settings().jwt_secret.encode()
    return hmac.new(secret, f"media:{source_id}:{expires}".encode(), hashlib.sha256).hexdigest()


def sign_media_url(source_id: UUID) -> SignedUrl:
    """Short-lived URL that streams a source's audio without a session (usable by <audio>)."""
    expires_at = datetime.now(UTC) + timedelta(seconds=get_settings().signed_url_ttl_seconds)
    exp = int(expires_at.timestamp())
    return SignedUrl(
        f"/api/media/{source_id}?exp={exp}&sig={_signature(source_id, exp)}", expires_at
    )


def verify_media_signature(source_id: UUID, exp: int, sig: str) -> bool:
    if exp < int(datetime.now(UTC).timestamp()):
        return False
    return hmac.compare_digest(_signature(source_id, exp), sig)


def temp_dir() -> str:
    path = get_settings().temp_dir or os.path.join(
        os.environ.get("TMPDIR", "/tmp"),  # noqa: S108
        "ams-uploads",
    )
    os.makedirs(path, exist_ok=True)
    return path
