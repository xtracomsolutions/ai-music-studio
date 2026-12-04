"use client";

import { Clock, Disc3, Download, FileStack, Gauge, KeyRound, Layers, Pencil, Upload } from "lucide-react";
import { useParams } from "next/navigation";
import { useState, type ReactNode } from "react";
import { ProjectFormDialog } from "@/components/library/ProjectFormDialog";
import { Button } from "@/components/shared/Button";
import { Badge, Card, CardHeader } from "@/components/shared/Card";
import { useToast } from "@/components/shared/Toast";
import { useLibrary, useProject, useUpdateProject } from "@/hooks/useProjects";
import { formatRelative } from "@/utils/format";

function Meta({ icon, label, value }: { icon: ReactNode; label: string; value: ReactNode }) {
  return (
    <div className="flex items-center gap-3 rounded-xl border border-border bg-bg-2 p-3">
      <span className="text-accent">{icon}</span>
      <div className="min-w-0">
        <p className="text-xs text-muted">{label}</p>
        <p className="truncate text-sm font-medium">{value}</p>
      </div>
    </div>
  );
}

export function ProjectOverview() {
  const { projectId } = useParams<{ projectId: string }>();
  const { data: project } = useProject(projectId);
  const { data: library } = useLibrary();
  const update = useUpdateProject();
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [formKey, setFormKey] = useState(0);
  if (!project) return null;

  const folder = library?.folders.find((f) => f.id === project.folder_id);

  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <Card className="lg:col-span-2">
        <CardHeader
          title="Song details"
          action={
            <Button variant="secondary" size="sm" onClick={() => { update.reset(); setFormKey((k) => k + 1); setEditing(true); }}>
              <Pencil size={14} /> Edit details
            </Button>
          }
        />
        <div className="grid grid-cols-2 gap-3 px-5 pb-5 sm:grid-cols-3">
          <Meta icon={<KeyRound size={18} />} label="Key" value={project.musical_key ?? "Unknown"} />
          <Meta icon={<Gauge size={18} />} label="Tempo" value={project.tempo_bpm ? `${Math.round(project.tempo_bpm)} BPM` : "Unknown"} />
          <Meta icon={<Clock size={18} />} label="Time signature" value={project.time_signature ?? "Unknown"} />
          <Meta icon={<Disc3 size={18} />} label="Instrument" value={project.primary_instrument ?? "Not set"} />
          <Meta icon={<Layers size={18} />} label="Folder" value={folder?.name ?? "None"} />
          <Meta icon={<FileStack size={18} />} label="Versions" value={project.version_count} />
        </div>
        <p className="px-5 pb-5 text-xs text-muted">
          Created {formatRelative(project.created_at)} · Edited {formatRelative(project.updated_at)}
        </p>
      </Card>

      <div className="flex flex-col gap-6">
        <Card>
          <CardHeader title="Audio sources" icon={<Upload size={16} />} />
          <div className="px-5 pb-5 text-sm text-muted">
            <p>{project.source_count ? `${project.source_count} source file(s)` : "No audio attached yet."}</p>
            <p className="mt-2">
              Upload, record or link audio in the Import Studio. <Badge>Phase 2</Badge>
            </p>
          </div>
        </Card>
        <Card>
          <CardHeader title="Arrangement" icon={<Layers size={16} />} />
          <div className="px-5 pb-5 text-sm text-muted">
            <p>{project.track_count} track(s) · {project.export_count} export(s)</p>
            <p className="mt-2">
              AI transcription fills in tracks, notes and chords. <Badge>Phase 3</Badge>
            </p>
          </div>
        </Card>
        <Card>
          <CardHeader title="Portable copy" icon={<Download size={16} />} />
          <p className="px-5 pb-5 text-sm text-muted">Use “Export bundle” in the project menu to download a JSON copy of this project.</p>
        </Card>
      </div>

      {editing && (
        <ProjectFormDialog
          key={formKey}
          mode="edit"
          open
          initial={project}
          loading={update.isPending}
          error={update.error}
          onClose={() => setEditing(false)}
          onSubmit={(values) =>
            update.mutate(
              { id: project.id, body: values },
              { onSuccess: () => { setEditing(false); toast.success("Details saved"); } },
            )
          }
        />
      )}
    </div>
  );
}
