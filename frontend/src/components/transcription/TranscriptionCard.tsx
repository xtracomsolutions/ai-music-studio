"use client";

import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  Circle,
  Download,
  FileMusic,
  Mic,
  Loader2,
  RotateCcw,
  Sparkles,
  Square,
  Wand2,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { Button } from "@/components/shared/Button";
import { Badge, Card, CardHeader } from "@/components/shared/Card";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { cn } from "@/components/shared/cn";
import { useToast } from "@/components/shared/Toast";
import {
  useAnalysis,
  useChords,
  useLyrics,
  useLiveTranscription,
  useTracks,
  useTranscriptionActions,
  useTranscriptionConfig,
  useTranscriptionHistory,
} from "@/hooks/useTranscription";
import { sourcesApi } from "@/services/api/imports";
import { transcriptionsApi } from "@/services/api/transcriptions";
import {
  confidenceLevel,
  formatPercent,
  isActive,
  stageLabel,
  type LiveTranscription,
} from "@/services/music/transcription";
import type { ProcessingLog, Source, Transcription, TranscriptionStage } from "@/types/api";
import { formatDuration, formatRelative } from "@/utils/format";

const LEVEL_TONE = { high: "success", medium: "warning", low: "danger" } as const;

export function ConfidenceBadge({ value, label }: { value: number | null | undefined; label?: string }) {
  const level = confidenceLevel(value);
  return (
    <Badge tone={LEVEL_TONE[level]} className="tabular-nums">
      <span className="sr-only">{label ? `${label} confidence ` : "Confidence "}</span>
      {formatPercent(value)}
    </Badge>
  );
}

function StageIcon({ status }: { status: TranscriptionStage["status"] }) {
  if (status === "done") return <CheckCircle2 size={15} className="text-success" aria-label="Done" />;
  if (status === "running") return <Loader2 size={15} className="animate-spin text-accent" aria-label="Running" />;
  if (status === "failed") return <XCircle size={15} className="text-danger" aria-label="Failed" />;
  return <Circle size={15} className="text-border" aria-label="Pending" />;
}

export function StageList({ stages }: { stages: TranscriptionStage[] }) {
  return (
    <ol className="gap-6 sm:columns-2" aria-label="Processing stages">
      {stages.map((s) => (
        <li key={s.key} className={cn("mb-1.5 flex break-inside-avoid items-center gap-2 text-xs", s.status === "pending" ? "text-muted" : "text-text")}>
          <StageIcon status={s.status} />
          <span className="truncate">{s.label}</span>
          {s.seconds != null && <span className="ml-auto tabular-nums text-muted">{s.seconds.toFixed(1)}s</span>}
        </li>
      ))}
    </ol>
  );
}

export function ProgressBar({ value, label }: { value: number; label: string }) {
  return (
    <div>
      <div className="flex justify-between text-sm">
        <span>{label}</span>
        <span className="tabular-nums text-muted">{value}%</span>
      </div>
      <div
        className="mt-2 h-2 overflow-hidden rounded-full bg-bg-2"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={value}
        aria-label="Transcription progress"
      >
        <div className="h-full bg-accent transition-[width] duration-500" style={{ width: `${value}%` }} />
      </div>
    </div>
  );
}

function LogPanel({ logs, defaultOpen = false }: { logs: ProcessingLog[]; defaultOpen?: boolean }) {
  const [open, setOpen] = useState(defaultOpen);
  if (!logs.length) return null;
  return (
    <div className="rounded-xl border border-border bg-bg-2">
      <button
        className="flex w-full items-center justify-between px-3 py-2 text-xs text-muted hover:text-text"
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
      >
        Processing log ({logs.length})
        <ChevronDown size={14} className={cn("transition-transform", open && "rotate-180")} />
      </button>
      {open && (
        <ol className="max-h-64 overflow-y-auto border-t border-border px-3 py-2 font-mono text-[11px] leading-relaxed">
          {logs.map((l) => (
            <li
              key={l.id}
              className={cn(l.level === "error" ? "text-danger" : l.level === "warning" ? "text-warning" : "text-muted")}
            >
              <span className="text-text/60">{new Date(l.created_at).toLocaleTimeString()}</span>{" "}
              <span className="text-accent">[{l.stage}]</span> {l.message}
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}

function StartPanel({ projectId, sources, onStarted }: { projectId: string; sources: Source[]; onStarted?: () => void }) {
  const toast = useToast();
  const { start } = useTranscriptionActions(projectId);
  const config = useTranscriptionConfig();
  const [sourceId, setSourceId] = useState<string>(sources[0]?.id ?? "");
  const [lyrics, setLyrics] = useState(false);
  const [lyricsPermitted, setLyricsPermitted] = useState(false);
  const selected = sources.find((s) => s.id === sourceId) ?? sources[0];
  const lyricsAvailable = !!config.data?.lyrics_available;
  const blocked = lyrics && !lyricsPermitted;
  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm text-muted">
        Analyse the audio to find its tempo, key, time signature, notes, melody, bass and chords, and generate MIDI
        and MusicXML. It runs in the background; you can leave this page.
      </p>
      {sources.length > 1 && (
        <label className="flex flex-col gap-1.5 text-sm">
          <span className="text-muted">Audio to transcribe</span>
          <select
            className="h-10 rounded-lg border border-border bg-bg-2 px-3 text-sm"
            value={selected?.id}
            onChange={(e) => setSourceId(e.target.value)}
          >
            {sources.map((s) => (
              <option key={s.id} value={s.id}>
                {s.original_filename ?? "Recording"} ({formatDuration(s.duration_seconds)})
              </option>
            ))}
          </select>
        </label>
      )}
      {lyricsAvailable && (
        <div className="flex flex-col gap-2 rounded-lg border border-border bg-bg-2 p-3 text-sm">
          <label className="flex cursor-pointer items-start gap-3">
            <input
              type="checkbox"
              checked={lyrics}
              onChange={(e) => setLyrics(e.target.checked)}
              className="mt-0.5 h-4 w-4 accent-[#8B5CF6]"
            />
            <span>
              <span className="flex items-center gap-1.5 font-medium">
                <Mic size={15} /> Also transcribe lyrics
              </span>
              <span className="mt-0.5 block text-xs text-muted">
                {config.data?.lyrics_provider === "openai"
                  ? "Sung words are sent to OpenAI's Whisper API for transcription."
                  : `Sung words are transcribed on this server with Whisper (${config.data?.whisper_model ?? "local"} model).`}{" "}
                Adds time to the job; if it fails, the music results are still saved.
              </span>
            </span>
          </label>
          {lyrics && (
            <label className="ml-7 flex cursor-pointer items-start gap-3">
              <input
                type="checkbox"
                checked={lyricsPermitted}
                onChange={(e) => setLyricsPermitted(e.target.checked)}
                className="mt-0.5 h-4 w-4 accent-[#8B5CF6]"
              />
              <span className="text-xs">I wrote these lyrics or have permission to store a copy of them in this project.</span>
            </label>
          )}
        </div>
      )}
      <div>
        <Button
          loading={start.isPending}
          disabled={blocked}
          onClick={() =>
            start.mutate(
              { sourceId: selected?.id, lyrics, lyricsPermitted },
              {
                onSuccess: () => {
                  toast.success("Transcription started");
                  onStarted?.();
                },
                onError: (e) => toast.error(e.message),
              },
            )
          }
        >
          <Wand2 size={16} /> Transcribe {sources.length === 1 ? (selected?.original_filename ?? "recording") : ""}
        </Button>
        {blocked && <p className="mt-1.5 text-xs text-muted">Confirm the lyrics permission to continue.</p>}
      </div>
    </div>
  );
}

function RunningPanel({ live, projectId }: { live: LiveTranscription; projectId: string }) {
  const toast = useToast();
  const { cancel } = useTranscriptionActions(projectId);
  const { job, logs } = live;
  return (
    <div className="flex flex-col gap-4">
      <ProgressBar value={job.progress} label={job.cancel_requested ? "Stopping..." : stageLabel(job.current_stage, job.status)} />
      {job.attempt > 1 && <p className="text-xs text-warning">Attempt {job.attempt} of {job.max_attempts}</p>}
      {job.stages && <StageList stages={job.stages} />}
      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant="secondary"
          size="sm"
          loading={cancel.isPending}
          disabled={job.cancel_requested}
          onClick={() => cancel.mutate(job.id, { onError: (e) => toast.error(e.message) })}
        >
          <Square size={14} /> Cancel
        </Button>
        <span className="text-xs text-muted">Started {formatRelative(job.started_at ?? job.created_at)}</span>
      </div>
      <LogPanel logs={logs} defaultOpen />
    </div>
  );
}

function StoppedPanel({ live, projectId, canRestart }: { live: LiveTranscription; projectId: string; canRestart: boolean }) {
  const toast = useToast();
  const { retry } = useTranscriptionActions(projectId);
  const { job, logs } = live;
  const failed = job.status === "failed";
  return (
    <div className="flex flex-col gap-4">
      <div className={cn("flex gap-3 rounded-xl border p-3 text-sm", failed ? "border-danger/40 bg-danger/10" : "border-border bg-bg-2")}>
        <AlertTriangle size={18} className={cn("mt-0.5 shrink-0", failed ? "text-danger" : "text-warning")} />
        <div>
          <p className="font-medium">{failed ? "Transcription failed" : "Transcription cancelled"}</p>
          {job.error_message && <p className="mt-1 text-muted">{job.error_message}</p>}
        </div>
      </div>
      {job.stages && <StageList stages={job.stages} />}
      {canRestart && (
        <div>
          <Button
            loading={retry.isPending}
            onClick={() => retry.mutate(job.id, { onError: (e) => toast.error(e.message) })}
          >
            <RotateCcw size={16} /> Retry
          </Button>
        </div>
      )}
      <LogPanel logs={logs} defaultOpen={failed} />
    </div>
  );
}

function Metric({ label, value, confidence }: { label: string; value: string; confidence: number | null | undefined }) {
  return (
    <div className="rounded-xl border border-border bg-bg-2 p-3">
      <p className="text-xs text-muted">{label}</p>
      <div className="mt-1 flex items-center justify-between gap-2">
        <p className="text-lg font-semibold">{value}</p>
        <ConfidenceBadge value={confidence} label={label} />
      </div>
    </div>
  );
}

function ResultsPanel({ projectId, job, logs, onRestart }: { projectId: string; job: Transcription; logs: ProcessingLog[]; onRestart: () => void }) {
  const analysis = useAnalysis(projectId, true);
  const chords = useChords(projectId, true);
  const tracks = useTracks(projectId, true);
  const lyricsSummary = job.result?.lyrics;
  const lyrics = useLyrics(projectId, !!lyricsSummary);
  const a = analysis.data;
  const breakdown = job.result?.confidence;
  const hasFiles = !!job.result?.artifacts?.midi;

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-3 gap-3">
        <Metric label="Key" value={a?.musical_key ?? job.result?.key ?? "?"} confidence={a?.key_confidence} />
        <Metric label="Tempo" value={a?.tempo_bpm ? `${Math.round(a.tempo_bpm)} BPM` : "?"} confidence={a?.tempo_confidence} />
        <Metric label="Time" value={a?.time_signature ?? "?"} confidence={a?.time_signature_confidence} />
      </div>

      {breakdown && (
        <div>
          <div className="flex items-center justify-between">
            <p className="text-sm font-medium">Overall confidence</p>
            <ConfidenceBadge value={breakdown.overall} label="Overall" />
          </div>
          <dl className="mt-2 grid grid-cols-2 gap-x-6 gap-y-1.5 text-xs sm:grid-cols-3">
            {(["notes", "chords", "key", "tempo", "metre"] as const).map((k) => (
              <div key={k} className="flex items-center gap-2">
                <dt className="w-12 capitalize text-muted">{k}</dt>
                <dd className="h-1.5 flex-1 overflow-hidden rounded-full bg-bg-2">
                  <div
                    className={cn("h-full", { high: "bg-success", medium: "bg-warning", low: "bg-danger" }[confidenceLevel(breakdown[k])])}
                    style={{ width: `${Math.round(breakdown[k] * 100)}%` }}
                  />
                </dd>
                <dd className="w-8 text-right tabular-nums text-muted">{formatPercent(breakdown[k])}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}

      <div>
        <p className="text-sm font-medium">Chord progression</p>
        {chords.data?.length ? (
          <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Detected chords">
            {chords.data.slice(0, 32).map((c) => (
              <li
                key={c.id}
                title={`Beat ${c.start_beat + 1}, ${c.duration_beats} beats, ${formatPercent(c.confidence)} confidence`}
                className={cn(
                  "rounded-md border px-2 py-1 font-mono text-xs",
                  confidenceLevel(c.confidence) === "low" ? "border-dashed border-warning/50 text-warning" : "border-border bg-bg-2",
                )}
              >
                {c.symbol}
              </li>
            ))}
            {chords.data.length > 32 && <li className="px-1 py-1 text-xs text-muted">+{chords.data.length - 32} more</li>}
          </ul>
        ) : (
          <p className="mt-1 text-sm text-muted">No chords detected.</p>
        )}
      </div>

      {lyricsSummary && (
        <div>
          <p className="flex items-center gap-1.5 text-sm font-medium">
            <Mic size={14} /> Lyrics
            {lyricsSummary.language && <span className="text-xs font-normal text-muted">· {lyricsSummary.language}</span>}
          </p>
          {lyricsSummary.error ? (
            <p className="mt-1 text-sm text-warning">Lyric transcription did not complete: {lyricsSummary.error}</p>
          ) : lyrics.data?.length ? (
            <ol className="mt-2 max-h-56 overflow-y-auto rounded-xl border border-border bg-bg-2 p-3 text-sm" aria-label="Transcribed lyrics">
              {lyrics.data.map((l) => (
                <li key={l.id} className="flex gap-3 py-0.5">
                  <span className="w-14 shrink-0 font-mono text-xs text-muted">
                    {l.start_beat != null ? `beat ${Math.floor(l.start_beat) + 1}` : ""}
                  </span>
                  <span>{l.text}</span>
                </li>
              ))}
            </ol>
          ) : (
            <p className="mt-1 text-sm text-muted">{lyrics.isLoading ? "Loading lyrics..." : "No sung words detected."}</p>
          )}
        </div>
      )}

      <div>
        <p className="text-sm font-medium">Tracks</p>
        <ul className="mt-2 grid gap-2 sm:grid-cols-3">
          {tracks.data?.map((t) => (
            <li key={t.id} className="flex items-center justify-between rounded-xl border border-border bg-bg-2 px-3 py-2 text-sm">
              <span>
                {t.name} <span className="text-xs text-muted">· {t.notes.length} notes</span>
              </span>
              <ConfidenceBadge value={t.confidence} label={t.name} />
            </li>
          ))}
        </ul>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {hasFiles && (
          <>
            <a
              href={transcriptionsApi.fileUrl(job.id, "midi")}
              download
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-panel px-3 text-sm hover:bg-panel-hover"
            >
              <Download size={14} /> MIDI
            </a>
            <a
              href={transcriptionsApi.fileUrl(job.id, "musicxml")}
              download
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-panel px-3 text-sm hover:bg-panel-hover"
            >
              <FileMusic size={14} /> MusicXML
            </a>
          </>
        )}
        <Button variant="ghost" size="sm" onClick={onRestart}>
          <RotateCcw size={14} /> Transcribe again
        </Button>
        <span className="text-xs text-muted">Finished {formatRelative(job.finished_at)}</span>
      </div>

      <p className="flex gap-2 rounded-xl border border-border bg-bg-2 p-3 text-xs text-muted">
        <Sparkles size={14} className="mt-0.5 shrink-0 text-accent" />
        AI transcriptions are estimates, not perfect scores. Low-confidence chords are outlined. Note and chord
        editing arrive with the sheet music and piano roll (Phase 4) and the chord editor (Phase 5).
      </p>
      <LogPanel logs={logs} />
    </div>
  );
}

export function TranscriptionCard({ projectId }: { projectId: string }) {
  const toast = useToast();
  const history = useTranscriptionHistory(projectId);
  const sources = useQuery({ queryKey: ["sources", projectId], queryFn: () => sourcesApi.list(projectId) });
  const latest = history.data?.[0];
  const { live } = useLiveTranscription(latest?.id);
  const { start } = useTranscriptionActions(projectId);
  const [confirmRestart, setConfirmRestart] = useState(false);
  const [choosing, setChoosing] = useState(false);
  const lyricsAvailable = !!useTranscriptionConfig().data?.lyrics_available;

  const audio = (sources.data ?? []).filter((s) => s.kind !== "youtube");
  const status = live?.job.status;

  let body;
  if (history.isLoading || sources.isLoading || (latest && !live)) {
    body = <p className="text-sm text-muted">Loading...</p>;
  } else if (!audio.length && !latest) {
    body = (
      <p className="text-sm text-muted">
        Add an audio file or a recording first.{" "}
        <Link href={`/import?project=${projectId}`} className="text-accent hover:underline">
          Import audio
        </Link>
        . YouTube links are for reference only and cannot be transcribed.
      </p>
    );
  } else if (!live || choosing) {
    body = <StartPanel projectId={projectId} sources={audio} onStarted={() => setChoosing(false)} />;
  } else if (isActive(status)) {
    body = <RunningPanel live={live} projectId={projectId} />;
  } else if (status === "succeeded") {
    body = <ResultsPanel projectId={projectId} job={live.job} logs={live.logs} onRestart={() => setConfirmRestart(true)} />;
  } else {
    body = <StoppedPanel live={live} projectId={projectId} canRestart />;
  }

  return (
    <Card>
      <CardHeader
        title="AI transcription"
        icon={<Wand2 size={16} />}
        action={
          live && status ? (
            <Badge tone={status === "succeeded" ? "success" : status === "failed" ? "danger" : isActive(status) ? "accent" : "neutral"}>
              {status}
            </Badge>
          ) : undefined
        }
      />
      <div className="px-5 pb-5">{body}</div>
      <ConfirmDialog
        open={confirmRestart}
        onClose={() => setConfirmRestart(false)}
        title="Transcribe again?"
        message="A new transcription replaces the AI-generated tracks, chords and score of this project. Your audio is kept."
        confirmLabel="Transcribe again"
        loading={start.isPending}
        onConfirm={() => {
          if (audio.length > 1 || lyricsAvailable) {
            setChoosing(true);
            setConfirmRestart(false);
            return;
          }
          start.mutate({ sourceId: audio[0]?.id }, {
            onSuccess: () => {
              setConfirmRestart(false);
              toast.success("Transcription started");
            },
            onError: (e) => toast.error(e.message),
          });
        }}
      />
    </Card>
  );
}
