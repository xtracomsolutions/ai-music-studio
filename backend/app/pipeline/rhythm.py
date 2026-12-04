"""Stage 3: tempo, beat positions, time signature and downbeats (librosa).

- Beats come from librosa's dynamic-programming beat tracker on the onset envelope.
- Tempo is the median inter-beat interval, folded into a 60-180 BPM range (beat trackers
  often lock onto half or double time).
- Time signature (3/4 vs 4/4) and the downbeat phase are chosen by how strongly onsets and
  harmonic changes line up with every 3rd or 4th beat.
- Confidence combines beat regularity and pulse clarity (onset autocorrelation peak).
"""

import librosa
import numpy as np
import numpy.typing as npt

from app.pipeline.datatypes import BeatGrid, FloatArray, RhythmResult

HOP = 512
IntArray = npt.NDArray[np.integer]
MIN_BPM, MAX_BPM = 60.0, 180.0


def _fold_beats(beats: FloatArray) -> FloatArray:
    """Double or halve the beat grid until the tempo is in a musical range."""
    for _ in range(3):
        if len(beats) < 3:
            break
        bpm = 60.0 / float(np.median(np.diff(beats)))
        if bpm < MIN_BPM:
            mids = (beats[:-1] + beats[1:]) / 2
            beats = np.sort(np.concatenate([beats, mids]))
        elif bpm > MAX_BPM:
            beats = beats[::2]
        else:
            break
    return beats


def _pulse_clarity(onset_env: FloatArray, sr: int) -> float:
    if onset_env.size < 8 or not np.any(onset_env):
        return 0.0
    env = onset_env - onset_env.mean()
    ac = librosa.autocorrelate(env, max_size=min(env.size, int(4 * sr / HOP)))
    if ac[0] <= 0:
        return 0.0
    ac = ac / ac[0]
    lo = int(60 / 300 * sr / HOP)  # 300 BPM
    hi = int(60 / 40 * sr / HOP)  # 40 BPM
    window = ac[lo : min(hi, ac.size)]
    return float(np.clip(window.max(), 0, 1)) if window.size else 0.0


def _beat_sync(values: FloatArray, beat_frames: IntArray, n_frames: int) -> FloatArray:
    edges = np.concatenate([beat_frames, [n_frames]]).astype(int)
    out = np.zeros(len(beat_frames))
    for i in range(len(beat_frames)):
        seg = values[..., edges[i] : max(edges[i + 1], edges[i] + 1)]
        out[i] = float(seg.mean()) if seg.size else 0.0
    return out


def _zscore(x: FloatArray) -> FloatArray:
    sd = x.std()
    return (x - x.mean()) / sd if sd > 1e-9 else np.zeros_like(x)


def _meter(
    onset_env: FloatArray, chroma: FloatArray | None, beat_frames: IntArray, chroma_frames: IntArray
) -> tuple[int, int, float]:
    """Returns (beats_per_bar, downbeat_phase, confidence)."""
    n = len(beat_frames)
    if n < 12:
        return 4, 0, 0.0
    accent = _zscore(_beat_sync(onset_env, beat_frames, onset_env.size))
    if chroma is not None and chroma.shape[1] > 0:
        edges = np.concatenate([chroma_frames, [chroma.shape[1]]]).astype(int)
        sync = np.stack(
            [chroma[:, edges[i] : max(edges[i + 1], edges[i] + 1)].mean(axis=1) for i in range(n)],
            axis=1,
        )
        norm = sync / (np.linalg.norm(sync, axis=0, keepdims=True) + 1e-9)
        change = np.concatenate([[0.0], 1 - np.sum(norm[:, 1:] * norm[:, :-1], axis=0)])
        accent = accent + _zscore(change)

    scores: dict[int, tuple[float, int]] = {}
    for bpb in (3, 4):
        best = (-np.inf, 0)
        for phase in range(bpb):
            on = accent[phase::bpb]
            off = np.delete(accent, np.arange(phase, n, bpb))
            score = float(np.mean(on)) - float(np.mean(off)) if off.size else 0.0
            if score > best[0]:
                best = (score, phase)
        scores[bpb] = best
    s3, s4 = scores[3][0], scores[4][0]
    # 4/4 is far more common; 3/4 must be clearly better.
    bpb = 3 if s3 > s4 * 1.15 + 0.05 else 4
    margin = abs(s4 - s3) / (abs(s4) + abs(s3) + 1e-9)
    confidence = float(np.clip(0.5 * margin + 0.5 * np.tanh(max(scores[bpb][0], 0)), 0, 1))
    return bpb, scores[bpb][1], confidence


def analyse_rhythm(
    y: FloatArray, sr: int, chroma: FloatArray | None = None, chroma_hop: int = 1024
) -> RhythmResult:
    onset_env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
    _, beat_frames = librosa.beat.beat_track(
        onset_envelope=onset_env, sr=sr, hop_length=HOP, trim=True
    )
    beat_times: npt.NDArray[np.float64] = _fold_beats(
        np.asarray(librosa.frames_to_time(beat_frames, sr=sr, hop_length=HOP), dtype=np.float64)
    )
    beat_frames = librosa.time_to_frames(beat_times, sr=sr, hop_length=HOP)

    if len(beat_times) >= 2:
        ibi = np.diff(beat_times)
        tempo = 60.0 / float(np.median(ibi))
        cv = float(np.std(ibi) / np.mean(ibi))
        regularity = float(np.clip(1 - cv * 4, 0, 1))
    else:
        # No pulse found (e.g. free-time or very short audio): fall back to a global estimate.
        tempo = float(librosa.feature.tempo(onset_envelope=onset_env, sr=sr, hop_length=HOP)[0])
        tempo = tempo if tempo > 0 else 120.0
        regularity = 0.0
        beat_times = np.arange(0, len(y) / sr, 60.0 / tempo, dtype=np.float64)
        beat_frames = librosa.time_to_frames(beat_times, sr=sr, hop_length=HOP)
    clarity = _pulse_clarity(onset_env, sr)
    tempo_conf = float(np.clip(0.6 * regularity + 0.4 * clarity, 0, 1))

    chroma_frames = librosa.time_to_frames(beat_times, sr=sr, hop_length=chroma_hop)
    bpb, phase, ts_conf = _meter(onset_env, chroma, beat_frames, chroma_frames)
    grid = BeatGrid(beat_times=[float(t) for t in beat_times], beats_per_bar=bpb, origin=0.0)
    raw0 = grid.raw_index(0.0)
    # Beat 0 = the downbeat at or before the start of the audio (leading silence becomes rests).
    # A quarter-beat tolerance stops a downbeat detected a few ms late from adding a bar.
    grid.origin = float(phase + bpb * np.floor((raw0 + 0.25 - phase) / bpb))
    return RhythmResult(
        tempo_bpm=round(tempo, 2),
        tempo_confidence=round(tempo_conf, 3),
        time_signature=f"{bpb}/4",
        time_signature_confidence=round(ts_conf, 3),
        grid=grid,
        onset_envelope=onset_env,
        hop_length=HOP,
    )
