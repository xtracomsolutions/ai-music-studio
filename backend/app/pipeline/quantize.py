"""Stage 10: rhythm and note durations.

Note times in seconds are mapped onto the detected beat grid (so tempo drift and rubato
follow the performance) and snapped to a sixteenth-note grid. Monophonic lines stay
monophonic after snapping; duplicate notes created by snapping are merged.
"""

from app.pipeline.datatypes import BeatGrid, NoteEvent, QuantizedNote

STEPS_PER_BEAT = 4  # sixteenth notes in x/4 time


def velocity_from_amplitude(amplitude: float) -> int:
    return int(max(1, min(127, round(30 + amplitude * 97))))


def quantize_notes(
    notes: list[NoteEvent], grid: BeatGrid, monophonic: bool = False
) -> list[QuantizedNote]:
    step = 1 / STEPS_PER_BEAT
    out: list[QuantizedNote] = []
    seen: dict[tuple[int, float], int] = {}
    for n in sorted(notes, key=lambda n: (n.start, n.pitch)):
        start = round(grid.to_beat(n.start) / step) * step
        end = round(grid.to_beat(n.end) / step) * step
        start = max(start, 0.0)
        if end <= start:
            end = start + step
        key = (n.pitch, start)
        if key in seen:  # two detections snapped onto the same slot: keep the longer
            existing = out[seen[key]]
            if end - start > existing.duration_beats:
                existing.duration_beats = end - start
            continue
        seen[key] = len(out)
        out.append(
            QuantizedNote(
                pitch=n.pitch,
                start_beat=start,
                duration_beats=end - start,
                velocity=velocity_from_amplitude(n.amplitude),
                confidence=round(n.amplitude, 3),
            )
        )
    if monophonic:
        out.sort(key=lambda q: (q.start_beat, -q.pitch))
        mono: list[QuantizedNote] = []
        for q in out:
            if mono and q.start_beat == mono[-1].start_beat:
                continue
            if mono and mono[-1].start_beat + mono[-1].duration_beats > q.start_beat:
                mono[-1].duration_beats = q.start_beat - mono[-1].start_beat
            mono.append(q)
        out = mono
    return out
