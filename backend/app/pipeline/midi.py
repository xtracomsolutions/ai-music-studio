"""Stage 11: Standard MIDI File generation (pretty_midi).

The internal representation is in beats; the MIDI file uses the detected tempo, so it plays
in time with itself (not with the original recording's tempo drift). Key and time signature
meta events are included. `verify_midi` reopens the written file to make sure it is valid.
"""

import pretty_midi

from app.music.theory import Key, chord_symbol
from app.pipeline.datatypes import ChordEvent, QuantizedTrack


def build_midi(
    tracks: list[QuantizedTrack],
    tempo_bpm: float,
    beats_per_bar: int,
    key: Key | None,
    chords: list[ChordEvent] | None = None,
) -> pretty_midi.PrettyMIDI:
    pm = pretty_midi.PrettyMIDI(initial_tempo=tempo_bpm)
    spb = 60.0 / tempo_bpm
    pm.time_signature_changes.append(pretty_midi.TimeSignature(beats_per_bar, 4, 0.0))
    if key is not None:
        key_number = key.tonic + (12 if key.mode == "minor" else 0)
        pm.key_signature_changes.append(pretty_midi.KeySignature(key_number, 0.0))
    for track in tracks:
        if not track.notes:
            continue
        inst = pretty_midi.Instrument(program=track.gm_program, name=track.name)
        for n in track.notes:
            inst.notes.append(
                pretty_midi.Note(
                    velocity=n.velocity,
                    pitch=n.pitch,
                    start=n.start_beat * spb,
                    end=(n.start_beat + n.duration_beats) * spb,
                )
            )
        pm.instruments.append(inst)
    # Chord names as MIDI text/lyric markers, so DAWs show the progression.
    for c in chords or []:
        pm.lyrics.append(
            pretty_midi.Lyric(chord_symbol(c.root, c.quality, c.bass, key), c.start_beat * spb)
        )
    return pm


def write_midi(pm: pretty_midi.PrettyMIDI, path: str) -> None:
    pm.write(path)


def verify_midi(path: str) -> int:
    """Reopen the file; returns the number of notes it contains."""
    reopened = pretty_midi.PrettyMIDI(path)
    return sum(len(i.notes) for i in reopened.instruments)
