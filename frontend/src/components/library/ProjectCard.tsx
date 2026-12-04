import { Music2, Star } from "lucide-react";
import Link from "next/link";
import { Badge } from "@/components/shared/Card";
import type { Project } from "@/types/api";
import { STATUS_LABELS, formatRelative } from "@/utils/format";
import { ProjectActions } from "./ProjectActions";

const statusTone = { draft: "neutral", importing: "warning", processing: "warning", ready: "success", failed: "danger" } as const;

export function ProjectCard({ project }: { project: Project }) {
  const meta = [project.musical_key, project.tempo_bpm ? `${Math.round(project.tempo_bpm)} BPM` : null, project.time_signature]
    .filter(Boolean)
    .join(" · ");
  return (
    <div className="group relative flex flex-col rounded-[var(--radius-card)] border border-border bg-panel p-4 transition-colors hover:border-accent/40 hover:bg-panel-hover">
      <div className="flex items-start gap-3">
        <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-accent/25 to-success/10 text-accent">
          <Music2 size={20} />
        </div>
        <div className="min-w-0 flex-1">
          <Link
            href={`/projects/${project.id}/overview`}
            className="block truncate font-medium after:absolute after:inset-0 after:content-['']"
          >
            {project.title}
          </Link>
          <p className="truncate text-sm text-muted">{project.artist || "Unknown artist"}</p>
        </div>
        <div className="relative z-10 flex items-center gap-1">
          {project.is_favourite && <Star size={15} className="fill-warning text-warning" aria-label="Favourite" />}
          <ProjectActions project={project} />
        </div>
      </div>
      <div className="mt-4 flex items-center justify-between gap-2 text-xs text-muted">
        <span className="truncate">{meta || "No key or tempo yet"}</span>
        <Badge tone={statusTone[project.status]}>{STATUS_LABELS[project.status]}</Badge>
      </div>
      <p className="mt-2 text-xs text-muted/70">Edited {formatRelative(project.updated_at)}</p>
    </div>
  );
}
