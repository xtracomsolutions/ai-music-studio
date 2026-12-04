import type {
  AudioAnalysis,
  Chord,
  Lyric,
  MusicalTrack,
  Transcription,
  TranscriptionConfig,
  TranscriptionDetail,
  TranscriptionOptions,
} from "@/types/api";
import { request } from "./client";

export const transcriptionsApi = {
  create: (projectId: string, options: TranscriptionOptions = {}) =>
    request<Transcription>("/transcriptions", {
      method: "POST",
      body: {
        project_id: projectId,
        source_id: options.sourceId ?? null,
        lyrics: !!options.lyrics,
        lyrics_permitted: !!options.lyricsPermitted,
      },
    }),
  config: () => request<TranscriptionConfig>("/transcriptions/config"),
  lyrics: (projectId: string) => request<Lyric[]>(`/projects/${projectId}/lyrics`),
  get: (id: string) => request<TranscriptionDetail>(`/transcriptions/${id}`),
  retry: (id: string) => request<Transcription>(`/transcriptions/${id}/retry`, { method: "POST" }),
  cancel: (id: string) => request<Transcription>(`/transcriptions/${id}/cancel`, { method: "POST" }),
  listForProject: (projectId: string) => request<Transcription[]>(`/projects/${projectId}/transcriptions`),
  analysis: (projectId: string) => request<AudioAnalysis>(`/projects/${projectId}/analysis`),
  tracks: (projectId: string) => request<MusicalTrack[]>(`/projects/${projectId}/tracks`),
  chords: (projectId: string) => request<Chord[]>(`/projects/${projectId}/chords`),
  /** Same-origin download link; the session cookie authorises it. */
  fileUrl: (id: string, kind: "midi" | "musicxml") => `/api/transcriptions/${id}/files/${kind}`,
  progressUrl: (id: string) => `/api/transcriptions/${id}/progress`,
};
