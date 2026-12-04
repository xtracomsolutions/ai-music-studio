import type { ImportLimits, ImportResult, Source, YouTubeMetadata } from "@/types/api";
import { ApiError, request, toApiError } from "./client";

export interface UploadOptions {
  kind: "upload" | "recording";
  rightsConfirmed: boolean;
  projectId?: string | null;
  title?: string | null;
  filename?: string;
  onProgress?: (fraction: number) => void;
  signal?: AbortSignal;
}

/** Multipart upload with progress (fetch cannot report upload progress, XHR can). */
export function uploadAudio(file: Blob, opts: UploadOptions): Promise<ImportResult> {
  const form = new FormData();
  form.append("file", file, opts.filename ?? (file instanceof File ? file.name : "recording.webm"));
  form.append("rights_confirmed", String(opts.rightsConfirmed));
  if (opts.projectId) form.append("project_id", opts.projectId);
  if (opts.title?.trim()) form.append("title", opts.title.trim());

  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/import/${opts.kind}`);
    xhr.withCredentials = true;
    xhr.responseType = "text";
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) opts.onProgress?.(e.loaded / e.total);
    };
    xhr.onload = () => {
      let data: unknown = null;
      try {
        data = xhr.responseText ? JSON.parse(xhr.responseText) : null;
      } catch {
        data = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data as ImportResult);
      else reject(toApiError(xhr.status, xhr.statusText, data));
    };
    xhr.onerror = () => reject(new ApiError(0, "network_error", "Upload failed. Check your connection and try again."));
    xhr.onabort = () => reject(new ApiError(0, "aborted", "Upload cancelled."));
    opts.signal?.addEventListener("abort", () => xhr.abort(), { once: true });
    xhr.send(form);
  });
}

export const importApi = {
  limits: () => request<ImportLimits>("/import/limits"),
  youtubePreview: (url: string) => request<YouTubeMetadata>("/import/youtube/preview", { method: "POST", body: { url } }),
  youtubeLink: (url: string, projectId?: string | null, title?: string | null) =>
    request<ImportResult>("/import/youtube", {
      method: "POST",
      body: { url, project_id: projectId ?? null, title: title?.trim() || null },
    }),
};

export const sourcesApi = {
  list: (projectId: string) => request<Source[]>(`/projects/${projectId}/sources`),
  remove: (id: string) => request<void>(`/sources/${id}`, { method: "DELETE" }),
  signedUrl: (id: string) => request<{ url: string; expires_at: string }>(`/sources/${id}/url`),
};
