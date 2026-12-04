"""Audio validation and inspection with FFmpeg.

The file's real format is determined by ffprobe, never by its name or the browser's MIME type.
"""

import array
import json
import subprocess
from dataclasses import dataclass

from app.core.config import get_settings
from app.core.errors import AppError

# ffprobe format_name -> (canonical extension, MIME type). ffprobe may report several
# comma-separated names; the first that matches wins.
FORMATS: dict[str, tuple[str, str]] = {
    "mp3": ("mp3", "audio/mpeg"),
    "wav": ("wav", "audio/wav"),
    "flac": ("flac", "audio/flac"),
    "ogg": ("ogg", "audio/ogg"),
    "webm": ("webm", "audio/webm"),
    "matroska": ("webm", "audio/webm"),
    "mov": ("m4a", "audio/mp4"),
    "mp4": ("m4a", "audio/mp4"),
    "m4a": ("m4a", "audio/mp4"),
    "aac": ("aac", "audio/aac"),
    "aiff": ("aiff", "audio/aiff"),
}

SUPPORTED_LABEL = "MP3, WAV, M4A/AAC, FLAC, OGG, WebM or AIFF"


@dataclass(frozen=True)
class AudioInfo:
    container: str
    extension: str
    mime_type: str
    codec: str
    duration_seconds: float | None
    sample_rate: int | None
    channels: int | None


def _unsupported(message: str) -> AppError:
    return AppError(415, "unsupported_media", message, details={"supported": SUPPORTED_LABEL})


def check_duration(duration: float) -> None:
    limit = get_settings().max_audio_duration_seconds
    if duration <= 0.1:
        raise _unsupported("The audio is empty or too short.")
    if duration > limit:
        raise AppError(
            413, "audio_too_long", f"Audio is longer than the {limit // 60}-minute limit."
        )


def probe(path: str) -> AudioInfo:
    s = get_settings()
    try:
        result = subprocess.run(  # noqa: S603
            [
                s.ffprobe_path,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                path,
            ],
            capture_output=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AppError(500, "audio_probe_failed", "Could not inspect the audio file") from exc
    if result.returncode != 0:
        raise _unsupported(f"This file is not a readable audio file. Use {SUPPORTED_LABEL}.")

    data = json.loads(result.stdout or b"{}")
    fmt = data.get("format", {})
    names = str(fmt.get("format_name", "")).split(",")
    match = next((FORMATS[n] for n in names if n in FORMATS), None)
    audio = next((st for st in data.get("streams", []) if st.get("codec_type") == "audio"), None)
    if match is None or audio is None:
        raise _unsupported(f"Unsupported or non-audio file. Use {SUPPORTED_LABEL}.")
    # Video containers are accepted only if they hold audio; we never use the picture.
    # Browser recordings (MediaRecorder WebM) often have no duration in the header, so a
    # missing value is left as None and measured by decoding (see analyse()).
    try:
        duration: float | None = float(fmt.get("duration") or audio.get("duration") or 0) or None
    except ValueError:
        duration = None
    if duration is not None:
        check_duration(duration)
    ext, mime = match
    return AudioInfo(
        container=names[0],
        extension=ext,
        mime_type=mime,
        codec=str(audio.get("codec_name", "")),
        duration_seconds=round(duration, 3) if duration else None,
        sample_rate=int(audio["sample_rate"]) if audio.get("sample_rate") else None,
        channels=int(audio["channels"]) if audio.get("channels") else None,
    )


DECODE_RATE = 4000


def analyse(path: str) -> tuple[AudioInfo, list[float]]:
    """Probe, then decode once for waveform peaks and (when the header lacks it) duration."""
    info = probe(path)
    peaks, decoded_seconds = waveform_peaks(path)
    if info.duration_seconds is None:
        if decoded_seconds is None:
            raise _unsupported("The audio could not be decoded.")
        check_duration(decoded_seconds)
        info = AudioInfo(**{**info.__dict__, "duration_seconds": round(decoded_seconds, 3)})
    return info, peaks


def waveform_peaks(path: str, points: int | None = None) -> tuple[list[float], float | None]:
    """Peak amplitude (0..1) per bucket for drawing a waveform without downloading the audio,
    plus the decoded duration in seconds."""
    s = get_settings()
    points = points or s.waveform_points
    try:
        result = subprocess.run(  # noqa: S603
            [
                s.ffmpeg_path,
                "-v",
                "error",
                "-i",
                path,
                "-ac",
                "1",
                "-ar",
                "4000",
                "-f",
                "s16le",
                "-acodec",
                "pcm_s16le",
                "-",
            ],
            capture_output=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return [], None
    if result.returncode != 0 or not result.stdout:
        return [], None
    samples = array.array("h")
    samples.frombytes(result.stdout[: len(result.stdout) // 2 * 2])
    n = len(samples)
    if n == 0:
        return [], None
    points = min(points, n)
    bucket = n / points
    peaks: list[float] = []
    for i in range(points):
        chunk = samples[int(i * bucket) : max(int((i + 1) * bucket), int(i * bucket) + 1)]
        peaks.append(max(abs(min(chunk)), abs(max(chunk))) / 32768)
    top = max(peaks) or 1.0
    return [round(p / top, 3) for p in peaks], n / DECODE_RATE
