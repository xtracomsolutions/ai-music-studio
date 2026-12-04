"""Pitch classes, key names, enharmonic spelling and chord vocabulary.

Pitch classes are integers 0-11 with C = 0. Keys are written the way the project stores them:
"C", "F#", "Bb" for major and "Am", "C#m", "Ebm" for minor.
"""

from dataclasses import dataclass

SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

# Conventional key names: the spelling a musician expects for each tonic.
MAJOR_KEY_NAMES = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
MINOR_KEY_NAMES = ["Cm", "C#m", "Dm", "Ebm", "Em", "Fm", "F#m", "Gm", "G#m", "Am", "Bbm", "Bm"]

# Number of sharps (positive) or flats (negative) in each key's signature, indexed by tonic.
MAJOR_FIFTHS = [0, -5, 2, -3, 4, -1, 6, 1, -4, 3, -2, 5]
MINOR_FIFTHS = [-3, 4, -1, -6, 1, -4, 3, -2, 5, 0, -5, 2]


@dataclass(frozen=True)
class Key:
    tonic: int  # pitch class
    mode: str  # "major" | "minor"

    @property
    def name(self) -> str:
        names = MAJOR_KEY_NAMES if self.mode == "major" else MINOR_KEY_NAMES
        return names[self.tonic]

    @property
    def fifths(self) -> int:
        """Key signature as music21/MusicXML expect: sharps > 0, flats < 0."""
        return (MAJOR_FIFTHS if self.mode == "major" else MINOR_FIFTHS)[self.tonic]

    @property
    def uses_flats(self) -> bool:
        return self.fifths < 0

    def spell(self, pitch_class: int) -> str:
        return (FLAT_NAMES if self.uses_flats else SHARP_NAMES)[pitch_class % 12]


def parse_key(name: str) -> Key:
    """Parse "C", "F#", "Bb", "Am", "C#m" into a Key."""
    mode = "minor" if name.endswith("m") else "major"
    tonic_name = name[:-1] if mode == "minor" else name
    return Key(pitch_class(tonic_name), mode)


def pitch_class(name: str) -> int:
    if name in SHARP_NAMES:
        return SHARP_NAMES.index(name)
    if name in FLAT_NAMES:
        return FLAT_NAMES.index(name)
    raise ValueError(f"Unknown pitch name: {name}")


def note_name(midi: int, key: Key | None = None) -> str:
    """MIDI number to a spelled name with octave, e.g. 61 -> "C#4" (or "Db4" in a flat key)."""
    names = FLAT_NAMES if key is not None and key.uses_flats else SHARP_NAMES
    return f"{names[midi % 12]}{midi // 12 - 1}"


# ---- Chords -------------------------------------------------------------------------------


@dataclass(frozen=True)
class ChordQuality:
    name: str  # stored in chord_progressions.quality
    suffix: str  # appended to the root in the chord symbol
    intervals: tuple[int, ...]
    prior: float  # multiplier on the template score: favours common, simpler chords


# Order matters only for ties. Priors were tuned on synthetic and real recordings so that a
# melody note passing over a triad does not turn it into a seventh chord.
CHORD_QUALITIES: list[ChordQuality] = [
    ChordQuality("maj", "", (0, 4, 7), 1.0),
    ChordQuality("min", "m", (0, 3, 7), 1.0),
    ChordQuality("7", "7", (0, 4, 7, 10), 0.87),
    ChordQuality("maj7", "maj7", (0, 4, 7, 11), 0.85),
    ChordQuality("m7", "m7", (0, 3, 7, 10), 0.86),
    ChordQuality("sus4", "sus4", (0, 5, 7), 0.9),
    ChordQuality("sus2", "sus2", (0, 2, 7), 0.88),
    ChordQuality("dim", "dim", (0, 3, 6), 0.87),
    ChordQuality("aug", "aug", (0, 4, 8), 0.85),
    ChordQuality("m7b5", "m7b5", (0, 3, 6, 10), 0.84),
    ChordQuality("dim7", "dim7", (0, 3, 6, 9), 0.83),
]
QUALITY_BY_NAME = {q.name: q for q in CHORD_QUALITIES}


def chord_symbol(root: int, quality: str, bass: int | None, key: Key | None = None) -> str:
    spell = key.spell if key else (lambda pc: SHARP_NAMES[pc % 12])
    symbol = spell(root) + QUALITY_BY_NAME[quality].suffix
    if bass is not None and bass != root:
        symbol += "/" + spell(bass)
    return symbol


def chord_pitch_classes(root: int, quality: str) -> list[int]:
    return [(root + i) % 12 for i in QUALITY_BY_NAME[quality].intervals]
