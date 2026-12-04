"use client";

import { ArrowLeft, Music2, Star } from "lucide-react";
import Link from "next/link";
import { useParams, usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";
import { ProjectActions } from "@/components/library/ProjectActions";
import { Badge, EmptyState } from "@/components/shared/Card";
import { cn } from "@/components/shared/cn";
import { Button } from "@/components/shared/Button";
import { PageLoader } from "@/components/shared/Spinner";
import { useProject, useUpdateProject } from "@/hooks/useProjects";
import { projectsApi } from "@/services/api/projects";
import { ApiError } from "@/services/api/client";
import { STATUS_LABELS } from "@/utils/format";

export const PROJECT_TABS = [
  { slug: "overview", label: "Overview" },
  { slug: "sheet-music", label: "Sheet music", phase: 4 },
  { slug: "piano-roll", label: "Piano roll", phase: 4 },
  { slug: "chords", label: "Chords", phase: 5 },
  { slug: "export", label: "Export", phase: 6 },
] as const;

export function ProjectShell({ children }: { children: ReactNode }) {
  const { projectId } = useParams<{ projectId: string }>();
  const pathname = usePathname();
  const router = useRouter();
  const { data: project, isLoading, error } = useProject(projectId);
  const update = useUpdateProject();
  const opened = useRef<string | null>(null);

  // Record "last opened" once per visit.
  useEffect(() => {
    if (project && opened.current !== project.id) {
      opened.current = project.id;
      projectsApi.open(project.id).catch(() => undefined);
    }
  }, [project]);

  if (isLoading) return <PageLoader label="Loading project" />;
  if (error || !project) {
    const notFound = error instanceof ApiError && (error.status === 404 || error.status === 422);
    return (
      <EmptyState
        icon={<Music2 size={20} />}
        title={notFound ? "Project not found" : "Couldn't load this project"}
        message={notFound ? "It may have been deleted, or it belongs to another account." : (error?.message ?? "")}
        action={<Button variant="secondary" onClick={() => router.push("/library")}>Back to library</Button>}
      />
    );
  }

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-5">
      <Link href="/library" className="inline-flex w-fit items-center gap-1.5 text-sm text-muted hover:text-text">
        <ArrowLeft size={15} /> Library
      </Link>
      <header className="flex items-start gap-4">
        <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-accent/30 to-success/10 text-accent">
          <Music2 size={26} />
        </div>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-2xl font-semibold tracking-tight">{project.title}</h1>
          <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
            {project.artist || "Unknown artist"}
            <Badge>{STATUS_LABELS[project.status]}</Badge>
          </p>
        </div>
        <button
          onClick={() => update.mutate({ id: project.id, body: { is_favourite: !project.is_favourite } })}
          aria-pressed={project.is_favourite}
          aria-label={project.is_favourite ? "Remove from favourites" : "Add to favourites"}
          className="rounded-lg p-2 text-muted hover:bg-panel hover:text-warning"
        >
          <Star size={20} className={project.is_favourite ? "fill-warning text-warning" : undefined} />
        </button>
        <ProjectActions project={project} afterDelete={() => router.replace("/library")} />
      </header>

      <nav aria-label="Project sections" className="-mx-4 flex gap-1 overflow-x-auto border-b border-border px-4 md:mx-0 md:px-0">
        {PROJECT_TABS.map((t) => {
          const href = `/projects/${project.id}/${t.slug}`;
          const active = pathname === href;
          return (
            <Link
              key={t.slug}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "-mb-px flex shrink-0 items-center gap-2 border-b-2 px-3 py-2.5 text-sm whitespace-nowrap transition-colors",
                active ? "border-accent text-text" : "border-transparent text-muted hover:text-text",
              )}
            >
              {t.label}
              {"phase" in t && <Badge className="hidden sm:inline-flex">P{t.phase}</Badge>}
            </Link>
          );
        })}
      </nav>
      {children}
    </div>
  );
}
