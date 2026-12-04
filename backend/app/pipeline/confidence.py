"""Stage 14: transcription confidence.

Every number is an estimate between 0 and 1, shown to the user next to the result:

- notes: mean Basic Pitch activation of the detected notes, duration-weighted;
- chords: duration-weighted mean of the chord confidences;
- tempo, metre and key: from their stages (beat regularity and pulse clarity; accent
  contrast; key-profile fit and separation from the runner-up).

The overall score weights the parts by how much they shape the written result.
"""

from dataclasses import asdict, dataclass

from app.pipeline.datatypes import ChordEvent, NoteEvent

WEIGHTS = {"notes": 0.35, "chords": 0.25, "key": 0.15, "tempo": 0.15, "metre": 0.10}


@dataclass
class ConfidenceReport:
    notes: float
    chords: float
    key: float
    tempo: float
    metre: float
    overall: float

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


def note_confidence(notes: list[NoteEvent]) -> float:
    total = sum(n.end - n.start for n in notes)
    if total <= 0:
        return 0.0
    # Activations of clearly played notes sit around 0.5-0.8; rescale so that reads as high.
    mean = sum(n.amplitude * (n.end - n.start) for n in notes) / total
    return round(min(1.0, max(0.0, (mean - 0.2) / 0.5)), 3)


def chord_confidence(chords: list[ChordEvent]) -> float:
    total = sum(c.duration_beats for c in chords)
    if total <= 0:
        return 0.0
    return round(sum(c.confidence * c.duration_beats for c in chords) / total, 3)


def combine(
    notes: float, chords: float, key: float, tempo: float, metre: float
) -> ConfidenceReport:
    parts = {"notes": notes, "chords": chords, "key": key, "tempo": tempo, "metre": metre}
    overall = sum(WEIGHTS[k] * v for k, v in parts.items())
    return ConfidenceReport(**{k: round(v, 3) for k, v in parts.items()}, overall=round(overall, 3))
