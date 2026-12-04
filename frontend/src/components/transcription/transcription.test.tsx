import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { jsonResponse, renderWithProviders } from "@/test/render";
import type { Source, Transcription, TranscriptionDetail } from "@/types/api";
import { TranscriptionCard } from "./TranscriptionCard";

/** Minimal EventSource stand-in: tests push events with `emit`. */
class FakeEventSource {
  static instances: FakeEventSource[] = [];
  listeners: Record<string, ((e: MessageEvent) => void)[]> = {};
  onerror: (() => void) | null = null;
  closed = false;
  constructor(public url: string) {
    FakeEventSource.instances.push(this);
  }
  addEventListener(type: string, fn: (e: MessageEvent) => void) {
    (this.listeners[type] ??= []).push(fn);
  }
  emit(type: string, data: unknown) {
    for (const fn of this.listeners[type] ?? []) fn(new MessageEvent(type, { data: JSON.stringify(data) }));
  }
  close() {
    this.closed = true;
  }
}

const source: Source = {
  id: "s1",
  project_id: "p1",
  kind: "upload",
  original_filename: "song.wav",
  mime_type: "audio/wav",
  container_format: "wav",
  codec: "pcm_s16le",
  size_bytes: 1000,
  duration_seconds: 18,
  sample_rate: 22050,
  channels: 1,
  youtube_video_id: null,
  external_metadata: null,
  waveform_peaks: null,
  rights_confirmed: true,
  retain_until: null,
  created_at: "2026-12-04T10:00:00Z",
};

const job: Transcription = {
  id: "j1",
  project_id: "p1",
  source_media_id: "s1",
  status: "running",
  current_stage: "notes",
  progress: 40,
  attempt: 1,
  max_attempts: 3,
  cancel_requested: false,
  error_message: null,
  stages: [
    { key: "decode", label: "Decode and normalise", status: "done", seconds: 0.4 },
    { key: "notes", label: "Transcribe notes (Basic Pitch)", status: "running" },
    { key: "chords", label: "Detect chords", status: "pending" },
  ],
  result: null,
  confidence: null,
  created_at: "2026-12-04T10:00:00Z",
  started_at: "2026-12-04T10:00:01Z",
  finished_at: null,
};

function mockApi(routes: Record<string, unknown>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const key = Object.keys(routes).find((k) => {
      const [m, path] = k.split(" ");
      return m === method && url.startsWith(path);
    });
    if (!key) return jsonResponse({ error: { code: "not_found", message: url } }, 404);
    return jsonResponse(routes[key]);
  });
}

beforeEach(() => {
  FakeEventSource.instances = [];
  vi.stubGlobal("EventSource", FakeEventSource);
});
afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("TranscriptionCard", () => {
  it("starts a transcription for the project's audio", async () => {
    const fetchMock = mockApi({
      "GET /api/projects/p1/transcriptions": [],
      "GET /api/projects/p1/sources": [source],
      "POST /api/transcriptions": { ...job, status: "queued" },
    });
    renderWithProviders(<TranscriptionCard projectId="p1" />);
    const button = await screen.findByRole("button", { name: /Transcribe song.wav/ });
    await userEvent.click(button);
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([u, i]) => String(u) === "/api/transcriptions" && i?.method === "POST")).toBe(true),
    );
    const post = fetchMock.mock.calls.find(([u, i]) => String(u) === "/api/transcriptions" && i?.method === "POST")!;
    expect(JSON.parse(String(post[1]!.body))).toEqual({ project_id: "p1", source_id: "s1", lyrics: false, lyrics_permitted: false });
    expect(screen.queryByText(/Also transcribe lyrics/)).not.toBeInTheDocument(); // no provider configured
  });

  it("asks for lyrics permission before transcribing lyrics", async () => {
    const fetchMock = mockApi({
      "GET /api/transcriptions/config": {
        lyrics_provider: "local",
        lyrics_available: true,
        lyrics_unavailable_reason: null,
        whisper_model: "small",
      },
      "GET /api/projects/p1/transcriptions": [],
      "GET /api/projects/p1/sources": [source],
      "POST /api/transcriptions": { ...job, status: "queued" },
    });
    renderWithProviders(<TranscriptionCard projectId="p1" />);
    await userEvent.click(await screen.findByRole("checkbox", { name: /Also transcribe lyrics/ }));
    expect(screen.getByText(/on this server with Whisper \(small model\)/)).toBeInTheDocument();
    const button = screen.getByRole("button", { name: /Transcribe song.wav/ });
    expect(button).toBeDisabled();
    await userEvent.click(screen.getByRole("checkbox", { name: /permission to store/ }));
    expect(button).toBeEnabled();
    await userEvent.click(button);
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([u, i]) => String(u) === "/api/transcriptions" && i?.method === "POST")).toBe(true),
    );
    const post = fetchMock.mock.calls.find(([u, i]) => String(u) === "/api/transcriptions" && i?.method === "POST")!;
    expect(JSON.parse(String(post[1]!.body))).toMatchObject({ lyrics: true, lyrics_permitted: true });
  });

  it("explains that YouTube links cannot be transcribed", async () => {
    mockApi({
      "GET /api/projects/p1/transcriptions": [],
      "GET /api/projects/p1/sources": [{ ...source, kind: "youtube", original_filename: null }],
    });
    renderWithProviders(<TranscriptionCard projectId="p1" />);
    expect(await screen.findByText(/cannot be transcribed/)).toBeInTheDocument();
  });

  it("shows live progress from the event stream", async () => {
    const detail: TranscriptionDetail = { ...job, logs: [] };
    mockApi({
      "GET /api/projects/p1/transcriptions": [job],
      "GET /api/projects/p1/sources": [source],
      "GET /api/transcriptions/j1": detail,
    });
    renderWithProviders(<TranscriptionCard projectId="p1" />);
    expect(await screen.findByText("Transcribing notes")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "40");
    await waitFor(() => expect(FakeEventSource.instances).toHaveLength(1));
    const es = FakeEventSource.instances[0];
    expect(es.url).toBe("/api/transcriptions/j1/progress");
    es.emit("progress", { ...job, progress: 82, current_stage: "chords" });
    es.emit("log", { id: "l1", stage: "chords", level: "info", message: "8 chord changes", details: null, created_at: job.created_at });
    expect(await screen.findByText("Detecting chords")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "82");
    expect(screen.getByText(/8 chord changes/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Cancel/ })).toBeEnabled();
  });

  it("shows results with confidence and downloads", async () => {
    const done: Transcription = {
      ...job,
      status: "succeeded",
      progress: 100,
      current_stage: null,
      confidence: 0.81,
      finished_at: "2026-12-04T10:01:00Z",
      result: {
        artifacts: { midi: "k1", musicxml: "k2" },
        confidence: { notes: 0.9, chords: 0.7, key: 0.95, tempo: 0.9, metre: 0.4, overall: 0.81 },
        lyrics: { provider: "local", model: "small", language: "en", lines: 2 },
      },
    };
    mockApi({
      "GET /api/projects/p1/transcriptions": [done],
      "GET /api/projects/p1/sources": [source],
      "GET /api/transcriptions/j1": { ...done, logs: [] },
      "GET /api/projects/p1/analysis": {
        id: "a1", job_id: "j1", duration_seconds: 18, tempo_bpm: 112.3, tempo_confidence: 0.95, musical_key: "C",
        key_confidence: 0.98, time_signature: "4/4", time_signature_confidence: 0.9, loudness_lufs: -20,
        overall_confidence: 0.81, beat_times: [], features: {}, created_at: done.created_at,
      },
      "GET /api/projects/p1/chords": [
        { id: "c1", start_beat: 0, duration_beats: 4, symbol: "C", root: "C", quality: "maj", bass: null, confidence: 0.8, is_user_edited: false, section_id: null },
        { id: "c2", start_beat: 4, duration_beats: 4, symbol: "G/B", root: "G", quality: "maj", bass: "B", confidence: 0.3, is_user_edited: false, section_id: null },
      ],
      "GET /api/projects/p1/lyrics": [
        { id: "l1", text: "Walking down the river", start_beat: 0, language: "en", source: "whisper", section_id: null },
        { id: "l2", text: "singing to the morning", start_beat: 7.5, language: "en", source: "whisper", section_id: null },
      ],
      "GET /api/projects/p1/tracks": [
        { id: "t1", name: "Melody", role: "melody", position: 0, midi_channel: 0, clef: "treble", volume: 0.8, pan: 0, is_muted: false, is_solo: false, instrument_id: null, job_id: "j1", confidence: 0.7, notes: [] },
      ],
    });
    renderWithProviders(<TranscriptionCard projectId="p1" />);
    expect(await screen.findByText("112 BPM")).toBeInTheDocument();
    expect(await screen.findByText("G/B")).toBeInTheDocument();
    expect(screen.getByText("G/B").className).toContain("border-dashed"); // low confidence
    expect(screen.getByRole("link", { name: /MIDI/ })).toHaveAttribute("href", "/api/transcriptions/j1/files/midi");
    expect(screen.getByRole("link", { name: /MusicXML/ })).toHaveAttribute("href", "/api/transcriptions/j1/files/musicxml");
    expect(screen.getByText(/estimates, not perfect scores/)).toBeInTheDocument();
    expect(await screen.findByText("singing to the morning")).toBeInTheDocument();
    expect(screen.getByText("beat 8")).toBeInTheDocument();
    expect(FakeEventSource.instances).toHaveLength(0); // finished jobs do not stream
  });

  it("offers retry after a failure", async () => {
    const failed: Transcription = { ...job, status: "failed", error_message: "The audio is silent" };
    const fetchMock = mockApi({
      "GET /api/projects/p1/transcriptions": [failed],
      "GET /api/projects/p1/sources": [source],
      "GET /api/transcriptions/j1": { ...failed, logs: [] },
      "POST /api/transcriptions/j1/retry": { ...job, status: "queued", attempt: 2 },
    });
    renderWithProviders(<TranscriptionCard projectId="p1" />);
    expect(await screen.findByText("The audio is silent")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Retry/ }));
    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([u, i]) => String(u) === "/api/transcriptions/j1/retry" && i?.method === "POST")).toBe(true),
    );
  });
});
