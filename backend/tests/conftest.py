"""Tests run against a real PostgreSQL database (TEST_DATABASE_URL), migrated with Alembic."""

import os
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Iterator

import pytest

TEST_DB = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://ams:ams@localhost:5432/ams_test"
)
os.environ["DATABASE_URL"] = TEST_DB
os.environ["ENVIRONMENT"] = "test"
os.environ.setdefault("RATE_LIMIT_AUTH_PER_MINUTE", "1000")
_STORAGE = tempfile.mkdtemp(prefix="ams-test-storage-")
os.environ["STORAGE_BACKEND"] = "local"
os.environ["LOCAL_STORAGE_PATH"] = _STORAGE
os.environ["TEMP_DIR"] = os.path.join(_STORAGE, "_tmp")
os.environ.pop("YOUTUBE_API_KEY", None)

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.rate_limit import limiter  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402

BACKEND_DIR = os.path.dirname(os.path.dirname(__file__))


@pytest.fixture(scope="session", autouse=True)
def migrated_db() -> Iterator[None]:
    cfg = Config(os.path.join(BACKEND_DIR, "alembic.ini"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_db() -> Iterator[None]:
    yield
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE users, library_folders, projects RESTART IDENTITY CASCADE"))
    limiter.reset()


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


def register(client: TestClient, email: str | None = None, password: str = "Sup3rSecret!") -> dict:
    email = email or f"user-{uuid.uuid4().hex[:8]}@example.com"
    res = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "display_name": "Test Musician"},
    )
    assert res.status_code == 201, res.text
    return res.json()


@pytest.fixture
def auth_client(client: TestClient) -> TestClient:
    """A client with a signed-in session cookie."""
    register(client)
    return client


@pytest.fixture
def other_client() -> Iterator[TestClient]:
    """A second, independent user (for data-isolation tests)."""
    with TestClient(app) as c:
        register(c)
        yield c


# ---- Audio fixtures (generated with FFmpeg: a known 440 Hz tone) ---------------------------

AUDIO_SECONDS = 2


@pytest.fixture(scope="session")
def audio_files() -> Iterator[dict[str, str]]:
    out = tempfile.mkdtemp(prefix="ams-audio-")
    specs = {
        "wav": ["-c:a", "pcm_s16le"],
        "mp3": ["-c:a", "libmp3lame", "-b:a", "96k"],
        "flac": ["-c:a", "flac"],
        "m4a": ["-c:a", "aac", "-b:a", "96k"],
        "ogg": ["-c:a", "libvorbis"],
        "webm": ["-c:a", "libopus"],
    }
    files = {}
    for ext, codec in specs.items():
        path = os.path.join(out, f"tone_440hz.{ext}")
        subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=440:duration={AUDIO_SECONDS}",
                *codec,
                path,
            ],
            check=True,
        )
        files[ext] = path
    long_path = os.path.join(out, "long.wav")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=8", long_path],
        check=True,
    )
    files["long"] = long_path
    # Like a browser MediaRecorder file: WebM written as a live stream, no duration in header.
    live = os.path.join(out, "live_recording.webm")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=duration=3",
            "-c:a",
            "libopus",
            "-f",
            "webm",
            "-live",
            "1",
            "-cluster_time_limit",
            "500",
            "pipe:1",
        ],
        check=True,
        stdout=open(live, "wb"),  # noqa: SIM115
    )
    files["live_webm"] = live
    fake = os.path.join(out, "not_audio.mp3")
    with open(fake, "w") as f:
        f.write("this is plain text pretending to be an mp3\n" * 50)
    files["fake"] = fake
    yield files
    shutil.rmtree(out, ignore_errors=True)


def upload(client: TestClient, path: str, *, endpoint: str = "upload", **form) -> "object":
    form.setdefault("rights_confirmed", "true")
    with open(path, "rb") as f:
        return client.post(
            f"/api/import/{endpoint}",
            files={"file": (os.path.basename(path), f, "application/octet-stream")},
            data={k: str(v) for k, v in form.items() if v is not None},
        )
