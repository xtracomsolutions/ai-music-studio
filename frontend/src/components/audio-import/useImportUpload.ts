"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { useToast } from "@/components/shared/Toast";
import { ApiError } from "@/services/api/client";
import { uploadAudio, type UploadOptions } from "@/services/api/imports";
import type { Destination } from "./shared";

/** Shared upload state machine for file uploads and recordings. */
export function useImportUpload() {
  const [progress, setProgress] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const qc = useQueryClient();
  const router = useRouter();
  const toast = useToast();

  async function submit(file: Blob, dest: Destination, opts: Pick<UploadOptions, "kind" | "rightsConfirmed" | "filename">) {
    setError(null);
    setBusy(true);
    setProgress(0);
    abort.current = new AbortController();
    try {
      const result = await uploadAudio(file, {
        ...opts,
        projectId: dest.mode === "existing" ? dest.projectId : null,
        title: dest.mode === "new" ? dest.title : null,
        onProgress: setProgress,
        signal: abort.current.signal,
      });
      ["projects", "dashboard", "library", "sources"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
      qc.invalidateQueries({ queryKey: ["project", result.project.id] });
      toast.success(`Added audio to "${result.project.title}"`);
      router.push(`/projects/${result.project.id}/overview`);
      return result;
    } catch (e) {
      const msg = e instanceof ApiError ? e.message : "Upload failed.";
      if (!(e instanceof ApiError && e.code === "aborted")) setError(msg);
      return null;
    } finally {
      setBusy(false);
      abort.current = null;
    }
  }

  return { submit, progress, busy, processing: busy && progress >= 1, error, setError, cancel: () => abort.current?.abort() };
}
