"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileAudio, Link2, Mic, Plus, Trash2, Upload } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { YouTubeEmbed } from "@/components/audio-import/YouTubePanel";
import { AudioPreview } from "@/components/audio-player/AudioPreview";
import { Badge, Card, CardHeader } from "@/components/shared/Card";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { useToast } from "@/components/shared/Toast";
import { sourcesApi } from "@/services/api/imports";
import type { Source } from "@/types/api";
import { formatBytes, formatDuration, formatRelative } from "@/utils/format";

const ICONS = { upload: FileAudio, recording: Mic, youtube: Link2 };

function SourceRow({ source, onDelete }: { source: Source; onDelete: () => void }) {
  const Icon = ICONS[source.kind];
  const yt = source.external_metadata;
  const name = source.kind === "youtube" ? (yt?.title as string) ?? "YouTube video" : source.original_filename ?? "Recording";
  const details =
    source.kind === "youtube"
      ? [yt?.channel, source.duration_seconds ? formatDuration(source.duration_seconds) : null, "reference only, no audio"]
      : [
          source.container_format?.toUpperCase(),
          formatDuration(source.duration_seconds),
          formatBytes(source.size_bytes),
          source.sample_rate ? `${(source.sample_rate / 1000).toFixed(1)} kHz` : null,
          source.channels === 1 ? "mono" : source.channels === 2 ? "stereo" : null,
        ];

  return (
    <li className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0">
      <div className="flex items-start gap-3">
        <Icon size={18} className="mt-0.5 shrink-0 text-accent" />
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-medium">{name}</p>
          <p className="text-xs text-muted">
            {details.filter(Boolean).join(" · ")} · added {formatRelative(source.created_at)}
          </p>
          {source.retain_until && (
            <p className="text-xs text-warning">Audio auto-deletes {formatRelative(source.retain_until).replace(/^in /, "in ")}</p>
          )}
        </div>
        <Badge>{source.kind}</Badge>
        <button onClick={onDelete} aria-label={`Delete ${name}`} className="rounded-md p-1 text-muted hover:text-danger">
          <Trash2 size={16} />
        </button>
      </div>
      {source.kind === "youtube" && source.youtube_video_id ? (
        yt?.embeddable !== false && <YouTubeEmbed videoId={source.youtube_video_id} title={name} />
      ) : (
        <AudioPreview
          src={() => sourcesApi.signedUrl(source.id).then((r) => r.url)}
          peaks={source.waveform_peaks}
          duration={source.duration_seconds}
          label={name}
        />
      )}
    </li>
  );
}

export function SourcesCard({ projectId }: { projectId: string }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [deleting, setDeleting] = useState<Source | null>(null);
  const { data: sources, isLoading } = useQuery({ queryKey: ["sources", projectId], queryFn: () => sourcesApi.list(projectId) });
  const remove = useMutation({
    mutationFn: sourcesApi.remove,
    onSuccess: () => {
      ["sources", "project", "dashboard"].forEach((k) => qc.invalidateQueries({ queryKey: [k] }));
      toast.success("Source deleted");
      setDeleting(null);
    },
    onError: (e) => toast.error(e.message),
  });

  return (
    <Card>
      <CardHeader
        title="Audio sources"
        icon={<Upload size={16} />}
        action={
          <Link href={`/import?project=${projectId}`} className="inline-flex items-center gap-1 text-sm text-accent hover:underline">
            <Plus size={14} /> Add audio
          </Link>
        }
      />
      <div className="px-5 pb-5">
        {isLoading ? null : sources?.length ? (
          <ul className="divide-y divide-border">
            {sources.map((s) => (
              <SourceRow key={s.id} source={s} onDelete={() => setDeleting(s)} />
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">
            No audio yet.{" "}
            <Link href={`/import?project=${projectId}`} className="text-accent hover:underline">Upload, record or link a song</Link>.
          </p>
        )}
        <p className="mt-4 text-xs text-muted">Uploaded and recorded audio can be transcribed with AI transcription above.</p>
      </div>
      <ConfirmDialog
        open={!!deleting}
        onClose={() => setDeleting(null)}
        title="Delete source?"
        message={deleting?.kind === "youtube" ? "The YouTube link will be removed from this project." : "The stored audio file will be permanently deleted."}
        confirmLabel="Delete"
        danger
        loading={remove.isPending}
        onConfirm={() => deleting && remove.mutate(deleting.id)}
      />
    </Card>
  );
}
