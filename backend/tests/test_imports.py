import os
import subprocess
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models import Project, SourceMedia, Subscription
from app.services.storage import get_storage
from app.tasks.cleanup import run_cleanup
from tests.conftest import AUDIO_SECONDS, upload


def test_upload_creates_project_and_source(auth_client: TestClient, audio_files) -> None:
    res = upload(auth_client, audio_files["wav"])
    assert res.status_code == 201, res.text
    body = res.json()
    project, source = body["project"], body["source"]
    assert project["title"] == "Tone 440Hz"  # derived from the filename
    assert project["source_count"] == 1
    assert source["kind"] == "upload"
    assert source["mime_type"] == "audio/wav"
    assert source["container_format"] == "wav"
    assert source["duration_seconds"] == pytest.approx(AUDIO_SECONDS, abs=0.05)
    assert source["sample_rate"] == 44100 and source["channels"] == 1
    assert source["size_bytes"] == os.path.getsize(audio_files["wav"])
    assert source["rights_confirmed"] is True
    peaks = source["waveform_peaks"]
    assert len(peaks) == get_settings().waveform_points
    assert max(peaks) == 1.0 and min(peaks) > 0.5  # a steady tone has a flat envelope
    with SessionLocal() as db:
        row = db.get(SourceMedia, source["id"])
        assert row is not None and row.storage_key and row.checksum_sha256
        assert get_storage().exists(row.storage_key)
        assert row.storage_key.endswith(f"/sources/{source['id']}.wav")


@pytest.mark.parametrize(
    ("fmt", "mime"),
    [
        ("mp3", "audio/mpeg"),
        ("flac", "audio/flac"),
        ("m4a", "audio/mp4"),
        ("ogg", "audio/ogg"),
        ("webm", "audio/webm"),
    ],
)
def test_supported_formats(auth_client: TestClient, audio_files, fmt: str, mime: str) -> None:
    res = upload(auth_client, audio_files[fmt], title=f"Format {fmt}")
    assert res.status_code == 201, res.text
    assert res.json()["source"]["mime_type"] == mime
    assert res.json()["source"]["duration_seconds"] == pytest.approx(AUDIO_SECONDS, abs=0.1)
    assert res.json()["project"]["title"] == f"Format {fmt}"


def test_upload_into_existing_project(auth_client: TestClient, audio_files) -> None:
    p = auth_client.post("/api/projects", json={"title": "Existing"}).json()
    res = upload(auth_client, audio_files["mp3"], project_id=p["id"])
    assert res.status_code == 201
    assert res.json()["project"]["id"] == p["id"]
    sources = auth_client.get(f"/api/projects/{p['id']}/sources").json()
    assert len(sources) == 1 and sources[0]["original_filename"] == "tone_440hz.mp3"


def test_fake_audio_rejected_by_content_not_name(auth_client: TestClient, audio_files) -> None:
    res = upload(auth_client, audio_files["fake"])
    assert res.status_code == 415
    assert res.json()["error"]["code"] == "unsupported_media"
    assert auth_client.get("/api/projects").json()["total"] == 0  # nothing created


def test_rights_must_be_confirmed(auth_client: TestClient, audio_files) -> None:
    res = upload(auth_client, audio_files["wav"], rights_confirmed="false")
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "rights_not_confirmed"
    assert auth_client.get("/api/projects").json()["total"] == 0


def test_size_limit(auth_client: TestClient, audio_files, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 10_000)
    res = upload(auth_client, audio_files["wav"])
    assert res.status_code == 413
    assert res.json()["error"]["code"] == "file_too_large"
    leftovers = [f for f in os.listdir(get_settings().temp_dir or "") if f.endswith(".part")]
    assert leftovers == []  # temp file cleaned up


def test_duration_limit(auth_client: TestClient, audio_files, monkeypatch) -> None:
    monkeypatch.setattr(get_settings(), "max_audio_duration_seconds", 5)
    res = upload(auth_client, audio_files["long"])
    assert res.status_code == 413
    assert res.json()["error"]["code"] == "audio_too_long"


def test_storage_quota(auth_client: TestClient, audio_files) -> None:
    with SessionLocal() as db:
        db.execute(update(Subscription).values(storage_quota_bytes=50_000))
        db.commit()
    assert upload(auth_client, audio_files["mp3"]).status_code == 201  # ~25 KB
    res = upload(auth_client, audio_files["wav"])  # ~176 KB
    assert res.status_code == 413
    assert res.json()["error"]["code"] == "quota_exceeded"


def test_recording(auth_client: TestClient, audio_files) -> None:
    res = upload(auth_client, audio_files["webm"], endpoint="recording")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["source"]["kind"] == "recording"
    assert body["project"]["title"].startswith("Recording ")


def test_recording_without_duration_header(auth_client: TestClient, audio_files) -> None:
    """Browser MediaRecorder WebM has no duration in its header: it is measured by decoding."""
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            audio_files["live_webm"],
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert probe.stdout.strip() in {"", "N/A"}  # the fixture really lacks a duration
    res = upload(auth_client, audio_files["live_webm"], endpoint="recording")
    assert res.status_code == 201, res.text
    assert res.json()["source"]["duration_seconds"] == pytest.approx(3, abs=0.1)


def test_signed_url_streaming_and_ranges(auth_client: TestClient, audio_files) -> None:
    source = upload(auth_client, audio_files["mp3"]).json()["source"]
    signed = auth_client.get(f"/api/sources/{source['id']}/url").json()
    url = signed["url"]
    assert url.startswith(f"/api/media/{source['id']}?exp=")

    anon = TestClient(auth_client.app)  # no session needed: the signature is the credential
    full = anon.get(url)
    assert full.status_code == 200
    assert full.headers["content-type"] == "audio/mpeg"
    assert full.headers["accept-ranges"] == "bytes"
    with open(audio_files["mp3"], "rb") as f:
        original = f.read()
    assert full.content == original

    part = anon.get(url, headers={"Range": "bytes=100-199"})
    assert part.status_code == 206
    assert part.content == original[100:200]
    assert part.headers["content-range"] == f"bytes 100-199/{len(original)}"
    tail = anon.get(url, headers={"Range": "bytes=-10"})
    assert tail.content == original[-10:]
    bad_range = anon.get(url, headers={"Range": f"bytes={len(original) + 5}-"})
    assert bad_range.status_code == 416

    tampered = url[:-4] + ("0000" if not url.endswith("0000") else "1111")
    assert anon.get(tampered).status_code == 403
    expired = url.replace("exp=", "exp=1").split("&sig=")[0] + "&sig=" + url.split("&sig=")[1]
    assert anon.get(expired).status_code == 403


def test_expired_signature(auth_client: TestClient, audio_files, monkeypatch) -> None:
    source = upload(auth_client, audio_files["mp3"]).json()["source"]
    monkeypatch.setattr(get_settings(), "signed_url_ttl_seconds", -5)
    url = auth_client.get(f"/api/sources/{source['id']}/url").json()["url"]
    assert TestClient(auth_client.app).get(url).status_code == 403


def test_delete_source_removes_audio(auth_client: TestClient, audio_files) -> None:
    body = upload(auth_client, audio_files["wav"]).json()
    sid = body["source"]["id"]
    assert auth_client.get("/api/dashboard").json()["storage"]["source_bytes"] > 0
    url = auth_client.get(f"/api/sources/{sid}/url").json()["url"]
    with SessionLocal() as db:
        key = db.get(SourceMedia, sid).storage_key  # type: ignore[union-attr]
    assert auth_client.delete(f"/api/sources/{sid}").status_code == 204
    assert not get_storage().exists(key)
    assert TestClient(auth_client.app).get(url).status_code == 404
    assert auth_client.get(f"/api/projects/{body['project']['id']}/sources").json() == []
    assert auth_client.get("/api/dashboard").json()["storage"]["source_bytes"] == 0


def test_dashboard_lists_recent_imports(auth_client: TestClient, audio_files) -> None:
    upload(auth_client, audio_files["flac"])
    dash = auth_client.get("/api/dashboard").json()
    assert dash["recent_imports"][0]["original_filename"] == "tone_440hz.flac"
    assert dash["storage"]["used_bytes"] == os.path.getsize(audio_files["flac"])


def test_source_isolation(auth_client: TestClient, other_client: TestClient, audio_files) -> None:
    body = upload(auth_client, audio_files["mp3"]).json()
    pid, sid = body["project"]["id"], body["source"]["id"]
    assert upload(other_client, audio_files["mp3"], project_id=pid).status_code == 404
    assert other_client.get(f"/api/projects/{pid}/sources").status_code == 404
    assert other_client.get(f"/api/sources/{sid}/url").status_code == 404
    assert other_client.delete(f"/api/sources/{sid}").status_code == 404
    assert auth_client.get(f"/api/sources/{sid}/url").status_code == 200


def test_imports_require_auth(client: TestClient, audio_files) -> None:
    assert upload(client, audio_files["wav"]).status_code == 401
    assert client.post("/api/import/youtube/preview", json={"url": "x"}).status_code == 401


def test_retention_and_cleanup(auth_client: TestClient, audio_files) -> None:
    auth_client.patch("/api/users/me/preferences", json={"source_audio_retention_days": 7})
    source = upload(auth_client, audio_files["wav"]).json()["source"]
    retain = datetime.fromisoformat(source["retain_until"])
    assert timedelta(days=6, hours=23) < retain - datetime.now(UTC) <= timedelta(days=7)
    with SessionLocal() as db:
        key = db.get(SourceMedia, source["id"]).storage_key  # type: ignore[union-attr]
        assert run_cleanup(db).expired_sources == 0
        report = run_cleanup(db, now=datetime.now(UTC) + timedelta(days=8))
        assert report.expired_sources == 1
    assert not get_storage().exists(key)


def test_cleanup_purges_audio_of_long_deleted_projects(
    auth_client: TestClient, audio_files
) -> None:
    body = upload(auth_client, audio_files["wav"]).json()
    auth_client.delete(f"/api/projects/{body['project']['id']}")
    with SessionLocal() as db:
        assert run_cleanup(db).deleted_project_sources == 0  # still within the grace period
        db.execute(
            update(Project)
            .where(Project.id == body["project"]["id"])
            .values(deleted_at=datetime.now(UTC) - timedelta(days=31))
        )
        db.commit()
        assert run_cleanup(db).deleted_project_sources == 1


def test_limits(auth_client: TestClient) -> None:
    body = auth_client.get("/api/import/limits").json()
    assert body["max_upload_bytes"] == get_settings().max_upload_bytes
    assert ".flac" in body["accepted_extensions"]
    assert body["youtube_metadata_source"] == "oembed"
