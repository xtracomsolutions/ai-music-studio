"""Stage 9: chord recognition from chroma features.

1. Harmonic chroma is averaged per musical beat (beat-synchronous chroma).
2. Each beat is scored against templates for 12 roots x 11 chord qualities (major, minor,
   7, maj7, m7, sus2, sus4, dim, aug, m7b5, dim7) by cosine similarity, weighted by a prior
   that favours simpler chords, plus a "no chord" state for silence.
3. A Viterbi pass with a change penalty picks the most likely sequence, so chords do not
   flicker on passing notes.
4. Beats with the same chord are merged into events; the bass line, when present, adds
   inversions (slash chords such as C/E).

Confidence per event = how well the chroma matched the chosen template and how far it was
ahead of the next-best chord.
"""

import numpy as np

from app.music.theory import CHORD_QUALITIES, chord_pitch_classes
from app.pipeline.datatypes import BeatGrid, ChordEvent, FloatArray, NoteEvent

CHANGE_PENALTY = 0.06
BASS_ROOT_WEIGHT = 0.12
NO_CHORD_SCORE = 0.42  # similarity a real chord must beat on a quiet beat
SILENCE_RATIO = 0.08  # beats quieter than this fraction of the median energy are silent


def _templates() -> tuple[FloatArray, list[tuple[int, str]]]:
    rows: list[FloatArray] = []
    labels: list[tuple[int, str]] = []
    for quality in CHORD_QUALITIES:
        for root in range(12):
            t = np.zeros(12)
            for i, pc in enumerate(chord_pitch_classes(root, quality.name)):
                t[pc] = 1.2 if i == 0 else 1.0  # slight root emphasis
            rows.append(t / np.linalg.norm(t))
            labels.append((root, quality.name))
    return np.array(rows), labels


TEMPLATES, LABELS = _templates()
PRIORS = np.array([q.prior for q in CHORD_QUALITIES for _ in range(12)])


def beat_chroma(
    chroma: FloatArray, hop: int, sr: int, grid: BeatGrid, duration: float
) -> tuple[FloatArray, FloatArray, int]:
    """Mean chroma and energy per musical beat. Returns (12 x beats, energy, first_beat)."""
    first = int(np.floor(grid.to_beat(0.0)))
    last = int(np.ceil(grid.to_beat(duration)))
    n_frames = chroma.shape[1]
    cols: list[FloatArray] = []
    energy: list[float] = []
    for k in range(first, last):
        a = int(grid.to_seconds(k) * sr / hop)
        b = int(grid.to_seconds(k + 1) * sr / hop)
        a, b = max(0, min(a, n_frames - 1)), max(0, min(b, n_frames))
        seg = chroma[:, a : max(b, a + 1)]
        v = seg.mean(axis=1) if seg.size else np.zeros(12)
        cols.append(v)
        energy.append(float(v.sum()))
    return np.array(cols).T if cols else np.zeros((12, 0)), np.array(energy), first


def score_beats(
    beats: FloatArray, energy: FloatArray, bass_beats: FloatArray | None = None
) -> FloatArray:
    """Similarity of each beat to each template. Shape: beats x (templates + 1); last = N."""
    compressed = np.log1p(100 * np.maximum(beats, 0))
    norms = np.linalg.norm(compressed, axis=0, keepdims=True)
    unit = compressed / np.where(norms > 0, norms, 1)
    sims = (TEMPLATES @ unit).T * PRIORS  # beats x templates
    if bass_beats is not None and bass_beats.shape == beats.shape:
        # The lowest sounding pitch is usually the chord root: separates Am from Fmaj7.
        b = np.maximum(bass_beats, 0) ** 2
        share = b / np.maximum(b.sum(axis=0, keepdims=True), 1e-12)  # 12 x beats
        roots = np.array([root for root, _ in LABELS])
        sims = sims + BASS_ROOT_WEIGHT * share[roots, :].T
    median = float(np.median(energy[energy > 0])) if np.any(energy > 0) else 0.0
    silent = energy < SILENCE_RATIO * median if median > 0 else np.ones_like(energy, bool)
    no_chord = np.where(silent, 1.0, NO_CHORD_SCORE)
    sims[silent] *= 0.2
    return np.concatenate([sims, no_chord[:, None]], axis=1)


def viterbi(scores: FloatArray, penalty: float = CHANGE_PENALTY) -> list[int]:
    n, k = scores.shape
    if n == 0:
        return []
    total = scores[0].copy()
    back = np.zeros((n, k), dtype=np.int32)
    for t in range(1, n):
        best_prev = int(np.argmax(total))
        switch = total[best_prev] - penalty
        stay = total
        take_switch = switch > stay
        back[t] = np.where(take_switch, best_prev, np.arange(k))
        total = np.where(take_switch, switch, stay) + scores[t]
    path = [int(np.argmax(total))]
    for t in range(n - 1, 0, -1):
        path.append(int(back[t, path[-1]]))
    return path[::-1]


def _slash_bass(
    root: int, quality: str, start_s: float, end_s: float, bass_notes: list[NoteEvent]
) -> int | None:
    weights = np.zeros(12)
    for n in bass_notes:
        overlap = min(n.end, end_s) - max(n.start, start_s)
        if overlap > 0:
            weights[n.pitch % 12] += overlap
    total = weights.sum()
    if total <= 0:
        return None
    pc = int(np.argmax(weights))
    if pc != root and pc in chord_pitch_classes(root, quality) and weights[pc] / total > 0.6:
        return pc
    return None


def mean_polyphony(notes: list[NoteEvent]) -> float:
    """Average number of notes sounding while anything sounds."""
    if not notes:
        return 0.0
    edges = sorted([(n.start, 1) for n in notes] + [(n.end, -1) for n in notes])
    active, last, weighted, sounding = 0, edges[0][0], 0.0, 0.0
    for t, delta in edges:
        if active > 0:
            weighted += active * (t - last)
            sounding += t - last
        active += delta
        last = t
    return weighted / sounding if sounding > 0 else 0.0


def detect_chords(
    chroma: FloatArray,
    hop: int,
    sr: int,
    grid: BeatGrid,
    duration: float,
    bass_notes: list[NoteEvent] | None = None,
    bass_chroma: FloatArray | None = None,
    polyphony: float | None = None,
) -> list[ChordEvent]:
    """`polyphony` (mean simultaneous notes) below 1.5 means a solo line: the chords are then
    only implied by the melody, and their confidence is halved."""
    beats, energy, first = beat_chroma(chroma, hop, sr, grid, duration)
    if beats.shape[1] == 0:
        return []
    bass_beats = None
    if bass_chroma is not None:
        bass_beats, _, _ = beat_chroma(bass_chroma, hop, sr, grid, duration)
    scores = score_beats(beats, energy, bass_beats)
    path = viterbi(scores)
    n_templates = len(LABELS)
    damping = 0.5 if polyphony is not None and polyphony < 1.5 else 1.0

    events: list[ChordEvent] = []
    i = 0
    while i < len(path):
        j = i
        while j + 1 < len(path) and path[j + 1] == path[i]:
            j += 1
        state = path[i]
        if state < n_templates:
            seg = scores[i : j + 1, :n_templates]
            chosen = seg[:, state]
            others = np.delete(seg, state, axis=1).max(axis=1)
            # Calibrated on recordings with known chords: a clean triad scores ~0.75-0.85,
            # and the runner-up is usually a close relative (e.g. C vs Cmaj7), hence the
            # small margin scale.
            fit = float(np.clip((chosen.mean() - 0.5) / 0.3, 0, 1))
            margin = float(np.clip((chosen - others).mean() / 0.03, 0, 1))
            root, quality = LABELS[state]
            start_beat, end_beat = float(first + i), float(first + j + 1)
            bass = _slash_bass(
                root,
                quality,
                grid.to_seconds(start_beat),
                grid.to_seconds(end_beat),
                bass_notes or [],
            )
            events.append(
                ChordEvent(
                    start_beat=max(start_beat, 0.0),
                    end_beat=end_beat,
                    root=root,
                    quality=quality,
                    bass=bass,
                    confidence=round((0.7 * fit + 0.3 * margin) * damping, 3),
                )
            )
        i = j + 1
    return [e for e in events if e.end_beat > e.start_beat]
