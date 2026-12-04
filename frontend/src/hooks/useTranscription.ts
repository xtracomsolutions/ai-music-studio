"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { transcriptionsApi } from "@/services/api/transcriptions";
import {
  applyProgressEvent,
  fromDetail,
  isActive,
  subscribeToProgress,
  type LiveTranscription,
} from "@/services/music/transcription";
import type { TranscriptionOptions } from "@/types/api";
import { queryKeys } from "./queryKeys";

export function useTranscriptionHistory(projectId: string) {
  return useQuery({
    queryKey: queryKeys.transcriptions(projectId),
    queryFn: () => transcriptionsApi.listForProject(projectId),
    enabled: !!projectId,
  });
}

/**
 * Detail of one job, kept live: while it runs, progress and log lines arrive over
 * Server-Sent Events. If the stream fails, the hook polls every 2 seconds instead.
 */
export function useLiveTranscription(jobId: string | null | undefined) {
  const qc = useQueryClient();
  const [live, setLive] = useState<LiveTranscription | null>(null);
  const [streamFailed, setStreamFailed] = useState(false);
  const detail = useQuery({
    queryKey: queryKeys.transcription(jobId ?? ""),
    queryFn: () => transcriptionsApi.get(jobId!),
    enabled: !!jobId,
    refetchInterval: (q) => (streamFailed && isActive(q.state.data?.status) ? 2000 : false),
  });

  // Each fetched detail (first load, poll, or refetch after an action) resets the live state.
  const [seen, setSeen] = useState<typeof detail.data>(undefined);
  if (detail.data !== seen) {
    setSeen(detail.data);
    setLive(detail.data ? fromDetail(detail.data) : null);
  }

  const status = live?.job.status;
  const active = isActive(status);
  useEffect(() => {
    if (!jobId || !active) return;
    let finished = false;
    const close = subscribeToProgress(transcriptionsApi.progressUrl(jobId), {
      onEvent: (event) => {
        setLive((prev) => (prev ? applyProgressEvent(prev, event) : prev));
        if (event.type === "done") {
          finished = true;
          // Results are in: refresh everything that shows them.
          for (const key of [
            queryKeys.transcription(jobId),
            ["transcriptions"],
            ["analysis"],
            ["tracks"],
            ["chords"],
            ["project"],
            queryKeys.dashboard,
            queryKeys.allProjects,
          ]) {
            qc.invalidateQueries({ queryKey: key });
          }
        }
      },
      onError: () => {
        if (!finished) setStreamFailed(true);
      },
    });
    return close;
  }, [jobId, active, qc]);

  return { live, isLoading: detail.isLoading, error: detail.error };
}

export function useTranscriptionActions(projectId: string) {
  const qc = useQueryClient();
  const refresh = (jobId?: string) => {
    qc.invalidateQueries({ queryKey: queryKeys.transcriptions(projectId) });
    qc.invalidateQueries({ queryKey: queryKeys.project(projectId) });
    qc.invalidateQueries({ queryKey: queryKeys.dashboard });
    if (jobId) qc.invalidateQueries({ queryKey: queryKeys.transcription(jobId) });
  };
  return {
    start: useMutation({
      mutationFn: (options: TranscriptionOptions = {}) => transcriptionsApi.create(projectId, options),
      onSuccess: (job) => refresh(job.id),
    }),
    retry: useMutation({ mutationFn: transcriptionsApi.retry, onSuccess: (job) => refresh(job.id) }),
    cancel: useMutation({ mutationFn: transcriptionsApi.cancel, onSuccess: (job) => refresh(job.id) }),
  };
}

export function useAnalysis(projectId: string, enabled: boolean) {
  return useQuery({
    queryKey: ["analysis", projectId],
    queryFn: () => transcriptionsApi.analysis(projectId),
    enabled,
  });
}

export function useTracks(projectId: string, enabled: boolean) {
  return useQuery({ queryKey: ["tracks", projectId], queryFn: () => transcriptionsApi.tracks(projectId), enabled });
}

export function useChords(projectId: string, enabled: boolean) {
  return useQuery({ queryKey: ["chords", projectId], queryFn: () => transcriptionsApi.chords(projectId), enabled });
}

export function useLyrics(projectId: string, enabled: boolean) {
  return useQuery({ queryKey: ["lyrics", projectId], queryFn: () => transcriptionsApi.lyrics(projectId), enabled });
}

/** Server-side transcription settings (which lyric provider is configured). Never contains secrets. */
export function useTranscriptionConfig() {
  return useQuery({ queryKey: ["transcription-config"], queryFn: transcriptionsApi.config, staleTime: 5 * 60_000 });
}
