import type { JobStatus, ProcessingLog, Transcription, TranscriptionDetail } from "@/types/api";

/** Stage keys as the backend reports them, with short labels for compact views. */
export const STAGE_LABELS: Record<string, string> = {
  validate: "Validating audio",
  decode: "Decoding and normalising",
  separate: "Separating sources",
  tempo: "Detecting tempo and beats",
  notes: "Transcribing notes",
  key: "Estimating key",
  voices: "Extracting melody and bass",
  chords: "Detecting chords",
  quantize: "Aligning rhythm",
  midi: "Writing MIDI",
  musicxml: "Writing notation",
  confidence: "Scoring confidence",
  save: "Saving results",
};

export function stageLabel(stage: string | null | undefined, status?: JobStatus): string {
  if (stage && STAGE_LABELS[stage]) return STAGE_LABELS[stage];
  if (status === "queued") return "Waiting for a worker";
  return status ? status.charAt(0).toUpperCase() + status.slice(1) : "";
}

export const isActive = (status: JobStatus | undefined) => status === "queued" || status === "running";

export type ConfidenceLevel = "high" | "medium" | "low";

/** AI results are estimates: band the score so the UI can say how much to trust it. */
export function confidenceLevel(value: number | null | undefined): ConfidenceLevel {
  if (value == null) return "low";
  if (value >= 0.75) return "high";
  if (value >= 0.5) return "medium";
  return "low";
}

export function formatPercent(value: number | null | undefined): string {
  return value == null ? "n/a" : `${Math.round(value * 100)}%`;
}

/** Live state of a job, built from the detail request and then the SSE stream. */
export interface LiveTranscription {
  job: Transcription;
  logs: ProcessingLog[];
}

export type ProgressEvent =
  | { type: "progress"; data: Transcription }
  | { type: "log"; data: ProcessingLog }
  | { type: "done"; data: { status: JobStatus } };

export function fromDetail(detail: TranscriptionDetail): LiveTranscription {
  const { logs, ...job } = detail;
  return { job, logs };
}

/** Pure reducer for stream events (kept out of the component so it can be unit-tested). */
export function applyProgressEvent(state: LiveTranscription, event: ProgressEvent): LiveTranscription {
  switch (event.type) {
    case "progress":
      return { ...state, job: event.data };
    case "log":
      if (state.logs.some((l) => l.id === event.data.id)) return state;
      return { ...state, logs: [...state.logs, event.data] };
    case "done":
      return { ...state, job: { ...state.job, status: event.data.status } };
  }
}

export interface ProgressHandlers {
  onEvent: (event: ProgressEvent) => void;
  onError?: () => void;
}

/** Subscribe to a job's Server-Sent Events. Returns a function that closes the stream. */
export function subscribeToProgress(url: string, handlers: ProgressHandlers): () => void {
  const source = new EventSource(url, { withCredentials: true });
  const listen = (type: ProgressEvent["type"]) =>
    source.addEventListener(type, (e) => {
      try {
        handlers.onEvent({ type, data: JSON.parse((e as MessageEvent<string>).data) } as ProgressEvent);
      } catch {
        /* ignore malformed frames */
      }
      if (type === "done") source.close();
    });
  listen("progress");
  listen("log");
  listen("done");
  source.onerror = () => {
    // EventSource reconnects by itself while the job runs; tell the caller in case it wants
    // to fall back to polling.
    handlers.onError?.();
  };
  return () => source.close();
}
