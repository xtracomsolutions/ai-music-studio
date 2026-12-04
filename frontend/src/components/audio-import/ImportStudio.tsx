"use client";

import { useQuery } from "@tanstack/react-query";
import { Link2, Mic, Upload } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { Card } from "@/components/shared/Card";
import { cn } from "@/components/shared/cn";
import { PageLoader } from "@/components/shared/Spinner";
import { importApi } from "@/services/api/imports";
import { RecordPanel } from "./RecordPanel";
import type { Destination } from "./shared";
import { UploadPanel } from "./UploadPanel";
import { YouTubePanel } from "./YouTubePanel";

const TABS = [
  { id: "upload", label: "Upload", icon: Upload },
  { id: "record", label: "Record", icon: Mic },
  { id: "youtube", label: "YouTube", icon: Link2 },
] as const;
type Tab = (typeof TABS)[number]["id"];

export function ImportStudio() {
  const params = useSearchParams();
  const router = useRouter();
  const tab: Tab = (TABS.find((t) => t.id === params.get("tab"))?.id ?? "upload") as Tab;
  const projectId = params.get("project") ?? "";
  const { data: limits, isLoading } = useQuery({ queryKey: ["import-limits"], queryFn: importApi.limits, staleTime: Infinity });
  const initialDestination: Destination = { mode: projectId ? "existing" : "new", title: "", projectId };

  const setTab = (id: Tab) => {
    const next = new URLSearchParams(params);
    next.set("tab", id);
    router.replace(`/import?${next.toString()}`, { scroll: false });
  };

  return (
    <div className="mx-auto flex max-w-3xl flex-col gap-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Import Studio</h1>
        <p className="text-sm text-muted">Bring in a song by uploading audio, recording it, or linking a YouTube video.</p>
      </div>

      <div role="tablist" aria-label="Import method" className="grid grid-cols-3 gap-1 rounded-xl border border-border bg-bg-2 p-1">
        {TABS.map(({ id, label, icon: Icon }) => (
          <button
            key={id}
            role="tab"
            aria-selected={tab === id}
            aria-controls={`panel-${id}`}
            onClick={() => setTab(id)}
            className={cn(
              "flex h-10 items-center justify-center gap-2 rounded-lg text-sm transition-colors",
              tab === id ? "bg-panel text-text shadow-panel" : "text-muted hover:text-text",
            )}
          >
            <Icon size={16} className={tab === id ? "text-accent" : undefined} />
            {label}
          </button>
        ))}
      </div>

      <Card id={`panel-${tab}`} role="tabpanel" className="p-5 md:p-6">
        {isLoading ? (
          <PageLoader />
        ) : tab === "upload" ? (
          <UploadPanel key={`u-${projectId}`} limits={limits} initialDestination={initialDestination} />
        ) : tab === "record" ? (
          <RecordPanel key={`r-${projectId}`} limits={limits} initialDestination={initialDestination} />
        ) : (
          <YouTubePanel key={`y-${projectId}`} initialDestination={initialDestination} />
        )}
      </Card>
    </div>
  );
}
