"""Data passed between pipeline stages."""

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import numpy.typing as npt

from app.music.theory import Key

# numpy's precise dtypes add noise without catching real bugs in this code.
FloatArray = npt.NDArray[Any]


@dataclass
class DecodedAudio:
    path: str  # normalised mono WAV at `sample_rate`
    samples: FloatArray
    sample_rate: int
    duration_seconds: float
    loudness_lufs: float | None  # integrated loudness of the original, before normalising
    peak_dbfs: float | None


@dataclass
class BeatGrid:
    """Maps seconds to musical beats. Beat 0 is the first downbeat at or before t = 0."""

    beat_times: list[float]
    beats_per_bar: int
    origin: float  # raw beat index (see `raw_index`) that becomes musical beat 0

    @property
    def period(self) -> float:
        if len(self.beat_times) >= 2:
            return float(np.median(np.diff(self.beat_times)))
        return 0.5

    def raw_index(self, t: float) -> float:
        b = self.beat_times
        if len(b) < 2:
            return t / self.period
        if t < b[0]:
            return (t - b[0]) / (b[1] - b[0])
        if t > b[-1]:
            return len(b) - 1 + (t - b[-1]) / (b[-1] - b[-2])
        return float(np.interp(t, b, np.arange(len(b))))

    def to_beat(self, t: float) -> float:
        return self.raw_index(t) - self.origin

    def to_seconds(self, beat: float) -> float:
        raw = beat + self.origin
        b = self.beat_times
        if len(b) < 2:
            return raw * self.period
        if raw < 0:
            return b[0] + raw * (b[1] - b[0])
        if raw > len(b) - 1:
            return b[-1] + (raw - (len(b) - 1)) * (b[-1] - b[-2])
        return float(np.interp(raw, np.arange(len(b)), b))


@dataclass
class RhythmResult:
    tempo_bpm: float
    tempo_confidence: float
    time_signature: str
    time_signature_confidence: float
    grid: BeatGrid
    onset_envelope: FloatArray
    hop_length: int


@dataclass
class SpectralResult:
    harmonic: FloatArray
    percussive: FloatArray
    chroma: FloatArray  # 12 x frames, from the harmonic component
    bass_chroma: FloatArray  # 12 x frames, low register only
    hop_length: int
    features: dict[str, float]
    separation_method: str


@dataclass
class KeyResult:
    key: Key
    confidence: float
    candidates: list[tuple[str, float]]  # best few (name, correlation)


@dataclass
class NoteEvent:
    start: float  # seconds
    end: float
    pitch: int  # MIDI number
    amplitude: float  # 0..1, model activation (used as confidence and velocity)


@dataclass
class NoteTracks:
    melody: list[NoteEvent]
    bass: list[NoteEvent]
    harmony: list[NoteEvent]
    all_notes: list[NoteEvent]
    model: str


@dataclass
class ChordEvent:
    start_beat: float
    end_beat: float
    root: int
    quality: str
    bass: int | None
    confidence: float

    @property
    def duration_beats(self) -> float:
        return self.end_beat - self.start_beat


@dataclass
class QuantizedNote:
    pitch: int
    start_beat: float
    duration_beats: float
    velocity: int
    confidence: float


@dataclass
class QuantizedTrack:
    name: str
    role: str  # TrackRole value
    clef: str
    gm_program: int
    notes: list[QuantizedNote] = field(default_factory=list)
