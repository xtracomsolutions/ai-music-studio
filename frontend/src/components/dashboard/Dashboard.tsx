"use client";

import { Activity, FileMusic, Folder, HardDrive, History, Link2, Mic, Music2, Star, Upload } from "lucide-react";
import Link from "next/link";
import type { ReactNode } from "react";
import { NewProjectButton } from "@/components/library/NewProjectButton";
import { ProjectCard } from "@/components/library/ProjectCard";
import { Button } from "@/components/shared/Button";
import { Card, CardHeader, EmptyState } from "@/components/shared/Card";
import { PageLoader } from "@/components/shared/Spinner";
import { useCurrentUser } from "@/hooks/useAuth";
import { useDashboard } from "@/hooks/useProjects";
import { stageLabel } from "@/services/music/transcription";
import type { Dashboard as DashboardData } from "@/types/api";
import { formatBytes, formatDuration, formatRelative, greeting } from "@/utils/format";

function Stat({ label, value, icon }: { label: string; value: number; icon: ReactNode }) {
  return (
    <Card className="flex items-center gap-4 p-4">
      <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-accent-soft text-accent">{icon}</div>
      <div>
        <p className="text-2xl font-semibold tabular-nums">{value}</p>
        <p className="text-xs text-muted">{label}</p>
      </div>
    </Card>
  );
}

export function StorageMeter({ storage }: { storage: DashboardData["storage"] }) {
  const pct = storage.quota_bytes ? Math.min(100, (storage.used_bytes / storage.quota_bytes) * 100) : 0;
  return (
    <div className="px-5 pb-5">
      <div className="flex items-baseline justify-between text-sm">
        <span className="font-medium">{formatBytes(storage.used_bytes)}</span>
        <span className="text-muted">of {formatBytes(storage.quota_bytes)}</span>
      </div>
      <div
        className="mt-2 h-2 overflow-hidden rounded-full bg-bg-2"
        role="meter"
        aria-label="Storage used"
        aria-valuenow={Math.round(pct)}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className="h-full rounded-full bg-gradient-to-r from-accent to-success" style={{ width: `${Math.max(pct, pct > 0 ? 2 : 0)}%` }} />
      </div>
      <dl className="mt-3 grid grid-cols-2 gap-2 text-xs text-muted">
        <div><dt>Source audio</dt><dd className="text-text">{formatBytes(storage.source_bytes)}</dd></div>
        <div><dt>Exports</dt><dd className="text-text">{formatBytes(storage.export_bytes)}</dd></div>
      </dl>
    </div>
  );
}

export function Dashboard() {
  const { data: user } = useCurrentUser();
  const { data, isLoading, error, refetch } = useDashboard();

  if (isLoading) return <PageLoader label="Loading dashboard" />;
  if (error || !data)
    return (
      <EmptyState
        icon={<Activity size={20} />}
        title="Couldn't load your dashboard"
        message={error instanceof Error ? error.message : "Something went wrong."}
        action={<Button variant="secondary" onClick={() => refetch()}>Try again</Button>}
      />
    );

  const firstName = user?.profile.display_name.split(" ")[0] ?? "";

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      {/* Welcome */}
      <section className="relative overflow-hidden rounded-2xl border border-border bg-gradient-to-br from-panel via-panel to-accent/15 p-6 md:p-8">
        <div aria-hidden className="pointer-events-none absolute -right-16 -top-16 h-56 w-56 rounded-full bg-accent/20 blur-3xl" />
        <p className="text-sm text-muted">{greeting()}{firstName && `, ${firstName}`}</p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight md:text-3xl">Turn any song into music you can play.</h1>
        <div className="mt-6 flex flex-wrap gap-2">
          <NewProjectButton size="lg" />
          <Link href="/import?tab=upload" className="inline-flex h-12 items-center gap-2 rounded-lg border border-border bg-panel px-5 text-base font-medium hover:bg-panel-hover">
            <Upload size={16} /> Import audio
          </Link>
          <Link href="/import?tab=record" className="inline-flex h-12 items-center gap-2 rounded-lg border border-border bg-panel px-5 text-base font-medium hover:bg-panel-hover">
            <Mic size={16} /> Record
          </Link>
          <Link href="/import?tab=youtube" className="inline-flex h-12 items-center gap-2 rounded-lg border border-border bg-panel px-5 text-base font-medium hover:bg-panel-hover">
            <Link2 size={16} /> Paste YouTube URL
          </Link>
        </div>
      </section>

      {/* Stats */}
      <section aria-label="Summary" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Projects" value={data.stats.total_projects} icon={<Music2 size={18} />} />
        <Stat label="Favourites" value={data.stats.favourite_count} icon={<Star size={18} />} />
        <Stat label="Ready to play" value={data.stats.ready_count} icon={<FileMusic size={18} />} />
        <Stat label="Processing" value={data.stats.processing_count} icon={<Activity size={18} />} />
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="flex flex-col gap-6 lg:col-span-2">
          {/* Recent projects */}
          <Card>
            <CardHeader
              title="Recent projects"
              icon={<History size={16} />}
              action={<Link href="/library" className="text-sm text-accent hover:underline">My Music Library</Link>}
            />
            {data.recent_projects.length ? (
              <div className="grid gap-3 px-5 pb-5 sm:grid-cols-2">
                {data.recent_projects.map((p) => <ProjectCard key={p.id} project={p} />)}
              </div>
            ) : (
              <EmptyState
                icon={<Music2 size={20} />}
                title="No projects yet"
                message="Create your first project to start building your music library."
                action={<NewProjectButton label="Create a project" />}
              />
            )}
          </Card>

          {/* Favourites */}
          <Card>
            <CardHeader title="Favourite songs" icon={<Star size={16} />} />
            {data.favourites.length ? (
              <div className="grid gap-3 px-5 pb-5 sm:grid-cols-2">
                {data.favourites.map((p) => <ProjectCard key={p.id} project={p} />)}
              </div>
            ) : (
              <p className="px-5 pb-5 text-sm text-muted">Star a project from its menu to pin it here.</p>
            )}
          </Card>
        </div>

        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader title="Processing queue" icon={<Activity size={16} />} />
            {data.processing_queue.length ? (
              <ul className="flex flex-col gap-3 px-5 pb-5">
                {data.processing_queue.map((j) => (
                  <li key={j.id}>
                    <div className="flex justify-between text-sm">
                      <Link href={`/projects/${j.project_id}/overview`} className="truncate hover:underline">{j.project_title}</Link>
                      <span className="text-muted tabular-nums">{j.progress}%</span>
                    </div>
                    <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-bg-2">
                      <div className="h-full bg-accent" style={{ width: `${j.progress}%` }} />
                    </div>
                    <p className="mt-1 text-xs text-muted">{stageLabel(j.current_stage, j.status)}</p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-5 pb-5 text-sm text-muted">No transcriptions running. Open a project with audio and choose Transcribe.</p>
            )}
          </Card>

          <Card>
            <CardHeader title="Recently imported" icon={<Upload size={16} />} />
            {data.recent_imports.length ? (
              <ul className="flex flex-col divide-y divide-border px-5 pb-3">
                {data.recent_imports.map((s) => (
                  <li key={s.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                    <Link href={`/projects/${s.project_id}/overview`} className="truncate hover:underline">
                      {s.original_filename ?? s.project_title}
                    </Link>
                    <span className="shrink-0 text-xs text-muted">{formatDuration(s.duration_seconds)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-5 pb-5 text-sm text-muted">Nothing imported yet. <Link href="/import" className="text-accent hover:underline">Import a song</Link>.</p>
            )}
          </Card>

          <Card>
            <CardHeader title="Saved sheet music" icon={<FileMusic size={16} />} />
            {data.saved_sheet_music.length ? (
              <ul className="flex flex-col divide-y divide-border px-5 pb-3">
                {data.saved_sheet_music.map((s) => (
                  <li key={s.id} className="flex items-center justify-between gap-2 py-2 text-sm">
                    <Link href={`/projects/${s.project_id}/sheet-music`} className="truncate hover:underline">{s.title}</Link>
                    <span className="shrink-0 text-xs text-muted">{formatRelative(s.updated_at)}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-5 pb-5 text-sm text-muted">Generated scores will appear here.</p>
            )}
          </Card>

          <Card>
            <CardHeader title="Storage" icon={<HardDrive size={16} />} />
            <StorageMeter storage={data.storage} />
          </Card>

          <Card>
            <CardHeader title="Library" icon={<Folder size={16} />} />
            <div className="px-5 pb-5">
              <Link href="/library" className="text-sm text-accent hover:underline">Browse all projects and folders →</Link>
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
