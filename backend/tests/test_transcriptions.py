"""Transcription jobs end to end: API, queue, worker, results, retry, cancel, progress (SSE)."""

import io
import json
import os
import tempfile
import threading
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pretty_midi
import pytest
from music21 import converter, harmony
from sqlalchemy import func, select, update

from app.db.session import SessionLocal
from app.models import MusicalTrack, Project, SourceMedia, TranscriptionJob
from app.models.enums import JobStatus
from app.pipeline import runner, spectral
from app.services import transcriptions as svc
from app.services.storage import get_storage
from app.worker import process_one
from tests import synth
from tests.conftest import upload


@pytest.fixture(scope="module")
def song() -> Iterator[str]:
    with tempfile.TemporaryDirectory(prefix="ams-song-") as d:
        path = os.path.join(d, "pop_in_c.wav")
        synth.write(synth.pop_in_c(), path)
        yield path


def new_project(client, path) -> dict:
    res = upload(client, path)
    assert res.status_code == 201, res.text
    return res.json()


def start(client, project_id, **extra) -> dict:
    res = client.post("/api/transcriptions", json={"project_id": project_id, **extra})
    assert res.status_code == 202, res.text
    return res.json()


def test_full_transcription(auth_client, song):
    imported = new_project(auth_client, song)
    pid = imported["project"]["id"]
    job = start(auth_client, pid)
    assert job["status"] == "queued" and job["progress"] == 0
    assert [s["key"] for s in job["stages"]][:3] == ["validate", "decode", "separate"]
    assert job["source_media_id"] == imported["source"]["id"]

    dash = auth_client.get("/api/dashboard").json()
    assert dash["processing_queue"][0]["id"] == job["id"]
    assert auth_client.get(f"/api/projects/{pid}").json()["status"] == "processing"

    job_id, status = process_one("test-worker")
    assert str(job_id) == job["id"] and status == JobStatus.SUCCEEDED

    detail = auth_client.get(f"/api/transcriptions/{job['id']}").json()
    assert detail["status"] == "succeeded" and detail["progress"] == 100
    assert all(s["status"] == "done" for s in detail["stages"])
    assert {e["stage"] for e in detail["logs"]} >= {"validate", "decode", "notes", "chords", "save"}
    assert 0 < detail["confidence"] <= 1
    assert set(detail["result"]["confidence"]) == {
        "notes",
        "chords",
        "key",
        "tempo",
        "metre",
        "overall",
    }

    project = auth_client.get(f"/api/projects/{pid}").json()
    assert project["status"] == "ready"
    assert project["musical_key"] == "C" and project["time_signature"] == "4/4"
    assert project["tempo_bpm"] == pytest.approx(112, abs=2)
    assert project["track_count"] == 3

    analysis = auth_client.get(f"/api/projects/{pid}/analysis").json()
    assert analysis["musical_key"] == "C" and len(analysis["beat_times"]) > 20
    assert analysis["loudness_lufs"] is not None

    tracks = auth_client.get(f"/api/projects/{pid}/tracks").json()
    assert [t["role"] for t in tracks] == ["melody", "harmony", "bass"]
    assert all(t["notes"] and t["job_id"] == job["id"] for t in tracks)
    note = tracks[0]["notes"][0]
    assert note["spelling"] and 0 <= note["confidence"] <= 1

    chords = auth_client.get(f"/api/projects/{pid}/chords").json()
    assert [c["symbol"] for c in chords][:4] == ["C", "G", "Am", "F"]

    res = auth_client.get(f"/api/transcriptions/{job['id']}/files/midi")
    assert res.status_code == 200 and res.headers["content-type"] == "audio/midi"
    pm = pretty_midi.PrettyMIDI(io.BytesIO(res.content))
    assert sum(len(i.notes) for i in pm.instruments) == sum(len(t["notes"]) for t in tracks)

    res = auth_client.get(f"/api/transcriptions/{job['id']}/files/musicxml")
    assert res.status_code == 200 and "attachment" in res.headers["content-disposition"]
    score = converter.parseData(res.content.decode())
    assert len(list(score.recurse().getElementsByClass(harmony.ChordSymbol))) == len(chords)

    dash = auth_client.get("/api/dashboard").json()
    assert dash["processing_queue"] == []
    assert dash["saved_sheet_music"][0]["project_id"] == pid


def test_progress_stream_reports_live_progress(auth_client, song, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "progress_poll_seconds", 0.05)
    pid = new_project(auth_client, song)["project"]["id"]
    job = start(auth_client, pid)
    worker = threading.Thread(target=process_one, args=("sse-worker",))
    events: list[tuple[str, dict]] = []
    with auth_client.stream("GET", f"/api/transcriptions/{job['id']}/progress") as res:
        assert res.status_code == 200
        assert res.headers["content-type"].startswith("text/event-stream")
        worker.start()
        event = None
        for line in res.iter_lines():
            if line.startswith("event: "):
                event = line[7:]
            elif line.startswith("data: ") and event:
                events.append((event, json.loads(line[6:])))
                if event == "done":
                    break
    worker.join()
    progress = [d["progress"] for e, d in events if e == "progress"]
    assert len(progress) >= 4 and progress == sorted(progress) and progress[-1] == 100
    assert any(e == "log" for e, _ in events)
    assert events[-1] == ("done", {"status": "succeeded"})


def test_one_active_job_per_project_and_validation(auth_client, song):
    pid = new_project(auth_client, song)["project"]["id"]
    start(auth_client, pid)
    res = auth_client.post("/api/transcriptions", json={"project_id": pid})
    assert res.status_code == 409

    empty = auth_client.post("/api/projects", json={"title": "No audio"}).json()
    res = auth_client.post("/api/transcriptions", json={"project_id": empty["id"]})
    assert res.status_code == 422 and res.json()["error"]["code"] == "no_audio"


def test_youtube_source_cannot_be_transcribed(auth_client, monkeypatch):
    from app.services import youtube

    monkeypatch.setattr(
        youtube,
        "fetch_metadata",
        lambda url: youtube.VideoMetadata(
            video_id="dQw4w9WgXcQ",
            url=url,
            title="Song",
            channel="Channel",
            thumbnail_url=None,
            duration_seconds=None,
            embeddable=True,
            source="oembed",
        ),
    )
    res = auth_client.post("/api/import/youtube", json={"url": "https://youtu.be/dQw4w9WgXcQ"})
    assert res.status_code == 201, res.text
    body = res.json()
    res = auth_client.post(
        "/api/transcriptions",
        json={"project_id": body["project"]["id"], "source_id": body["source"]["id"]},
    )
    assert res.status_code == 422 and res.json()["error"]["code"] == "source_not_transcribable"


def test_other_users_cannot_see_jobs(auth_client, other_client, song):
    pid = new_project(auth_client, song)["project"]["id"]
    job = start(auth_client, pid)
    for path in ("", "/progress", "/files/midi"):
        assert other_client.get(f"/api/transcriptions/{job['id']}{path}").status_code == 404
    assert other_client.post(f"/api/transcriptions/{job['id']}/cancel").status_code == 404
    assert other_client.post("/api/transcriptions", json={"project_id": pid}).status_code == 404
    assert other_client.get(f"/api/projects/{pid}/tracks").status_code == 404


def test_cancel_queued_then_retry_reuses_job(auth_client, song):
    pid = new_project(auth_client, song)["project"]["id"]
    job = start(auth_client, pid)
    res = auth_client.post(f"/api/transcriptions/{job['id']}/cancel")
    assert res.json()["status"] == "cancelled"
    assert auth_client.get(f"/api/projects/{pid}").json()["status"] == "draft"
    assert process_one("w") is None  # nothing queued

    res = auth_client.post(f"/api/transcriptions/{job['id']}/retry")
    assert res.status_code == 202
    assert res.json()["id"] == job["id"] and res.json()["attempt"] == 2
    assert process_one("w") == (uuid.UUID(job["id"]), JobStatus.SUCCEEDED)
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(TranscriptionJob)) == 1
        assert db.scalar(select(func.count()).select_from(Project)) == 1
    # A succeeded job cannot be "retried"; start a new transcription instead.
    assert auth_client.post(f"/api/transcriptions/{job['id']}/retry").status_code == 409


def test_cancel_running_job(auth_client, song):
    pid = new_project(auth_client, song)["project"]["id"]
    job = start(auth_client, pid)
    with SessionLocal() as db:
        jid = svc.claim_next_job(db, "w")

    def on_stage(stage: str) -> None:
        if stage == "tempo":
            res = auth_client.post(f"/api/transcriptions/{job['id']}/cancel")
            assert res.json()["cancel_requested"] is True

    assert runner.run_job(jid, SessionLocal, on_stage=on_stage) == JobStatus.CANCELLED
    detail = auth_client.get(f"/api/transcriptions/{job['id']}").json()
    assert detail["status"] == "cancelled"
    done = [s["key"] for s in detail["stages"] if s["status"] == "done"]
    assert "notes" not in done and "separate" in done
    assert auth_client.get(f"/api/projects/{pid}/tracks").json() == []
    # No artifacts were left behind in storage.
    assert auth_client.get(f"/api/transcriptions/{job['id']}/files/midi").status_code == 404


def test_unreadable_audio_fails_with_message_and_can_retry(auth_client, song):
    imported = new_project(auth_client, song)
    pid = imported["project"]["id"]
    with SessionLocal() as db:
        source = db.get(SourceMedia, uuid.UUID(imported["source"]["id"]))
        key = source.storage_key
    storage = get_storage()
    original = os.path.join(tempfile.mkdtemp(), "orig")
    storage.download_to(key, original)
    garbage = os.path.join(tempfile.mkdtemp(), "bad")
    with open(garbage, "wb") as f:
        f.write(b"not audio at all" * 100)
    storage.put_file(key, garbage, "audio/wav")

    job = start(auth_client, pid)
    assert process_one("w")[1] == JobStatus.FAILED
    detail = auth_client.get(f"/api/transcriptions/{job['id']}").json()
    assert detail["status"] == "failed" and "audio" in detail["error_message"].lower()
    assert detail["attempt"] == 1  # user-facing errors are not retried automatically
    assert any(e["level"] == "error" for e in detail["logs"])
    assert auth_client.get(f"/api/projects/{pid}").json()["status"] == "failed"

    storage.put_file(key, original, "audio/wav")
    assert auth_client.post(f"/api/transcriptions/{job['id']}/retry").status_code == 202
    assert process_one("w")[1] == JobStatus.SUCCEEDED
    assert auth_client.get(f"/api/projects/{pid}").json()["status"] == "ready"


def test_unexpected_error_is_retried_automatically(auth_client, song, monkeypatch):
    pid = new_project(auth_client, song)["project"]["id"]
    job = start(auth_client, pid)
    real = spectral.analyse_spectrum
    calls = {"n": 0}

    def flaky(y, sr):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("transient failure")
        return real(y, sr)

    monkeypatch.setattr(spectral, "analyse_spectrum", flaky)
    assert process_one("w")[1] == JobStatus.QUEUED
    detail = auth_client.get(f"/api/transcriptions/{job['id']}").json()
    assert detail["status"] == "queued" and detail["attempt"] == 2
    assert any("transient failure" in e["message"] for e in detail["logs"])
    assert process_one("w")[1] == JobStatus.SUCCEEDED


def test_stale_running_job_is_requeued(auth_client, song):
    pid = new_project(auth_client, song)["project"]["id"]
    job = start(auth_client, pid)
    with SessionLocal() as db:
        jid = svc.claim_next_job(db, "crashed-worker")
        db.execute(
            update(TranscriptionJob)
            .where(TranscriptionJob.id == jid)
            .values(heartbeat_at=datetime.now(UTC) - timedelta(hours=1))
        )
        db.commit()
        assert svc.recover_stale_jobs(db) == 1
    detail = auth_client.get(f"/api/transcriptions/{job['id']}").json()
    assert detail["status"] == "queued" and detail["attempt"] == 2
    with SessionLocal() as db:
        db.execute(
            update(TranscriptionJob)
            .where(TranscriptionJob.id == jid)
            .values(
                status=JobStatus.RUNNING,
                attempt=3,
                heartbeat_at=datetime.now(UTC) - timedelta(hours=1),
            )
        )
        db.commit()
        assert svc.recover_stale_jobs(db) == 1
    assert auth_client.get(f"/api/transcriptions/{job['id']}").json()["status"] == "failed"


def test_retranscribing_replaces_generated_content(auth_client, song):
    pid = new_project(auth_client, song)["project"]["id"]
    first = start(auth_client, pid)
    process_one("w")
    first_detail = auth_client.get(f"/api/transcriptions/{first['id']}").json()
    old_midi = first_detail["result"]["artifacts"]["midi"]
    second = start(auth_client, pid)
    process_one("w")
    tracks = auth_client.get(f"/api/projects/{pid}/tracks").json()
    assert len(tracks) == 3 and {t["job_id"] for t in tracks} == {second["id"]}
    chords = auth_client.get(f"/api/projects/{pid}/chords").json()
    assert len({c["start_beat"] for c in chords}) == len(chords)  # no duplicates
    assert not get_storage().exists(old_midi)
    assert auth_client.get(f"/api/transcriptions/{first['id']}/files/midi").status_code == 404
    history = auth_client.get(f"/api/projects/{pid}/transcriptions").json()
    assert [h["id"] for h in history] == [second["id"], first["id"]]
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(MusicalTrack)) == 3
