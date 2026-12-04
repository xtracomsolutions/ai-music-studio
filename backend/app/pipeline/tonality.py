"""Stage 4: musical key estimation.

Krumhansl-Kessler key profiles are correlated with a pitch-class distribution that combines
the harmonic chroma (what the audio sounds like) and, when available, the duration-weighted
histogram of transcribed notes (what was played). The bass register gets extra weight because
the tonic is usually prominent there.
"""

import numpy as np

from app.music.theory import Key
from app.pipeline.datatypes import FloatArray, KeyResult, NoteEvent

KK_MAJOR = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KK_MINOR = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def _normalise(v: FloatArray) -> FloatArray:
    total = float(np.sum(v))
    return v / total if total > 0 else v


def pitch_class_profile(
    chroma: FloatArray | None,
    bass_chroma: FloatArray | None = None,
    notes: list[NoteEvent] | None = None,
) -> FloatArray:
    parts: list[FloatArray] = []
    if chroma is not None and chroma.size:
        parts.append(_normalise(np.asarray(chroma, dtype=float).sum(axis=1)))
    if bass_chroma is not None and bass_chroma.size:
        parts.append(0.5 * _normalise(np.asarray(bass_chroma, dtype=float).sum(axis=1)))
    if notes:
        hist = np.zeros(12)
        for n in notes:
            hist[n.pitch % 12] += (n.end - n.start) * (0.5 + n.amplitude)
        parts.append(_normalise(hist))
    if not parts:
        return np.zeros(12)
    return _normalise(np.sum(parts, axis=0))


def estimate_key(profile: FloatArray) -> KeyResult:
    if not np.any(profile):
        return KeyResult(Key(0, "major"), 0.0, [])
    scores: list[tuple[Key, float]] = []
    for tonic in range(12):
        for mode, template in (("major", KK_MAJOR), ("minor", KK_MINOR)):
            r = float(np.corrcoef(profile, np.roll(template, tonic))[0, 1])
            scores.append((Key(tonic, mode), r if np.isfinite(r) else -1.0))
    scores.sort(key=lambda kv: kv[1], reverse=True)
    best, r1 = scores[0]
    r2 = scores[1][1]
    # Fit quality times separation from the runner-up (often the relative major/minor).
    fit = float(np.clip(r1, 0, 1))
    separation = float(np.clip((r1 - r2) / 0.12, 0, 1))
    confidence = round(fit * (0.4 + 0.6 * separation), 3)
    return KeyResult(
        key=best,
        confidence=confidence,
        candidates=[(k.name, round(r, 3)) for k, r in scores[:4]],
    )
