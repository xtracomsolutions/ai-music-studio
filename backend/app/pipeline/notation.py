"""Stages 12-13: MusicXML notation (music21).

Builds a score from the shared beat-based representation: a Melody staff (treble), a Harmony
staff (clef chosen from its register) and a Bass staff (bass clef), with the detected key
signature, time signature, tempo marking and chord symbols above the melody. Polyphonic parts
are "chordified" (simultaneous notes become chords, overlaps become ties); music21 then builds
measures, rests and ties across bar lines. MusicXML is the interchange format that the
Phase 4 sheet-music view renders with OpenSheetMusicDisplay.
"""

from dataclasses import dataclass

from music21 import (
    clef,
    harmony,
    metadata,
    meter,
    note,
    stream,
    tempo,
)
from music21 import (
    key as m21key,
)
from music21 import (
    pitch as m21pitch,
)

from app.music.theory import Key
from app.pipeline.datatypes import ChordEvent, QuantizedTrack

KIND = {
    "maj": "major",
    "min": "minor",
    "7": "dominant-seventh",
    "maj7": "major-seventh",
    "m7": "minor-seventh",
    "sus4": "suspended-fourth",
    "sus2": "suspended-second",
    "dim": "diminished",
    "aug": "augmented",
    "m7b5": "half-diminished-seventh",
    "dim7": "diminished-seventh",
}


@dataclass
class NotationSummary:
    measures: int
    parts: list[str]
    notes: int


def _m21_name(name: str) -> str:
    return name.replace("b", "-") if len(name) > 1 else name


def _pitch(midi: int, key: Key | None) -> m21pitch.Pitch:
    p = m21pitch.Pitch(midi=midi)
    if key is not None:
        p = m21pitch.Pitch(_m21_name(key.spell(midi % 12)) + str(midi // 12 - 1))
    return p


def _clef_for(track: QuantizedTrack) -> clef.Clef:
    if track.clef == "bass":
        return clef.BassClef()
    if track.clef == "treble":
        return clef.TrebleClef()
    pitches = sorted(n.pitch for n in track.notes)
    median = pitches[len(pitches) // 2] if pitches else 60
    return clef.BassClef() if median < 57 else clef.TrebleClef()


def build_score(
    title: str,
    tracks: list[QuantizedTrack],
    chords: list[ChordEvent],
    key: Key | None,
    beats_per_bar: int,
    tempo_bpm: float,
) -> stream.Score:
    score = stream.Score()
    score.metadata = metadata.Metadata()
    score.metadata.title = title
    score.metadata.composer = "Transcribed by AI Music Studio (estimate)"

    for index, track in enumerate(tracks):
        if not track.notes:
            continue
        part = stream.Part()
        part.id = track.role
        part.partName = track.name
        part.insert(0, _clef_for(track))
        if key is not None:
            part.insert(0, m21key.KeySignature(key.fifths))
        part.insert(0, meter.TimeSignature(f"{beats_per_bar}/4"))
        if index == 0:
            part.insert(0, tempo.MetronomeMark(number=round(tempo_bpm)))

        voice = stream.Part()
        for q in track.notes:
            n = note.Note(_pitch(q.pitch, key))
            n.quarterLength = q.duration_beats
            n.volume.velocity = q.velocity
            voice.insert(q.start_beat, n)
        flat = voice.chordify() if len(track.notes) > 1 else voice
        for el in flat.notesAndRests:
            if el.isRest:
                continue
            part.insert(el.offset, el)

        if index == 0:
            for c in chords:
                root = _m21_name(key.spell(c.root) if key else m21pitch.Pitch(c.root).name)
                bass = None
                if c.bass is not None:
                    bass = _m21_name(key.spell(c.bass) if key else m21pitch.Pitch(c.bass).name)
                cs = harmony.ChordSymbol(root=root, bass=bass, kind=KIND[c.quality])
                cs.writeAsChord = False
                part.insert(c.start_beat, cs)
        score.insert(0, part)

    if not score.parts:
        # Nothing was transcribed: still write a valid, empty score with the analysis.
        part = stream.Part()
        part.partName = "Melody"
        part.insert(0, clef.TrebleClef())
        if key is not None:
            part.insert(0, m21key.KeySignature(key.fifths))
        part.insert(0, meter.TimeSignature(f"{beats_per_bar}/4"))
        part.insert(0, tempo.MetronomeMark(number=round(tempo_bpm)))
        r = note.Rest()
        r.quarterLength = beats_per_bar
        part.insert(0, r)
        score.insert(0, part)
    return score


def write_musicxml(score: stream.Score, path: str) -> NotationSummary:
    made = score.makeNotation(inPlace=False)
    made.write("musicxml", fp=path)
    first = made.parts[0]
    return NotationSummary(
        measures=len(first.getElementsByClass(stream.Measure)),
        parts=[str(p.partName) for p in made.parts],
        notes=sum(len(p.recurse().notes) for p in made.parts),
    )
