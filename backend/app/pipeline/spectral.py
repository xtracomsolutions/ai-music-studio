"""Stages 5-6: source separation and harmonic/frequency analysis (librosa).

Separation uses harmonic-percussive source separation (HPSS, median filtering of the
spectrogram). The harmonic part feeds chroma for key and chord detection; drums and other
transients go to the percussive part, which keeps them from smearing the harmony.
Long files are processed in overlapping chunks to bound memory use.
"""

import librosa
import numpy as np

from app.pipeline.datatypes import FloatArray, SpectralResult

CHROMA_HOP = 1024
CHUNK_SECONDS = 30.0
PAD_SECONDS = 1.0


def hpss_chunked(y: FloatArray, sr: int) -> tuple[FloatArray, FloatArray]:
    chunk = int(CHUNK_SECONDS * sr)
    pad = int(PAD_SECONDS * sr)
    harmonic = np.zeros_like(y)
    percussive = np.zeros_like(y)
    for start in range(0, len(y), chunk):
        a, b = max(0, start - pad), min(len(y), start + chunk + pad)
        h, p = librosa.effects.hpss(y[a:b])
        keep_a = start - a
        keep_b = keep_a + min(chunk, len(y) - start)
        harmonic[start : start + (keep_b - keep_a)] = h[keep_a:keep_b]
        percussive[start : start + (keep_b - keep_a)] = p[keep_a:keep_b]
    return harmonic, percussive


def analyse_spectrum(y: FloatArray, sr: int) -> SpectralResult:
    harmonic, percussive = hpss_chunked(y, sr)

    tuning = float(librosa.estimate_tuning(y=harmonic, sr=sr))
    chroma = librosa.feature.chroma_cqt(
        y=harmonic, sr=sr, hop_length=CHROMA_HOP, tuning=tuning, n_octaves=6, norm=None
    )
    # Bass register only (C1-B3): used for slash chords and as a key cue.
    bass_chroma = librosa.feature.chroma_cqt(
        y=harmonic,
        sr=sr,
        hop_length=CHROMA_HOP,
        tuning=tuning,
        fmin=librosa.note_to_hz("C1"),
        n_octaves=3,
        norm=None,
    )

    e_h = float(np.sum(harmonic.astype(np.float64) ** 2))
    e_p = float(np.sum(percussive.astype(np.float64) ** 2))
    total = e_h + e_p + 1e-12
    centroid = librosa.feature.spectral_centroid(y=y, sr=sr, hop_length=CHROMA_HOP)
    rolloff = librosa.feature.spectral_rolloff(y=y, sr=sr, hop_length=CHROMA_HOP)
    flatness = librosa.feature.spectral_flatness(y=y, hop_length=CHROMA_HOP)
    rms = librosa.feature.rms(y=y, hop_length=CHROMA_HOP)
    features = {
        "harmonic_ratio": round(e_h / total, 3),
        "percussive_ratio": round(e_p / total, 3),
        "tuning_offset_cents": round(tuning * 100, 1),
        "spectral_centroid_hz": round(float(np.mean(centroid)), 1),
        "spectral_rolloff_hz": round(float(np.mean(rolloff)), 1),
        "spectral_flatness": round(float(np.mean(flatness)), 4),
        "rms_mean": round(float(np.mean(rms)), 4),
    }
    return SpectralResult(
        harmonic=harmonic,
        percussive=percussive,
        chroma=chroma,
        bass_chroma=bass_chroma,
        hop_length=CHROMA_HOP,
        features=features,
        separation_method="hpss",
    )
