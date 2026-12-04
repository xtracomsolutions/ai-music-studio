"""Lyric transcription: switchable local (faster-whisper) / hosted (OpenAI) providers."""

import json
import os
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from types import SimpleNamespace

import httpx
import numpy as np
import pytest

from app.core.config import get_settings
from app.pipeline import lyrics
from app.worker import process_one
from tests import synth
from tests.conftest import upload


@pytest.fixture(scope="module")
def song() -> Iterator[str]:
    with tempfile.TemporaryDirectory(prefix="ams-lyrics-") as d:
        path = os.path.join(d, "song.wav")
        synth.write(synth.pop_in_c(), path)
        yield path


@pytest.fixture
def settings(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "openai_api_key", None)
    monkeypatch.setattr(s, "lyrics_provider", "local")
    return s


@pytest.fixture
def openai_mock(settings, monkeypatch):
    """OpenAI's /audio/transcriptions, answering with two timed segments."""
    monkeypatch.setattr(settings, "lyrics_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "sk-test")
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(
            200,
            json={
                "language": "english",
                "duration": 18.0,
                "text": "Amazing grace how sweet the sound",
                "segments": [
                    {"start": 2.2, "end": 5.0, "text": " Amazing grace,"},
                    {"start": 6.4, "end": 9.0, "text": " how sweet  the sound"},
                ],
            },
        )

    monkeypatch.setattr(lyrics, "transport", httpx.MockTransport(handler))
    return calls


def start(client, pid, **body):
    return client.post("/api/transcriptions", json={"project_id": pid, **body})


def test_config_reports_provider(auth_client, settings, monkeypatch):
    res = auth_client.get("/api/transcriptions/config").json()
    assert res == {
        "lyrics_provider": "local",
        "lyrics_available": True,
        "lyrics_unavailable_reason": None,
        "whisper_model": settings.whisper_model,
    }
    monkeypatch.setattr(settings, "lyrics_provider", "openai")
    res = auth_client.get("/api/transcriptions/config").json()
    assert res["lyrics_available"] is False and "API key" in res["lyrics_unavailable_reason"]
    monkeypatch.setattr(settings, "lyrics_provider", "none")
    assert auth_client.get("/api/transcriptions/config").json()["lyrics_available"] is False


def test_lyrics_need_permission_and_a_provider(auth_client, song, settings, monkeypatch):
    pid = upload(auth_client, song).json()["project"]["id"]
    res = start(auth_client, pid, lyrics=True)
    assert res.status_code == 422 and res.json()["error"]["code"] == "lyrics_permission_required"
    monkeypatch.setattr(settings, "lyrics_provider", "none")
    res = start(auth_client, pid, lyrics=True, lyrics_permitted=True)
    assert res.status_code == 422 and res.json()["error"]["code"] == "lyrics_unavailable"
    # Without lyrics the job has no lyrics stage.
    job = start(auth_client, pid).json()
    assert "lyrics" not in [s["key"] for s in job["stages"]]


def test_hosted_lyrics_end_to_end(auth_client, song, openai_mock):
    pid = upload(auth_client, song).json()["project"]["id"]
    res = start(auth_client, pid, lyrics=True, lyrics_permitted=True)
    assert res.status_code == 202
    assert [s["key"] for s in res.json()["stages"]][4:6] == ["notes", "lyrics"]
    assert process_one("w")[1].value == "succeeded"

    (req,) = openai_mock
    assert req.url == "https://api.openai.com/v1/audio/transcriptions"
    assert req.headers["authorization"] == "Bearer sk-test"
    body = req.content
    assert b'name="model"\r\n\r\nwhisper-1' in body
    assert b'name="response_format"\r\n\r\nverbose_json' in body
    assert b"audio/mpeg" in body and len(body) > 10_000  # the compressed audio itself

    rows = auth_client.get(f"/api/projects/{pid}/lyrics").json()
    assert [r["text"] for r in rows] == ["Amazing grace,", "how sweet the sound"]
    assert all(r["source"] == "whisper" and r["language"] == "english" for r in rows)
    # 2.2 s at 112 BPM is about beat 4.1.
    assert rows[0]["start_beat"] == pytest.approx(2.2 * 112 / 60, abs=0.3)

    history = auth_client.get(f"/api/projects/{pid}/transcriptions").json()
    detail = auth_client.get(f"/api/transcriptions/{history[0]['id']}").json()
    assert detail["result"]["lyrics"]["provider"] == "openai"
    assert any(e["stage"] == "lyrics" and "2 lyric line" in e["message"] for e in detail["logs"])


def test_lyrics_failure_does_not_fail_the_job(auth_client, song, settings, monkeypatch):
    monkeypatch.setattr(settings, "lyrics_provider", "openai")
    monkeypatch.setattr(settings, "openai_api_key", "sk-bad")
    monkeypatch.setattr(
        lyrics,
        "transport",
        httpx.MockTransport(
            lambda r: httpx.Response(401, json={"error": {"message": "Incorrect API key"}})
        ),
    )
    pid = upload(auth_client, song).json()["project"]["id"]
    job = start(auth_client, pid, lyrics=True, lyrics_permitted=True).json()
    assert process_one("w")[1].value == "succeeded"
    detail = auth_client.get(f"/api/transcriptions/{job['id']}").json()
    assert "Incorrect API key" in detail["result"]["lyrics"]["error"]
    assert any(e["level"] == "warning" and e["stage"] == "lyrics" for e in detail["logs"])
    assert auth_client.get(f"/api/projects/{pid}/chords").json()  # music still saved
    assert auth_client.get(f"/api/projects/{pid}/lyrics").json() == []


class FakeWhisper:
    def transcribe(self, audio, **kwargs):
        # Real 16 kHz mono float32 samples decoded by FFmpeg, not a file path.
        assert isinstance(audio, np.ndarray) and audio.dtype == np.float32 and audio.size > 16000
        assert kwargs["vad_filter"] is True
        segs = [
            SimpleNamespace(start=1.0, end=3.0, text=" Hello  world "),
            SimpleNamespace(start=3.5, end=4.0, text="  "),
        ]
        return iter(segs), SimpleNamespace(language="en")


def test_local_provider_and_replacement(auth_client, song, settings, monkeypatch):
    loaded = []

    def fake_model(name, compute_type, root):
        loaded.append((name, compute_type))
        return FakeWhisper()

    monkeypatch.setattr(lyrics, "_local_model", fake_model)
    pid = upload(auth_client, song).json()["project"]["id"]
    # A lyric the user typed is never replaced by AI lyrics.
    from app.db.session import SessionLocal
    from app.models import Lyric

    with SessionLocal() as db:
        db.add(Lyric(project_id=pid, text="My own note", source="user", is_permitted=True))
        db.commit()
    for _ in range(2):  # transcribe twice: lyrics are replaced, not duplicated
        assert start(auth_client, pid, lyrics=True, lyrics_permitted=True).status_code == 202
        assert process_one("w")[1].value == "succeeded"
    assert loaded[0] == (settings.whisper_model, "int8")
    rows = auth_client.get(f"/api/projects/{pid}/lyrics").json()
    assert sorted(r["text"] for r in rows) == ["Hello world", "My own note"]


@pytest.mark.skipif(
    not os.environ.get("RUN_WHISPER_MODEL_TEST"),
    reason="Downloads the Whisper tiny model; CI sets RUN_WHISPER_MODEL_TEST=1",
)
def test_real_local_whisper_model(settings, monkeypatch, tmp_path):
    """Real faster-whisper inference on synthesised speech (needs espeak-ng and network)."""
    espeak = shutil.which("espeak-ng") or shutil.which("espeak")
    assert espeak, "install espeak-ng"
    wav = tmp_path / "speech.wav"
    subprocess.run(
        [espeak, "-s", "130", "-w", str(wav), "Amazing grace, how sweet the sound"], check=True
    )
    monkeypatch.setattr(settings, "whisper_model", "tiny")
    result = lyrics.transcribe_lyrics(str(wav), str(tmp_path))
    text = result.text.lower()
    assert result.provider == "local" and result.segments
    assert "grace" in text or "sweet" in text, json.dumps(text)
