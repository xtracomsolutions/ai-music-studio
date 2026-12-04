"use client";

import { FileAudio, UploadCloud, X } from "lucide-react";
import { useEffect, useRef, useState, type DragEvent } from "react";
import { AudioPreview } from "@/components/audio-player/AudioPreview";
import { Button } from "@/components/shared/Button";
import { cn } from "@/components/shared/cn";
import { decodeForPreview } from "@/services/audio/peaks";
import { acceptAttribute, validateAudioFile } from "@/services/audio/validation";
import type { ImportLimits } from "@/types/api";
import { formatBytes, formatDuration } from "@/utils/format";
import { DestinationPicker, RightsCheckbox, UploadProgress, type Destination } from "./shared";
import { useImportUpload } from "./useImportUpload";

export function UploadPanel({ limits, initialDestination }: { limits?: ImportLimits; initialDestination: Destination }) {
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [peaks, setPeaks] = useState<number[] | null>(null);
  const [duration, setDuration] = useState<number | null>(null);
  const [decoding, setDecoding] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [rights, setRights] = useState(false);
  const [dest, setDest] = useState<Destination>(initialDestination);
  const [clientError, setClientError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const up = useImportUpload();

  useEffect(() => () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
  }, [previewUrl]);

  async function choose(f: File | undefined | null) {
    if (!f) return;
    const problem = validateAudioFile(f, limits);
    setClientError(problem);
    up.setError(null);
    if (problem) return;
    setFile(f);
    setPreviewUrl(URL.createObjectURL(f));
    setPeaks(null);
    setDuration(null);
    setDecoding(true);
    const decoded = await decodeForPreview(f);
    setDecoding(false);
    if (decoded) {
      setPeaks(decoded.peaks);
      setDuration(decoded.duration);
      if (limits && decoded.duration > limits.max_audio_duration_seconds)
        setClientError(`Audio is longer than the ${limits.max_audio_duration_seconds / 60}-minute limit.`);
    }
  }

  function clear() {
    setFile(null);
    setPreviewUrl(null);
    setPeaks(null);
    setDuration(null);
    setClientError(null);
    up.setError(null);
    if (inputRef.current) inputRef.current.value = "";
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragging(false);
    void choose(e.dataTransfer.files?.[0]);
  }

  return (
    <div className="flex flex-col gap-5">
      {!file ? (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={cn(
            "flex flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed px-6 py-12 text-center transition-colors",
            dragging ? "border-accent bg-accent-soft" : "border-border bg-bg-2/60",
          )}
        >
          <div className="flex h-14 w-14 items-center justify-center rounded-full bg-accent-soft text-accent">
            <UploadCloud size={26} />
          </div>
          <div>
            <p className="font-medium">
              <span className="hidden sm:inline">Drag and drop an audio file, or </span>
              <button type="button" onClick={() => inputRef.current?.click()} className="text-accent hover:underline">
                <span className="sm:hidden">Choose an audio file</span>
                <span className="hidden sm:inline">browse</span>
              </button>
            </p>
            <p className="mt-1 text-sm text-muted">
              MP3, WAV, M4A, FLAC, OGG or WebM · up to {limits ? formatBytes(limits.max_upload_bytes) : "100 MB"}
              {limits && ` · ${limits.max_audio_duration_seconds / 60} min`}
            </p>
          </div>
          <input
            ref={inputRef}
            type="file"
            accept={acceptAttribute(limits)}
            className="sr-only"
            aria-label="Choose audio file"
            onChange={(e) => void choose(e.target.files?.[0])}
          />
        </div>
      ) : (
        <div className="rounded-2xl border border-border bg-bg-2 p-4">
          <div className="mb-3 flex items-center gap-3">
            <FileAudio size={20} className="text-accent" />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{file.name}</p>
              <p className="text-xs text-muted">
                {formatBytes(file.size)} · {decoding ? "Reading audio…" : duration ? formatDuration(duration) : "Duration detected after upload"}
              </p>
            </div>
            {!up.busy && (
              <button type="button" onClick={clear} aria-label="Remove file" className="rounded-md p-1 text-muted hover:text-text">
                <X size={18} />
              </button>
            )}
          </div>
          {previewUrl && <AudioPreview src={previewUrl} peaks={peaks} duration={duration} onDuration={(d) => setDuration((x) => x ?? d)} label={file.name} />}
        </div>
      )}

      <DestinationPicker value={dest} onChange={setDest} titlePlaceholder={file ? file.name.replace(/\.[^.]+$/, "") : "e.g. Amazing Grace"} />
      <RightsCheckbox checked={rights} onChange={setRights} />

      {up.busy && <UploadProgress fraction={up.progress} processing={up.processing} onCancel={up.cancel} />}
      {(clientError ?? up.error) && (
        <p role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">{clientError ?? up.error}</p>
      )}

      <div className="flex justify-end">
        <Button
          size="lg"
          disabled={!file || !rights || !!clientError || (dest.mode === "existing" && !dest.projectId)}
          loading={up.busy}
          onClick={() => file && void up.submit(file, dest, { kind: "upload", rightsConfirmed: rights })}
        >
          Upload audio
        </Button>
      </div>
    </div>
  );
}
