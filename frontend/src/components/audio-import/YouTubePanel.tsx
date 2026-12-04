"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Info, Link2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/shared/Button";
import { TextField } from "@/components/shared/Field";
import { useToast } from "@/components/shared/Toast";
import { importApi } from "@/services/api/imports";
import { embedUrl, parseYouTubeId } from "@/services/audio/youtube";
import type { YouTubeMetadata } from "@/types/api";
import { formatDuration } from "@/utils/format";
import { DestinationPicker, type Destination } from "./shared";

export function YouTubeEmbed({ videoId, title }: { videoId: string; title: string }) {
  return (
    <div className="aspect-video w-full overflow-hidden rounded-xl border border-border bg-black">
      <iframe
        src={embedUrl(videoId)}
        title={title}
        className="h-full w-full"
        allow="accelerometer; encrypted-media; gyroscope; picture-in-picture"
        allowFullScreen
        loading="lazy"
        referrerPolicy="strict-origin-when-cross-origin"
      />
    </div>
  );
}

export function YouTubePanel({ initialDestination }: { initialDestination: Destination }) {
  const [url, setUrl] = useState("");
  const [touched, setTouched] = useState(false);
  const [meta, setMeta] = useState<YouTubeMetadata | null>(null);
  const [dest, setDest] = useState<Destination>(initialDestination);
  const qc = useQueryClient();
  const router = useRouter();
  const toast = useToast();

  const validId = parseYouTubeId(url);
  const preview = useMutation({ mutationFn: importApi.youtubePreview, onSuccess: setMeta });
  const link = useMutation({
    mutationFn: () => importApi.youtubeLink(meta!.url, dest.mode === "existing" ? dest.projectId : null, dest.mode === "new" ? dest.title : null),
    onSuccess: (res) => {
      ["projects", "dashboard", "library"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
      toast.success(`Linked to "${res.project.title}"`);
      router.push(`/projects/${res.project.id}/overview`);
    },
  });

  function submit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    setMeta(null);
    if (validId) preview.mutate(url);
  }

  return (
    <div className="flex flex-col gap-5">
      <div className="flex gap-3 rounded-xl border border-accent/30 bg-accent-soft p-3 text-sm">
        <Info size={18} className="mt-0.5 shrink-0 text-accent" />
        <p className="text-text/90">
          YouTube links bring in the video&apos;s title, channel, thumbnail and an embedded player for reference. AI Music Studio
          does <strong>not</strong> download audio from YouTube. To transcribe the song, upload an audio copy you own or are
          authorised to use.
        </p>
      </div>

      <form onSubmit={submit} className="flex flex-col gap-2 sm:flex-row sm:items-end">
        <div className="flex-1">
          <TextField
            label="YouTube link"
            type="url"
            inputMode="url"
            placeholder="https://www.youtube.com/watch?v=…"
            value={url}
            onChange={(e) => {
              setUrl(e.target.value);
              setMeta(null);
              preview.reset();
            }}
            onBlur={() => setTouched(true)}
            error={touched && url && !validId ? "That isn't a YouTube video link." : undefined}
          />
        </div>
        <Button type="submit" size="lg" variant="secondary" loading={preview.isPending} disabled={!validId}>
          <Link2 size={16} /> Look up
        </Button>
      </form>

      {preview.error && <p role="alert" className="text-sm text-danger">{preview.error.message}</p>}

      {meta && (
        <div className="flex flex-col gap-4 rounded-2xl border border-border bg-bg-2 p-4">
          {meta.embeddable ? (
            <YouTubeEmbed videoId={meta.video_id} title={meta.title} />
          ) : (
            <div className="flex items-center gap-2 rounded-lg border border-warning/30 bg-warning/10 p-3 text-sm text-warning">
              <AlertTriangle size={16} /> The owner doesn&apos;t allow this video to be embedded.
            </div>
          )}
          <div>
            <p className="font-medium">{meta.title}</p>
            <p className="text-sm text-muted">
              {meta.channel ?? "Unknown channel"}
              {meta.duration_seconds ? ` · ${formatDuration(meta.duration_seconds)}` : ""}
            </p>
          </div>
          <DestinationPicker value={dest} onChange={setDest} titlePlaceholder={meta.title} titleHint="Leave blank to use the video title." />
          {link.error && <p role="alert" className="text-sm text-danger">{link.error.message}</p>}
          <div className="flex justify-end">
            <Button size="lg" loading={link.isPending} disabled={dest.mode === "existing" && !dest.projectId} onClick={() => link.mutate()}>
              {dest.mode === "new" ? "Create project from video" : "Link video to project"}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
