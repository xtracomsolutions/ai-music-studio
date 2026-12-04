"""Stages 7-8: polyphonic note transcription (Basic Pitch) and melody / bass extraction.

Basic Pitch (Spotify, Apache-2.0) runs from its bundled ONNX model with onnxruntime on CPU.
Its note events are split into three lines:

- melody: the highest sounding note at each moment (skyline), made monophonic;
- bass: the lowest sounding note below G3, made monophonic;
- harmony: everything else (chord tones, inner voices).
"""

import bisect
import logging
from functools import lru_cache
from typing import Any

import numpy as np

from app.pipeline.datatypes import NoteEvent, NoteTracks

log = logging.getLogger(__name__)

BASS_MAX_PITCH = 55  # G3: notes at or above this are never treated as bass
SOLO_MELODY_MIN_PITCH = 52  # E3: a lone note at or above this is melody, below it bass
MIN_NOTE_SECONDS = 0.05


@lru_cache(maxsize=1)
def _model() -> Any:
    # Imported lazily: loading onnxruntime and the model takes a moment and only the worker
    # needs it.
    # basic_pitch warns at import about every optional backend (TensorFlow, CoreML, TFLite)
    # that is not installed; we deliberately use only ONNX, so silence that noise.
    root = logging.getLogger()
    level = root.level
    root.setLevel(logging.ERROR)
    try:
        from basic_pitch import ICASSP_2022_MODEL_PATH
        from basic_pitch.inference import Model
    finally:
        root.setLevel(level)
    return Model(ICASSP_2022_MODEL_PATH)


def transcribe_notes(
    wav_path: str,
    onset_threshold: float = 0.5,
    frame_threshold: float = 0.3,
    min_note_ms: float = 100.0,
) -> list[NoteEvent]:
    from basic_pitch.inference import predict

    _, _, events = predict(
        wav_path,
        _model(),
        onset_threshold=onset_threshold,
        frame_threshold=frame_threshold,
        minimum_note_length=min_note_ms,
        minimum_frequency=27.5,  # A0
        maximum_frequency=4186.0,  # C8
        melodia_trick=True,
    )
    notes = [
        NoteEvent(
            start=float(start),
            end=float(end),
            pitch=int(pitch),
            amplitude=float(np.clip(amp, 0, 1)),
        )
        for start, end, pitch, amp, _bends in events
        if end - start >= MIN_NOTE_SECONDS
    ]
    notes = remove_harmonic_ghosts(notes)
    notes.sort(key=lambda n: (n.start, n.pitch))
    return notes


GHOST_INTERVALS = (12, 19, 24)  # octave, octave + fifth, two octaves
GHOST_RATIO = 0.85
ONSET_TOLERANCE = 0.06


def remove_harmonic_ghosts(notes: list[NoteEvent]) -> list[NoteEvent]:
    """Drop notes that are overtones of a louder note starting at the same time.

    Note-transcription models often report a quieter copy of a note an octave (or an
    octave and a fifth) above it. A real doubling played at a similar level is kept.
    """
    notes = sorted(notes, key=lambda n: n.start)
    starts = [n.start for n in notes]
    keep: list[NoteEvent] = []
    for note in notes:
        lo = bisect.bisect_left(starts, note.start - ONSET_TOLERANCE)
        hi = bisect.bisect_right(starts, note.start + ONSET_TOLERANCE)
        ghost = any(
            notes[j].pitch == note.pitch - interval
            and notes[j].amplitude * GHOST_RATIO > note.amplitude
            and notes[j].end > note.start
            for j in range(lo, hi)
            for interval in GHOST_INTERVALS
        )
        if not ghost:
            keep.append(note)
    return keep


def _overlapping(notes: list[NoteEvent], starts: list[float], i: int, max_dur: float) -> list[int]:
    """Indices of notes that sound during the middle of note i."""
    n = notes[i]
    mid_a = n.start + (n.end - n.start) * 0.25
    mid_b = n.end - (n.end - n.start) * 0.25
    lo = bisect.bisect_left(starts, n.start - max_dur)
    hi = bisect.bisect_left(starts, mid_b)
    return [j for j in range(lo, hi) if notes[j].end > mid_a]


def _make_monophonic(
    line: list[NoteEvent], prefer_high: bool
) -> tuple[list[NoteEvent], list[NoteEvent]]:
    """Trim overlaps so only one note sounds at a time. Returns (kept, displaced)."""
    line = sorted(line, key=lambda n: (n.start, -n.pitch if prefer_high else n.pitch))
    out: list[NoteEvent] = []
    displaced: list[NoteEvent] = []
    for note in line:
        if out and note.start < out[-1].end:
            prev = out[-1]
            if abs(note.start - prev.start) < 0.03:
                # Same onset: the line keeps its outer voice; the other note is harmony.
                displaced.append(note)
                continue
            trimmed = NoteEvent(prev.start, note.start, prev.pitch, prev.amplitude)
            if trimmed.end - trimmed.start < MIN_NOTE_SECONDS:
                displaced.append(out.pop())
            else:
                out[-1] = trimmed
        out.append(note)
    return out, displaced


def split_voices(
    notes: list[NoteEvent],
) -> tuple[list[NoteEvent], list[NoteEvent], list[NoteEvent]]:
    if not notes:
        return [], [], []
    notes = sorted(notes, key=lambda n: (n.start, n.pitch))
    starts = [n.start for n in notes]
    max_dur = max(n.end - n.start for n in notes)
    role: list[str] = []
    for i, note in enumerate(notes):
        group = _overlapping(notes, starts, i, max_dur)
        pitches = [notes[j].pitch for j in group] or [note.pitch]
        alone = len(set(pitches)) <= 1
        if alone:
            role.append("melody" if note.pitch >= SOLO_MELODY_MIN_PITCH else "bass")
        elif note.pitch >= max(pitches):
            role.append("melody")
        elif note.pitch <= min(pitches) and note.pitch < BASS_MAX_PITCH:
            role.append("bass")
        else:
            role.append("harmony")
    melody_raw = [n for n, r in zip(notes, role, strict=True) if r == "melody"]
    bass_raw = [n for n, r in zip(notes, role, strict=True) if r == "bass"]
    harmony = [n for n, r in zip(notes, role, strict=True) if r == "harmony"]
    melody, displaced_m = _make_monophonic(melody_raw, prefer_high=True)
    bass, displaced_b = _make_monophonic(bass_raw, prefer_high=False)
    # Notes pushed out of a line are not lost: they move to the harmony.
    harmony = sorted(harmony + displaced_m + displaced_b, key=lambda n: (n.start, n.pitch))
    return melody, bass, harmony


def extract_tracks(wav_path: str) -> NoteTracks:
    notes = transcribe_notes(wav_path)
    melody, bass, harmony = split_voices(notes)
    return NoteTracks(
        melody=melody, bass=bass, harmony=harmony, all_notes=notes, model="basic-pitch"
    )
