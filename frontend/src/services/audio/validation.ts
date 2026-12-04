import type { ImportLimits } from "@/types/api";

export const DEFAULT_ACCEPTED = [".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".oga", ".opus", ".webm", ".aif", ".aiff", ".mp4"];

/** Value for <input accept>: extensions plus audio/* so phones show their music pickers. */
export function acceptAttribute(limits?: ImportLimits | null): string {
  return ["audio/*", ...(limits?.accepted_extensions ?? DEFAULT_ACCEPTED)].join(",");
}

export function fileExtension(name: string): string {
  const i = name.lastIndexOf(".");
  return i >= 0 ? name.slice(i).toLowerCase() : "";
}

/**
 * Quick client-side checks so users get instant feedback. The server re-checks everything
 * and inspects the real content with FFmpeg.
 */
export function validateAudioFile(file: File, limits?: ImportLimits | null): string | null {
  const accepted = limits?.accepted_extensions ?? DEFAULT_ACCEPTED;
  const ext = fileExtension(file.name);
  const supported = ext ? accepted.includes(ext) : file.type.startsWith("audio/");
  if (!supported) {
    return ext && file.type.startsWith("audio/")
      ? `${ext.slice(1).toUpperCase()} files aren't supported. Use MP3, WAV, M4A, FLAC, OGG or WebM.`
      : "This doesn't look like an audio file. Use MP3, WAV, M4A, FLAC, OGG or WebM.";
  }
  if (file.size === 0) return "This file is empty.";
  const max = limits?.max_upload_bytes;
  if (max && file.size > max) return `This file is larger than the ${Math.round(max / 1024 / 1024)} MB limit.`;
  return null;
}
