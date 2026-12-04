"""Render test audio with known musical content (tempo, key, chords, melody, bass).

Instruments are additive synthesis (harmonic partials with a piano-like decay) plus simple
drums, so the expected answer is known exactly.
"""

from dataclasses import dataclass, field

import numpy as np
import soundfile as sf

SR = 22050

# Chord name -> pitch classes (root first) for building the test progressions.
CHORDS = {
    "C": (0, [0, 4, 7]),
    "G": (7, [7, 11, 2]),
    "Am": (9, [9, 0, 4]),
    "F": (5, [5, 9, 0]),
    "Dm": (2, [2, 5, 9]),
    "Em": (4, [4, 7, 11]),
    "D": (2, [2, 6, 9]),
    "Bb": (10, [10, 2, 5]),
    "Eb": (3, [3, 7, 10]),
    "G7": (7, [7, 11, 2, 5]),
}


@dataclass
class Piece:
    bpm: float
    beats_per_bar: int
    progression: list[str]  # one chord per bar
    melody: list[tuple[int, float, float]]  # (midi, start_beat, duration_beats)
    bass: list[tuple[int, float, float]] = field(default_factory=list)
    lead_in_seconds: float = 0.0


def tone(midi: int, seconds: float, velocity: float = 0.6, sr: int = SR) -> np.ndarray:
    f0 = 440.0 * 2 ** ((midi - 69) / 12)
    t = np.arange(int(seconds * sr)) / sr
    wave = np.zeros_like(t)
    for h, amp in enumerate([1.0, 0.5, 0.33, 0.25, 0.15, 0.1], start=1):
        if f0 * h < sr / 2:
            wave += amp * np.sin(2 * np.pi * f0 * h * t)
    attack = np.minimum(1.0, t / 0.01)
    decay = np.exp(-t * 2.5)
    release = np.minimum(1.0, (seconds - t) / 0.03)
    return velocity * wave * attack * decay * np.clip(release, 0, 1) / 2.4


def kick(sr: int = SR) -> np.ndarray:
    t = np.arange(int(0.15 * sr)) / sr
    return 0.9 * np.sin(2 * np.pi * (50 + 80 * np.exp(-t * 30)) * t) * np.exp(-t * 25)


def hat(rng: np.random.Generator, sr: int = SR) -> np.ndarray:
    t = np.arange(int(0.05 * sr)) / sr
    return 0.15 * rng.standard_normal(t.size) * np.exp(-t * 80)


def render(piece: Piece, drums: bool = True, sr: int = SR) -> np.ndarray:
    spb = 60.0 / piece.bpm
    bars = len(piece.progression)
    total_beats = bars * piece.beats_per_bar
    lead = int(piece.lead_in_seconds * sr)
    out = np.zeros(lead + int((total_beats * spb + 1.0) * sr))
    rng = np.random.default_rng(7)

    def add(sig: np.ndarray, at_beat: float) -> None:
        i = lead + int(at_beat * spb * sr)
        j = min(out.size, i + sig.size)
        out[i:j] += sig[: j - i]

    for bar, name in enumerate(piece.progression):
        _, pcs = CHORDS[name]
        start = bar * piece.beats_per_bar
        # Chord pad: block chord in octave 4, re-struck on each beat ("comping").
        for beat in range(piece.beats_per_bar):
            for pc in pcs:
                accent = 0.32 if beat == 0 else 0.22
                add(tone(60 + pc, spb * 0.95, accent), start + beat)
        if drums:
            for beat in range(piece.beats_per_bar):
                if beat == 0 or (piece.beats_per_bar == 4 and beat == 2):
                    add(kick(), start + beat)
                add(hat(rng), start + beat)
                add(hat(rng) * 0.5, start + beat + 0.5)
    for midi, b, d in piece.bass:
        add(tone(midi, d * spb * 0.98, 0.7), b)
    for midi, b, d in piece.melody:
        add(tone(midi, d * spb * 0.95, 0.75), b)
    peak = np.max(np.abs(out))
    return (out / peak * 0.8).astype(np.float32) if peak > 0 else out.astype(np.float32)


def write(piece: Piece, path: str, drums: bool = True) -> None:
    sf.write(path, render(piece, drums=drums), SR, subtype="PCM_16")


def pop_in_c() -> Piece:
    """8 bars, 4/4, 112 BPM, C major: | C | G | Am | F | C | G | F | C |."""
    prog = ["C", "G", "Am", "F", "C", "G", "F", "C"]
    # Melody (octave 5): two half notes per bar drawn from the chord, plus a passing note.
    motifs = {
        "C": [(76, 0, 1), (74, 1, 1), (72, 2, 2)],
        "G": [(74, 0, 2), (71, 2, 2)],
        "Am": [(72, 0, 1), (76, 1, 1), (69, 2, 2)],
        "F": [(77, 0, 2), (72, 2, 2)],
    }
    melody = []
    bass = []
    for bar, name in enumerate(prog):
        root, _ = CHORDS[name]
        for midi, b, d in motifs[name]:
            melody.append((midi, bar * 4 + b, d))
        bass_note = 36 + root if root < 7 else 24 + root  # keep the bass between C2 and F#2/G1
        bass.append((bass_note, bar * 4, 2))
        bass.append((bass_note, bar * 4 + 2, 2))
    return Piece(bpm=112, beats_per_bar=4, progression=prog, melody=melody, bass=bass)


def waltz_in_f() -> Piece:
    """12 bars, 3/4, 96 BPM, F major (one flat): | F | Bb | C7 ... |."""
    prog = ["F", "F", "Bb", "Bb", "G7", "G7", "C", "C", "F", "Dm", "Bb", "F"]
    melody = []
    bass = []
    for bar, name in enumerate(prog):
        root, pcs = CHORDS[name]
        melody.append((72 + pcs[1], bar * 3, 2))
        melody.append((72 + pcs[2], bar * 3 + 2, 1))
        bass.append((36 + root if root < 7 else 24 + root, bar * 3, 3))
    return Piece(bpm=96, beats_per_bar=3, progression=prog, melody=melody, bass=bass)
