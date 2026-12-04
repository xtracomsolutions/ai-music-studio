"""Tests run against a real PostgreSQL database (TEST_DATABASE_URL), migrated with Alembic."""

import os
import uuid
from collections.abc import Iterator

import pytest

TEST_DB = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+psycopg://ams:ams@localhost:5432/ams_test"
)
os.environ["DATABASE_URL"] = TEST_DB
os.environ["ENVIRONMENT"] = "test"
os.environ.setdefault("RATE_LIMIT_AUTH_PER_MINUTE", "1000")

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
