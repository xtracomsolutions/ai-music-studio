"use client";

import { Mic, Pause, Play, RotateCcw, Square } from "lucide-react";
import { useEffect, useState } from "react";
import { AudioPreview } from "@/components/audio-player/AudioPreview";
import { Button } from "@/components/shared/Button";
import { cn } from "@/components/shared/cn";
import { useRecorder } from "@/hooks/useRecorder";
import { decodeForPreview } from "@/services/audio/peaks";
import { extensionForMime } from "@/services/audio/recorder";
import type { ImportLimits } from "@/types/api";
import { formatDuration } from "@/utils/format";
import { DestinationPicker, RightsCheckbox, UploadProgress, type Destination } from "./shared";
import { useImportUpload } from "./useImportUpload";

export function RecordPanel({ limits, initialDestination }: { limits?: ImportLimits; initialDestination: Destination }) {
  const rec = useRecorder();
  const [peaks, setPeaks] = useState<number[] | null>(null);
  const [dest, setDest] = useState<Destination>(initialDestination);
  const [rights, setRights] = useState(false);
  const up = useImportUpload();
  const maxSeconds = limits?.max_audio_duration_seconds ?? 1200;

  // Auto-stop at the duration limit.
  useEffect(() => {
    if (rec.state === "recording" && rec.elapsed >= maxSeconds) rec.stop();
  }, [rec, maxSeconds]);

  useEffect(() => {
    let alive = true;
    if (rec.recording) void decodeForPreview(rec.recording.blob).then((d) => alive && setPeaks(d?.peaks ?? null));
    return () => {
      alive = false;
    };
  }, [rec.recording]);

  const active = rec.state === "recording" || rec.state === "paused";

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col items-center gap-5 rounded-2xl border border-border bg-bg-2/60 px-6 py-8">
        <div className="relative flex h-24 w-24 items-center justify-center">
          <span
            aria-hidden
            className="absolute inset-0 rounded-full bg-accent/25 transition-transform duration-100"
            style={{ transform: `scale(${1 + (rec.state === "recording" ? rec.level * 0.6 : 0)})` }}
          />
          <span className={cn("relative flex h-20 w-20 items-center justify-center rounded-full", rec.state === "recording" ? "bg-danger text-white" : "bg-accent-soft text-accent")}>
            <Mic size={30} />
          </span>
        </div>
        <p className="text-3xl font-semibold tabular-nums" aria-live="off" data-testid="record-timer">
          {formatDuration(rec.recording && !active ? rec.recording.duration : rec.elapsed)}
        </p>
        <p className="-mt-3 text-sm text-muted" aria-live="polite">
          {rec.state === "idle" && "Ready to record"}
          {rec.state === "requesting" && "Waiting for microphone permission…"}
          {rec.state === "recording" && "Recording"}
          {rec.state === "paused" && "Paused"}
          {rec.state === "stopped" && "Recording finished. Listen back below."}
          {rec.state === "error" && "Recording unavailable"}
        </p>

        <div className="flex flex-wrap justify-center gap-2">
          {(rec.state === "idle" || rec.state === "error") && (
            <Button size="lg" onClick={() => void rec.start()}>
              <Mic size={16} /> Start recording
            </Button>
          )}
          {rec.state === "recording" && (
            <Button size="lg" variant="secondary" onClick={rec.pause}>
              <Pause size={16} /> Pause
            </Button>
          )}
          {rec.state === "paused" && (
            <Button size="lg" variant="secondary" onClick={rec.resume}>
              <Play size={16} /> Resume
            </Button>
          )}
          {active && (
            <Button size="lg" variant="danger" onClick={rec.stop}>
              <Square size={14} /> Stop
            </Button>
          )}
          {rec.state === "stopped" && !up.busy && (
            <Button size="lg" variant="secondary" onClick={() => { setPeaks(null); rec.reset(); }}>
              <RotateCcw size={16} /> Record again
            </Button>
          )}
        </div>
        {rec.error && <p role="alert" className="text-center text-sm text-danger">{rec.error}</p>}
      </div>

      {rec.recording && (
        <div className="rounded-2xl border border-border bg-bg-2 p-4">
          <AudioPreview src={rec.recording.url} peaks={peaks} duration={rec.recording.duration} label="recording" />
        </div>
      )}

      {rec.recording && (
        <>
          <DestinationPicker value={dest} onChange={setDest} titlePlaceholder="e.g. Verse idea" titleHint="Leave blank to name it by date and time." />
          <RightsCheckbox checked={rights} onChange={setRights}>
            Your own performance, or music you have permission to record and transcribe.
          </RightsCheckbox>
          {up.busy && <UploadProgress fraction={up.progress} processing={up.processing} onCancel={up.cancel} />}
          {up.error && <p role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">{up.error}</p>}
          <div className="flex justify-end">
            <Button
              size="lg"
              disabled={!rights || (dest.mode === "existing" && !dest.projectId)}
              loading={up.busy}
              onClick={() =>
                rec.recording &&
                void up.submit(rec.recording.blob, dest, {
                  kind: "recording",
                  rightsConfirmed: rights,
                  filename: `recording.${extensionForMime(rec.recording.mimeType)}`,
                })
              }
            >
              Save recording
            </Button>
          </div>
        </>
      )}
    </div>
  );
}
