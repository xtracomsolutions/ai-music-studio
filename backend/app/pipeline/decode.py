"""Stage 1-2: validate the source and decode it to normalised mono PCM with FFmpeg.

Loudness is measured and normalised with FFmpeg's EBU R128 `loudnorm` filter, so quiet phone
recordings and loud masters reach the analysis stages at a similar level.
"""

import json
import re
import subprocess

import numpy as np
import soundfile as sf

from app.core.config import get_settings
from app.pipeline.datatypes import DecodedAudio

ANALYSIS_SAMPLE_RATE = 22050  # Basic Pitch and librosa both work at 22.05 kHz
TARGET_LUFS = -16.0


class DecodeError(Exception):
    pass


def _loudnorm_stats(stderr: str) -> dict[str, str]:
    # loudnorm prints a JSON block at the end of stderr when print_format=json.
    match = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, re.S)
    if not match:
        return {}
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return {}
    return {str(k): str(v) for k, v in data.items()}


def _as_float(value: str | None) -> float | None:
    try:
        f = float(value) if value is not None else None
    except ValueError:
        return None
    return f if f is not None and np.isfinite(f) else None


def decode(source_path: str, out_path: str, timeout: int = 600) -> DecodedAudio:
    s = get_settings()
    cmd = [
        s.ffmpeg_path,
        "-v",
        "info",
        "-nostdin",
        "-y",
        "-i",
        source_path,
        "-vn",
        "-ac",
        "1",
        "-af",
        f"loudnorm=I={TARGET_LUFS}:TP=-1.5:LRA=11:print_format=json",
        "-ar",
        str(ANALYSIS_SAMPLE_RATE),
        "-c:a",
        "pcm_f32le",
        out_path,
    ]
    try:
        result = subprocess.run(  # noqa: S603
            cmd, capture_output=True, timeout=timeout, check=False, text=True
        )
    except subprocess.TimeoutExpired as exc:
        raise DecodeError("Decoding the audio took too long") from exc
    except OSError as exc:
        raise DecodeError(f"FFmpeg is not available: {exc}") from exc
    if result.returncode != 0:
        tail = (result.stderr or "").strip().splitlines()[-3:]
        raise DecodeError("FFmpeg could not decode the audio: " + " ".join(tail))

    samples, sr = sf.read(out_path, dtype="float32", always_2d=False)
    if samples.ndim > 1:
        samples = samples.mean(axis=1)
    if samples.size < sr * 0.5:
        raise DecodeError("The audio is shorter than half a second")
    if not np.any(np.abs(samples) > 1e-4):
        raise DecodeError("The audio is silent")

    stats = _loudnorm_stats(result.stderr or "")
    peak = float(np.max(np.abs(samples)))
    return DecodedAudio(
        path=out_path,
        samples=samples,
        sample_rate=int(sr),
        duration_seconds=round(samples.size / sr, 3),
        loudness_lufs=_as_float(stats.get("input_i")),
        peak_dbfs=round(20 * np.log10(peak), 2) if peak > 0 else None,
    )
