"""Optional stage: lyric transcription with Whisper.

Two interchangeable providers, chosen by the LYRICS_PROVIDER setting:

- "local"  (default): faster-whisper (CTranslate2 build of OpenAI's Whisper) runs in the worker.
  No API key and no per-minute cost; the audio never leaves your servers. The model is
  downloaded once from Hugging Face and cached in WHISPER_MODEL_DIR.
- "openai": OpenAI's hosted Whisper API. A compressed mono copy of the audio (16 kHz MP3, well
  under the 25 MB upload limit even for 20 minutes) is sent with OPENAI_API_KEY.

Lyrics are only transcribed when the user asks for them and confirms they may be stored.
A failure here never fails the job: the music results are still saved.
"""

import os
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import httpx
import numpy as np

from app.core.config import get_settings


class LyricsUnavailable(Exception):
    """Lyric transcription is switched off or not configured."""


class LyricsError(Exception):
    pass


@dataclass
class LyricSegment:
    start: float
    end: float
    text: str


@dataclass
class LyricsResult:
    provider: str
    model: str
    language: str | None
    segments: list[LyricSegment]

    @property
    def text(self) -> str:
        return "\n".join(s.text for s in self.segments)


# Replaced in tests with an httpx.MockTransport.
transport: httpx.BaseTransport | None = None


def availability() -> tuple[str, bool, str | None]:
    """(provider, available, reason if not)."""
    s = get_settings()
    if s.lyrics_provider == "none":
        return "none", False, "Lyric transcription is switched off on this server."
    if s.lyrics_provider == "openai" and not s.openai_api_key:
        return "openai", False, "Hosted lyric transcription needs an OpenAI API key."
    return s.lyrics_provider, True, None


@lru_cache(maxsize=2)
def _local_model(name: str, compute_type: str, root: str | None) -> Any:
    from faster_whisper import WhisperModel

    return WhisperModel(name, device="cpu", compute_type=compute_type, download_root=root)


def _clean(text: str) -> str:
    return " ".join(text.split())


def _local(wav_path: str) -> LyricsResult:
    s = get_settings()
    try:
        model = _local_model(s.whisper_model, s.whisper_compute_type, s.whisper_model_dir)
    except Exception as exc:  # download or load failure
        raise LyricsError(f"Could not load the Whisper '{s.whisper_model}' model: {exc}") from exc
    # Decode with our FFmpeg rather than faster-whisper's PyAV path, whose av.open() call
    # breaks on newer PyAV releases. Whisper expects 16 kHz mono float32.
    segments, info = model.transcribe(_load_16k(wav_path), beam_size=5, vad_filter=True)
    out = [
        LyricSegment(float(seg.start), float(seg.end), _clean(seg.text))
        for seg in segments
        if _clean(seg.text)
    ]
    return LyricsResult("local", f"faster-whisper {s.whisper_model}", info.language, out)


_PCM_16K_ARGS = ("-f", "f32le", "-ac", "1", "-ar", "16000", "-")


def _load_16k(wav_path: str) -> Any:
    s = get_settings()
    result = subprocess.run(  # noqa: S603
        [s.ffmpeg_path, "-v", "error", "-i", wav_path, *_PCM_16K_ARGS],
        capture_output=True,
        timeout=600,
        check=False,
    )
    if result.returncode != 0:
        detail = result.stderr.decode(errors="replace")[-300:]
        raise LyricsError(f"Could not prepare audio for Whisper: {detail}")
    return np.frombuffer(result.stdout, dtype=np.float32).copy()


def _compress(wav_path: str, work_dir: str) -> str:
    s = get_settings()
    out = os.path.join(work_dir, "lyrics.mp3")
    result = subprocess.run(  # noqa: S603
        [
            s.ffmpeg_path,
            "-v",
            "error",
            "-y",
            "-i",
            wav_path,
            "-ac",
            "1",
            "-ar",
            "16000",
            "-b:a",
            "48k",
            out,
        ],
        capture_output=True,
        timeout=600,
        check=False,
    )
    if result.returncode != 0:
        raise LyricsError("Could not prepare the audio for lyric transcription")
    return out


def _openai(wav_path: str, work_dir: str) -> LyricsResult:
    s = get_settings()
    path = _compress(wav_path, work_dir)
    with open(path, "rb") as f, httpx.Client(timeout=600, transport=transport) as client:
        res = client.post(
            f"{s.openai_base_url.rstrip('/')}/audio/transcriptions",
            headers={"Authorization": f"Bearer {s.openai_api_key}"},
            data={
                "model": s.openai_whisper_model,
                "response_format": "verbose_json",
                "timestamp_granularities[]": "segment",
            },
            files={"file": ("audio.mp3", f, "audio/mpeg")},
        )
    if res.status_code != 200:
        try:
            detail = res.json().get("error", {}).get("message", "")
        except ValueError:
            detail = ""
        raise LyricsError(f"OpenAI returned {res.status_code}: {detail}".strip())
    body = res.json()
    segments = [
        LyricSegment(float(seg["start"]), float(seg["end"]), _clean(str(seg.get("text", ""))))
        for seg in body.get("segments") or []
        if _clean(str(seg.get("text", "")))
    ]
    if not segments and _clean(str(body.get("text", ""))):
        segments = [LyricSegment(0.0, float(body.get("duration") or 0), _clean(body["text"]))]
    return LyricsResult("openai", s.openai_whisper_model, body.get("language"), segments)


def transcribe_lyrics(wav_path: str, work_dir: str) -> LyricsResult:
    provider, available, reason = availability()
    if not available:
        raise LyricsUnavailable(reason or "Lyric transcription is not available")
    if provider == "openai":
        return _openai(wav_path, work_dir)
    return _local(wav_path)
