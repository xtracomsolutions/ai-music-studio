"""Runs the transcription pipeline for one job: stages, progress, logs, cancellation and saving.

The worker claims a job (status `running`) and calls `run_job`. Every progress update and log
line is committed straight away in its own short transaction, so the API can stream it to the
browser while the job is still running. The results are written in one final transaction:
either everything from this run is saved, or nothing is.
"""

import hashlib
import logging
import os
import tempfile
import time
import traceback
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, insert, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import AppError
from app.models import (
    AudioAnalysis,
    ChordProgression,
    Instrument,
    Lyric,
    MusicalNote,
    MusicalTrack,
    ProcessingLog,
    Project,
    SheetMusic,
    SourceMedia,
    TranscriptionJob,
)
from app.models.enums import JobStatus, LogLevel, ProjectStatus, TrackRole
from app.music.theory import Key, chord_symbol, note_name
from app.pipeline import (
    chords as chord_stage,
)
from app.pipeline import (
    confidence as confidence_stage,
)
from app.pipeline import (
    decode as decode_stage,
)
from app.pipeline import (
    lyrics as lyrics_stage,
)
from app.pipeline import (
    midi as midi_stage,
)
from app.pipeline import (
    notation as notation_stage,
)
from app.pipeline import (
    notes as notes_stage,
)
from app.pipeline import (
    quantize as quantize_stage,
)
from app.pipeline import (
    rhythm as rhythm_stage,
)
from app.pipeline import (
    spectral as spectral_stage,
)
from app.pipeline import (
    tonality as tonality_stage,
)
from app.pipeline.datatypes import ChordEvent, DecodedAudio, QuantizedTrack, RhythmResult
from app.services import audio
from app.services.storage import get_storage, transcription_key

log = logging.getLogger(__name__)

# (key, label, weight). Weights roughly follow how long each stage takes on a typical song.
STAGES: list[tuple[str, str, int]] = [
    ("validate", "Validate audio", 2),
    ("decode", "Decode and normalise", 5),
    ("separate", "Separate sources and analyse harmonics", 12),
    ("tempo", "Detect tempo, beats and metre", 8),
    ("notes", "Transcribe notes (Basic Pitch)", 30),
    ("lyrics", "Transcribe lyrics (Whisper)", 20),  # only when the job asks for lyrics
    ("key", "Estimate key", 2),
    ("voices", "Extract melody and bass", 3),
    ("chords", "Detect chords", 6),
    ("quantize", "Rhythm and note durations", 3),
    ("midi", "Generate MIDI", 3),
    ("musicxml", "Generate MusicXML notation", 15),
    ("confidence", "Calculate confidence", 1),
    ("save", "Save results", 10),
]
STAGE_LABELS = {key: label for key, label, _ in STAGES}


class PipelineError(Exception):
    """A failure with a message the user can act on. Not retried automatically."""


class JobCancelled(Exception):
    pass


OPTIONAL_STAGES = {"lyrics": "lyrics"}  # stage key -> job option that enables it


def initial_stages(options: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    opts = options or {}
    return [
        {"key": k, "label": label, "status": "pending"}
        for k, label, _ in STAGES
        if k not in OPTIONAL_STAGES or opts.get(OPTIONAL_STAGES[k])
    ]


def _now() -> datetime:
    return datetime.now(UTC)


class Reporter:
    """Writes progress, stage status and log lines for a job, each in its own transaction."""

    def __init__(self, job_id: uuid.UUID, session_factory: sessionmaker[Session]) -> None:
        self.job_id = job_id
        self.session_factory = session_factory
        self.stages = initial_stages()
        self._weights = {k: w for k, _, w in STAGES}
        self._started: dict[str, float] = {}

    def _progress(self) -> int:
        total = sum(self._weights[s["key"]] for s in self.stages) or 1
        done = sum(self._weights[s["key"]] for s in self.stages if s["status"] == "done")
        running = sum(
            self._weights[s["key"]] * 0.1 for s in self.stages if s["status"] == "running"
        )
        return min(99, int((done + running) * 100 / total))

    def _write(self, **values: Any) -> None:
        with self.session_factory() as db:
            db.execute(
                update(TranscriptionJob)
                .where(TranscriptionJob.id == self.job_id)
                .values(
                    stages=[dict(s) for s in self.stages],
                    progress=self._progress(),
                    heartbeat_at=_now(),
                    **values,
                )
            )
            db.commit()

    def log(
        self,
        stage: str,
        message: str,
        level: LogLevel = LogLevel.INFO,
        details: dict[str, Any] | None = None,
    ) -> None:
        with self.session_factory() as db:
            db.add(
                ProcessingLog(
                    job_id=self.job_id, stage=stage, level=level, message=message, details=details
                )
            )
            db.commit()
        log.log(
            logging.WARNING if level in (LogLevel.WARNING, LogLevel.ERROR) else logging.INFO,
            "job %s [%s] %s",
            self.job_id,
            stage,
            message,
        )

    def check_cancel(self) -> None:
        with self.session_factory() as db:
            cancelled = db.scalar(
                select(TranscriptionJob.cancel_requested).where(TranscriptionJob.id == self.job_id)
            )
        if cancelled:
            raise JobCancelled()

    def start(self, key: str) -> None:
        self.check_cancel()
        self._started[key] = time.monotonic()
        for s in self.stages:
            if s["key"] == key:
                s.update(status="running", started_at=_now().isoformat())
        self._write(current_stage=key)

    def finish(self, key: str, message: str, details: dict[str, Any] | None = None) -> None:
        seconds = round(time.monotonic() - self._started.get(key, time.monotonic()), 2)
        for s in self.stages:
            if s["key"] == key:
                s.update(status="done", finished_at=_now().isoformat(), seconds=seconds)
        self._write()
        self.log(key, message, details={**(details or {}), "seconds": seconds})

    def fail_running(self) -> None:
        for s in self.stages:
            if s["status"] == "running":
                s["status"] = "failed"


@dataclass
class JobContext:
    job_id: uuid.UUID
    project_id: uuid.UUID
    owner_id: uuid.UUID
    project_title: str
    source_id: uuid.UUID
    storage_key: str
    options: dict[str, Any]
    uploaded_keys: list[str] = field(default_factory=list)


def _load_context(db: Session, job_id: uuid.UUID) -> JobContext:
    job = db.get(TranscriptionJob, job_id)
    if job is None:
        raise PipelineError("The job no longer exists")
    project = db.get(Project, job.project_id)
    if project is None or project.deleted_at is not None:
        raise PipelineError("The project was deleted")
    source = db.get(SourceMedia, job.source_media_id) if job.source_media_id else None
    if source is None or source.deleted_at is not None or not source.storage_key:
        raise PipelineError(
            "The source audio is no longer stored. Upload it again and start a new transcription."
        )
    return JobContext(
        job_id=job.id,
        project_id=project.id,
        owner_id=project.owner_id,
        project_title=project.title,
        source_id=source.id,
        storage_key=source.storage_key,
        options=dict(job.options or {}),
    )


def _sha256(path: str) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_job(
    job_id: uuid.UUID,
    session_factory: sessionmaker[Session],
    on_stage: Callable[[str], None] | None = None,
) -> JobStatus:
    """Run every stage for a claimed job and record the outcome. Returns the final status."""
    reporter = Reporter(job_id, session_factory)
    ctx: JobContext | None = None
    try:
        with session_factory() as db:
            ctx = _load_context(db, job_id)
        reporter.stages = initial_stages(ctx.options)
        with tempfile.TemporaryDirectory(prefix=f"ams-job-{job_id}-") as work:
            _run_stages(ctx, reporter, work, on_stage)
        return JobStatus.SUCCEEDED
    except JobCancelled:
        _cleanup_uploads(ctx)
        reporter.fail_running()
        _finish(session_factory, reporter, JobStatus.CANCELLED, None)
        reporter.log("job", "Cancelled at the user's request", LogLevel.WARNING)
        return JobStatus.CANCELLED
    except PipelineError as exc:
        _cleanup_uploads(ctx)
        reporter.fail_running()
        reporter.log(reporter_stage(reporter), str(exc), LogLevel.ERROR)
        _finish(session_factory, reporter, JobStatus.FAILED, str(exc))
        return JobStatus.FAILED
    except Exception as exc:
        _cleanup_uploads(ctx)
        reporter.fail_running()
        stage = reporter_stage(reporter)
        reporter.log(
            stage,
            f"Unexpected error: {type(exc).__name__}: {exc}",
            LogLevel.ERROR,
            details={"traceback": traceback.format_exc(limit=8)[-4000:]},
        )
        return _retry_or_fail(session_factory, reporter, stage)


def reporter_stage(reporter: Reporter) -> str:
    running = [s["key"] for s in reporter.stages if s["status"] in ("running", "failed")]
    return running[0] if running else "job"


def _cleanup_uploads(ctx: JobContext | None) -> None:
    if ctx is None:
        return
    for key in ctx.uploaded_keys:
        try:
            get_storage().delete(key)
        except Exception:
            log.exception("Could not delete %s", key)


def _project_status_without_results(db: Session, project_id: uuid.UUID) -> ProjectStatus:
    has_results = db.scalar(
        select(MusicalTrack.id)
        .where(MusicalTrack.project_id == project_id, MusicalTrack.job_id.is_not(None))
        .limit(1)
    )
    return ProjectStatus.READY if has_results else ProjectStatus.FAILED


def _finish(
    session_factory: sessionmaker[Session],
    reporter: Reporter,
    status: JobStatus,
    error: str | None,
) -> None:
    with session_factory() as db:
        job = db.get(TranscriptionJob, reporter.job_id)
        if job is None:
            return
        job.status = status
        job.error_message = error
        job.finished_at = _now()
        job.stages = [dict(s) for s in reporter.stages]
        project = db.get(Project, job.project_id)
        if project is not None:
            if status == JobStatus.CANCELLED:
                has = _project_status_without_results(db, project.id) == ProjectStatus.READY
                project.status = ProjectStatus.READY if has else ProjectStatus.DRAFT
            else:
                project.status = _project_status_without_results(db, project.id)
        db.commit()


def _retry_or_fail(
    session_factory: sessionmaker[Session], reporter: Reporter, stage: str
) -> JobStatus:
    with session_factory() as db:
        job = db.get(TranscriptionJob, reporter.job_id)
        if job is None:
            return JobStatus.FAILED
        if job.attempt < job.max_attempts and not job.cancel_requested:
            job.attempt += 1
            job.status = JobStatus.QUEUED
            job.progress = 0
            job.current_stage = None
            job.worker_id = None
            job.stages = initial_stages(job.options)
            db.commit()
            reporter.log(
                "job",
                f"Retrying automatically (attempt {job.attempt} of {job.max_attempts})",
                LogLevel.WARNING,
            )
            return JobStatus.QUEUED
    message = (
        f"Transcription failed during '{STAGE_LABELS.get(stage, stage)}'. "
        "You can retry; if it keeps failing, try another recording of the song."
    )
    _finish(session_factory, reporter, JobStatus.FAILED, message)
    return JobStatus.FAILED


def _run_stages(
    ctx: JobContext,
    r: Reporter,
    work: str,
    on_stage: Callable[[str], None] | None,
) -> None:
    def begin(key: str) -> None:
        r.start(key)
        if on_stage:
            on_stage(key)

    storage = get_storage()

    # 1. Validate ------------------------------------------------------------------------------
    begin("validate")
    src = os.path.join(work, "source")
    try:
        storage.download_to(ctx.storage_key, src)
    except Exception as exc:
        raise PipelineError("The source audio could not be read from storage") from exc
    try:
        info = audio.probe(src)
    except AppError as exc:
        raise PipelineError(exc.message) from exc
    r.finish(
        "validate",
        f"{info.container.upper()} / {info.codec}, "
        f"{info.sample_rate or '?'} Hz, {info.channels or '?'} channel(s)",
        {"container": info.container, "codec": info.codec, "duration": info.duration_seconds},
    )

    # 2. Decode and normalise ------------------------------------------------------------------
    begin("decode")
    try:
        decoded = decode_stage.decode(src, os.path.join(work, "normalised.wav"))
    except decode_stage.DecodeError as exc:
        raise PipelineError(str(exc)) from exc
    r.finish(
        "decode",
        f"Decoded {decoded.duration_seconds:.1f} s at {decoded.sample_rate} Hz mono; "
        f"loudness {decoded.loudness_lufs if decoded.loudness_lufs is not None else '?'} LUFS "
        f"normalised to {decode_stage.TARGET_LUFS:.0f} LUFS",
        {"loudness_lufs": decoded.loudness_lufs, "peak_dbfs": decoded.peak_dbfs},
    )
    y, sr = decoded.samples, decoded.sample_rate

    # 3. Source separation and harmonic analysis -----------------------------------------------
    begin("separate")
    spectrum = spectral_stage.analyse_spectrum(y, sr)
    r.finish(
        "separate",
        f"Harmonic/percussive separation ({spectrum.separation_method}): "
        f"{spectrum.features['harmonic_ratio']:.0%} harmonic energy",
        spectrum.features,
    )

    # 4. Tempo, beats and metre ----------------------------------------------------------------
    begin("tempo")
    rhythm = rhythm_stage.analyse_rhythm(y, sr, spectrum.chroma, spectrum.hop_length)
    r.finish(
        "tempo",
        f"{rhythm.tempo_bpm:.1f} BPM ({rhythm.tempo_confidence:.0%} confidence), "
        f"{len(rhythm.grid.beat_times)} beats, {rhythm.time_signature} time",
        {
            "tempo_bpm": rhythm.tempo_bpm,
            "time_signature": rhythm.time_signature,
            "time_signature_confidence": rhythm.time_signature_confidence,
        },
    )

    # 5. Notes (Basic Pitch) -------------------------------------------------------------------
    begin("notes")
    from app.core.config import get_settings

    s = get_settings()
    all_notes = notes_stage.transcribe_notes(
        decoded.path,
        onset_threshold=s.basic_pitch_onset_threshold,
        frame_threshold=s.basic_pitch_frame_threshold,
    )
    if not all_notes:
        r.log("notes", "No pitched notes were found in this audio", LogLevel.WARNING)
    r.finish("notes", f"{len(all_notes)} notes detected", {"notes": len(all_notes)})

    # Optional: lyrics (Whisper). Never fails the job; music results are saved regardless.
    lyric_rows: list[dict[str, Any]] | None = None
    lyrics_summary: dict[str, Any] | None = None
    if ctx.options.get("lyrics"):
        begin("lyrics")
        try:
            lyr = lyrics_stage.transcribe_lyrics(decoded.path, work)
            lyric_rows = [
                {
                    "text": seg.text,
                    "start_beat": round(max(rhythm.grid.to_beat(seg.start), 0.0), 3),
                    "language": lyr.language,
                }
                for seg in lyr.segments
            ]
            lyrics_summary = {
                "provider": lyr.provider,
                "model": lyr.model,
                "language": lyr.language,
                "lines": len(lyr.segments),
            }
            r.finish(
                "lyrics",
                f"{len(lyr.segments)} lyric line(s), language {lyr.language or 'unknown'} "
                f"({lyr.model}, {'on this server' if lyr.provider == 'local' else 'OpenAI API'})",
                lyrics_summary,
            )
        except Exception as exc:
            message = str(exc) or type(exc).__name__
            lyrics_summary = {"error": message}
            r.log("lyrics", f"Lyrics skipped: {message}", LogLevel.WARNING)
            r.finish("lyrics", "Lyric transcription did not complete; continuing without it")

    # 6. Key -----------------------------------------------------------------------------------
    begin("key")
    profile = tonality_stage.pitch_class_profile(spectrum.chroma, spectrum.bass_chroma, all_notes)
    key_result = tonality_stage.estimate_key(profile)
    key: Key = key_result.key
    r.finish(
        "key",
        f"{key.name} ({key.mode}), {key_result.confidence:.0%} confidence",
        {"candidates": key_result.candidates},
    )

    # 7-8. Melody and bass ---------------------------------------------------------------------
    begin("voices")
    melody, bass, harmony = notes_stage.split_voices(all_notes)
    r.finish(
        "voices",
        f"Melody {len(melody)} notes, bass {len(bass)}, harmony {len(harmony)}",
        {"melody": len(melody), "bass": len(bass), "harmony": len(harmony)},
    )

    # 9. Chords --------------------------------------------------------------------------------
    begin("chords")
    chord_events = chord_stage.detect_chords(
        spectrum.chroma,
        spectrum.hop_length,
        sr,
        rhythm.grid,
        decoded.duration_seconds,
        bass_notes=bass,
        bass_chroma=spectrum.bass_chroma,
        polyphony=chord_stage.mean_polyphony(all_notes),
    )
    if all_notes and chord_stage.mean_polyphony(all_notes) < 1.5:
        r.log(
            "chords",
            "Mostly one note at a time: chords are implied by the melody and less certain",
            LogLevel.WARNING,
        )
    preview = " ".join(chord_symbol(c.root, c.quality, c.bass, key) for c in chord_events[:8])
    r.finish(
        "chords",
        f"{len(chord_events)} chord changes" + (f": {preview} ..." if preview else ""),
        {"chords": len(chord_events)},
    )

    # 10. Rhythm quantisation ------------------------------------------------------------------
    begin("quantize")
    grid = rhythm.grid
    tracks = [
        QuantizedTrack(
            "Melody",
            TrackRole.MELODY.value,
            "treble",
            0,
            quantize_stage.quantize_notes(melody, grid, monophonic=True),
        ),
        QuantizedTrack(
            "Harmony",
            TrackRole.HARMONY.value,
            "auto",
            0,
            quantize_stage.quantize_notes(harmony, grid),
        ),
        QuantizedTrack(
            "Bass",
            TrackRole.BASS.value,
            "bass",
            33,
            quantize_stage.quantize_notes(bass, grid, monophonic=True),
        ),
    ]
    total_beats = max(
        [n.start_beat + n.duration_beats for t in tracks for n in t.notes]
        + [c.end_beat for c in chord_events]
        + [0.0]
    )
    bars = total_beats / grid.beats_per_bar
    r.finish(
        "quantize",
        f"Notes aligned to the beat grid (1/16 resolution), {bars:.0f} bars",
        {"bars": round(total_beats / grid.beats_per_bar, 1)},
    )

    # 11. MIDI ---------------------------------------------------------------------------------
    begin("midi")
    midi_path = os.path.join(work, "transcription.mid")
    pm = midi_stage.build_midi(tracks, rhythm.tempo_bpm, grid.beats_per_bar, key, chord_events)
    midi_stage.write_midi(pm, midi_path)
    midi_notes = midi_stage.verify_midi(midi_path)
    midi_key = transcription_key(ctx.owner_id, ctx.project_id, ctx.job_id, "transcription.mid")
    storage.put_file(midi_key, midi_path, "audio/midi")
    ctx.uploaded_keys.append(midi_key)
    r.finish("midi", f"MIDI file written and re-opened ({midi_notes} notes)")

    # 12-13. MusicXML --------------------------------------------------------------------------
    begin("musicxml")
    xml_path = os.path.join(work, "score.musicxml")
    score = notation_stage.build_score(
        ctx.project_title, tracks, chord_events, key, grid.beats_per_bar, rhythm.tempo_bpm
    )
    summary = notation_stage.write_musicxml(score, xml_path)
    xml_key = transcription_key(ctx.owner_id, ctx.project_id, ctx.job_id, "score.musicxml")
    storage.put_file(xml_key, xml_path, "application/vnd.recordare.musicxml+xml")
    ctx.uploaded_keys.append(xml_key)
    r.finish(
        "musicxml",
        f"MusicXML score: {summary.measures} measures, parts {', '.join(summary.parts)}",
        {"measures": summary.measures, "parts": summary.parts},
    )

    # 14. Confidence ---------------------------------------------------------------------------
    begin("confidence")
    report = confidence_stage.combine(
        notes=confidence_stage.note_confidence(all_notes),
        chords=confidence_stage.chord_confidence(chord_events),
        key=key_result.confidence,
        tempo=rhythm.tempo_confidence,
        metre=rhythm.time_signature_confidence,
    )
    r.finish("confidence", f"Overall confidence {report.overall:.0%}", report.as_dict())

    # 15. Save ---------------------------------------------------------------------------------
    begin("save")
    result: dict[str, Any] = {
        "artifacts": {"midi": midi_key, "musicxml": xml_key},
        "confidence": report.as_dict(),
        "counts": {
            "notes": sum(len(t.notes) for t in tracks),
            "chords": len(chord_events),
            "measures": summary.measures,
            "beats": len(grid.beat_times),
        },
        "key": key.name,
        "tempo_bpm": rhythm.tempo_bpm,
        "time_signature": rhythm.time_signature,
        "models": {"notes": "basic-pitch icassp_2022 (onnx)", "separation": "hpss"},
        "lyrics": lyrics_summary,
    }
    with r.session_factory() as db:
        old_artifacts = _replace_results(
            db,
            ctx,
            tracks=tracks,
            chord_events=chord_events,
            key=key,
            rhythm=rhythm,
            key_confidence=key_result.confidence,
            decoded=decoded,
            spectrum_features=spectrum.features,
            key_candidates=key_result.candidates,
            report=report,
            xml_path=xml_path,
            xml_key=xml_key,
            summary=summary,
            result=result,
            reporter=r,
            lyric_rows=lyric_rows,
        )
        db.commit()
    ctx.uploaded_keys.clear()  # now owned by the saved results
    for old in old_artifacts:
        try:
            storage.delete(old)
        except Exception:
            log.exception("Could not delete old artifact %s", old)
    r.log(
        "save",
        f"Saved {result['counts']['notes']} notes in {len(tracks)} tracks, "
        f"{len(chord_events)} chords and the score",
    )


def _replace_results(
    db: Session,
    ctx: JobContext,
    *,
    tracks: list[QuantizedTrack],
    chord_events: list[ChordEvent],
    key: Key,
    rhythm: RhythmResult,
    key_confidence: float,
    decoded: DecodedAudio,
    spectrum_features: dict[str, float],
    key_candidates: list[tuple[str, float]],
    report: confidence_stage.ConfidenceReport,
    xml_path: str,
    xml_key: str,
    summary: notation_stage.NotationSummary,
    result: dict[str, Any],
    reporter: Reporter,
    lyric_rows: list[dict[str, Any]] | None = None,
) -> list[str]:
    """Swap the project's AI-generated content for this run's. Returns storage keys to delete."""
    pid = ctx.project_id
    # Earlier runs' artifacts, deleted from storage once this transaction commits.
    old_jobs = db.scalars(
        select(TranscriptionJob).where(
            TranscriptionJob.project_id == pid,
            TranscriptionJob.id != ctx.job_id,
            TranscriptionJob.result.is_not(None),
        )
    ).all()
    old_keys: list[str] = []
    for old_job in old_jobs:
        artifacts = (old_job.result or {}).get("artifacts") or {}
        old_keys.extend(str(v) for v in artifacts.values() if v)
        old_job.result = {
            **(old_job.result or {}),
            "artifacts": {},
            "replaced_by": str(ctx.job_id),
        }

    # Generated content only: tracks, chords and sheets a user created stay.
    db.execute(
        delete(MusicalTrack).where(MusicalTrack.project_id == pid, MusicalTrack.job_id.is_not(None))
    )
    db.execute(
        delete(ChordProgression).where(
            ChordProgression.project_id == pid, ChordProgression.job_id.is_not(None)
        )
    )
    db.execute(
        delete(SheetMusic).where(SheetMusic.project_id == pid, SheetMusic.job_id.is_not(None))
    )
    db.execute(delete(AudioAnalysis).where(AudioAnalysis.job_id == ctx.job_id))
    if lyric_rows is not None:
        # New AI lyrics replace earlier AI lyrics; lyrics typed by the user stay.
        db.execute(delete(Lyric).where(Lyric.project_id == pid, Lyric.source == "whisper"))
        for lyric in lyric_rows:
            # Stored only because the user confirmed permission when starting the job.
            db.add(Lyric(project_id=pid, source="whisper", is_permitted=True, **lyric))

    db.add(
        AudioAnalysis(
            project_id=pid,
            job_id=ctx.job_id,
            duration_seconds=decoded.duration_seconds,
            tempo_bpm=rhythm.tempo_bpm,
            tempo_confidence=rhythm.tempo_confidence,
            musical_key=key.name,
            key_confidence=key_confidence,
            time_signature=rhythm.time_signature,
            time_signature_confidence=rhythm.time_signature_confidence,
            loudness_lufs=decoded.loudness_lufs,
            overall_confidence=report.overall,
            beat_times=[round(t, 4) for t in rhythm.grid.beat_times],
            features={
                **spectrum_features,
                "peak_dbfs": decoded.peak_dbfs,
                "beats_per_bar": rhythm.grid.beats_per_bar,
                "beat_origin": rhythm.grid.origin,
                "key_candidates": key_candidates,
                "confidence": report.as_dict(),
            },
        )
    )

    instruments: dict[str, uuid.UUID] = {
        str(slug): iid for slug, iid in db.execute(select(Instrument.slug, Instrument.id)).all()
    }
    instrument_for = {"melody": "grand-piano", "harmony": "grand-piano", "bass": "bass"}
    position = 0
    for track in tracks:
        if not track.notes:
            continue
        mean_conf = sum(n.confidence for n in track.notes) / len(track.notes)
        row = MusicalTrack(
            project_id=pid,
            instrument_id=instruments.get(instrument_for.get(track.role, "grand-piano")),
            name=track.name,
            role=TrackRole(track.role),
            position=position,
            midi_channel=position,
            clef=track.clef if track.clef != "auto" else None,
            job_id=ctx.job_id,
            confidence=round(mean_conf, 3),
        )
        db.add(row)
        db.flush()
        db.execute(
            insert(MusicalNote),
            [
                {
                    "id": uuid.uuid4(),
                    "track_id": row.id,
                    "pitch": n.pitch,
                    "start_beat": n.start_beat,
                    "duration_beats": n.duration_beats,
                    "velocity": n.velocity,
                    "confidence": n.confidence,
                    "spelling": note_name(n.pitch, key),
                }
                for n in track.notes
            ],
        )
        position += 1

    if chord_events:
        db.execute(
            insert(ChordProgression),
            [
                {
                    "id": uuid.uuid4(),
                    "project_id": pid,
                    "start_beat": c.start_beat,
                    "duration_beats": c.duration_beats,
                    "symbol": chord_symbol(c.root, c.quality, c.bass, key),
                    "root": key.spell(c.root),
                    "quality": c.quality,
                    "bass": key.spell(c.bass) if c.bass is not None else None,
                    "confidence": c.confidence,
                    "job_id": ctx.job_id,
                }
                for c in chord_events
            ],
        )

    db.add(
        SheetMusic(
            project_id=pid,
            title=ctx.project_title,
            kind="score",
            musicxml_storage_key=xml_key,
            checksum_sha256=_sha256(xml_path),
            layout={"measures": summary.measures, "parts": summary.parts},
            notes="Generated by AI transcription. An estimate: check and correct by ear.",
            job_id=ctx.job_id,
        )
    )

    project = db.get(Project, pid)
    if project is not None:
        project.musical_key = key.name
        project.tempo_bpm = round(rhythm.tempo_bpm, 1)
        project.time_signature = rhythm.time_signature
        project.status = ProjectStatus.READY

    job = db.get(TranscriptionJob, ctx.job_id)
    if job is not None:
        for s in reporter.stages:
            if s["key"] == "save":
                s.update(status="done", finished_at=_now().isoformat())
        job.stages = [dict(s) for s in reporter.stages]
        job.status = JobStatus.SUCCEEDED
        job.progress = 100
        job.current_stage = None
        job.finished_at = _now()
        job.error_message = None
        job.result = result
        job.confidence = report.overall
    return old_keys
