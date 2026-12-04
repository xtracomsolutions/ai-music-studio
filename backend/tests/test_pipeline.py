"""Pipeline stages on audio with known musical content (no database)."""

import itertools
import os
import subprocess
import tempfile
from collections.abc import Iterator

import numpy as np
import pretty_midi
import pytest
from music21 import converter, harmony, key, meter, stream

from app.music.theory import Key, chord_symbol, note_name, parse_key
from app.pipeline import chords, decode, midi, notation, notes, quantize, rhythm, spectral, tonality
from app.pipeline.datatypes import BeatGrid, NoteEvent, QuantizedTrack
from tests import synth


@pytest.fixture(scope="module")
def workdir() -> Iterator[str]:
    with tempfile.TemporaryDirectory(prefix="ams-pipe-") as d:
        yield d


def run_pipeline(piece: synth.Piece, workdir: str, name: str) -> dict:
    src = os.path.join(workdir, f"{name}.wav")
    synth.write(piece, src)
    d = decode.decode(src, os.path.join(workdir, f"{name}-norm.wav"))
    sp = spectral.analyse_spectrum(d.samples, d.sample_rate)
    rh = rhythm.analyse_rhythm(d.samples, d.sample_rate, sp.chroma, sp.hop_length)
    all_notes = notes.transcribe_notes(d.path)
    k = tonality.estimate_key(tonality.pitch_class_profile(sp.chroma, sp.bass_chroma, all_notes))
    mel, bas, har = notes.split_voices(all_notes)
    ch = chords.detect_chords(
        sp.chroma, sp.hop_length, d.sample_rate, rh.grid, d.duration_seconds, bas, sp.bass_chroma
    )
    tracks = [
        QuantizedTrack(
            "Melody", "melody", "treble", 0, quantize.quantize_notes(mel, rh.grid, True)
        ),
        QuantizedTrack("Harmony", "harmony", "auto", 0, quantize.quantize_notes(har, rh.grid)),
        QuantizedTrack("Bass", "bass", "bass", 33, quantize.quantize_notes(bas, rh.grid, True)),
    ]
    return {"decoded": d, "rhythm": rh, "key": k, "chords": ch, "tracks": tracks}


@pytest.fixture(scope="module")
def pop(workdir: str) -> dict:
    return run_pipeline(synth.pop_in_c(), workdir, "pop")


@pytest.fixture(scope="module")
def waltz(workdir: str) -> dict:
    return run_pipeline(synth.waltz_in_f(), workdir, "waltz")


def chord_per_bar(events, bars: int, bpb: int, k: Key) -> list[str]:
    """The chord sounding in the middle of each bar."""
    out = []
    for bar in range(bars):
        mid = bar * bpb + bpb / 2
        sym = next(
            (
                chord_symbol(c.root, c.quality, None, k)
                for c in events
                if c.start_beat <= mid < c.end_beat
            ),
            "N",
        )
        out.append(sym)
    return out


# ---- Theory ---------------------------------------------------------------------------------


def test_key_names_and_spelling():
    assert parse_key("Bb") == Key(10, "major")
    assert parse_key("F#m") == Key(6, "minor")
    assert Key(5, "major").fifths == -1 and Key(5, "major").spell(10) == "Bb"
    assert Key(7, "major").fifths == 1 and Key(7, "major").spell(6) == "F#"
    assert Key(9, "minor").name == "Am" and Key(9, "minor").fifths == 0
    assert note_name(61, Key(5, "major")) == "Db4"
    assert note_name(60) == "C4"
    assert chord_symbol(0, "maj", 4) == "C/E"
    assert chord_symbol(10, "m7", None, Key(3, "major")) == "Bbm7"


# ---- Decode -----------------------------------------------------------------------------------


def test_decode_normalises_and_measures_loudness(workdir):
    src = os.path.join(workdir, "quiet.wav")
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "sine=f=330:d=3",
            "-af",
            "volume=0.05",
            "-ac",
            "2",
            "-ar",
            "44100",
            src,
        ],
        check=True,
    )
    d = decode.decode(src, os.path.join(workdir, "quiet-norm.wav"))
    assert d.sample_rate == 22050 and d.samples.ndim == 1
    assert d.duration_seconds == pytest.approx(3.0, abs=0.05)
    assert d.loudness_lufs is not None and d.loudness_lufs < -30  # quiet original
    rms_db = 20 * np.log10(np.sqrt(np.mean(d.samples**2)))
    assert rms_db > -25  # brought up towards -16 LUFS


def test_decode_rejects_silence(workdir):
    src = os.path.join(workdir, "silent.wav")
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=d=2", src], check=True
    )
    with pytest.raises(decode.DecodeError, match="silent"):
        decode.decode(src, os.path.join(workdir, "silent-norm.wav"))


# ---- Known songs ---------------------------------------------------------------------------------


def test_pop_tempo_metre_and_key(pop):
    rh = pop["rhythm"]
    assert rh.tempo_bpm == pytest.approx(112, abs=2)
    assert rh.time_signature == "4/4"
    assert rh.tempo_confidence > 0.6
    assert pop["key"].key.name == "C"
    assert pop["key"].confidence > 0.5


def test_pop_chords(pop):
    expected = ["C", "G", "Am", "F", "C", "G", "F", "C"]
    got = chord_per_bar(pop["chords"], 8, 4, pop["key"].key)
    correct = sum(a == b for a, b in zip(expected, got, strict=True))
    assert correct >= 7, got
    assert all(0 <= c.confidence <= 1 for c in pop["chords"])


def test_pop_melody_and_bass(pop):
    piece = synth.pop_in_c()
    melody = {(round(n.start_beat * 4) / 4): n.pitch for n in pop["tracks"][0].notes}
    hits = sum(1 for pitch, start, _ in piece.melody if melody.get(start) == pitch)
    assert hits / len(piece.melody) >= 0.7, melody
    bass = {n.start_beat: n.pitch for n in pop["tracks"][2].notes}
    bass_hits = sum(1 for pitch, start, _ in piece.bass if bass.get(start) == pitch)
    assert bass_hits / len(piece.bass) >= 0.8, bass


def test_waltz_three_four_in_f(waltz):
    assert waltz["rhythm"].time_signature == "3/4"
    assert waltz["rhythm"].tempo_bpm == pytest.approx(96, abs=2)
    assert waltz["key"].key.name == "F"
    expected = synth.waltz_in_f().progression
    got = chord_per_bar(waltz["chords"], len(expected), 3, waltz["key"].key)
    correct = sum(a == b for a, b in zip(expected, got, strict=True))
    assert correct >= len(expected) - 2, got


def test_midi_roundtrip(pop, workdir):
    rh, k = pop["rhythm"], pop["key"].key
    pm = midi.build_midi(pop["tracks"], rh.tempo_bpm, 4, k, pop["chords"])
    path = os.path.join(workdir, "pop.mid")
    midi.write_midi(pm, path)
    total = sum(len(t.notes) for t in pop["tracks"])
    assert midi.verify_midi(path) == total
    reopened = pretty_midi.PrettyMIDI(path)
    assert [i.name for i in reopened.instruments] == ["Melody", "Harmony", "Bass"]
    assert reopened.get_tempo_changes()[1][0] == pytest.approx(rh.tempo_bpm, abs=0.01)
    assert reopened.time_signature_changes[0].numerator == 4
    # Durations survive the round trip (beats -> seconds -> beats).
    spb = 60 / rh.tempo_bpm
    first = pop["tracks"][0].notes[0]
    m = reopened.instruments[0].notes[0]
    assert (m.end - m.start) / spb == pytest.approx(first.duration_beats, abs=1e-3)


def test_musicxml_renders_back(pop, waltz, workdir):
    for name, result, fifths, ts in (("pop", pop, 0, "4/4"), ("waltz", waltz, -1, "3/4")):
        rh, k = result["rhythm"], result["key"].key
        score = notation.build_score(
            name, result["tracks"], result["chords"], k, rh.grid.beats_per_bar, rh.tempo_bpm
        )
        path = os.path.join(workdir, f"{name}.musicxml")
        summary = notation.write_musicxml(score, path)
        parsed = converter.parse(path)
        assert isinstance(parsed, stream.Score)
        assert parsed.recurse().getElementsByClass(key.KeySignature).first().sharps == fifths
        assert parsed.recurse().getElementsByClass(meter.TimeSignature).first().ratioString == ts
        symbols = list(parsed.recurse().getElementsByClass(harmony.ChordSymbol))
        assert len(symbols) == len(result["chords"])
        assert summary.measures >= len(
            synth.pop_in_c().progression if name == "pop" else synth.waltz_in_f().progression
        )
        assert {"Melody", "Bass"} <= set(summary.parts)


def test_empty_score_is_still_valid(workdir):
    score = notation.build_score("Empty", [], [], Key(0, "major"), 4, 120)
    path = os.path.join(workdir, "empty.musicxml")
    summary = notation.write_musicxml(score, path)
    assert summary.measures == 1
    assert converter.parse(path) is not None


# ---- Units ---------------------------------------------------------------------------


def test_quantize_follows_tempo_drift():
    # Beats slow down from 0.5 s to 0.6 s apart: a note on beat 6 is still beat 6.
    beat_times = [0.0, 0.5, 1.0, 1.5, 2.0, 2.6, 3.2, 3.8]
    grid = BeatGrid(beat_times=beat_times, beats_per_bar=4, origin=0.0)
    q = quantize.quantize_notes([NoteEvent(3.2, 3.5, 60, 0.7), NoteEvent(1.26, 1.5, 62, 0.4)], grid)
    assert [(n.pitch, n.start_beat, n.duration_beats) for n in q] == [
        (62, 2.5, 0.5),
        (60, 6.0, 0.5),
    ]
    assert q[1].velocity == quantize.velocity_from_amplitude(0.7)


def test_quantize_monophonic_has_no_overlaps():
    grid = BeatGrid(beat_times=[i * 0.5 for i in range(10)], beats_per_bar=4, origin=0.0)
    q = quantize.quantize_notes(
        [NoteEvent(0, 1.0, 72, 0.6), NoteEvent(0.5, 1.5, 74, 0.6), NoteEvent(0.5, 1.0, 60, 0.6)],
        grid,
        monophonic=True,
    )
    for a, b in itertools.pairwise(q):
        assert a.start_beat + a.duration_beats <= b.start_beat


def test_ghost_octaves_removed_but_real_doublings_kept():
    ns = [
        NoteEvent(0.0, 1.0, 60, 0.7),
        NoteEvent(0.01, 0.9, 72, 0.3),  # quiet octave: overtone
        NoteEvent(2.0, 3.0, 48, 0.7),
        NoteEvent(2.0, 3.0, 60, 0.68),  # played octave at the same level: kept
    ]
    kept = notes.remove_harmonic_ghosts(ns)
    assert [n.pitch for n in kept] == [60, 48, 60]


def test_split_voices():
    ns = [
        NoteEvent(0, 1, 48, 0.6),
        NoteEvent(0, 1, 64, 0.6),
        NoteEvent(0, 1, 67, 0.6),
        NoteEvent(0, 1, 76, 0.6),
        NoteEvent(1, 2, 79, 0.6),  # alone and high: melody
        NoteEvent(2, 3, 40, 0.6),  # alone and low: bass
    ]
    melody, bass, harmony_notes = notes.split_voices(ns)
    assert [n.pitch for n in melody] == [76, 79]
    assert [n.pitch for n in bass] == [48, 40]
    assert sorted(n.pitch for n in harmony_notes) == [64, 67]


def test_viterbi_smooths_single_beat_flicker():
    scores = np.array([[1.0, 0.0], [1.0, 0.0], [0.45, 0.5], [1.0, 0.0], [1.0, 0.0]])
    assert chords.viterbi(scores, penalty=0.1) == [0, 0, 0, 0, 0]
    assert chords.viterbi(scores, penalty=0.0) == [0, 0, 1, 0, 0]


def test_key_estimate_from_note_histogram():
    # A minor scale with emphasis on A and E.
    scale = [69, 71, 72, 74, 76, 77, 79, 69, 76, 69, 64, 57]
    ns = [NoteEvent(i * 0.5, i * 0.5 + 0.5, p, 0.8) for i, p in enumerate(scale)]
    result = tonality.estimate_key(tonality.pitch_class_profile(None, None, ns))
    assert result.key.name == "Am"


def test_polyphony_measure_and_solo_damping():
    solo = [NoteEvent(i * 0.5, i * 0.5 + 0.45, 60 + i, 0.7) for i in range(8)]
    block = [NoteEvent(0, 2, p, 0.7) for p in (48, 60, 64, 67)]
    assert chords.mean_polyphony(solo) == pytest.approx(1.0)
    assert chords.mean_polyphony(block) == pytest.approx(4.0)
    assert chords.mean_polyphony([]) == 0.0
